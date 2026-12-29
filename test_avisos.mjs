// node --test test_avisos.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { avisos } from './supabase/functions/avisar/avisos.js';
const ver = (tabla, op, ...filas) => avisos({ tabla, op, filas }).map(s => [s.para.join(), s.aviso.title, s.aviso.body]);
const m = { id: 1, autor: 'Potus', texto: 'hola', archivos: [], reacciones: {} };
const g = { id: 1, texto: 'leer', quien: 'Yittan', creado_por: 'Potus' };
const r = { id: 1, numero: 12, cuando: '2027-01-01T00:00:00Z', creado_por: 'Ingrid' };

test('mensajes: a todos menos al autor', () => {
  assert.deepEqual(ver('ldsa_entries', 'INSERT', { n: { ...m, cita: { autor: 'Ingrid' } } }),
    [['Yittan', 'Potus', 'hola'], ['Ingrid', 'Potus te respondió', 'hola']]);
  assert.equal(ver('ldsa_entries', 'INSERT', { n: { ...m, texto: '', archivos: [{ type: 'audio/mp4', name: 'a' }] } })[0][2], '🎤 Audio');
  assert.ok(ver('ldsa_entries', 'INSERT', { n: { ...m, texto: 'x'.repeat(9999) } })[0][2].length < 200);
});
test('reacciones: solo las nuevas y ajenas', () => {
  const re = (o, n) => ver('ldsa_entries', 'UPDATE', { o: { ...m, reacciones: o }, n: { ...m, reacciones: n } });
  assert.deepEqual(re({ '🔥': ['Ingrid'] }, { '🔥': ['Ingrid', 'Yittan', 'Potus'] }), [['Potus', 'Yittan reaccionó 🔥', 'hola']]);
  assert.deepEqual(re({ '🔥': ['Ingrid'] }, { '🔥': [] }), []);
});
test('objetivos', () => {
  assert.deepEqual(ver('ldsa_goals', 'INSERT', { n: g }), [['Yittan', 'Potus te puso un objetivo', 'leer'], ['Ingrid', 'Nuevo objetivo de Yittan', 'leer']]);
  assert.deepEqual(ver('ldsa_goals', 'INSERT', { n: g }, { n: g }, { n: g }), [['Yittan,Ingrid', 'Nuevo objetivo para todos', 'leer']]);
  const t = x => ver('ldsa_goals', 'UPDATE', { n: { ...g, ...x }, o: g })[0].slice(0, 2).join(': ');
  assert.equal(t({ hecho: true }), 'Potus,Ingrid: Yittan cumplió un objetivo ✅');
  assert.equal(t({ hecho: true, fallido: true }), 'Potus,Ingrid: Yittan no cumplió un objetivo ❌');
  assert.equal(t({ hecho: false }), 'Potus,Ingrid: Yittan reabrió un objetivo');
  assert.equal(t({ quien: 'Ingrid' }), 'Ingrid: Yittan te pasó un objetivo');
});
test('objetivos por vencer y atrasados: uno por persona', () => {
  const f = (quien, texto, tarde) => ({ n: { ...g, quien, texto }, tarde });
  assert.deepEqual(ver('ldsa_goals', 'VENCE', f('Yittan', 'a', false), f('Potus', 'b', true), f('Potus', 'c', true)),
    [['Potus', 'Tienes 2 objetivos atrasados ⚠️', 'b · c'], ['Yittan', 'Tienes un objetivo para mañana ⏰', 'a']]);
  assert.deepEqual(ver('ldsa_goals', 'VENCE', f(null, 'a', true)).map(x => x[0]), ['Potus', 'Yittan', 'Ingrid']);
});
test('reuniones', () => {
  assert.deepEqual(ver('ldsa_meetings', 'INSERT', { n: r }), [['Potus,Yittan', 'LDSA #12 agendada', '']]);
  assert.deepEqual(ver('ldsa_meetings', 'UPDATE', { n: r, o: r }), [['Potus,Yittan,Ingrid', 'LDSA #12 cambió de hora', '']]);
  assert.equal(ver('ldsa_meetings', 'DELETE', { o: r })[0][1], 'LDSA #12 se canceló');
  assert.equal(ver('ldsa_meetings', 'RECORDAR', { n: r, min: 1440 })[0][1], 'LDSA #12 es en 1 día');
  assert.equal(ver('ldsa_meetings', 'RECORDAR', { n: r, min: 0 })[0][1], 'LDSA #12 empieza ahora');
  const p = pend => ver('ldsa_meetings', 'RECORDAR', { n: r, min: 60, pend })[0][2];
  assert.equal(p({ equipo: 1, Yittan: 1, Potus: 3 }), 'Pendientes: Potus 3 · equipo 1 · Yittan 1');
  assert.equal(p({}), 'Sin objetivos pendientes ✅');
});
