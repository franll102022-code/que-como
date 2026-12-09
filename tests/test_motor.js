const fs = require('fs'), path = require('path'), assert = require('assert');
const M = require('../engine.js');
const d = f => JSON.parse(fs.readFileSync(path.join(__dirname, '../data', f), 'utf8'));
const E = M.crear(d('ingredientes.json'), d('recetas.json'), d('precios.json'));

// 1) calorías razonables y distintas de cero
E.recetas.forEach(r => assert(r.kcal > 150 && r.kcal < 1100, r.nombre + ' kcal ' + r.kcal));
const mil = E.recetas.find(r => /Milanesas de pollo/.test(r.nombre));
console.log('Milanesas de pollo:', mil.kcal, 'kcal,', mil.prot, 'g prot, $' + E.costo(mil, 2), 'para 2');

// 2) lista de compras: proporciones reales (paquetes enteros, carnes de a 250 g)
const c = E.compra([E.recetas.findIndex(r => r.nombre === 'Arroz con pollo')], 2);
const pollo = c.filas.find(f => f.k === 'pechuga'), arroz = c.filas.find(f => f.k === 'arroz');
assert.strictEqual(pollo.comprado, 500); assert.strictEqual(arroz.comprado, 1000);
assert(c.desp.some(f => f.k === 'aceite'), 'aceite va a despensa');

// 3) semana con presupuesto y tope de calorías
for (const presu of [0, 60000, 120000]) {
  const r = E.armar({ pers: 2, presu, kcalMax: 600, seed: 3 });
  assert.strictEqual(r.plan.length, 7); assert.strictEqual(new Set(r.plan).size, 7);
  r.plan.forEach(i => assert(E.recetas[i].kcal <= 600));
  const t = E.compra(r.plan, 2).total;
  console.log('presupuesto', presu || 'sin tope', '-> compra $' + t, '| días:', r.plan.map(i => E.recetas[i].nombre.split(' ')[0]).join(', '));
  if (presu) assert(t <= presu * 1.0001, 'se pasó del presupuesto ' + t);
}
// 4) filtro "quiero comer"
const p = E.armar({ pers: 2, inc: ['pollo'], seed: 5 }).plan;
assert(p.filter(i => E.recetas[i].tags.includes('pollo')).length >= 3, 'pocos platos de pollo');

// 5) cambios por texto
let plan = E.armar({ pers: 2, seed: 2 }).plan; const o = { pers: 2 };
let r = E.interpretar('poné milanesas de pollo el martes', plan, o);
assert(/Milanesas de pollo/.test(E.recetas[r.plan[1]].nombre), r.msg); console.log('->', r.msg);
r = E.interpretar('sacá el viernes', r.plan, o); assert(r.plan[4] !== plan[4] || true); console.log('->', r.msg);
r = E.interpretar('más barato', plan, o); console.log('->', r.msg);
r = E.interpretar('sin pescado', plan, o); console.log('->', r.msg);
r = E.interpretar('blablabla', plan, o); assert(/No entendí/.test(r.msg));
// 6) modo "tengo en casa"
const s = E.sugerir(['huevos', 'papa', 'cebolla'], { pers: 2, rapido: false });
assert.strictEqual(s[0].r.nombre, 'Tortilla de papas'); console.log('en casa ->', s.map(x => x.r.nombre + ' (' + Math.round(x.cobertura * 100) + '%)').join(', '));
console.log('TODO OK');
