-- Databasen över HTTPS, för miljöer som inte når port 5432 (Claudes molnmiljö har bara en HTTPS-proxy).
-- Boten anropar funktionen genom Supabases REST-gränssnitt: POST /rest/v1/rpc/stockbot_sql.
-- Bara serverrollen (service_role) får anropa den. Den publika nyckeln och inloggade användare får det inte.

create or replace function stockbot_sql(q text, readonly boolean default false) returns json
language plpgsql as $$
declare
    rows json;
    n bigint;
begin
    if readonly then
        set local transaction_read_only = on;
    end if;
    if q ~* '^\s*(select|with)\M' then
        execute 'select coalesce(json_agg(row_to_json(t)), ''[]''::json) from (' || q || ') t' into rows;
        return json_build_object('rows', rows);
    end if;
    execute q;
    get diagnostics n = row_count;
    return json_build_object('n', n);
end $$;

revoke all on function stockbot_sql(text, boolean) from public;
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'anon') then
        revoke all on function stockbot_sql(text, boolean) from anon, authenticated;
        grant execute on function stockbot_sql(text, boolean) to service_role;
    end if;
end $$;

-- Lås utan databassession: en rad per portfölj som går ut av sig själv om en körning dör.
create table if not exists locks (
    name text primary key, holder text not null, expires timestamptz not null);
alter table locks enable row level security;
