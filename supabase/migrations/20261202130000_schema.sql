-- Supabase väcker GitHub-ticken. GitHubs eget schema startade inte en enda körning på över två timmar 2026-12-02,
-- så klockan ligger här i stället: pg_cron anropar GitHubs API (workflow_dispatch) genom pg_net.
-- Kräver en GitHub-token med rätten Actions: write på repot, sparad i Supabase Vault under namnet
-- github_dispatch_token. Utan den gör jobben ingenting. Tiderna är UTC och täcker sommar- och vintertid.
do $outer$
begin
    if not exists (select 1 from pg_available_extensions where name = 'pg_cron')
       or not exists (select 1 from pg_available_extensions where name = 'pg_net') then
        raise notice 'pg_cron eller pg_net saknas (lokal testdatabas): hoppar över schemat';
        return;
    end if;
    create extension if not exists pg_cron;
    create extension if not exists pg_net;
    execute $f$
        create or replace function stockbot_dispatch(mode text) returns void
        language plpgsql security definer set search_path = public as $body$
        declare
            token text;
        begin
            select decrypted_secret into token from vault.decrypted_secrets where name = 'github_dispatch_token';
            if token is null then
                return;
            end if;
            perform net.http_post(
                url := 'https://api.github.com/repos/ErikKarlkvist/montyolose/actions/workflows/tick.yml/dispatches',
                headers := jsonb_build_object('Authorization', 'Bearer ' || token, 'Accept', 'application/vnd.github+json',
                                              'X-GitHub-Api-Version', '2022-11-28', 'User-Agent', 'stockbot',
                                              'Content-Type', 'application/json'),
                body := jsonb_build_object('ref', 'main', 'inputs', jsonb_build_object('mode', mode)));
        end $body$;
    $f$;
    execute 'revoke all on function stockbot_dispatch(text) from public, anon, authenticated';
    perform cron.schedule('stockbot-tick', '*/15 7-21 * * 1-5', $$select stockbot_dispatch('tick')$$);
    perform cron.schedule('stockbot-sync', '45 6 * * 1-5', $$select stockbot_dispatch('sync')$$);
    perform cron.schedule('stockbot-sync-helg', '45 7-10 * * 0,6', $$select stockbot_dispatch('sync')$$);
    perform cron.schedule('stockbot-learn', '50 21 * * 1-5', $$select stockbot_dispatch('learn')$$);
end $outer$;
