// Recordatorios de LDSA por correo. Corre en script.google.com (gratis), no en la página.
// Instalar: 1) pegar este archivo en un proyecto nuevo de script.google.com
//           2) Configuración del proyecto → Propiedades del script → CORREOS = a@gmail.com,b@gmail.com,c@gmail.com
//              (ahí quedan privados; no los pongas en este archivo, el repo es público)
//           3) Ejecutar `instalar` una vez y aceptar los permisos.
const BASE = 'https://nopnsiauqnakxqltzcls.supabase.co/rest/v1/';
const KEY = 'sb_publishable_ZWWlpewVkXPjkO8XEuhmrw_4qe44mTL';

function instalar() {
  ScriptApp.getProjectTriggers().forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('revisar').timeBased().everyMinutes(5).create();
  revisar();
}

// Objetivos abiertos de cada quien, un renglón por persona
function pendientes(leer) {
  const n = {};
  for (const g of leer('ldsa_goals?select=quien&hecho=is.false&order=quien')) n[g.quien || 'equipo'] = (n[g.quien || 'equipo'] || 0) + 1;
  const l = Object.keys(n).map(q => '- ' + q + ': ' + n[q]);
  return l.length ? 'Objetivos pendientes:\n' + l.join('\n') : 'No quedan objetivos pendientes.';
}

function revisar() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(1000)) return;
  try {
    const props = PropertiesService.getScriptProperties();
    const correos = props.getProperty('CORREOS');
    if (!correos) throw new Error('Falta la propiedad CORREOS');
    const estado = JSON.parse(props.getProperty('ESTADO') || '{}');
    const guardar = () => props.setProperty('ESTADO', JSON.stringify(estado));
    const ahora = Date.now();
    const fecha = t => Utilities.formatDate(new Date(t), Session.getScriptTimeZone(), 'dd/MM/yyyy HH:mm');
    // Si la consulta falla, fetch lanza error y no se toca nada.
    const leer = q => JSON.parse(UrlFetchApp.fetch(BASE + q, { headers: { apikey: KEY } }).getContentText());
    const reuniones = leer('ldsa_meetings?select=id,cuando,numero,avisos&order=cuando');

    for (const m of reuniones) {
      const inicio = +new Date(m.cuando);
      if (inicio <= ahora) continue;
      const vencidos = m.avisos.filter(a => ahora >= inicio - a * 60000);
      const nombre = 'LDSA #' + m.numero, fin = new Date(inicio + 3600000);
      const crear = () => CalendarApp.getDefaultCalendar().createEvent(nombre, new Date(inicio), fin,
        { description: 'En Discord.', guests: correos, sendInvites: true });
      if (!estado[m.id]) {
        const ev = crear();
        // La invitación ya avisa: no repetir los recordatorios cuya hora pasó antes de agendar.
        estado[m.id] = { ev: ev.getId(), inicio, nombre, enviados: vencidos };
        guardar();
        continue;
      }
      if (estado[m.id].inicio !== inicio) { // le cambiaron la hora en la página
        const antes = estado[m.id].inicio;
        let ev = CalendarApp.getDefaultCalendar().getEventById(estado[m.id].ev);
        if (ev) ev.setTime(new Date(inicio), fin); else ev = crear(); // quizá la borraron a mano
        estado[m.id] = { ev: ev.getId(), inicio, nombre, enviados: vencidos };
        guardar();
        MailApp.sendEmail(correos, 'Cambió de hora: ' + nombre + ', ' + fecha(inicio),
          nombre + ' pasó del ' + fecha(antes) + ' al ' + fecha(inicio) + ', en Discord.');
        continue;
      }
      const st = estado[m.id], faltan = vencidos.filter(a => !st.enviados.includes(a));
      if (!faltan.length) continue;
      MailApp.sendEmail(correos, 'Recordatorio: ' + st.nombre + ', ' + fecha(inicio),
        st.nombre + ' es el ' + fecha(inicio) + ', en Discord.\n\n' + pendientes(leer));
      st.enviados.push(...faltan);
      guardar();
    }

    const vivas = reuniones.map(m => m.id);
    for (const id of Object.keys(estado)) {
      const st = estado[id], futura = st.inicio > ahora;
      if (futura && vivas.includes(id)) continue;
      if (futura) { // la borraron de la página
        const ev = CalendarApp.getDefaultCalendar().getEventById(st.ev);
        if (ev) try { ev.deleteEvent(); } catch (e) { console.warn(e); } // quizá ya la borraron a mano
        MailApp.sendEmail(correos, 'Cancelada: ' + st.nombre, st.nombre + ' del ' + fecha(st.inicio) + ' se canceló.');
      }
      delete estado[id];
      guardar();
    }
  } finally { lock.releaseLock(); }
}
