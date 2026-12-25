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
  add column if not exists reacciones jsonb not null default '{}';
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

notify pgrst, 'reload schema';
