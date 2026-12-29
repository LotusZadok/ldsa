// Recibe los cambios que manda la base (schema.sql) y los envía como notificación a cada dispositivo.
// Secretos: LDSA_SECRETO (el mismo que está en Vault), VAPID_PUBLICA, VAPID_PRIVADA.
import webpush from 'npm:web-push@3.6.7';
import { createClient } from 'npm:@supabase/supabase-js@2';
import { avisos } from './avisos.js';

const env = (k: string) => Deno.env.get(k)!;
const db = createClient(env('SUPABASE_URL'), env('SUPABASE_SERVICE_ROLE_KEY'));
webpush.setVapidDetails('https://lotuszadok.github.io/ldsa/', env('VAPID_PUBLICA'), env('VAPID_PRIVADA'));

Deno.serve(async req => {
  const secreto = Deno.env.get('LDSA_SECRETO');
  if (!secreto || req.headers.get('x-ldsa') !== secreto) return new Response('no', { status: 401 });
  const salen = avisos(await req.json());
  const { data, error } = await db.from('ldsa_push').select('*').in('quien', [...new Set(salen.flatMap((s: any) => s.para))]);
  if (error) { console.error(error); return new Response(error.message, { status: 500 }); }
  const estados = await Promise.all(salen.flatMap((s: any) => data.filter(d => s.para.includes(d.quien)).map(async d => {
    try {
      const r = await webpush.sendNotification({ endpoint: d.endpoint, keys: { p256dh: d.p256dh, auth: d.auth } },
        JSON.stringify(s.aviso), { TTL: 86400, urgency: 'high', timeout: 10000 });
      return r.statusCode;
    } catch (e: any) {
      if (e.statusCode === 404 || e.statusCode === 410) 
        // Desinstaló. Google también responde 410 en los primeros segundos (~7) tras suscribirse: a esos no se les borra.
        await db.from('ldsa_push').delete().eq('endpoint', d.endpoint).lt('creado', new Date(Date.now() - 60000).toISOString());
      else console.error(d.quien, e.statusCode, e.body ?? e.message);
      return e.statusCode ?? 0;
    }
  })));
  return Response.json(estados);
});
