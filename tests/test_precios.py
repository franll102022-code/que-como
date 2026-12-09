"""Prueba del programa de precios con un zip SEPA de ejemplo armado a mano."""
import io, json, os, subprocess, sys, tempfile, zipfile
from pathlib import Path
RAIZ = Path(__file__).resolve().parent.parent

SUC = "id_comercio|id_bandera|id_sucursal|sucursales_provincia\n1|1|1|AR-C\n1|1|2|AR-B\n1|1|3|AR-X\n"
filas = ["id_comercio|id_bandera|id_sucursal|id_producto|productos_descripcion|productos_cantidad_presentacion|productos_unidad_medida_presentacion|productos_precio_lista"]
import random
random.seed(1)
def add(desc, q, u, base, n=12):
    for i in range(n):
        suc = random.choice([1, 2, 2, 3])  # la 3 es de otra provincia: no debe contar
        p = base * random.uniform(0.9, 1.1) * (50 if suc == 3 else 1)  # precio disparatado fuera de zona
        filas.append(f"1|1|{suc}|{i}|{desc}|{q}|{u}|{p:.2f}".replace('.', ','))
add('ARROZ LARGO FINO GALLO 1 KG', '1', 'Kilogramos', 4600)
add('ARROZ INTEGRAL GALLO 1 KG', '1', 'Kilogramos', 9000)       # excluido
add('FIDEOS TALLARINES MATARAZZO 500 G', '500', 'Gramos', 3300)
add('PECHUGA DE POLLO X KG', '1', 'Kilogramos', 12500)
add('MILANESA DE POLLO X KG', '1', 'Kilogramos', 9999)           # excluida
add('HUEVOS DE COLOR DOCENA', '1', 'Unidades', 6700)
add('ACEITE DE GIRASOL COCINERO 1,5 L', '1,5', 'Litros', 8200)
add('LECHE ENTERA LA SERENISIMA 1 L', '1', 'Litros', 1900, n=2)  # pocas muestras: mantiene anterior
PROD = "\n".join(filas) + "\n"

def main():
    with tempfile.TemporaryDirectory() as t:
        z = os.path.join(t, 'sepa.zip')
        with zipfile.ZipFile(z, 'w') as zf:
            zf.writestr('comercio-1/sucursales.csv', SUC)
            zf.writestr('comercio-1/productos.csv', PROD)
        salida = os.path.join(t, 'precios.json')
        subprocess.run([sys.executable, str(RAIZ / 'scripts/actualizar_precios.py'), '--archivo', z, '--salida', salida], check=True)
        d = json.load(open(salida))
        it = d['items']
        assert it['arroz']['fuente'] == 'precios_claros' and 4000 < it['arroz']['precio_kg'] < 5200, it['arroz']
        assert it['fideos']['fuente'] == 'precios_claros' and 5800 < it['fideos']['precio_kg'] < 7400, it['fideos']
        assert 11000 < it['pechuga']['precio_kg'] < 14000, it['pechuga']
        assert 9500 < it['huevos']['precio_kg'] < 13000, it['huevos']      # 6700 / 600 g * 1000 = 11167
        assert 5000 < it['aceite']['precio_kg'] < 6500, it['aceite']        # 8200 / (1,5*920 g) * 1000
        assert it['leche']['fuente'] == 'referencia', it['leche']
        assert it['asado']['fuente'] == 'referencia'
        print('TODO OK', {k: (v['precio_kg'], v['fuente']) for k, v in it.items() if v['fuente'] == 'precios_claros'})

main()
