-- SMARTBIN SPRINT 7
-- Public role privilege hardening.
-- Applied to Supabase on 2026-12-03.
-- service_role and postgres remain unchanged.

BEGIN;

REVOKE TRUNCATE, TRIGGER, REFERENCES
ON TABLE
    public.device_iot,
    public.konfirmasi_pengangkutan,
    public.location,
    public.sensor_data,
    public.tong_sampah,
    public.laporan_warga,
    public.user_roles
FROM anon, authenticated;

COMMIT;
