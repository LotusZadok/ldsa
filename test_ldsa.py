"""Prueba la página y recordatorios.gs contra un Supabase falso (no toca datos reales).
pip install playwright && python test_ldsa.py [captura.png]
Los avisos se prueban aparte: node --test test_avisos.mjs"""
import sys, uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse, parse_qsl
from playwright.sync_api import sync_playwright, expect

AQUI = Path(__file__).parent
ahora = datetime.now(timezone.utc)
iso = lambda d: d.isoformat()
msg = lambda i, autor, texto, creado=None: dict(id=f'm{i}', fecha=None, autor=autor, texto=texto, archivos=[],
    creado=iso(creado or ahora - timedelta(seconds=200 - i)), reacciones={}, cita=None, editado=None)
DB = {
    'ldsa_entries': [msg(i, 'Yittan', f'mensaje {i}') for i in range(60)],
    'ldsa_goals': [dict(id='g1', texto='de Potus', quien='Potus', para=None, hecho=False, creado=iso(ahora)),
                   dict(id='g2', texto='de Ingrid', quien='Ingrid', para=None, hecho=False, creado=iso(ahora))],
    'ldsa_meetings': [dict(id='r1', cuando=iso(ahora + timedelta(days=5)), tema='LDSA #10', numero=10, avisos=[1440, 60])],
}
borrados = []

def supabase(route):
    q, u = route.request, urlparse(route.request.url)
    if '/storage/' in u.path:
        if q.method == 'DELETE': borrados.extend(q.post_data_json['prefixes'])
        return route.fulfill(status=200, json={})
    t, p = DB[u.path.split('/')[-1]], dict(parse_qsl(u.query))
    filas = [f for f in t if ('id' not in p or f['id'] == p['id'][3:])
             and ('hecho' not in p or f['hecho'] == (p['hecho'] == 'is.true'))
             and ('fijado' not in p or f.get('fijado'))
             and ('texto' not in p or p['texto'][7:-1].lower() in f['texto'].lower())]
    if q.method == 'GET':
        if p.get('order') == 'creado.desc': filas.sort(key=lambda f: f['creado'], reverse=True)
        return route.fulfill(json=filas[:int(p.get('limit', 999))])
    if q.method == 'POST':
        nuevas = q.post_data_json
        for f in nuevas if isinstance(nuevas, list) else [nuevas]:
            t.append({'id': str(uuid.uuid4()), 'creado': iso(datetime.now(timezone.utc)), 'hecho': False, 'fallido': False, 'reacciones': {}, **f})
        return route.fulfill(status=201, body='')
    for f in filas: t.remove(f) if q.method == 'DELETE' else f.update(q.post_data_json)
    route.fulfill(status=204, body='')

def pagina(pg):
    errores = []
    pg.on('pageerror', lambda e: errores.append(str(e)))
    pg.route('https://*.supabase.co/**', supabase)
    pg.route('https://ldsa.test/', lambda r: r.fulfill(content_type='text/html', body=(AQUI / 'index.html').read_text('utf-8')))
    pg.goto('https://ldsa.test/')

    # Identidad obligatoria y recordada
    for _ in range(3): pg.keyboard.press('Escape')
    expect(pg.locator('#yo')).to_be_visible()
    pg.click('#yo button:text-is("Potus")')
    pg.reload()
    expect(pg.locator('#entries')).to_contain_text('mensaje 59')
    expect(pg.locator('#yo')).to_be_hidden()

    # Mensajes seguidos en un bloque: lo corta otra persona, 5 minutos o una búsqueda
    base = DB['ldsa_entries'][:]
    t = ahora + timedelta(seconds=1)
    DB['ldsa_entries'] += [msg(700 + i, q, 'bloque', t + timedelta(minutes=m)) for i, (q, m) in enumerate([('Ingrid', 0), ('Ingrid', 4), ('Ingrid', 8), ('Ingrid', 14), ('Potus', 15), ('Ingrid', 16)])]
    pg.evaluate("dispatchEvent(new Event('focus'))"); expect(pg.locator('[data-k=m705]')).to_be_visible()
    sigue = lambda: [pg.locator(f'[data-k=m{700 + i}]').evaluate("n=>n.classList.contains('sigue')") for i in range(6)]
    if (t + timedelta(minutes=16)).astimezone().date() == ahora.astimezone().date(): assert sigue() == [False, True, True, False, False, False], sigue()
    pg.fill('#buscar', 'bloque'); expect(pg.locator('#entries p')).to_have_count(6); assert not any(sigue())
    pg.fill('#buscar', ''); DB['ldsa_entries'][:] = base
    expect(pg.locator('[data-k=m705]')).to_have_count(0, timeout=8000)

    # Paginado, abre al fondo
    expect(pg.locator('text="mensaje 0"')).to_have_count(0)
    assert pg.evaluate('entries.scrollHeight-entries.scrollTop-entries.clientHeight') < 5
    pg.click('text=Ver anteriores')
    expect(pg.locator('text="mensaje 0"')).to_have_count(1)
    assert pg.evaluate('entries.scrollTop') > 100, 'no debe saltar al ver anteriores'

    # Enter envía, Shift+Enter no; vacío no envía; doble envío no duplica
    n = len(DB['ldsa_entries'])
    pg.focus('#etexto'); pg.keyboard.press('Enter')
    pg.keyboard.type('hola <b>'); pg.keyboard.press('Shift+Enter'); pg.keyboard.type('https://x.com/a?b=1&c=2')
    pg.evaluate('fe.requestSubmit();fe.requestSubmit()')
    ultimo = pg.locator('#entries > li').last
    expect(ultimo).to_contain_text('hola <b>')
    assert len(DB['ldsa_entries']) == n + 1 and '\n' in DB['ldsa_entries'][-1]['texto']
    assert ultimo.locator('p a').get_attribute('href') == 'https://x.com/a?b=1&c=2'
    expect(pg.locator('#etexto')).to_have_value('')

    # Editar conserva el borrador
    pg.fill('#etexto', 'borrador')
    ultimo.locator('summary').click(); ultimo.locator('text=Editar').click()
    pg.fill('#etexto', 'corregido'); pg.keyboard.press('Enter')
    expect(ultimo).to_contain_text('editado')
    expect(pg.locator('#etexto')).to_have_value('borrador')
    assert DB['ldsa_entries'][-1]['texto'] == 'corregido'
    pg.fill('#etexto', '')

    # Responder + video sin texto; lo ajeno no se edita ni se borra
    ajeno = pg.locator('[data-k=m59]')
    ajeno.locator('summary').click()
    expect(ajeno.locator('text=Editar')).to_have_count(0); expect(ajeno.locator('[data-del]')).to_have_count(0)
    ajeno.locator('text=Responder').click()
    pg.set_input_files('#efiles', dict(name='v.mp4', mimeType='video/mp4', buffer=b'x'))
    expect(pg.locator('#adj')).to_contain_text('v.mp4')
    pg.focus('#etexto'); pg.keyboard.press('Enter')
    con_video = pg.locator('#entries > li:has(video)')
    expect(con_video.locator('.cita')).to_contain_text('mensaje 59')

    # Un mensaje nuevo no recrea el video; la reacción se pone y se quita
    con_video.locator('video').evaluate('v=>v.marca=1')
    DB['ldsa_entries'].append(msg(500, 'Ingrid', 'entrante', datetime.now(timezone.utc)))
    expect(pg.locator('text="entrante"')).to_be_visible(timeout=8000)
    assert con_video.locator('video').evaluate('v=>v.marca') == 1
    con_video.locator('summary').click(); con_video.locator('.menu [data-re="🔥"]').click()
    expect(con_video.locator('.rs')).to_contain_text('🔥 1')
    if len(sys.argv) > 1:
        con_video.locator('summary').click(); pg.screenshot(path=sys.argv[1], full_page=True); con_video.locator('summary').click()
    con_video.locator('.rs button').click()
    expect(con_video.locator('.rs')).to_have_count(0)

    # Borrar el mensaje borra su archivo
    con_video.locator('summary').click()
    for _ in range(2): con_video.locator('[data-del]').click()
    expect(con_video).to_have_count(0)
    assert len(borrados) == 1

    # Audio: subir un archivo, y grabar + Enviar sin parar antes
    pg.set_input_files('#efiles', dict(name='nota.mp3', mimeType='audio/mpeg', buffer=b'x'))
    pg.focus('#etexto'); pg.keyboard.press('Enter')
    expect(pg.locator('#entries audio')).to_have_count(1)
    pg.click('#mic'); expect(pg.locator('#mic')).to_contain_text('0:01')
    pg.set_viewport_size(dict(width=360, height=740))
    assert pg.evaluate('document.documentElement.scrollWidth') <= 360, 'grabando se desborda en celular'
    pg.set_viewport_size(dict(width=1200, height=900))
    pg.click('#fe button:text-is("Enviar")')
    expect(pg.locator('#entries audio')).to_have_count(2)
    a = DB['ldsa_entries'][-1]['archivos'][0]
    assert a['type'] in ('audio/mp4', 'audio/webm') and a['name'].startswith('Audio '), a
    expect(pg.locator('#mic')).to_have_text('🎤')
    # Grabar, parar y descartar
    pg.click('#mic'); expect(pg.locator('#mic')).to_contain_text('⏹'); pg.wait_for_timeout(300); pg.click('#mic')
    pg.locator('#adj [data-quita]').click(); expect(pg.locator('#adj')).to_be_hidden()

    # Fijar un mensaje ajeno: queda completo arriba aunque el original ya no esté cargado, y se quita desde ahí
    ajeno.locator('summary').click(); ajeno.locator('text=Fijar').click()
    expect(pg.locator('#fijos summary')).to_have_text('📌 Fijados (1)'); expect(ajeno.locator('.meta i')).to_have_text('📌')
    DB['ldsa_entries'][0]['fijado'] = iso(ahora); DB['ldsa_entries'][0]['texto'] = 'viejo https://x.com/' + 'a' * 200
    pg.evaluate("dispatchEvent(new Event('focus'))"); expect(pg.locator('#fijos li')).to_have_count(2)
    pg.click('#fijos summary'); expect(pg.locator('#fijos li a')).to_be_visible()
    for w, h in ((320, 568), (360, 640), (844, 390)):
        pg.set_viewport_size(dict(width=w, height=h))
        assert pg.evaluate("document.documentElement.scrollWidth<=innerWidth&&fijos.scrollWidth<=fijos.clientWidth&&fe.getBoundingClientRect().bottom<=tabs.getBoundingClientRect().top"), f'fijados descuadran en {w}x{h}'
        if len(sys.argv) > 1: pg.screenshot(path=sys.argv[1].replace('.png', f'-fij{w}.png'))
    pg.set_viewport_size(dict(width=1200, height=900))
    for n in (1, 0):
        pg.locator('#fijos .x').first.click(); expect(pg.locator('#fijos li')).to_have_count(n)
    expect(pg.locator('#fijos')).to_be_hidden(); assert not any(e.get('fijado') for e in DB['ldsa_entries'])

    # Búsqueda
    pg.fill('#buscar', 'mensaje 59')
    expect(pg.locator('#entries p')).to_have_count(1)
    pg.fill('#buscar', '')

    # Objetivos: solo los propios; «Todos» crea uno por persona; los cumplidos se guardan aparte
    expect(pg.locator('[data-g=g2]')).to_be_disabled()
    pg.locator('[data-g=g1]').click()
    expect(pg.locator('#hechos summary')).to_contain_text('(1)')
    expect(pg.locator('#goals li')).to_have_count(1)
    # No cumplido, reabrir, no cumplido, y corregir a cumplido
    g1 = DB['ldsa_goals'][0]; estado = lambda: (g1['hecho'], g1['fallido'])
    expect(pg.locator('[data-no=g2]')).to_have_count(0)
    assert estado() == (True, False)
    pg.click('#hechos summary'); no = pg.locator('[data-no=g1]')
    no.click(); expect(pg.locator('#done .fallido')).to_contain_text('no cumplido'); assert estado() == (True, True)
    expect(pg.locator('[data-g=g1]')).not_to_be_checked()
    if len(sys.argv) > 1: pg.screenshot(path=sys.argv[1].replace('.png', '-obj.png'), full_page=True)
    no.click(); expect(pg.locator('#goals [data-g=g1]')).to_be_visible(); assert estado() == (False, False)
    no.click(); expect(pg.locator('#done .fallido')).to_have_count(1)
    pg.locator('[data-g=g1]').click(); expect(pg.locator('#done .done')).to_have_count(1); assert estado() == (True, False)
    # La fecha viene puesta con la próxima reunión; si se quita, se queda vacía, y vuelve para el siguiente objetivo
    prox = datetime.fromisoformat(DB['ldsa_meetings'][0]['cuando']).astimezone().strftime('%Y-%m-%d')
    expect(pg.locator('#gpara')).to_have_value(prox)
    pg.fill('#gtexto', 'para todos'); pg.select_option('#gquien', 'Todos'); pg.click('#fg button')
    expect(pg.locator('#goals li')).to_have_count(4)
    assert DB['ldsa_goals'][-1]['para'] == prox
    pg.fill('#gpara', ''); pg.wait_for_timeout(5500)  # pasa una recarga
    expect(pg.locator('#gpara')).to_have_value('')
    pg.fill('#gtexto', 'sin fecha'); pg.click('#fg button')
    expect(pg.locator('#goals li')).to_have_count(5); expect(pg.locator('#gpara')).to_have_value(prox)
    assert DB['ldsa_goals'][-1]['para'] is None

    # Editar un objetivo: solo los propios abiertos; cancelar no guarda; no crea otro
    n = len(DB['ldsa_goals']); g = DB['ldsa_goals'][-1]; antes = dict(g)
    expect(pg.locator('[data-ed="goals:g2"]')).to_have_count(0); expect(pg.locator('#done [data-ed]')).to_have_count(0)
    lapiz = pg.locator(f'[data-ed="goals:{g["id"]}"]')
    lapiz.click(); expect(pg.locator('#gtexto')).to_have_value('sin fecha'); expect(pg.locator('#gpara')).to_have_value('')
    pg.fill('#gtexto', 'nada'); pg.click('#fg [type=reset]')
    expect(pg.locator('#anadir')).to_have_text('Añadir'); expect(pg.locator('#gpara')).to_have_value(prox); assert g == antes
    lapiz.click(); expect(pg.locator('#anadir')).to_have_text('Guardar')
    pg.fill('#gtexto', 'con fecha'); pg.fill('#gpara', '2030-05-06'); pg.click('#anadir')
    expect(pg.locator('#goals')).to_contain_text('con fecha'); expect(pg.locator('#anadir')).to_have_text('Añadir')
    assert (g['texto'], g['para'], g['quien'], len(DB['ldsa_goals'])) == ('con fecha', '2030-05-06', 'Potus', n), g

    # Reuniones: siguiente número, una semana después, al menos un aviso
    expect(pg.locator('#agendar')).to_have_text('Agendar LDSA #11')
    for v in (1440, 60): pg.uncheck(f'[name=aviso][value="{v}"]')
    pg.click('#agendar'); expect(pg.locator('#msg')).to_contain_text('al menos un')
    pg.check('[name=aviso][value="180"]'); pg.click('#agendar')
    expect(pg.locator('#meets')).to_contain_text('LDSA #11')
    r = DB['ldsa_meetings'][-1]
    assert r['numero'] == 11 and r['avisos'] == [180], r
    dif = datetime.fromisoformat(r['cuando']) - datetime.fromisoformat(DB['ldsa_meetings'][0]['cuando'])
    assert abs(dif - timedelta(days=7)) < timedelta(hours=2), dif
    expect(pg.locator('#agendar')).to_have_text('Agendar LDSA #12')

    # Editar una reunión: otra hora reinicia los recordatorios; solo cambiar recordatorios, no
    r['avisados'] = [180]; hora = r['cuando']; lapiz = pg.locator(f'[data-ed="meetings:{r["id"]}"]')
    lapiz.click(); expect(pg.locator('#agendar')).to_have_text('Guardar LDSA #11')
    expect(pg.locator('[name=aviso][value="180"]')).to_be_checked(); expect(pg.locator('[name=aviso][value="60"]')).not_to_be_checked()
    pg.check('[name=aviso][value="10"]'); pg.click('#agendar'); expect(pg.locator('#agendar')).to_have_text('Agendar LDSA #12')
    assert sorted(r['avisos']) == [10, 180] and r['avisados'] == [180] and r['cuando'] == hora, r
    lapiz.click(); pg.fill('#mcuando', '2030-05-06T19:30'); pg.click('#agendar')
    expect(pg.locator('#meets')).to_contain_text('6 may')
    assert r['avisados'] == [] and r['numero'] == 11 and len(DB['ldsa_meetings']) == 2, r
    assert datetime.fromisoformat(r['cuando']).astimezone().strftime('%Y-%m-%dT%H:%M') == '2030-05-06T19:30'

    assert r['creado_por'] == DB['ldsa_goals'][-1]['creado_por'] == 'Potus'

    # Cada quien con su color
    color = lambda q: pg.locator(f'#entries li[data-q={q}]').last.evaluate('n=>getComputedStyle(n).backgroundColor')
    assert len({color(q) for q in ('Potus', 'Yittan', 'Ingrid')}) == 3

    # Celular: una sección a la vez, y atrás vuelve a la anterior
    pg.set_viewport_size(dict(width=360, height=740))
    for t, sel in (('bitacora', '#entries'), ('objetivos', '#goals'), ('reuniones', '#meets')):
        pg.click(f'#tabs a[href="#{t}"]')
        for otro in ('#entries', '#goals', '#meets'):
            (expect(pg.locator(otro)).to_be_visible if otro == sel else expect(pg.locator(otro)).to_be_hidden)()
        assert pg.evaluate('document.documentElement.scrollWidth') <= 360, 'se desborda en celular: ' + t
        if len(sys.argv) > 1: pg.screenshot(path=sys.argv[1].replace('.png', f'-{t}.png'))
    pg.go_back(); expect(pg.locator('#goals')).to_be_visible()

    # De teléfono mínimo a tableta, acostado y con teclado abierto: Enviar nunca queda tras las pestañas ni se corta nada
    DB['ldsa_goals'].append(dict(id='g3', texto='W' * 90, quien='Potus', para='2025-01-01', hecho=False, creado=iso(ahora)))
    DB['ldsa_entries'].append(msg(900, 'Potus', 'https://x.com/' + 'a' * 200, datetime.now(timezone.utc)))
    pg.evaluate("dispatchEvent(new Event('focus'))"); expect(pg.locator('[data-g=g3]')).to_be_visible()
    for w, h in ((280, 653), (320, 568), (360, 640), (390, 844), (430, 932), (768, 1024), (844, 390), (932, 430), (360, 400), (320, 300)):
        pg.set_viewport_size(dict(width=w, height=h))
        for t in ('objetivos', 'reuniones', 'bitacora'):
            pg.click(f'#tabs a[href="#{t}"]'); expect(pg.locator('body')).to_have_attribute('data-tab', t)
            cortado = pg.evaluate('''[...document.querySelectorAll('.win,.body,.body li,.body span')].filter(n=>n.checkVisibility()
              &&getComputedStyle(n).display!='inline'&&n.scrollWidth>n.clientWidth+1).map(n=>n.outerHTML.slice(0,80))''')
            assert pg.evaluate('document.documentElement.scrollWidth') <= w and not cortado, (w, h, t, cortado)
        pg.fill('#etexto', 'linea\n' * 8)
        assert pg.evaluate('fe.getBoundingClientRect().bottom<=tabs.getBoundingClientRect().top'), f'Enviar tapado en {w}x{h}'
        pg.wait_for_function('entries.scrollHeight-entries.scrollTop-entries.clientHeight<5')
        pg.fill('#etexto', '')
    if len(sys.argv) > 1: pg.screenshot(path=sys.argv[1].replace('.png', '-cel.png'), full_page=True)
    assert not errores, errores

def recordatorios(pg):
    pg.goto('about:blank')
    r = pg.evaluate('''src => {
      const H=36e5, props={CORREOS:'a@x,b@x'}, log=[]; let t=1e12, rs=[];
      Date.now=()=>t;
      const PropertiesService={getScriptProperties:()=>({getProperty:k=>props[k],setProperty:(k,v)=>props[k]=v})};
      const LockService={getScriptLock:()=>({tryLock:()=>true,releaseLock(){}})};
      const Utilities={formatDate:()=>'F'}, Session={getScriptTimeZone:()=>''};
      const UrlFetchApp={fetch:u=>({getContentText:()=>JSON.stringify(u.includes('goals')?[{quien:'Potus'},{quien:null},{quien:'Potus'}]:rs)})};
      const MailApp={sendEmail:(_,s,c)=>{log.push(s.split(',')[0]);if(s.startsWith('Recordatorio')&&!c.endsWith('- Potus: 2\\n- equipo: 1'))log.push('mal: '+c)}};
      const CalendarApp={getDefaultCalendar:()=>({createEvent:n=>(log.push('evento '+n),{getId:()=>'e'}),getEventById:()=>({getId:()=>'e',setTime:()=>log.push('evento movido'),deleteEvent:()=>log.push('evento borrado')})})};
      const revisar=eval('(()=>{'+src+';return revisar})()');
      const m=(id,numero,h)=>({id,numero,cuando:new Date(1e12+h*H).toISOString(),avisos:[1440,60]});
      rs=[m('a',11,48)]; revisar(); revisar();
      t+=24*H; revisar(); revisar();
      t+=23*H; revisar(); revisar();
      t+=2*H; revisar();
      rs.push(m('b',12,49.5)); revisar(); revisar();
      rs[1]=m('b',12,120); revisar(); revisar();
      rs.pop(); revisar(); revisar();
      return [log, props.ESTADO] }''', (AQUI / 'recordatorios.gs').read_text('utf-8'))
    assert r == [['evento LDSA #11', 'Recordatorio: LDSA #11', 'Recordatorio: LDSA #11',
                  'evento LDSA #12', 'evento movido', 'Cambió de hora: LDSA #12', 'evento borrado', 'Cancelada: LDSA #12'], '{}'], r

with sync_playwright() as p:
    pg = p.chromium.launch(args=['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream']).new_page(viewport=dict(width=1200, height=900))
    pg.set_default_timeout(5000)
    pagina(pg); recordatorios(pg)
print('ok')
