-- SMARTBIN SPRINT 7
-- Controlled collection scheduler registration.
-- Execute only after database migrations and verification.
-- Schedule: 00:05-00:09 WIB (17:05-17:09 GMT).

BEGIN;

DO $block$
BEGIN
    IF current_setting('cron.timezone') NOT IN ('GMT', 'UTC') THEN
        RAISE EXCEPTION 'Unexpected pg_cron timezone';
    END IF;

    IF to_regprocedure(
        'public.smartbin_run_collection_daily()'
    ) IS NULL THEN
        RAISE EXCEPTION 'Collection scheduler function missing';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM cron.job
        WHERE jobname = 'smartbin-collection-daily'
    ) THEN
        RAISE EXCEPTION 'Collection scheduler already registered';
    END IF;
END;
$block$;

SELECT cron.schedule(
    'smartbin-collection-daily',
    '5-9 17 * * *',
    'SELECT public.smartbin_run_collection_daily();'
);

COMMIT;
