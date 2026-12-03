-- Rundan i Claudes moln kör SQL genom stockbot_sql som rollen service_role. Den rollen kunde läsa Supabase Vault,
-- där GitHub-tokenen som väcker ticken ligger. Boten behöver aldrig valvet (pg_cron kör stockbot_dispatch som postgres),
-- så rätten tas bort. Hoppas över där valvet inte finns (lokal Postgres i testerna).
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'vault') AND EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
    REVOKE ALL ON ALL TABLES IN SCHEMA vault FROM service_role;
    REVOKE ALL ON ALL FUNCTIONS IN SCHEMA vault FROM service_role;
    REVOKE USAGE ON SCHEMA vault FROM service_role;
  END IF;
  IF EXISTS (SELECT 1 FROM pg_proc WHERE proname = 'stockbot_dispatch') AND EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
    REVOKE EXECUTE ON FUNCTION stockbot_dispatch(text) FROM PUBLIC, service_role, anon, authenticated;
  END IF;
END $$;
