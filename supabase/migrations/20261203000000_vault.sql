-- Rundan i Claudes moln kör SQL genom stockbot_sql. Förut kördes frågan som den anropande rollen service_role,
-- som Supabase ger läsrätt till Vault (där GitHub-tokenen som väcker ticken ligger), och den rätten kan vi inte ta bort.
-- Nu körs frågan i stället som en egen roll, stockbot_app, som bara når botens tabeller.

do $$
begin
    if not exists (select 1 from pg_roles where rolname = 'stockbot_app') then
        create role stockbot_app nologin;
    end if;
end $$;
grant stockbot_app to current_user;                      -- krävs för att få lämna över funktionen
grant usage, create on schema public to stockbot_app;    -- create behövs bara under ägarbytet, tas bort sist
grant select, insert, update, delete on signals, events, news, insider, macro, optflow, orders, trades, equity, docs, locks
    to stockbot_app;
grant usage, select, update on all sequences in schema public to stockbot_app;

-- Tabellerna har radskydd utan regler (stängt för alla utom ägaren och service_role). Den nya rollen släpps in.
do $$
declare t text;
begin
    foreach t in array array['signals', 'events', 'news', 'insider', 'macro', 'optflow', 'orders', 'trades', 'equity', 'docs', 'locks'] loop
        execute format('drop policy if exists stockbot_app_all on %I', t);
        execute format('create policy stockbot_app_all on %I for all to stockbot_app using (true) with check (true)', t);
    end loop;
end $$;

alter function stockbot_sql(text, boolean) owner to stockbot_app;
alter function stockbot_sql(text, boolean) security definer set search_path = public, extensions;
revoke create on schema public from stockbot_app;

-- Bara schemat (pg_cron, som postgres) ska kunna väcka ticken.
do $$
begin
    if exists (select 1 from pg_proc where proname = 'stockbot_dispatch') then
        revoke execute on function stockbot_dispatch(text) from public;
    end if;
end $$;
