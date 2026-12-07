-- SMARTBIN SPRINT 7
-- Automatic rate limit cleanup
-- Applied to Supabase on 2026-12-03.
-- Scheduler execution: hourly at minute 07.
-- Retention: 1 hour after counter expiration.

SELECT cron.schedule(
    'smartbin-report-rate-limit-cleanup',
    '7 * * * *',
    $$
    DELETE FROM public.report_rate_limits
    WHERE expires_at <= NOW() - INTERVAL '1 hour';
    $$
) AS cleanup_job_id;
