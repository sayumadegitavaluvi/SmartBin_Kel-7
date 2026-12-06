from datetime import datetime
from zoneinfo import ZoneInfo

from django.db import connection, transaction


@transaction.atomic
def publish_daily_clustering(run_id):

    if (
        isinstance(run_id, bool)
        or not isinstance(run_id, int)
        or run_id <= 0
    ):
        raise ValueError("Identitas analisis tidak valid.")

    today = datetime.now(
        ZoneInfo("Asia/Jakarta")
    ).date()

    with connection.cursor() as cursor:

        cursor.execute("""
            SELECT
                tanggal_analisis,
                sumber_analisis,
                jumlah_tong,
                jumlah_terkelompok,
                status,
                status_publikasi,
                waktu_publikasi
            FROM public.clustering_daily_runs
            WHERE id_run = %s
            FOR UPDATE
        """, [run_id])

        snapshot = cursor.fetchone()

        if snapshot is None:
            raise ValueError(
                "Snapshot analisis tidak ditemukan."
            )

        (
            tanggal,
            sumber,
            jumlah_tong,
            jumlah_terkelompok,
            status,
            status_publikasi,
            waktu_publikasi,
        ) = snapshot

        if tanggal >= today:
            raise ValueError(
                "Tanggal analisis belum berakhir."
            )

        if status != "berhasil":
            raise ValueError(
                "Hanya analisis berhasil yang dapat "
                "dipublikasikan."
            )

        cursor.execute("""
            SELECT
                r.id_tong,
                r.sumber_data,
                r.cluster_id,
                r.profil_cluster,
                r.status_clustering,
                t.jenis_tong
            FROM public.clustering_daily_results r
            JOIN public.tong_sampah t
                ON t.id_tong = r.id_tong
            WHERE r.id_run = %s
            ORDER BY r.id_tong
            FOR SHARE OF r, t
        """, [run_id])

        rows = cursor.fetchall()

        if len(rows) != jumlah_tong:
            raise ValueError(
                "Jumlah hasil snapshot tidak konsisten."
            )

        expected_types = {
            "fisik": "fisik",
            "simulasi": "virtual",
        }

        expected_profiles = {
            0: "Keterisian rendah",
            1: "Keterisian menengah",
            2: "Keterisian tinggi",
        }

        successful = []

        for row in rows:

            (
                id_tong,
                sumber_data,
                cluster_id,
                profil_cluster,
                status_clustering,
                jenis_tong,
            ) = row

            if expected_types.get(sumber_data) != jenis_tong:
                raise ValueError(
                    "Jenis tong dan sumber data tidak sesuai."
                )

            if (
                sumber != "gabungan"
                and sumber_data != sumber
            ):
                raise ValueError(
                    "Sumber hasil tidak sesuai snapshot."
                )

            if status_clustering == "berhasil":

                if (
                    cluster_id not in expected_profiles
                    or expected_profiles[cluster_id]
                    != profil_cluster
                ):
                    raise ValueError(
                        "Profil clustering tidak konsisten."
                    )

                successful.append(row)

        if len(successful) != jumlah_terkelompok:
            raise ValueError(
                "Jumlah tong terkelompok tidak konsisten."
            )

        if {row[2] for row in successful} != {0, 1, 2}:
            raise ValueError(
                "Tiga profil clustering belum lengkap."
            )

        if status_publikasi == "publikasi_pengujian":

            if waktu_publikasi is None:
                raise ValueError(
                    "Waktu publikasi tidak valid."
                )

            return {
                "id_run": run_id,
                "tanggal": tanggal.isoformat(),
                "status_publikasi": status_publikasi,
                "waktu_publikasi":
                    waktu_publikasi.isoformat(),
                "operasional_tervalidasi": False,
                "already_published": True,
            }

        # Only combined analysis can be newly published.
        # Previously published records remain immutable.

        if sumber != "gabungan":

            raise ValueError(
                "Hanya analisis Semua Tong Sampah "
                "yang dapat dipublikasikan."
            )

        if status_publikasi != "draft":
            raise ValueError(
                "Status publikasi tidak valid."
            )

        cursor.execute("""
            UPDATE public.clustering_daily_runs
            SET
                status_publikasi = 'publikasi_pengujian',
                waktu_publikasi = now()
            WHERE id_run = %s
              AND status_publikasi = 'draft'
            RETURNING waktu_publikasi
        """, [run_id])

        updated = cursor.fetchone()

        if updated is None:
            raise RuntimeError(
                "Publikasi snapshot gagal."
            )

        return {
            "id_run": run_id,
            "tanggal": tanggal.isoformat(),
            "status_publikasi": "publikasi_pengujian",
            "waktu_publikasi": updated[0].isoformat(),
            "operasional_tervalidasi": False,
            "already_published": False,
        }
