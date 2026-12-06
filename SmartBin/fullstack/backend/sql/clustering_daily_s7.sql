-- SMARTBIN SPRINT 7
-- Daily Clustering Persistence
-- New schema, pending database acceptance testing.
-- Legacy hasil_clustering table remains unchanged.

BEGIN;

CREATE TABLE public.clustering_daily_runs (

    id_run bigint GENERATED ALWAYS AS IDENTITY
        PRIMARY KEY,

    tanggal_analisis date NOT NULL,

    sumber_analisis text NOT NULL
        CHECK (
            sumber_analisis IN (
                'fisik',
                'simulasi',
                'gabungan'
            )
        ),

    versi_model text NOT NULL
        CHECK (length(trim(versi_model)) > 0),

    jumlah_pembacaan integer NOT NULL
        CHECK (jumlah_pembacaan >= 0),

    jumlah_tong integer NOT NULL
        CHECK (jumlah_tong >= 0),

    jumlah_terkelompok integer NOT NULL
        CHECK (
            jumlah_terkelompok >= 0
            AND jumlah_terkelompok <= jumlah_tong
        ),

    status text NOT NULL
        CHECK (
            status IN (
                'berhasil',
                'tidak_ada_histori',
                'belum_memenuhi_syarat'
            )
        ),

    waktu_analisis timestamptz NOT NULL
        DEFAULT now(),

    status_publikasi text NOT NULL
        DEFAULT 'draft'
        CHECK (
            status_publikasi IN (
                'draft',
                'publikasi_pengujian'
            )
        ),

    waktu_publikasi timestamptz,

    CONSTRAINT daily_run_identity_unique
        UNIQUE (
            tanggal_analisis,
            sumber_analisis,
            versi_model
        ),

    CONSTRAINT daily_run_status_check
        CHECK (
            (
                status = 'berhasil'
                AND jumlah_terkelompok >= 3
            )
            OR (
                status = 'tidak_ada_histori'
                AND jumlah_pembacaan = 0
                AND jumlah_tong = 0
                AND jumlah_terkelompok = 0
            )
            OR (
                status = 'belum_memenuhi_syarat'
                AND jumlah_terkelompok = 0
            )
        ),

    CONSTRAINT daily_run_publication_check
        CHECK (
            (
                status_publikasi = 'draft'
                AND waktu_publikasi IS NULL
            )
            OR (
                status_publikasi = 'publikasi_pengujian'
                AND waktu_publikasi IS NOT NULL
                AND status = 'berhasil'
            )
        )
);

CREATE TABLE public.clustering_daily_results (

    id_result bigint GENERATED ALWAYS AS IDENTITY
        PRIMARY KEY,

    id_run bigint NOT NULL
        REFERENCES public.clustering_daily_runs(id_run)
        ON DELETE CASCADE,

    id_tong bigint NOT NULL
        REFERENCES public.tong_sampah(id_tong),

    sumber_data text NOT NULL
        CHECK (
            sumber_data IN ('fisik', 'simulasi')
        ),

    cluster_id integer
        CHECK (cluster_id IN (0, 1, 2)),

    profil_cluster text
        CHECK (
            profil_cluster IN (
                'Keterisian rendah',
                'Keterisian menengah',
                'Keterisian tinggi'
            )
        ),

    interpretasi text,

    rata_rata_fill_waktu numeric
        CHECK (
            rata_rata_fill_waktu >= 0
            AND rata_rata_fill_waktu <= 100
        ),

    durasi_valid_jam numeric NOT NULL
        CHECK (
            durasi_valid_jam >= 0
            AND durasi_valid_jam <= 24
        ),

    jumlah_interval_valid integer NOT NULL
        CHECK (jumlah_interval_valid >= 0),

    jumlah_interval_ditolak integer NOT NULL
        CHECK (jumlah_interval_ditolak >= 0),

    status_fitur text NOT NULL,

    status_clustering text NOT NULL,

    CONSTRAINT daily_result_bin_unique
        UNIQUE (id_run, id_tong),

    CONSTRAINT daily_result_cluster_check
        CHECK (
            (
                status_clustering = 'berhasil'
                AND status_fitur = 'siap_clustering'
                AND durasi_valid_jam >= 12
                AND jumlah_interval_valid > 0
                AND rata_rata_fill_waktu IS NOT NULL
                AND cluster_id IS NOT NULL
                AND profil_cluster IS NOT NULL
                AND (
                    (cluster_id = 0 AND
                     profil_cluster = 'Keterisian rendah')
                    OR
                    (cluster_id = 1 AND
                     profil_cluster = 'Keterisian menengah')
                    OR
                    (cluster_id = 2 AND
                     profil_cluster = 'Keterisian tinggi')
                )
            )
            OR (
                status_clustering <> 'berhasil'
                AND cluster_id IS NULL
                AND profil_cluster IS NULL
            )
        )
);

CREATE INDEX idx_daily_runs_publication
ON public.clustering_daily_runs (
    tanggal_analisis DESC,
    waktu_publikasi DESC
)
WHERE status_publikasi = 'publikasi_pengujian';

CREATE INDEX idx_daily_results_bin
ON public.clustering_daily_results (id_tong);

CREATE INDEX idx_daily_results_run_profile
ON public.clustering_daily_results (
    id_run,
    profil_cluster
);

ALTER TABLE public.clustering_daily_runs
ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.clustering_daily_results
ENABLE ROW LEVEL SECURITY;

REVOKE ALL PRIVILEGES
ON TABLE
    public.clustering_daily_runs,
    public.clustering_daily_results
FROM PUBLIC, anon, authenticated, service_role;

REVOKE ALL PRIVILEGES
ON SEQUENCE
    public.clustering_daily_runs_id_run_seq,
    public.clustering_daily_results_id_result_seq
FROM PUBLIC, anon, authenticated, service_role;

COMMIT;
