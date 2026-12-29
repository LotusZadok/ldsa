// De un cambio en la base a los avisos que salen. Sin efectos: se prueba con `node --test`.
export const EQUIPO = ['Potus', 'Yittan', 'Ingrid'];
const corto = s => (s = String(s ?? ''), s.length > 180 ? s.slice(0, 180) + '…' : s);
const TIPOS = { image: '📷 Foto', video: '🎬 Video', audio: '🎤 Audio' };
const resumen = m => corto(m.texto || (f => f ? TIPOS[f.type?.split('/')[0]] || '📎 ' + f.name : '')(m.archivos?.[0]));
const falta = min => min === 0 ? 'empieza ahora' : 'es en ' + ({ 1440: '1 día', 180: '3 horas', 60: '1 hora' }[min] ?? min + ' min');

// {Potus: 2, equipo: 1} → 'Pendientes: Potus 2 · equipo 1'
const pendientes = p => { const l = Object.entries(p ?? {}).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])); return l.length ? 'Pendientes: ' + l.map(x => x.join(' ')).join(' · ') : 'Sin objetivos pendientes ✅'; };

// evento: {tabla, op, filas:[{n: fila nueva, o: fila vieja}]} → [{para:[nombres], aviso}]
// El aviso puede llevar `cuando` (ISO): cada teléfono lo muestra en su propia hora.
export function avisos({ tabla, op, filas }) {
  const todosMenos = q => EQUIPO.filter(x => x !== q), sale = [];
  const di = (para, title, body, tag, ir, extra) => para.length && sale.push({ para, aviso: { title, body, tag, ir, ...extra } });
  if (tabla === 'ldsa_entries') for (const { n, o } of filas) {
    if (op === 'INSERT') for (const p of todosMenos(n.autor))
      di([p], n.cita?.autor === p ? n.autor + ' te respondió' : n.autor, resumen(n), 'm' + n.id, 'bitacora');
    else if (EQUIPO.includes(n.autor)) for (const [em, q] of Object.entries(n.reacciones ?? {}))
      for (const x of q) if (x !== n.autor && !o.reacciones?.[em]?.includes(x))
        di([n.autor], `${x} reaccionó ${em}`, resumen(n), 'r' + n.id + x, 'bitacora');
  }
  // Una notificación por persona, aunque tenga varios. Lo que no es de nadie del equipo les llega a todos.
  if (tabla === 'ldsa_goals' && op === 'VENCE') for (const p of EQUIPO) for (const tarde of [false, true]) {
    const suyos = filas.filter(f => f.tarde === tarde && (f.n.quien === p || !EQUIPO.includes(f.n.quien))).map(f => f.n.texto), k = suyos.length;
    if (k) di([p], (k > 1 ? `Tienes ${k} objetivos` : 'Tienes un objetivo') + (tarde ? ` atrasado${k > 1 ? 's' : ''} ⚠️` : ` para mañana ⏰`),
      corto(suyos.join(' · ')), tarde ? 'atrasado' : 'vence', 'objetivos');
  }
  else if (tabla === 'ldsa_goals') {
    if (op === 'INSERT' && filas.length > 1)
      di(todosMenos(filas[0].n.creado_por), 'Nuevo objetivo para todos', corto(filas[0].n.texto), 'g' + filas[0].n.id, 'objetivos');
    else for (const { n, o } of filas) {
      const quien = n.quien || 'equipo', cuerpo = corto(n.texto), tag = 'g' + n.id;
      if (op === 'INSERT') for (const p of todosMenos(n.creado_por))
        di([p], p === n.quien ? `${n.creado_por || 'Alguien'} te puso un objetivo` : 'Nuevo objetivo de ' + quien, cuerpo, tag, 'objetivos');
      else if (o.quien !== n.quien) { if (EQUIPO.includes(o.quien)) di([n.quien], `${o.quien} te pasó un objetivo`, cuerpo, tag, 'objetivos'); }
      else di(todosMenos(n.quien), !n.hecho ? `${quien} reabrió un objetivo` : n.fallido ? `${quien} no cumplió un objetivo ❌` : `${quien} cumplió un objetivo ✅`, cuerpo, tag, 'objetivos');
    }
  }
  if (tabla === 'ldsa_meetings') for (const { n, o, min, pend } of filas) {
    const m = n ?? o, nombre = 'LDSA #' + m.numero, extra = { cuando: m.cuando };
    if (op === 'INSERT') di(todosMenos(m.creado_por), nombre + ' agendada', '', 'j' + m.id, 'reuniones', extra);
    if (op === 'UPDATE') di(EQUIPO, nombre + ' cambió de hora', '', 'j' + m.id, 'reuniones', extra);
    if (op === 'DELETE') di(EQUIPO, nombre + ' se canceló', '', 'j' + m.id, 'reuniones', extra);
    if (op === 'RECORDAR') di(EQUIPO, `${nombre} ${falta(min)}`, pendientes(pend), 'j' + m.id, 'reuniones', extra);
  }
  return sale;
}
