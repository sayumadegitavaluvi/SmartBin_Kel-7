-- SMARTBIN SPRINT 7
-- Production rate limiting
-- Schema applied to Supabase on 2026-12-03.

BEGIN;

CREATE TABLE public.report_rate_limits (
    scope TEXT NOT NULL,
    identity_hash TEXT NOT NULL,
    window_start TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    request_count INTEGER NOT NULL DEFAULT 1,

    CONSTRAINT report_rate_limits_pkey
        PRIMARY KEY (scope, identity_hash, window_start),

    CONSTRAINT report_rate_limits_scope_check
        CHECK (
            scope IN (
                'report_submit_minute',
                'report_submit_hour',
                'report_tracking'
            )
        ),

    CONSTRAINT report_rate_limits_identity_check
        CHECK (identity_hash ~ '^[0-9a-f]{64}$'),

    CONSTRAINT report_rate_limits_count_check
        CHECK (request_count > 0),

    CONSTRAINT report_rate_limits_expiry_check
        CHECK (expires_at > window_start)
);

CREATE INDEX report_rate_limits_expiry_idx
ON public.report_rate_limits (expires_at);

ALTER TABLE public.report_rate_limits
ENABLE ROW LEVEL SECURITY;

REVOKE ALL PRIVILEGES
ON TABLE public.report_rate_limits
FROM PUBLIC, anon, authenticated, service_role;

COMMENT ON TABLE public.report_rate_limits IS
'SMARTBIN Sprint 7: shared rate limiting counters for public report endpoints.';

COMMIT;
