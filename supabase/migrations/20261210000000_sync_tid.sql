-- Synken före öppning gick 06:45 UTC, alltså 07:45 svensk vintertid i stället för 08:45. pg_cron räknar i UTC,
-- så jobbet går nu både 06:45 och 07:45 UTC: 08:45 svensk tid finns med både vinter- och sommartid, och den extra
-- synken (07:45 vinter, 09:45 sommar) är ofarlig eftersom synken inte fyller order. cron.schedule med samma namn
-- ersätter jobbet.
do $outer$
begin
    if not exists (select 1 from pg_available_extensions where name = 'pg_cron') then
        raise notice 'pg_cron saknas (lokal testdatabas): hoppar över schemat';
        return;
    end if;
    perform cron.schedule('stockbot-sync', '45 6,7 * * 1-5', $$select stockbot_dispatch('sync')$$);
end $outer$;
