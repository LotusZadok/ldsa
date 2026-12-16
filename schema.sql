-- LDSA bitácora. Acceso abierto a quien tenga el enlace (clave publicable).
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

do $$ declare t text; begin
  foreach t in array array['ldsa_entries','ldsa_goals','ldsa_meetings'] loop
    execute format('alter table public.%I enable row level security', t);
    execute format('grant select, insert, update, delete on public.%I to anon', t);
    execute format('drop policy if exists ldsa_open on public.%I', t);
    execute format('create policy ldsa_open on public.%I for all to anon using (true) with check (true)', t);
  end loop;
end $$;

insert into storage.buckets (id, name, public, file_size_limit)
values ('ldsa', 'ldsa', true, 26214400) on conflict (id) do nothing;
drop policy if exists ldsa_read on storage.objects;
drop policy if exists ldsa_up on storage.objects;
drop policy if exists ldsa_del on storage.objects;
create policy ldsa_read on storage.objects for select to anon using (bucket_id = 'ldsa');
create policy ldsa_up on storage.objects for insert to anon with check (bucket_id = 'ldsa');
create policy ldsa_del on storage.objects for delete to anon using (bucket_id = 'ldsa');
