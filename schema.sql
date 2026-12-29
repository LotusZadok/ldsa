-- LDSA bitácora. Acceso abierto a quien tenga el enlace (clave publicable).
-- Se puede correr completo las veces que haga falta: no borra datos.
create table if not exists public.ldsa_entries(
  id uuid primary key default gen_random_uuid(),
  fecha date not null default current_date,
  autor text check (char_length(autor) <= 80),
  texto text not null check (char_length(texto) between 1 and 10000),
  archivos jsonb not null default '[]',
  creado timestamptz not null default now());
create table if not exists public.ldsa_goals(
  id uuid primary key default gen_random_uuid(),
  texto text not null check (char_length(texto) between 1 and 500),
  quien text check (char_length(quien) <= 80),
  para date,
  hecho boolean not null default false,
  creado timestamptz not null default now());
create table if not exists public.ldsa_meetings(
  id uuid primary key default gen_random_uuid(),
  cuando timestamptz not null,
  tema text check (char_length(tema) <= 200));

-- Chat: responder, editar, reaccionar y mensajes de solo archivos.
alter table public.ldsa_entries
  add column if not exists cita jsonb,
  add column if not exists editado timestamptz,
  add column if not exists reacciones jsonb not null default '{}',
  add column if not exists fijado timestamptz; -- cuándo se fijó arriba del chat
alter table public.ldsa_entries drop constraint if exists ldsa_entries_texto_check;
alter table public.ldsa_entries add constraint ldsa_entries_texto_check
  check (char_length(texto) <= 10000 and (texto <> '' or archivos <> '[]'));
-- Nadie escribe sin identidad (not valid: no revisa lo viejo).
alter table public.ldsa_entries drop constraint if exists ldsa_entries_con_autor;
alter table public.ldsa_entries add constraint ldsa_entries_con_autor
  check (autor is not null and autor <> '') not valid;

-- Objetivos: hecho = cerrado; fallido = se cerró sin cumplirse.
alter table public.ldsa_goals add column if not exists fallido boolean not null default false;

-- Reuniones numeradas (LDSA #n) y minutos de antelación de cada correo.
alter table public.ldsa_meetings
  add column if not exists numero int check (numero > 0),
  add column if not exists avisos int[] not null default '{1440,60}'
    check (cardinality(avisos) > 0 and avisos <@ array[10,60,180,1440]);
update public.ldsa_meetings set numero = substring(tema from '#(\d+)')::int where numero is null;
create unique index if not exists ldsa_meetings_numero on public.ldsa_meetings(numero);

do $$ declare t text; begin
  foreach t in array array['ldsa_entries','ldsa_goals','ldsa_meetings'] loop
    execute format('alter table public.%I enable row level security', t);
    execute format('grant select, insert, update, delete on public.%I to anon', t);
    execute format('drop policy if exists ldsa_open on public.%I', t);
    execute format('create policy ldsa_open on public.%I for all to anon using (true) with check (true)', t);
  end loop;
end $$;

insert into storage.buckets (id, name, public, file_size_limit)
values ('ldsa', 'ldsa', true, 52428800) -- 50 MB, el máximo del plan gratis
on conflict (id) do update set file_size_limit = excluded.file_size_limit;
drop policy if exists ldsa_read on storage.objects;
drop policy if exists ldsa_up on storage.objects;
drop policy if exists ldsa_del on storage.objects;
create policy ldsa_read on storage.objects for select to anon using (bucket_id = 'ldsa');
create policy ldsa_up on storage.objects for insert to anon with check (bucket_id = 'ldsa');
create policy ldsa_del on storage.objects for delete to anon using (bucket_id = 'ldsa');

-- Notificaciones: un renglón por dispositivo. Nadie lo lee desde la página; se escribe solo con las dos funciones.
create extension if not exists pg_net;
create extension if not exists pg_cron;
alter table public.ldsa_goals add column if not exists creado_por text check (char_length(creado_por) <= 80);
alter table public.ldsa_meetings
  add column if not exists creado_por text check (char_length(creado_por) <= 80),
  add column if not exists avisados int[] not null default '{}'; -- recordatorios ya enviados
create table if not exists public.ldsa_push(
  -- solo servicios de notificaciones reales: el servidor le escribe a esta dirección
  endpoint text primary key check (char_length(endpoint) <= 2000 and endpoint ~
    '^https://(fcm\.googleapis\.com|updates\.push\.services\.mozilla\.com|[a-z0-9.-]+\.push\.apple\.com|[a-z0-9.-]+\.notify\.windows\.com)/'),
  p256dh text not null check (char_length(p256dh) <= 200),
  auth text not null check (char_length(auth) <= 100),
  quien text not null check (quien in ('Potus','Yittan','Ingrid')),
  creado timestamptz not null default now());
alter table public.ldsa_push enable row level security;
revoke all on public.ldsa_push from public, anon, authenticated;
grant select, delete on public.ldsa_push to service_role;

create or replace function public.ldsa_suscribir(endpoint text, p256dh text, auth text, quien text)
returns void language sql security definer set search_path = '' as $$
  insert into public.ldsa_push as p (endpoint, p256dh, auth, quien) values ($1, $2, $3, $4)
  on conflict on constraint ldsa_push_pkey do update set p256dh = excluded.p256dh, auth = excluded.auth, quien = excluded.quien $$;
create or replace function public.ldsa_desuscribir(endpoint text)
returns void language sql security definer set search_path = '' as $$
  delete from public.ldsa_push p where p.endpoint = $1 $$;

-- Manda el cambio a la función `avisar`. El secreto vive en Vault (ldsa_secreto), no aquí.
-- Si algo falla, el mensaje igual se guarda.
create or replace function public.ldsa_avisar(evento jsonb)
returns void language plpgsql security definer set search_path = '' as $$
declare s text; begin
  select decrypted_secret into s from vault.decrypted_secrets where name = 'ldsa_secreto';
  if s is null or not exists (select 1 from public.ldsa_push) then return; end if;
  perform net.http_post('https://nopnsiauqnakxqltzcls.supabase.co/functions/v1/avisar', evento,
    headers => jsonb_build_object('Content-Type', 'application/json', 'x-ldsa', s), timeout_milliseconds => 20000);
exception when others then raise warning 'ldsa_avisar: %', sqlerrm; end $$;

create or replace function public.ldsa_nuevas()
returns trigger language plpgsql security definer set search_path = '' as $$
declare f jsonb; begin
  select jsonb_agg(jsonb_build_object('n', to_jsonb(x))) into f from nuevas x;
  if f is not null then perform public.ldsa_avisar(jsonb_build_object('tabla', tg_table_name, 'op', 'INSERT', 'filas', f)); end if;
  return null; end $$;
create or replace function public.ldsa_cambio()
returns trigger language plpgsql security definer set search_path = '' as $$ begin
  perform public.ldsa_avisar(jsonb_build_object('tabla', tg_table_name, 'op', tg_op,
    'filas', jsonb_build_array(jsonb_build_object('n', to_jsonb(new), 'o', to_jsonb(old)))));
  return null; end $$;

do $$ declare t text; begin
  foreach t in array array['ldsa_entries','ldsa_goals','ldsa_meetings'] loop
    execute format('create or replace trigger ldsa_nuevas after insert on public.%I referencing new table as nuevas for each statement execute function public.ldsa_nuevas()', t);
  end loop;
end $$;
create or replace trigger ldsa_cambio after update on public.ldsa_entries for each row
  when (old.reacciones is distinct from new.reacciones) execute function public.ldsa_cambio();
create or replace trigger ldsa_cambio after update on public.ldsa_goals for each row
  when ((old.hecho, old.fallido, old.quien) is distinct from (new.hecho, new.fallido, new.quien)) execute function public.ldsa_cambio();
create or replace trigger ldsa_cambio after delete on public.ldsa_meetings for each row
  when (old.cuando > now()) execute function public.ldsa_cambio();
create or replace trigger ldsa_movida after update on public.ldsa_meetings for each row
  when (old.cuando <> new.cuando and new.cuando > now()) execute function public.ldsa_cambio();

-- Recordatorios de reunión: los mismos del correo, más uno al empezar (0). Si llega más de 10 min tarde, no se manda.
create or replace function public.ldsa_recordar()
returns void language plpgsql security definer set search_path = '' as $$
declare m public.ldsa_meetings; a int; pend jsonb; begin
  for m in select * from public.ldsa_meetings where cuando > now() - interval '10 min' for update loop
    foreach a in array m.avisos || 0 loop
      if not a = any(m.avisados) and now() >= m.cuando - a * interval '1 min' and now() < m.cuando - (a - 10) * interval '1 min' then
        update public.ldsa_meetings set avisados = avisados || a where id = m.id;
        select coalesce(jsonb_object_agg(q, k), '{}') into pend -- objetivos abiertos de cada quien
          from (select coalesce(nullif(quien, ''), 'equipo') q, count(*) k from public.ldsa_goals where not hecho group by 1) x;
        perform public.ldsa_avisar(jsonb_build_object('tabla', 'ldsa_meetings', 'op', 'RECORDAR',
          'filas', jsonb_build_array(jsonb_build_object('n', to_jsonb(m), 'min', a, 'pend', pend))));
      end if;
    end loop;
  end loop;
  delete from cron.job_run_details d using cron.job j
    where d.jobid = j.jobid and j.jobname = 'ldsa-recordar' and d.end_time < now() - interval '3 days';
end $$;
select cron.schedule('ldsa-recordar', '*/5 * * * *', 'select public.ldsa_recordar()');

-- Objetivos: aviso el día antes; si se atrasa, al día siguiente y luego cada semana. Todos los días a las 8 a. m. de Costa Rica.
create or replace function public.ldsa_vencen()
returns void language plpgsql security definer set search_path = '' as $$
declare hoy date := (now() at time zone 'America/Costa_Rica')::date; f jsonb; begin
  select jsonb_agg(jsonb_build_object('n', to_jsonb(g), 'tarde', g.para < hoy) order by g.para, g.creado) into f
    from public.ldsa_goals g where not g.hecho and (g.para = hoy + 1 or (g.para < hoy and (hoy - g.para) % 7 = 1));
  if f is not null then perform public.ldsa_avisar(jsonb_build_object('tabla', 'ldsa_goals', 'op', 'VENCE', 'filas', f)); end if;
end $$;
select cron.schedule('ldsa-vencen', '0 14 * * *', 'select public.ldsa_vencen()'); -- 14:00 UTC

revoke execute on function public.ldsa_avisar(jsonb), public.ldsa_recordar(), public.ldsa_vencen(), public.ldsa_nuevas(), public.ldsa_cambio() from public, anon, authenticated;
revoke execute on function public.ldsa_suscribir(text,text,text,text), public.ldsa_desuscribir(text) from public;
grant execute on function public.ldsa_suscribir(text,text,text,text), public.ldsa_desuscribir(text) to anon;

notify pgrst, 'reload schema';
