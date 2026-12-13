-- SMARTBIN SPRINT 8
-- Daily AI Clustering Short History Hotfix
--
-- Align database persistence with the updated AI algorithm.
-- No minimum 12-hour history requirement.
-- Preserve existing snapshots, RLS, grants and triggers.
-- Do not modify the AI algorithm.

BEGIN;

SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';

LOCK TABLE public.clustering_daily_results
IN ACCESS EXCLUSIVE MODE;

DO $hotfix$
DECLARE
    current_definition text;
    expected_definition text;
    updated_definition text;
    constraint_validated boolean;
BEGIN

    updated_definition :=
        'CHECK ((((status_clustering = ''berhasil''::text) AND (status_fitur = ''siap_clustering''::text) AND (durasi_valid_jam > (0)::numeric) AND (jumlah_interval_valid > 0) AND (rata_rata_fill_waktu IS NOT NULL) AND (cluster_id IS NOT NULL) AND (profil_cluster IS NOT NULL) AND (((cluster_id = 0) AND (profil_cluster = ''Keterisian rendah''::text)) OR ((cluster_id = 1) AND (profil_cluster = ''Keterisian menengah''::text)) OR ((cluster_id = 2) AND (profil_cluster = ''Keterisian tinggi''::text)))) OR ((status_clustering <> ''berhasil''::text) AND (cluster_id IS NULL) AND (profil_cluster IS NULL))))';

    expected_definition := replace(
        updated_definition,
        'durasi_valid_jam > (0)::numeric',
        'durasi_valid_jam >= (12)::numeric'
    );

    SELECT
        pg_get_constraintdef(oid),
        convalidated
    INTO
        current_definition,
        constraint_validated
    FROM pg_constraint
    WHERE conrelid =
        'public.clustering_daily_results'::regclass
    AND conname = 'daily_result_cluster_check'
    AND contype = 'c';

    IF current_definition IS NULL THEN
        RAISE EXCEPTION
            'Expected clustering constraint not found';
    END IF;

    IF constraint_validated IS DISTINCT FROM true THEN
        RAISE EXCEPTION
            'Existing constraint is not validated';
    END IF;

    IF current_definition = updated_definition THEN

        RAISE NOTICE
            'Clustering short-history hotfix already applied';

    ELSIF current_definition = expected_definition THEN

        ALTER TABLE public.clustering_daily_results
        DROP CONSTRAINT daily_result_cluster_check;

        EXECUTE
            'ALTER TABLE public.clustering_daily_results '
            || 'ADD CONSTRAINT daily_result_cluster_check '
            || updated_definition;

        RAISE NOTICE
            'Clustering short-history constraint updated';

    ELSE

        RAISE EXCEPTION
            'Unexpected constraint definition. Migration aborted';

    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conrelid =
            'public.clustering_daily_results'::regclass
        AND conname = 'daily_result_cluster_check'
        AND contype = 'c'
        AND convalidated
        AND pg_get_constraintdef(oid) = updated_definition
    ) THEN
        RAISE EXCEPTION
            'Final constraint verification failed';
    END IF;

END;
$hotfix$;

COMMIT;
