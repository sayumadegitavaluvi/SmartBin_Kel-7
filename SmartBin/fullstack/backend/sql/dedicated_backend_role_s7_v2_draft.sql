-- SMARTBIN SPRINT 7
-- Dedicated Backend Database Role V2
-- Date: 2026-12-06
--
-- STATUS: DRAFT - NOT APPLIED
-- Includes daily AI persistence and publication.
-- Requires isolated PostgreSQL permission testing.
-- Do not execute directly on production.
-- LOGIN credentials are not included.
--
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

-- DELETE is restricted to draft AI results.
-- No administrative privileges.
-- No virtual scheduler execution grant.
-- LOGIN credentials configured separately
-- only after final integration verification.


-- =================================================
-- SPRINT 7: DAILY AI CLUSTERING PERMISSIONS
-- =================================================

GRANT SELECT ON
    public.clustering_daily_runs,
    public.clustering_daily_results
TO smartbin_backend;

CREATE POLICY s7_backend_ai_runs_select
ON public.clustering_daily_runs
FOR SELECT TO smartbin_backend
USING (true);

CREATE POLICY s7_backend_ai_results_select
ON public.clustering_daily_results
FOR SELECT TO smartbin_backend
USING (true);


-- =================================================
-- AI RUN INSERT: DRAFT ONLY
-- =================================================

GRANT INSERT (
    tanggal_analisis,
    sumber_analisis,
    versi_model,
    jumlah_pembacaan,
    jumlah_tong,
    jumlah_terkelompok,
    status
)
ON public.clustering_daily_runs
TO smartbin_backend;

CREATE POLICY s7_backend_ai_runs_insert
ON public.clustering_daily_runs
FOR INSERT TO smartbin_backend
WITH CHECK (
    status_publikasi = 'draft'
    AND waktu_publikasi IS NULL
    AND tanggal_analisis <
        (now() AT TIME ZONE 'Asia/Jakarta')::date
    AND versi_model = 's7-daily-kmeans-v1'
);


-- =================================================
-- AI RUN UPDATE AND ROW LOCKING
-- =================================================

GRANT UPDATE (
    jumlah_pembacaan,
    jumlah_tong,
    jumlah_terkelompok,
    status,
    waktu_analisis,
    status_publikasi,
    waktu_publikasi
)
ON public.clustering_daily_runs
TO smartbin_backend;

-- Published rows must remain visible for row locking.
-- Actual modification is restricted by the trigger.

CREATE POLICY s7_backend_ai_runs_update
ON public.clustering_daily_runs
FOR UPDATE TO smartbin_backend
USING (true)
WITH CHECK (
    (
        status_publikasi = 'draft'
        AND waktu_publikasi IS NULL
    )
    OR (
        status_publikasi = 'publikasi_pengujian'
        AND sumber_analisis = 'gabungan'
        AND status = 'berhasil'
        AND waktu_publikasi IS NOT NULL
    )
);


-- =================================================
-- AI RESULT INSERT AND DRAFT REPLACEMENT
-- =================================================

GRANT INSERT (
    id_run,
    id_tong,
    sumber_data,
    cluster_id,
    profil_cluster,
    interpretasi,
    rata_rata_fill_waktu,
    durasi_valid_jam,
    jumlah_interval_valid,
    jumlah_interval_ditolak,
    status_fitur,
    status_clustering
)
ON public.clustering_daily_results
TO smartbin_backend;

GRANT DELETE
ON public.clustering_daily_results
TO smartbin_backend;

CREATE POLICY s7_backend_ai_results_insert
ON public.clustering_daily_results
FOR INSERT TO smartbin_backend
WITH CHECK (
    EXISTS (
        SELECT 1
        FROM public.clustering_daily_runs AS run
        WHERE run.id_run =
            clustering_daily_results.id_run
          AND run.status_publikasi = 'draft'
    )
);

CREATE POLICY s7_backend_ai_results_delete
ON public.clustering_daily_results
FOR DELETE TO smartbin_backend
USING (
    EXISTS (
        SELECT 1
        FROM public.clustering_daily_runs AS run
        WHERE run.id_run =
            clustering_daily_results.id_run
          AND run.status_publikasi = 'draft'
    )
);


-- =================================================
-- AI RESULT ROW LOCKING
-- =================================================

GRANT UPDATE (interpretasi)
ON public.clustering_daily_results
TO smartbin_backend;

CREATE POLICY s7_backend_ai_results_lock
ON public.clustering_daily_results
FOR UPDATE TO smartbin_backend
USING (true)
WITH CHECK (false);


-- =================================================
-- SEQUENCE ACCESS
-- =================================================

GRANT USAGE ON SEQUENCE
    public.laporan_warga_id_laporan_seq,
    public.clustering_daily_runs_id_run_seq,
    public.clustering_daily_results_id_result_seq
TO smartbin_backend;


-- =================================================
-- AI RUN IMMUTABILITY GUARD
-- =================================================

CREATE FUNCTION public.smartbin_s7_guard_ai_run()
RETURNS trigger
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = pg_catalog
AS $function$
BEGIN

    -- Keep owner maintenance outside this app-role guard.

    IF current_user <> 'smartbin_backend' THEN
        RETURN NEW;
    END IF;

    IF OLD.status_publikasi <> 'draft' THEN

        RAISE EXCEPTION
            'Published AI snapshot cannot be modified'
            USING ERRCODE = '42501';

    END IF;

    IF NEW.id_run IS DISTINCT FROM OLD.id_run
       OR NEW.tanggal_analisis
            IS DISTINCT FROM OLD.tanggal_analisis
       OR NEW.sumber_analisis
            IS DISTINCT FROM OLD.sumber_analisis
       OR NEW.versi_model
            IS DISTINCT FROM OLD.versi_model
    THEN

        RAISE EXCEPTION
            'AI snapshot identity cannot be modified'
            USING ERRCODE = '42501';

    END IF;

    IF NEW.status_publikasi = 'publikasi_pengujian'
    THEN

        IF NEW.sumber_analisis <> 'gabungan'
           OR NEW.status <> 'berhasil'
           OR NEW.waktu_publikasi IS NULL
           OR NEW.tanggal_analisis >=
                (now() AT TIME ZONE 'Asia/Jakarta')::date
           OR NEW.versi_model <> 's7-daily-kmeans-v1'
        THEN

            RAISE EXCEPTION
                'AI publication requirements not satisfied'
                USING ERRCODE = '42501';

        END IF;

        -- Publication may only change publication metadata.

        IF (
            to_jsonb(NEW)
            - 'status_publikasi'
            - 'waktu_publikasi'
        ) IS DISTINCT FROM (
            to_jsonb(OLD)
            - 'status_publikasi'
            - 'waktu_publikasi'
        )
        THEN

            RAISE EXCEPTION
                'Analysis content cannot change during publication'
                USING ERRCODE = '42501';

        END IF;

    END IF;

    RETURN NEW;

END;
$function$;

REVOKE ALL ON FUNCTION
    public.smartbin_s7_guard_ai_run()
FROM PUBLIC;

CREATE TRIGGER smartbin_s7_guard_ai_run
BEFORE UPDATE
ON public.clustering_daily_runs
FOR EACH ROW
EXECUTE FUNCTION public.smartbin_s7_guard_ai_run();


-- =================================================
-- AI RESULT WRITE GUARD
-- =================================================

CREATE FUNCTION public.smartbin_s7_guard_ai_result()
RETURNS trigger
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = pg_catalog
AS $function$
DECLARE
    target_run bigint;
    publication_status text;
BEGIN

    IF current_user <> 'smartbin_backend' THEN

        IF TG_OP = 'DELETE' THEN
            RETURN OLD;
        END IF;

        RETURN NEW;

    END IF;

    IF TG_OP = 'UPDATE' THEN

        RAISE EXCEPTION
            'Direct AI result updates are not permitted'
            USING ERRCODE = '42501';

    ELSIF TG_OP = 'DELETE' THEN

        target_run := OLD.id_run;

    ELSE

        target_run := NEW.id_run;

    END IF;

    -- Serialize result writes against snapshot publication.

    SELECT run.status_publikasi
    INTO publication_status
    FROM public.clustering_daily_runs AS run
    WHERE run.id_run = target_run
    FOR UPDATE;

    IF NOT FOUND
       OR publication_status IS DISTINCT FROM 'draft'
    THEN

        RAISE EXCEPTION
            'Only draft AI results can be replaced'
            USING ERRCODE = '42501';

    END IF;

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;

    RETURN NEW;

END;
$function$;

REVOKE ALL ON FUNCTION
    public.smartbin_s7_guard_ai_result()
FROM PUBLIC;

CREATE TRIGGER smartbin_s7_guard_ai_result
BEFORE INSERT OR UPDATE OR DELETE
ON public.clustering_daily_results
FOR EACH ROW
EXECUTE FUNCTION public.smartbin_s7_guard_ai_result();


-- =================================================
-- END DAILY AI PERMISSIONS
-- =================================================


COMMIT;

*/
