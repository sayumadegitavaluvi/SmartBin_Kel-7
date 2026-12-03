-- ============================================================
-- SMARTBIN SPRINT 7
-- SISTEM PELAPORAN WARGA BERBASIS ROLE
-- ============================================================
-- Pengunjung: mengirim laporan tanpa login
-- Petugas: menangani sampah dan pengangkutan
-- Pengelola: menangani kerusakan tong dan sensor
-- Admin: validasi administratif dan peninjauan kategori
--
-- Skrip untuk tabel BARU.
-- Tidak mengubah 7 tabel SmartBin yang sudah tersedia.
-- ============================================================

BEGIN;

-- 1. TABEL UTAMA LAPORAN WARGA

CREATE TABLE public.laporan_warga (

    id_laporan BIGINT GENERATED ALWAYS AS IDENTITY
        PRIMARY KEY,

    kode_pelacakan UUID NOT NULL
        DEFAULT gen_random_uuid()
        UNIQUE,

    id_tong BIGINT NOT NULL
        REFERENCES public.tong_sampah(id_tong),

    nama_pelapor VARCHAR(100),

    kategori TEXT NOT NULL,

    -- Kategori hasil peninjauan Admin.
    -- Kategori asli warga tidak perlu diubah.
    kategori_penanganan TEXT,

    deskripsi TEXT NOT NULL,

    -- Referensi lampiran di penyimpanan objek.
    foto_path TEXT,

    -- Ditentukan oleh backend, bukan oleh pengunjung.
    assigned_role TEXT,

    status TEXT NOT NULL,

    ditangani_oleh UUID
        REFERENCES public.user_roles(user_id),

    catatan_penanganan TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    -- 2. VALIDASI KATEGORI ASLI

    CONSTRAINT laporan_kategori_check CHECK (
        kategori IN (
            'sampah_penuh',
            'belum_diangkut',
            'berserakan',
            'sensor_rusak',
            'tong_rusak',
            'masalah_aplikasi',
            'lainnya'
        )
    ),

    -- 3. VALIDASI KATEGORI HASIL PENINJAUAN

    CONSTRAINT laporan_kategori_penanganan_check CHECK (
        kategori_penanganan IS NULL
        OR (
            kategori IN ('masalah_aplikasi', 'lainnya')
            AND kategori_penanganan IN (
                'sampah_penuh',
                'belum_diangkut',
                'berserakan',
                'sensor_rusak',
                'tong_rusak'
            )
        )
    ),

    -- 4. VALIDASI DISTRIBUSI OTOMATIS
    -- IS NOT DISTINCT FROM memastikan NULL
    -- tidak lolos akibat logika CHECK tiga nilai.

    CONSTRAINT laporan_role_check CHECK (
        assigned_role IS NOT DISTINCT FROM (
            CASE
                WHEN COALESCE(
                    kategori_penanganan,
                    kategori
                ) IN (
                    'sampah_penuh',
                    'belum_diangkut',
                    'berserakan'
                )
                THEN 'petugas'

                WHEN COALESCE(
                    kategori_penanganan,
                    kategori
                ) IN (
                    'sensor_rusak',
                    'tong_rusak'
                )
                THEN 'pengelola'

                ELSE NULL
            END
        )
    ),

    -- 5. VALIDASI STATUS

    CONSTRAINT laporan_status_check CHECK (
        status IN (
            'menunggu',
            'perlu_tinjauan',
            'diproses',
            'selesai',
            'ditolak'
        )
    ),

    -- 6. KESESUAIAN STATUS DAN PENERIMA

    CONSTRAINT laporan_status_role_check CHECK (
        (
            assigned_role IS NULL
            AND status IN (
                'perlu_tinjauan',
                'ditolak'
            )
        )
        OR
        (
            assigned_role IS NOT NULL
            AND status IN (
                'menunggu',
                'diproses',
                'selesai',
                'ditolak'
            )
        )
    ),

    -- 7. VALIDASI DESKRIPSI

    CONSTRAINT laporan_deskripsi_check CHECK (
        char_length(trim(deskripsi))
        BETWEEN 10 AND 1000
    )
);

-- 8. INDEX UNTUK ANTREAN TUGAS

CREATE INDEX idx_laporan_role_status
ON public.laporan_warga (
    assigned_role,
    status,
    created_at DESC
);

-- 9. INDEX HISTORI PER TONG

CREATE INDEX idx_laporan_tong
ON public.laporan_warga (
    id_tong,
    created_at DESC
);

-- 10. INDEX LAPORAN TERBARU

CREATE INDEX idx_laporan_created
ON public.laporan_warga (
    created_at DESC
);

-- 11. FUNGSI PEMBARUAN WAKTU OTOMATIS

CREATE FUNCTION public.smartbin_s7_laporan_touch_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = ''
AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;

-- 12. TRIGGER PEMBARUAN WAKTU

CREATE TRIGGER smartbin_laporan_updated_at
BEFORE UPDATE ON public.laporan_warga
FOR EACH ROW
EXECUTE FUNCTION
    public.smartbin_s7_laporan_touch_updated_at();

-- 13. AKTIFKAN ROW LEVEL SECURITY

ALTER TABLE public.laporan_warga
ENABLE ROW LEVEL SECURITY;

-- 14. BATASI AKSES LANGSUNG
-- Browser tidak boleh menulis atau membaca
-- laporan lengkap melalui Supabase Data API.
-- Backend menggunakan jalur akses terotorisasi
-- yang akan disiapkan pada tahap berikutnya.

REVOKE ALL ON TABLE public.laporan_warga
FROM PUBLIC, anon, authenticated;

-- Tidak membuat policy akses langsung publik.
-- Hak akses endpoint akan divalidasi oleh Django.

COMMIT;

-- ============================================================
-- SELESAI: STRUKTUR DATABASE PELAPORAN SMARTBIN S7
-- ============================================================
