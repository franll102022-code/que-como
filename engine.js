/* Motor de menús (sin IA): calorías, precios, lista de compras y armado de la semana.
   Funciona en el navegador (window.Motor) y en Node (para las pruebas). */
(function (root) {
  const DIAS = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo'];
  const norm = t => String(t || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
  const R5 = n => Math.round(n / 5) * 5;
  const GRUPOS = {
    pollo: ['pechuga', 'pata_muslo'], carne: ['bola_lomo', 'carne_picada', 'paleta', 'asado'],
    pescado: ['merluza', 'atun'], pasta: ['fideos'], arroz: ['arroz'], huevos: ['huevos'], legumbres: ['lentejas']
  };
  const VEG = ['papa', 'zapallo', 'zanahoria', 'cebolla', 'tomate', 'morron', 'acelga', 'lechuga'];

  function rng(seed) { let a = seed >>> 0; return () => { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }

  function crear(ING, REC, PRE) {
    const precioG = k => (PRE.items[k] ? PRE.items[k].precio_kg : ING[k].precio_ref_kg) / 1000;
    const recetas = REC.map((r, i) => {
      const keys = r.ing.map(x => x.k);
      const tags = [];
      for (const [t, ks] of Object.entries(GRUPOS)) if (keys.some(k => ks.includes(k))) tags.push(t);
      if (/ñoqui/i.test(r.nombre)) tags.push('pasta');
      if (keys.filter(k => VEG.includes(k)).length >= 3 && !tags.includes('verduras')) tags.push('verduras');
      const conCarne = keys.some(k => GRUPOS.pollo.concat(GRUPOS.carne, GRUPOS.pescado).includes(k));
      if (!conCarne) tags.push('vegetariano');
      const kcal = r.ing.reduce((a, x) => a + ING[x.k].kcal * x.g / 100, 0);
      const prot = r.ing.reduce((a, x) => a + ING[x.k].prot * x.g / 100, 0);
      const grupo = ['pollo', 'carne', 'pescado'].find(t => tags.includes(t)) || (tags.includes('huevos') ? 'huevos' : 'veg');
      return { ...r, id: i, tags, grupo, kcal: R5(kcal), prot: Math.round(prot), costoPers: r.ing.reduce((a, x) => a + x.g * precioG(x.k), 0), n: norm(r.nombre) };
    });
    const costo = (r, pers) => Math.round(r.costoPers * pers);

    function compra(ids, pers) {
      const tot = {};
      ids.forEach(id => recetas[id].ing.forEach(x => { tot[x.k] = (tot[x.k] || 0) + x.g * pers; }));
      const filas = [], desp = []; let suma = 0;
      for (const [k, g] of Object.entries(tot)) {
        const it = ING[k], pk = PRE.items[k] ? PRE.items[k].precio_kg : it.precio_ref_kg;
        const conf = PRE.items[k] ? PRE.items[k].confianza : it.confianza;
        let texto, precio, comprado;
        if (it.tipo === 'w') { comprado = Math.ceil(g / 250) * 250; texto = it.nombre + ' · ' + (comprado >= 1000 ? (comprado / 1000).toString().replace('.', ',') + ' kg' : comprado + ' g'); precio = comprado * pk / 1000; }
        else { const n = Math.max(1, Math.ceil(g / it.pack)); comprado = n * it.pack; texto = n + ' × ' + it.nombre; precio = comprado * pk / 1000; }
        const fila = { k, texto, precio: Math.round(precio), usado: Math.round(g), comprado, conf, fuente: PRE.items[k] ? PRE.items[k].fuente : 'referencia' };
        if (it.despensa) desp.push(fila); else { filas.push(fila); suma += fila.precio; }
      }
      filas.sort((a, b) => b.precio - a.precio);
      return { filas, desp, total: suma };
    }

    function elegibles(o) {
      let pool = recetas.filter(r => !o.kcalMax || r.kcal <= o.kcalMax);
      let relajado = false;
      if (pool.length < 7) { pool = recetas.slice().sort((a, b) => a.kcal - b.kcal).slice(0, Math.max(7, pool.length)); relajado = true; }
      return { pool, relajado };
    }

    function armar(o) {
      const { pers = 2, presu = 0, inc = [], seed = 1, fijos = {}, excluir = [] } = o;
      const rnd = rng(seed), { pool: base, relajado } = elegibles(o);
      const pool = base.filter(r => !excluir.some(t => r.tags.includes(t)));
      const useP = pool.length >= 7 ? pool : base;
      const libres = [0, 1, 2, 3, 4, 5, 6].filter(d => fijos[d] == null);
      const usados = new Set(Object.values(fijos));
      let mejor = null, mejorPen = Infinity;
      for (let it = 0; it < 2500; it++) {
        const plan = []; const tomados = new Set(usados);
        for (let d = 0; d < 7; d++) {
          if (fijos[d] != null) { plan[d] = fijos[d]; continue; }
          let r, tries = 0;
          do { r = useP[Math.floor(rnd() * useP.length)]; tries++; } while (tomados.has(r.id) && tries < 40);
          plan[d] = r.id; tomados.add(r.id);
        }
        const rs = plan.map(i => recetas[i]);
        const cnt = {}; rs.forEach(r => { cnt[r.grupo] = (cnt[r.grupo] || 0) + 1; });
        let pen = Object.entries(cnt).reduce((a, [g, c]) => a + Math.max(0, c - (inc.includes(g) ? 4 : 2)) * 6, 0);
        pen += new Set(plan).size < 7 ? 40 : 0;
        const tot = compra(plan, pers).total;
        if (presu && tot > presu) pen += 50 + (tot - presu) / presu * 100;
        pen += rnd() * 2; // entre los planes buenos, elige uno al azar para que no sea siempre el mismo
        if (inc.length) pen -= rs.filter(r => inc.some(t => r.tags.includes(t))).length * 2;
        if (pen < mejorPen) { mejorPen = pen; mejor = plan; }
      }
      return { plan: mejor, relajado };
    }

    function cambiarDia(plan, d, modo, o) {
      const { pers = 2, kcalMax = 0 } = o || {}, rnd = rng((o && o.seed) || Date.now());
      const actual = recetas[plan[d]];
      let cand = recetas.filter(r => !plan.includes(r.id) && (!kcalMax || r.kcal <= kcalMax));
      if (modo === 'barato') cand = cand.filter(r => r.costoPers < actual.costoPers).sort((a, b) => a.costoPers - b.costoPers).slice(0, 4);
      else if (modo === 'kcal') cand = cand.filter(r => r.kcal < actual.kcal).sort((a, b) => a.kcal - b.kcal).slice(0, 4);
      else if (modo === 'prot') cand = cand.filter(r => r.prot > actual.prot).sort((a, b) => b.prot - a.prot).slice(0, 4);
      if (!cand.length) return null;
      const nuevo = cand[Math.floor(rnd() * cand.length)].id, p = plan.slice(); p[d] = nuevo; return p;
    }

    function diaDe(plan, modo, pers) {
      const rs = plan.map((i, d) => ({ d, r: recetas[i] }));
      const ord = modo === 'barato' ? rs.sort((a, b) => b.r.costoPers - a.r.costoPers) : modo === 'kcal' ? rs.sort((a, b) => b.r.kcal - a.r.kcal) : rs.sort((a, b) => a.r.prot - b.r.prot);
      return ord.map(x => x.d);
    }

    function mejorar(plan, modo, o) {
      for (const d of diaDe(plan, modo, o.pers)) { const p = cambiarDia(plan, d, modo, o); if (p) return { plan: p, dia: d }; }
      return null;
    }

    const ALIAS = { lunes: 0, lun: 0, martes: 1, mar: 1, miercoles: 2, mie: 2, jueves: 3, jue: 3, viernes: 4, vie: 4, sabado: 5, sab: 5, domingo: 6, dom: 6 };
    const STOP = new Set('de con y el la los las un una al del en para por que quiero pone poner pon pone poneme dame cambia cambiar cambiame saca sacar saca sacame borra borrar el dia mejor otro otra algo mas menos sin no hoy plato comida'.split(' '));
    const raiz = w => w.length > 4 ? w.replace(/(es|s)$/, '') : w;

    function interpretar(texto, plan, o) {
      const t = norm(texto), palabras = t.split(/[^a-zñ]+/).filter(Boolean);
      const dias = palabras.filter(w => ALIAS[w] != null).map(w => ALIAS[w]);
      if (/mas barato|baratos?\b/.test(t) && !dias.length && !/\bno\b/.test(t)) { const r = mejorar(plan, 'barato', o); return r ? { plan: r.plan, msg: 'Cambié ' + DIAS[r.dia] + ' por algo más barato.' } : { plan, msg: 'No encontré nada más barato para cambiar.' }; }
      if (/menos calorias|mas liviano|liviano|light/.test(t)) { const r = mejorar(plan, 'kcal', o); return r ? { plan: r.plan, msg: 'Cambié ' + DIAS[r.dia] + ' por algo con menos calorías.' } : { plan, msg: 'No encontré nada con menos calorías.' }; }
      if (/mas proteina|proteico/.test(t)) { const r = mejorar(plan, 'prot', o); return r ? { plan: r.plan, msg: 'Cambié ' + DIAS[r.dia] + ' por algo con más proteína.' } : { plan, msg: 'No encontré nada con más proteína.' }; }
      const claves = palabras.filter(w => !STOP.has(w) && ALIAS[w] == null && w.length > 2).map(raiz);
      let mejorR = null, mejorS = 0;
      if (claves.length) for (const r of recetas) {
        const rw = r.n.split(/[^a-zñ]+/).filter(Boolean).map(raiz);
        const s = claves.filter(c => rw.includes(c)).length * 3 + (claves.some(c => r.tags.includes(c)) ? 1 : 0) - (plan.includes(r.id) ? 0.5 : 0);
        if (s > mejorS) { mejorS = s; mejorR = r; }
      }
      const quita = /\b(saca|sacar|saque|borra|borrar|cambia|cambiar|cambiame|sin)\b/.test(t);
      if (/\bsin\b/.test(t) && claves.length) {
        const tag = claves.map(c => Object.keys(GRUPOS).concat('vegetariano').find(g => norm(g).startsWith(c.slice(0, 4)))).find(Boolean);
        if (tag) { let p = plan.slice(), n = 0; for (let d = 0; d < 7; d++) if (recetas[p[d]].tags.includes(tag)) { const q = cambiarDia(p, d, 'azar', { ...o, seed: d + 7 }); if (q) { p = q; n++; } } return { plan: p, msg: n ? 'Saqué ' + n + ' plato(s) con ' + tag + '.' : 'No había platos con ' + tag + '.' }; }
      }
      if (mejorR && mejorS >= 3) {
        const d = dias.length ? dias[0] : diaDe(plan, 'barato', o.pers)[0];
        const p = plan.slice(), j = p.indexOf(mejorR.id); if (j >= 0 && j !== d) p[j] = plan[d];
        p[d] = mejorR.id; return { plan: p, msg: 'Puse "' + mejorR.nombre + '" el ' + DIAS[d].toLowerCase() + '.' };
      }
      if (dias.length && quita) { const p = cambiarDia(plan, dias[0], 'azar', { ...o, seed: Date.now() }); return p ? { plan: p, msg: 'Cambié el ' + DIAS[dias[0]].toLowerCase() + ' por otro plato.' } : { plan, msg: 'No encontré otro plato para ese día.' }; }
      return { plan, msg: 'No entendí qué cambiar. Probá con: "poné milanesas el martes", "sacá el viernes" o "sin pescado".' };
    }

    function sugerir(tengo, o) {
      const { pers = 2, rapido = false } = o, T = new Set(tengo);
      const out = recetas.filter(r => !rapido || r.min <= 25).map(r => {
        const nec = r.ing.filter(x => !ING[x.k].despensa), falta = nec.filter(x => !T.has(x.k));
        const cobertura = nec.length ? 1 - falta.length / nec.length : 1;
        return { r, cobertura, falta, costoFalta: Math.round(falta.reduce((a, x) => a + x.g * pers * precioG(x.k), 0)), tiene: nec.filter(x => T.has(x.k)) };
      });
      out.sort((a, b) => b.cobertura - a.cobertura || a.costoFalta - b.costoFalta);
      return out.slice(0, 4);
    }

    return { ING, PRE, recetas, compra, armar, cambiarDia, mejorar, interpretar, sugerir, costo, DIAS, GRUPOS };
  }
  const API = { crear, norm, GRUPOS, DIAS };
  if (typeof module !== 'undefined' && module.exports) module.exports = API; else root.Motor = API;
})(typeof window !== 'undefined' ? window : globalThis);
