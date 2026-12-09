#!/usr/bin/env python3
"""Actualiza data/precios.json con precios reales de Precios Claros (base SEPA).

Uso:
  python scripts/actualizar_precios.py            # descarga y actualiza
  python scripts/actualizar_precios.py --archivo sepa.zip   # usa un zip ya descargado

Si algo falla NO toca precios.json (la app sigue con los precios anteriores) y sale con error.
"""
import argparse, csv, io, json, os, re, statistics, sys, tempfile, time, unicodedata, urllib.request, zipfile
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ING = RAIZ / 'data' / 'ingredientes.json'
OUT = RAIZ / 'data' / 'precios.json'
# Catálogos donde puede estar el dataset (se prueban en orden)
CKANS = [
    'https://datos.gob.ar/api/3/action/package_show?id=produccion-precios-claros---base-sepa',
    'https://datos.produccion.gob.ar/api/3/action/package_show?id=sepa-precios',
]
UA = {'User-Agent': 'que-como-precios/1.0 (proyecto personal)'}
# CABA y Buenos Aires. Se puede cambiar con la variable PROVINCIAS="AR-C,AR-B,AR-S"
PROVINCIAS = set(p.strip().upper() for p in os.environ.get('PROVINCIAS', 'AR-C,AR-B').split(','))
MIN_MUESTRAS = 5
DIAG = {}  # diagnóstico por ingrediente: en qué paso se pierden las filas
ZONA = {'filas_en_zona': 0}


def dg(k, paso, ejemplo=None):
    d = DIAG.setdefault(k, {'coincide': 0, 'excluido': 0, 'sin_peso': 0, 'peso_fuera_de_rango': 0, 'ok': 0, 'ejemplos': [], 'descartados': []})
    d[paso] += 1
    if ejemplo and paso == 'ok' and len(d['ejemplos']) < 3:
        d['ejemplos'].append(ejemplo)
    if ejemplo and paso != 'ok' and paso != 'coincide' and len(d['descartados']) < 2:
        d['descartados'].append(paso + ': ' + ejemplo)


def norm(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    return ''.join(c for c in t if unicodedata.category(c) != 'Mn')


def num(v):
    v = str(v or '').strip().replace('$', '').replace(' ', '')
    if not v:
        return None
    if ',' in v and '.' in v:
        v = v.replace('.', '').replace(',', '.')
    else:
        v = v.replace(',', '.')
    try:
        return float(v)
    except ValueError:
        return None


def gramos(qty, unidad, dens):
    """Convierte cantidad + unidad a gramos. None si no es peso/volumen."""
    u = norm(unidad)
    if qty is None or qty <= 0:
        return None
    if re.search(r'^(kg|kilo)', u): return qty * 1000
    if re.search(r'^(gr|g\b|gramo)', u): return qty
    if re.search(r'^(ml|mililitro|cc|cm3)', u): return qty * dens
    if re.search(r'^(l\b|lt|litro)', u): return qty * 1000 * dens
    return None


def gramos_desde_texto(desc, dens):
    m = re.search(r'(\d+(?:[.,]\d+)?)\s*(kg|kilos?|grs?|g|gramos?|ml|cc|lts?|l|litros?)\b', desc)
    if not m:
        return None
    return gramos(num(m.group(1)), m.group(2), dens)


def unidades_huevo(desc):
    if re.search(r'media docena|x ?6\b|6 un', desc): return 6
    if re.search(r'docena|x ?12\b|12 un|\b12\b', desc): return 12
    if re.search(r'x ?30\b|maple|30 un', desc): return 30
    if re.search(r'x ?18\b|18 un', desc): return 18
    return None


def col(cabecera, *claves):
    for i, c in enumerate(cabecera):
        c = norm(c)
        if all(k in c for k in claves):
            return i
    return None


def leer_csv(texto):
    muestra = texto[:4096]
    delim = '|' if muestra.count('|') > muestra.count(',') else (';' if muestra.count(';') > muestra.count(',') else ',')
    r = csv.reader(io.StringIO(texto), delimiter=delim)
    try:
        cab = next(r)
    except StopIteration:
        return [], []
    return cab, r


def miembros(zf, prof=0):
    """Recorre un zip (y zips anidados) devolviendo (nombre, bytes)."""
    for nombre in zf.namelist():
        if nombre.endswith('/'):
            continue
        datos = zf.read(nombre)
        if nombre.lower().endswith('.zip') and prof < 3:
            try:
                yield from miembros(zipfile.ZipFile(io.BytesIO(datos)), prof + 1)
                continue
            except zipfile.BadZipFile:
                pass
        yield nombre, datos


def decodificar(b):
    for enc in ('utf-8-sig', 'utf-8', 'latin-1'):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            continue
    return b.decode('latin-1', 'ignore')


def reglas(ing):
    out = {}
    for k, v in ing.items():
        out[k] = dict(
            inc=[re.compile(p) for p in v['include']],
            exc=re.compile(v['exclude']) if v.get('exclude') else None,
            peso=v.get('peso_g'), dens=v.get('densidad', 1.0), tipo=v['tipo'])
    return out


def procesar_zip(zf, R, muestras):
    """Acumula precios por kilo en muestras[k]. Devuelve cantidad de filas leídas."""
    sucursal_ok = {}
    filas = 0
    por_carpeta = {}
    for nombre, datos in miembros(zf):
        base = nombre.lower().rsplit('/', 1)
        carpeta = base[0] if len(base) > 1 else ''
        arch = base[-1]
        if arch.endswith('.csv') or arch.endswith('.txt'):
            por_carpeta.setdefault(carpeta, {})[arch] = datos
    for carpeta, archs in por_carpeta.items():
        # sucursales -> provincia
        suc = next((v for k, v in archs.items() if 'sucursal' in k), None)
        permitidas = None
        if suc:
            cab, rows = leer_csv(decodificar(suc))
            ic, ib, isu, ip = col(cab, 'id_comercio'), col(cab, 'id_bandera'), col(cab, 'id_sucursal'), col(cab, 'provincia')
            if None not in (ic, ib, isu, ip):
                permitidas = set()
                for r in rows:
                    try:
                        if r[ip].strip().upper() in PROVINCIAS:
                            permitidas.add((r[ic].strip(), r[ib].strip(), r[isu].strip()))
                    except IndexError:
                        pass
        prod = next((v for k, v in archs.items() if 'producto' in k), None)
        if not prod:
            continue
        cab, rows = leer_csv(decodificar(prod))
        ic, ib, isu = col(cab, 'id_comercio'), col(cab, 'id_bandera'), col(cab, 'id_sucursal')
        idesc = col(cab, 'descripcion')
        ipre = col(cab, 'precio_lista')
        iq, iu = col(cab, 'cantidad_presentacion'), col(cab, 'unidad_medida_presentacion')
        if idesc is None or ipre is None:
            continue
        for r in rows:
            filas += 1
            try:
                if permitidas is not None and None not in (ic, ib, isu):
                    if (r[ic].strip(), r[ib].strip(), r[isu].strip()) not in permitidas:
                        continue
                ZONA['filas_en_zona'] += 1
                desc = norm(r[idesc])
                precio = num(r[ipre])
                if not precio or precio <= 0:
                    continue
                for k, rg in R.items():
                    if not any(p.search(desc) for p in rg['inc']):
                        continue
                    dg(k, 'coincide')
                    if rg['exc'] and rg['exc'].search(desc):
                        dg(k, 'excluido', desc[:70])
                        continue
                    if k == 'huevos':
                        n = unidades_huevo(desc)
                        g = n * 50 if n else None
                    else:
                        g = gramos(num(r[iq]) if iq is not None else None, r[iu] if iu is not None else '', rg['dens'])
                        if g is None:
                            g = gramos_desde_texto(desc, rg['dens'])
                        if g is None and rg['tipo'] == 'w':
                            g = 1000  # suelto: se asume precio por kilo
                    if not g or g <= 0:
                        dg(k, 'sin_peso', desc[:70])
                        continue
                    if rg['peso'] and not (rg['peso'][0] <= g <= rg['peso'][1]):
                        dg(k, 'peso_fuera_de_rango', f'{desc[:55]} ({g:.0f} g)')
                        continue
                    dg(k, 'ok', f'{desc[:55]} | {g:.0f} g | ${precio:.0f} | ${precio / g * 1000:.0f}/kg')
                    muestras.setdefault(k, []).append(precio / g * 1000)
            except (IndexError, ValueError):
                continue
    return filas


def resumir(muestras, ing, previo):
    """Mediana sin atípicos; descarta lo que se aleja demasiado de la referencia."""
    items, avisos = {}, []
    for k, v in ing.items():
        ref = previo.get(k, {}).get('precio_kg') or v['precio_ref_kg']
        xs = sorted(muestras.get(k, []))
        if len(xs) >= MIN_MUESTRAS:
            med = statistics.median(xs)
            xs = [x for x in xs if 0.5 * med <= x <= 2 * med]
            med = statistics.median(xs)
            if 0.4 * ref <= med <= 2.5 * ref and len(xs) >= MIN_MUESTRAS:
                items[k] = dict(precio_kg=round(med), fuente='precios_claros', muestras=len(xs), confianza='alta' if len(xs) >= 30 else 'media')
                continue
            avisos.append(f'{k}: mediana {med:.0f} fuera de rango vs {ref:.0f}; se mantiene el anterior')
        else:
            avisos.append(f'{k}: solo {len(xs)} muestras; se mantiene el anterior')
        p = previo.get(k) or {}
        items[k] = dict(precio_kg=round(ref), fuente=p.get('fuente', 'referencia'), muestras=p.get('muestras', 0), confianza=p.get('confianza', v['confianza']), fecha_dato=p.get('fecha_dato', previo.get('_fecha')))
    return items, avisos


def con_reintentos(fn, intentos=3, espera=15, etiqueta=''):
    ultimo = None
    for i in range(1, intentos + 1):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            ultimo = e
            print(f'  intento {i}/{intentos} falló ({etiqueta}): {e}', flush=True)
            if i < intentos:
                time.sleep(espera * i)
    raise ultimo


def descargar(url, destino):
    def hacer():
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=180) as r, open(destino, 'wb') as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
    con_reintentos(hacer, etiqueta=url)


def candidatos():
    """Archivos zip del dataset, del más reciente al más viejo, de todos los catálogos."""
    out = []
    for api in CKANS:
        try:
            def pedir():
                req = urllib.request.Request(api, headers=UA)
                with urllib.request.urlopen(req, timeout=60) as r:
                    return json.load(r)
            data = con_reintentos(pedir, etiqueta=api)
            recs = [x for x in data['result']['resources'] if x.get('url') and (str(x.get('format', '')).lower() in ('zip', '') or str(x['url']).lower().endswith('.zip'))]
            recs.sort(key=lambda x: (x.get('last_modified') or x.get('modified') or x.get('created') or ''), reverse=True)
            print(f'Catálogo OK: {api} ({len(recs)} archivos)', flush=True)
            for x in recs[:7]:
                print('  -', x.get('name') or '(sin nombre)', x.get('last_modified') or x.get('modified') or '', x['url'], flush=True)
            out += recs
        except Exception as e:  # noqa: BLE001
            print(f'Catálogo no disponible: {api} -> {e}', flush=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--archivo', help='zip SEPA ya descargado')
    ap.add_argument('--salida', default=str(OUT))
    a = ap.parse_args()
    ing = json.load(open(ING, encoding='utf-8'))
    salida = Path(a.salida)
    previo_doc = json.load(open(salida, encoding='utf-8')) if salida.exists() else {}
    previo = previo_doc.get('items', {})
    previo['_fecha'] = previo_doc.get('fecha')
    R = reglas(ing)
    muestras = {}
    with tempfile.TemporaryDirectory() as tmp:
        if a.archivo:
            ruta = a.archivo
        else:
            cands = candidatos()
            if not cands:
                raise RuntimeError('Ningún catálogo de datos abiertos respondió. Mirá las líneas "Catálogo no disponible" más arriba.')
            ruta = os.path.join(tmp, 'sepa.zip')
            ok = False
            for rec in cands[:4]:
                print('Descargando', rec.get('name') or rec['url'], '->', rec['url'], flush=True)
                try:
                    descargar(rec['url'], ruta)
                    zipfile.ZipFile(ruta).close()
                    ok = True
                    break
                except Exception as e:  # noqa: BLE001
                    print('  no sirvió este archivo:', e, flush=True)
            if not ok:
                raise RuntimeError('No pude descargar ninguno de los archivos probados. Mirá las líneas "no sirvió este archivo" más arriba.')
        with zipfile.ZipFile(ruta) as zf:
            filas = procesar_zip(zf, R, muestras)
    print(f'Filas leídas: {filas}')
    if filas == 0:
        raise RuntimeError('No pude leer ninguna fila de productos: el formato del archivo cambió.')
    print(f'Filas dentro de la zona ({", ".join(sorted(PROVINCIAS))}): {ZONA["filas_en_zona"]}')
    print('--- Diagnóstico por ingrediente ---')
    for k in ing:
        d = DIAG.get(k)
        if not d:
            print(f'{k}: ninguna fila coincide con el nombre')
            continue
        print(f'{k}: coincide={d["coincide"]} excluido={d["excluido"]} sin_peso={d["sin_peso"]} peso_fuera={d["peso_fuera_de_rango"]} ok={d["ok"]}')
        for e in d['ejemplos']:
            print('     ok  ', e)
        if d['ok'] == 0:
            for e in d['descartados']:
                print('     perdido', e)
    print('--- Fin del diagnóstico ---')
    items, avisos = resumir(muestras, ing, previo)
    reales = sum(1 for v in items.values() if v['fuente'] == 'precios_claros')
    if reales == 0:
        raise RuntimeError('Ningún ingrediente tuvo suficientes precios: no actualizo nada.')
    doc = dict(fecha=date.today().isoformat(), origen='precios_claros', nota=f'{reales} de {len(items)} precios salen de Precios Claros ({", ".join(sorted(PROVINCIAS))}); el resto son de referencia.', items=items)
    salida.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'OK: {reales}/{len(items)} ingredientes con precio real')
    for x in avisos:
        print('  aviso:', x)


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print('ERROR:', e, file=sys.stderr)
        sys.exit(1)
