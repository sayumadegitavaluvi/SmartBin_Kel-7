-- SMARTBIN SPRINT 7
-- S7-40 & S7-41
-- Daily Collection Checker and Notifications
--
-- STATUS: LOCAL DRAFT
-- NOT APPLIED TO SUPABASE
--
-- Operational timezone: Asia/Jakarta
-- Daily scheduler target: 00:05 WIB
-- Snapshot window: 00:05 inclusive to 00:10 exclusive
-- Missing historical snapshots are never reconstructed.
-- Scheduler GMT expression: 5-9 17 * * *

-- Proposed retry expression: 5-9 17 * * *
-- Scheduler lock order: bins before confirmations
-- Cron registration remains deferred.

BEGIN;

SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';

-- 1. Daily examination record

CREATE TABLE public.pemeriksaan_pengangkutan_harian (
    tanggal_pengangkutan DATE PRIMARY KEY,

    waktu_snapshot TIMESTAMPTZ NOT NULL
        DEFAULT now(),

    waktu_pemeriksaan TIMESTAMPTZ,

    CONSTRAINT pemeriksaan_waktu_check
        CHECK (
            waktu_pemeriksaan IS NULL
            OR waktu_pemeriksaan >= waktu_snapshot
        )
);

-- 2. Daily collection obligation snapshot

CREATE TABLE public.kewajiban_pengangkutan_harian (
    tanggal_pengangkutan DATE NOT NULL
        REFERENCES public.pemeriksaan_pengangkutan_harian(
            tanggal_pengangkutan
        ),

    id_tong BIGINT NOT NULL,

    kode_tong TEXT NOT NULL,

    status_pemeriksaan TEXT NOT NULL
        DEFAULT 'pending',

    waktu_notifikasi TIMESTAMPTZ,

    CONSTRAINT kewajiban_pengangkutan_pkey
        PRIMARY KEY (
            tanggal_pengangkutan,
            id_tong
        ),

    CONSTRAINT kewajiban_id_tong_check
        CHECK (id_tong > 0),

    CONSTRAINT kewajiban_status_check
        CHECK (
            status_pemeriksaan IN (
                'pending',
                'confirmed',
                'missed'
            )
        ),

    CONSTRAINT kewajiban_notifikasi_check
        CHECK (
            (
                status_pemeriksaan = 'missed'
                AND waktu_notifikasi IS NOT NULL
            )
            OR
            (
                status_pemeriksaan IN (
                    'pending',
                    'confirmed'
                )
                AND waktu_notifikasi IS NULL
            )
        )
);

-- 3. Notification lookup index

CREATE INDEX kewajiban_notifikasi_lookup_idx
ON public.kewajiban_pengangkutan_harian (
    tanggal_pengangkutan DESC,
    id_tong
)
WHERE status_pemeriksaan = 'missed';

-- 4. Initial security boundaries

ALTER TABLE public.pemeriksaan_pengangkutan_harian
    ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.kewajiban_pengangkutan_harian
    ENABLE ROW LEVEL SECURITY;

REVOKE ALL
ON TABLE public.pemeriksaan_pengangkutan_harian,
         public.kewajiban_pengangkutan_harian
FROM PUBLIC, anon, authenticated, smartbin_backend;

-- 5. Dedicated backend read access

GRANT SELECT
ON TABLE public.pemeriksaan_pengangkutan_harian,
         public.kewajiban_pengangkutan_harian
TO smartbin_backend;

CREATE POLICY smartbin_backend_daily_exam_select
ON public.pemeriksaan_pengangkutan_harian
FOR SELECT
TO smartbin_backend
USING (true);

CREATE POLICY smartbin_backend_daily_obligation_select
ON public.kewajiban_pengangkutan_harian
FOR SELECT
TO smartbin_backend
USING (true);


-- 6. Daily collection obligation snapshot

CREATE FUNCTION public.smartbin_snapshot_collection_daily(
    p_tanggal DATE
)
RETURNS INTEGER
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = pg_catalog
AS $function$
DECLARE
    v_today DATE;
    v_now TIMESTAMPTZ;
    v_local TIMESTAMP;
    v_inserted INTEGER;
BEGIN
    v_now := clock_timestamp();
    v_local := v_now AT TIME ZONE 'Asia/Jakarta';
    v_today := v_local::date;

    IF p_tanggal IS DISTINCT FROM v_today THEN
        RAISE EXCEPTION
            'Snapshot hanya dapat dibuat untuk hari berjalan';
    END IF;

    -- Preserve previously recorded obligations.

    IF EXISTS (
        SELECT 1
        FROM public.pemeriksaan_pengangkutan_harian p
        WHERE p.tanggal_pengangkutan = p_tanggal
    ) THEN
        RETURN 0;
    END IF;

    IF v_local::time < TIME '00:05:00' THEN
        RAISE EXCEPTION
            'Snapshot belum memasuki waktu operasional';
    END IF;

    -- Never reconstruct an excessively delayed snapshot.

    IF v_local::time >= TIME '00:10:00' THEN
        RETURN 0;
    END IF;

    -- Prevent changes to source bin eligibility
    -- while recording the snapshot.

    PERFORM set_config(
        'lock_timeout',
        '5s',
        true
    );

    LOCK TABLE public.tong_sampah
        IN SHARE MODE;

    -- Recheck wall-clock time after acquiring the lock.

    v_now := clock_timestamp();
    v_local := v_now AT TIME ZONE 'Asia/Jakarta';

    IF v_local::date IS DISTINCT FROM p_tanggal
       OR v_local::time < TIME '00:05:00'
       OR v_local::time >= TIME '00:10:00' THEN
        RETURN 0;
    END IF;

    INSERT INTO public.pemeriksaan_pengangkutan_harian (
        tanggal_pengangkutan,
        waktu_snapshot
    )
    VALUES (
        p_tanggal,
        v_now
    )
    ON CONFLICT (tanggal_pengangkutan)
    DO NOTHING;

    IF NOT FOUND THEN
        RETURN 0;
    END IF;

    INSERT INTO public.kewajiban_pengangkutan_harian (
        tanggal_pengangkutan,
        id_tong,
        kode_tong
    )
    SELECT
        p_tanggal,
        t.id_tong,
        t.kode_tong
    FROM public.tong_sampah t
    WHERE t.jenis_tong = 'fisik'
      AND t.status_aktif IS TRUE;

    GET DIAGNOSTICS v_inserted = ROW_COUNT;

    RETURN v_inserted;
END;
$function$;


-- 7. Daily collection confirmation checker

CREATE FUNCTION public.smartbin_check_collection_daily(
    p_tanggal DATE
)
RETURNS INTEGER
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = pg_catalog
AS $function$
DECLARE
    v_today DATE;
    v_checked_at TIMESTAMPTZ;
    v_now TIMESTAMPTZ := CURRENT_TIMESTAMP;
    v_missed INTEGER;
BEGIN
    v_today := (
        v_now AT TIME ZONE 'Asia/Jakarta'
    )::date;

    IF p_tanggal IS NULL
       OR p_tanggal >= v_today THEN
        RAISE EXCEPTION
            'Pemeriksaan hanya untuk hari yang telah berakhir';
    END IF;

    -- Require fresh committed data for examination.

    IF current_setting('transaction_isolation')
       <> 'read committed' THEN
        RAISE EXCEPTION
            'Pemeriksaan memerlukan Read Committed';
    END IF;

    -- Wait for existing confirmation writes.
    -- Abort safely if the lock cannot be acquired.

    PERFORM set_config(
        'lock_timeout',
        '5s',
        true
    );

    LOCK TABLE public.konfirmasi_pengangkutan
        IN SHARE MODE;

    -- Record actual examination time after waiting.
    v_now := clock_timestamp();

    SELECT p.waktu_pemeriksaan
    INTO v_checked_at
    FROM public.pemeriksaan_pengangkutan_harian p
    WHERE p.tanggal_pengangkutan = p_tanggal
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION
            'Snapshot kewajiban harian tidak tersedia';
    END IF;

    IF v_checked_at IS NOT NULL THEN
        SELECT COUNT(*)::INTEGER
        INTO v_missed
        FROM public.kewajiban_pengangkutan_harian k
        WHERE k.tanggal_pengangkutan = p_tanggal
          AND k.status_pemeriksaan = 'missed';

        RETURN v_missed;
    END IF;

    UPDATE public.kewajiban_pengangkutan_harian k
    SET
        status_pemeriksaan = CASE
            WHEN EXISTS (
                SELECT 1
                FROM public.konfirmasi_pengangkutan c
                WHERE c.id_tong = k.id_tong
                  AND c.tanggal_pengangkutan = p_tanggal
                  AND c.status_konfirmasi = 'selesai'
            )
            THEN 'confirmed'
            ELSE 'missed'
        END,
        waktu_notifikasi = CASE
            WHEN EXISTS (
                SELECT 1
                FROM public.konfirmasi_pengangkutan c
                WHERE c.id_tong = k.id_tong
                  AND c.tanggal_pengangkutan = p_tanggal
                  AND c.status_konfirmasi = 'selesai'
            )
            THEN NULL
            ELSE v_now
        END
    WHERE k.tanggal_pengangkutan = p_tanggal
      AND k.status_pemeriksaan = 'pending';

    UPDATE public.pemeriksaan_pengangkutan_harian
    SET waktu_pemeriksaan = v_now
    WHERE tanggal_pengangkutan = p_tanggal;

    SELECT COUNT(*)::INTEGER
    INTO v_missed
    FROM public.kewajiban_pengangkutan_harian k
    WHERE k.tanggal_pengangkutan = p_tanggal
      AND k.status_pemeriksaan = 'missed';

    RETURN v_missed;
END;
$function$;


-- 8. Restrict direct function execution

REVOKE ALL
ON FUNCTION public.smartbin_snapshot_collection_daily(DATE)
FROM PUBLIC, anon, authenticated, smartbin_backend;

REVOKE ALL
ON FUNCTION public.smartbin_check_collection_daily(DATE)
FROM PUBLIC, anon, authenticated, smartbin_backend;


-- 9. Daily scheduler orchestration

CREATE FUNCTION public.smartbin_run_collection_daily()
RETURNS JSONB
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = pg_catalog
AS $function$
DECLARE
    v_today DATE;
    v_date DATE;
    v_now TIMESTAMPTZ := CURRENT_TIMESTAMP;
    v_checked_days INTEGER := 0;
    v_total_missed INTEGER := 0;
    v_current_missed INTEGER := 0;
    v_snapshot_inserted INTEGER := 0;
    v_today_obligations INTEGER := 0;
    v_snapshot_exists BOOLEAN;
    v_snapshot_created BOOLEAN;
    v_snapshot_status TEXT;
BEGIN
    -- Prevent overlapping scheduler executions.

    PERFORM set_config(
        'lock_timeout',
        '5s',
        true
    );

    PERFORM pg_advisory_xact_lock(734071);

    v_now := clock_timestamp();

    v_today := (
        v_now AT TIME ZONE 'Asia/Jakarta'
    )::date;

    -- Final examination starts at 00:05 WIB.

    IF (
        v_now AT TIME ZONE 'Asia/Jakarta'
    )::time < TIME '00:05:00' THEN
        RAISE EXCEPTION
            'Pemeriksaan belum memasuki waktu operasional';
    END IF;

    -- Identify whether today's snapshot already exists.

    SELECT EXISTS (
        SELECT 1
        FROM public.pemeriksaan_pengangkutan_harian p
        WHERE p.tanggal_pengangkutan = v_today
    )
    INTO v_snapshot_exists;

    -- Record today's physical active bin obligations.

    v_snapshot_inserted :=
        public.smartbin_snapshot_collection_daily(
            v_today
        );

    SELECT EXISTS (
        SELECT 1
        FROM public.pemeriksaan_pengangkutan_harian p
        WHERE p.tanggal_pengangkutan = v_today
    )
    INTO v_snapshot_created;

    v_snapshot_created :=
        v_snapshot_created
        AND NOT v_snapshot_exists;

    IF v_snapshot_created THEN
        v_snapshot_status := 'created';
    ELSIF v_snapshot_exists THEN
        v_snapshot_status := 'existing';
    ELSE
        v_snapshot_status := 'skipped_outside_window';
    END IF;

    SELECT COUNT(*)::INTEGER
    INTO v_today_obligations
    FROM public.kewajiban_pengangkutan_harian k
    WHERE k.tanggal_pengangkutan = v_today;

    -- Process only existing unfinished historical snapshots.
    -- Never reconstruct missing historical obligations.

    FOR v_date IN
        SELECT p.tanggal_pengangkutan
        FROM public.pemeriksaan_pengangkutan_harian p
        WHERE p.tanggal_pengangkutan < v_today
          AND p.waktu_pemeriksaan IS NULL
        ORDER BY p.tanggal_pengangkutan
    LOOP
        v_current_missed :=
            public.smartbin_check_collection_daily(
                v_date
            );

        v_checked_days := v_checked_days + 1;

        v_total_missed :=
            v_total_missed + v_current_missed;
    END LOOP;

    RETURN jsonb_build_object(
        'status', 'berhasil',
        'tanggal_operasional', v_today,
        'jumlah_hari_diperiksa', v_checked_days,
        'jumlah_konfirmasi_terlewat', v_total_missed,
        'status_snapshot', v_snapshot_status,
        'snapshot_baru', v_snapshot_created,
        'jumlah_snapshot_baru', v_snapshot_inserted,
        'jumlah_kewajiban_hari_ini', v_today_obligations
    );
END;
$function$;


-- 10. Restrict scheduler execution

REVOKE ALL
ON FUNCTION public.smartbin_run_collection_daily()
FROM PUBLIC, anon, authenticated, smartbin_backend;


-- 11. Late confirmation protection

CREATE FUNCTION public.smartbin_guard_collection_date()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = pg_catalog
AS $function$
DECLARE
    v_today DATE;
BEGIN
    -- Use actual wall-clock time instead of
    -- the transaction start timestamp.

    v_today := (
        clock_timestamp()
        AT TIME ZONE 'Asia/Jakarta'
    )::date;

    IF NEW.tanggal_pengangkutan
       IS DISTINCT FROM v_today THEN

        RAISE EXCEPTION USING
            ERRCODE = '23514',
            MESSAGE =
                'Tanggal pengangkutan telah berubah.',
            CONSTRAINT =
                'smartbin_collection_current_date';
    END IF;

    RETURN NEW;
END;
$function$;


CREATE TRIGGER smartbin_collection_date_guard
BEFORE INSERT
ON public.konfirmasi_pengangkutan
FOR EACH ROW
EXECUTE FUNCTION
    public.smartbin_guard_collection_date();


REVOKE ALL
ON FUNCTION public.smartbin_guard_collection_date()
FROM PUBLIC, anon, authenticated, smartbin_backend;


-- 12. Cron registration
-- Intentionally deferred until PostgreSQL testing passes.
-- Target GMT expression: 5-9 17 * * *
-- Existing cron jobs must remain unchanged.
-- No production scheduler is registered by this draft.

COMMIT;
