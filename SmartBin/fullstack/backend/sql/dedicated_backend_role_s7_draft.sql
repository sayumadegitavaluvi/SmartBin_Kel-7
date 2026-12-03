-- SMARTBIN SPRINT 7
-- Dedicated Backend Database Role
-- Validated through isolated SQL simulations.
-- Date: 2026-12-03
--
-- STATUS: DRAFT - NOT APPLIED
-- Review after AI Nailaa source synchronization.
-- Do not execute before final integration review.

/*

BEGIN;

CREATE ROLE smartbin_backend
    NOLOGIN
    NOSUPERUSER
    NOBYPASSRLS
    NOCREATEDB
    NOCREATEROLE
    NOINHERIT
    NOREPLICATION;

GRANT USAGE ON SCHEMA public
TO smartbin_backend;

-- Read permissions.

GRANT SELECT ON
    public.sensor_data,
    public.tong_sampah,
    public.location,
    public.hasil_clustering,
    public.user_roles,
    public.laporan_warga,
    public.report_rate_limits
TO smartbin_backend;

-- SELECT policies.

DO $$
DECLARE
    table_name TEXT;
BEGIN
    FOREACH table_name IN ARRAY ARRAY[
        'sensor_data',
        'tong_sampah',
        'location',
        'hasil_clustering',
        'user_roles',
        'laporan_warga',
        'report_rate_limits'
    ]
    LOOP
        EXECUTE format(
            'CREATE POLICY s7_backend_select
             ON public.%I
             FOR SELECT
             TO smartbin_backend
             USING (true)',
            table_name
        );
    END LOOP;
END;
$$;

-- Protected row locking.

GRANT UPDATE (updated_at)
ON public.user_roles
TO smartbin_backend;

GRANT UPDATE (kode_tong)
ON public.tong_sampah
TO smartbin_backend;

CREATE POLICY s7_backend_user_lock
ON public.user_roles
FOR UPDATE TO smartbin_backend
USING (true)
WITH CHECK (false);

CREATE POLICY s7_backend_bin_lock
ON public.tong_sampah
FOR UPDATE TO smartbin_backend
USING (true)
WITH CHECK (false);

-- Report creation.

GRANT INSERT (
    id_tong,
    nama_pelapor,
    kategori,
    deskripsi,
    assigned_role,
    status
)
ON public.laporan_warga
TO smartbin_backend;

CREATE POLICY s7_backend_report_insert
ON public.laporan_warga
FOR INSERT TO smartbin_backend
WITH CHECK (true);

-- Restricted report updates.

GRANT UPDATE (
    status,
    ditangani_oleh,
    catatan_penanganan,
    kategori_penanganan,
    assigned_role,
    foto_path
)
ON public.laporan_warga
TO smartbin_backend;

CREATE POLICY s7_backend_report_update
ON public.laporan_warga
FOR UPDATE TO smartbin_backend
USING (true)
WITH CHECK (true);

-- Shared atomic rate limiting.

GRANT INSERT (
    scope,
    identity_hash,
    window_start,
    expires_at,
    request_count
)
ON public.report_rate_limits
TO smartbin_backend;

GRANT UPDATE (request_count)
ON public.report_rate_limits
TO smartbin_backend;

CREATE POLICY s7_backend_rate_insert
ON public.report_rate_limits
FOR INSERT TO smartbin_backend
WITH CHECK (true);

CREATE POLICY s7_backend_rate_update
ON public.report_rate_limits
FOR UPDATE TO smartbin_backend
USING (true)
WITH CHECK (true);

-- No DELETE privileges.
-- No administrative privileges.
-- No virtual scheduler execution grant.
-- LOGIN credentials configured separately
-- only after final integration verification.

COMMIT;

*/
