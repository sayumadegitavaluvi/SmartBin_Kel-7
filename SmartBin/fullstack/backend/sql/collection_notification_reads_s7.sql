-- SMARTBIN SPRINT 7
-- Collection Notification Read Receipts
--
-- STATUS: LOCAL DRAFT
-- NOT APPLIED TO SUPABASE
--
-- Dependency: collection_notifications_s7.sql
-- Active recipients: petugas and pengelola
-- Admin: read-only notification audit
--
-- Read receipts are independent for each user.
-- Reading a notification never changes collection status.
-- No notification history is deleted by this migration.


BEGIN;

SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';


-- 1. Per-user notification read receipts

CREATE TABLE public.notifikasi_pengangkutan_dibaca (

    user_id UUID NOT NULL,

    tanggal_pengangkutan DATE NOT NULL,

    id_tong BIGINT NOT NULL,

    waktu_dibaca TIMESTAMPTZ NOT NULL
        DEFAULT clock_timestamp(),

    CONSTRAINT notifikasi_pengangkutan_dibaca_pkey
        PRIMARY KEY (
            user_id,
            tanggal_pengangkutan,
            id_tong
        ),

    CONSTRAINT notifikasi_dibaca_user_fkey
        FOREIGN KEY (user_id)
        REFERENCES public.user_roles(user_id)
        ON DELETE CASCADE,

    CONSTRAINT notifikasi_dibaca_kewajiban_fkey
        FOREIGN KEY (
            tanggal_pengangkutan,
            id_tong
        )
        REFERENCES public.kewajiban_pengangkutan_harian (
            tanggal_pengangkutan,
            id_tong
        )
        ON DELETE RESTRICT,

    CONSTRAINT notifikasi_dibaca_id_tong_check
        CHECK (id_tong > 0)
);


-- 2. Reverse foreign-key lookup index

CREATE INDEX notifikasi_dibaca_kewajiban_idx
ON public.notifikasi_pengangkutan_dibaca (
    tanggal_pengangkutan,
    id_tong
);


-- 3. Enable row-level security

ALTER TABLE public.notifikasi_pengangkutan_dibaca
    ENABLE ROW LEVEL SECURITY;


-- 4. Remove inherited public access

REVOKE ALL
ON TABLE public.notifikasi_pengangkutan_dibaca
FROM PUBLIC, anon, authenticated, smartbin_backend;


-- 5. Dedicated backend permissions

GRANT SELECT
ON TABLE public.notifikasi_pengangkutan_dibaca
TO smartbin_backend;

GRANT INSERT (
    user_id,
    tanggal_pengangkutan,
    id_tong
)
ON TABLE public.notifikasi_pengangkutan_dibaca
TO smartbin_backend;


-- 6. Backend read policy
--
-- The Django service must scope every receipt query
-- to the authenticated user's verified UUID.

CREATE POLICY smartbin_backend_notification_read_select
ON public.notifikasi_pengangkutan_dibaca
FOR SELECT
TO smartbin_backend
USING (true);


-- 7. Backend receipt creation policy
--
-- Only current operational recipients can receive
-- read receipts for existing missed notifications.

CREATE POLICY smartbin_backend_notification_read_insert
ON public.notifikasi_pengangkutan_dibaca
FOR INSERT
TO smartbin_backend
WITH CHECK (

    EXISTS (
        SELECT 1
        FROM public.user_roles AS u
        WHERE u.user_id =
            notifikasi_pengangkutan_dibaca.user_id
        AND u.role IN ('petugas', 'pengelola')
    )

    AND EXISTS (
        SELECT 1
        FROM public.kewajiban_pengangkutan_harian AS k
        WHERE k.tanggal_pengangkutan =
            notifikasi_pengangkutan_dibaca.tanggal_pengangkutan
        AND k.id_tong =
            notifikasi_pengangkutan_dibaca.id_tong
        AND k.status_pemeriksaan = 'missed'
        AND k.waktu_notifikasi IS NOT NULL
        AND notifikasi_pengangkutan_dibaca.waktu_dibaca
            >= k.waktu_notifikasi
    )
);


-- 8. Documentation

COMMENT ON TABLE public.notifikasi_pengangkutan_dibaca
IS 'Per-user read receipts for missed collection notifications.';

COMMENT ON COLUMN
    public.notifikasi_pengangkutan_dibaca.waktu_dibaca
IS 'Timestamp of the first successful read receipt insertion.';


-- 9. Integration contract
--
-- Django derives user_id from verified authentication.
-- Django revalidates and locks the actor role.
-- Every receipt lookup must be scoped to that actor.
-- INSERT uses ON CONFLICT DO NOTHING for idempotency.
-- Read receipts cannot update collection obligations.
-- No scheduler modification is required.
-- No historical receipt backfill is performed.
-- Production activation remains deferred.


COMMIT;
