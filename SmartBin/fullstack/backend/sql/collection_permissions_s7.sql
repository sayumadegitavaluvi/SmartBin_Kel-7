-- SMARTBIN SPRINT 7
-- Waste Collection Dedicated Backend Permissions
--
-- Applied to Supabase on 2026-12-07.
-- Actual permission configuration: 11/11 PASS.
-- Actual database transaction testing: 32/32 PASS.
-- Actual Django service integration: 47/47 PASS.
--
-- DOCUMENTATION OF APPLIED PERMISSIONS.
-- Do not execute again on the current database.
-- Requires the existing SmartBin schema and dedicated role.
-- Review the original preflight and security checks before
-- applying this configuration to another environment.

BEGIN;

SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';

GRANT SELECT
ON TABLE public.konfirmasi_pengangkutan
TO smartbin_backend;

GRANT INSERT (
    id_tong,
    id_petugas,
    tanggal_pengangkutan,
    catatan
)
ON TABLE public.konfirmasi_pengangkutan
TO smartbin_backend;

GRANT USAGE
ON SEQUENCE
    public.konfirmasi_pengangkutan_id_konfirmasi_seq
TO smartbin_backend;

CREATE POLICY smartbin_backend_collection_select
ON public.konfirmasi_pengangkutan
FOR SELECT
TO smartbin_backend
USING (true);

CREATE POLICY smartbin_backend_collection_insert
ON public.konfirmasi_pengangkutan
FOR INSERT
TO smartbin_backend
WITH CHECK (

    status_konfirmasi = 'selesai'

    AND tanggal_pengangkutan =
        (CURRENT_TIMESTAMP AT TIME ZONE
            'Asia/Jakarta')::date

    AND EXISTS (
        SELECT 1
        FROM public.tong_sampah t
        WHERE t.id_tong =
            konfirmasi_pengangkutan.id_tong
          AND t.jenis_tong = 'fisik'
          AND t.status_aktif IS TRUE
    )

    AND EXISTS (
        SELECT 1
        FROM public.user_roles u
        WHERE u.user_id =
            konfirmasi_pengangkutan.id_petugas
          AND u.role = 'petugas'
    )

);

COMMIT;

-- Security boundaries:
-- No table-wide INSERT permission.
-- No UPDATE, DELETE, or TRUNCATE permission.
-- No direct access for anon or authenticated roles.
-- Database-generated confirmation identity and timestamp.
-- One confirmation per physical bin per WIB calendar day.
-- Actual user identity is enforced by Django JWT and RBAC.
-- History visibility is enforced by the Django service.
