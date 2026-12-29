// Lo que hace que el sitio sea una app: recibe notificaciones cerrado y abre sin conexión.
addEventListener('install',e=>{skipWaiting();e.waitUntil(caches.open('ldsa').then(c=>c.add('./')))});
addEventListener('activate',e=>e.waitUntil(clients.claim()));
// Siempre la versión publicada; la guardada solo si no hay red.
addEventListener('fetch',e=>{if(e.request.mode!=='navigate')return;
 e.respondWith(fetch(e.request).then(r=>{if(r.ok){const c=r.clone();e.waitUntil(caches.open('ldsa').then(k=>k.put('./',c)))}return r})
  .catch(async()=>await caches.match('./')||Response.error()))});

const ventanas=()=>clients.matchAll({type:'window',includeUncontrolled:true});
// iOS quita el permiso si llega un aviso y no se muestra, así que ahí se muestra siempre.
const APPLE=/iPhone|iPad|Macintosh/.test(navigator.userAgent);
addEventListener('push',e=>e.waitUntil((async()=>{
 const a=e.data.json();
 if(a.cuando){const f=new Date(a.cuando).toLocaleString('es',{weekday:'short',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'});a.body=a.body?f+' · '+a.body:f}
 const abierta=(await ventanas()).filter(w=>w.visibilityState==='visible');
 for(const w of abierta)w.postMessage({aviso:a.title,ir:a.ir});
 if(abierta.length&&!APPLE)return;
 await registration.showNotification(a.title,{body:a.body,tag:a.tag,icon:'icono-192.png',badge:'insignia.png',data:{ir:a.ir}});
 await navigator.setAppBadge?.((await registration.getNotifications()).length).catch(()=>{});
})()));
addEventListener('notificationclick',e=>{e.notification.close();const {ir}=e.notification.data;
 e.waitUntil((async()=>{const [w]=await ventanas();
  if(!w)return clients.openWindow('./#'+ir);
  await w.focus();w.postMessage({ir,abrir:1})})())});
