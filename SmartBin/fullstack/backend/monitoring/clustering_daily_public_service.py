from django.db import connection, transaction

from monitoring.clustering_daily_persistence import (
    MODEL_VERSION,
    PROFILES,
)


def build_empty_overview():

    return {
        "mode": "ringkasan_pengujian_harian",
        "operasional_tervalidasi": False,
        "tersedia": False,
        "tanggal_analisis": None,
        "sumber_analisis": None,
        "versi_model": None,
        "waktu_publikasi": None,
        "jumlah_pembacaan": 0,
        "jumlah_tong": 0,
        "jumlah_terkelompok": 0,
        "jumlah_belum_terkelompok": 0,
        "kelompok": [
            {
                "cluster_id": cluster,
                "profil_cluster": profile,
                "jumlah_tong": 0,
                "persentase": None,
                "lokasi": [],
            }
            for cluster, profile in PROFILES.items()
        ],
        "belum_terkelompok": [],
    }


def as_number(value):

    return float(value) if value is not None else None


@transaction.atomic
def get_public_daily_clustering():

    overview = build_empty_overview()

    with connection.cursor() as cursor:

        if not connection.savepoint_ids:
            cursor.execute(
                "SET TRANSACTION "
                "ISOLATION LEVEL REPEATABLE READ, READ ONLY"
            )

        cursor.execute("""
            SELECT
                id_run,
                tanggal_analisis,
                sumber_analisis,
                versi_model,
                jumlah_pembacaan,
                jumlah_tong,
                jumlah_terkelompok,
                waktu_publikasi
            FROM public.clustering_daily_runs
            WHERE status_publikasi = 'publikasi_pengujian'
              AND sumber_analisis = 'gabungan'
              AND status = 'berhasil'
              AND versi_model = %s
              AND waktu_publikasi IS NOT NULL
            ORDER BY
                tanggal_analisis DESC,
                waktu_publikasi DESC,
                id_run DESC
            LIMIT 1
        """, [MODEL_VERSION])

        snapshot = cursor.fetchone()

        if snapshot is None:
            return overview

        (
            run_id,
            tanggal,
            sumber,
            versi,
            pembacaan,
            jumlah_tong,
            jumlah_terkelompok,
            waktu_publikasi,
        ) = snapshot

        cursor.execute("""
            SELECT
                t.id_tong,
                t.kode_tong,
                t.jenis_tong,
                l.nama_lokasi,
                l.latitude,
                l.longitude,
                r.sumber_data,
                r.cluster_id,
                r.profil_cluster,
                r.rata_rata_fill_waktu,
                r.durasi_valid_jam,
                r.status_clustering
            FROM public.clustering_daily_results r

            JOIN public.tong_sampah t
                ON t.id_tong = r.id_tong

            JOIN public.location l
                ON l.id_lokasi = t.id_lokasi

            WHERE r.id_run = %s

            ORDER BY
                r.cluster_id NULLS LAST,
                t.kode_tong
        """, [run_id])

        rows = cursor.fetchall()

    if len(rows) != jumlah_tong:
        raise RuntimeError(
            "Jumlah hasil clustering tidak konsisten."
        )

    overview.update({
        "tersedia": True,
        "tanggal_analisis": tanggal.isoformat(),
        "sumber_analisis": sumber,
        "versi_model": versi,
        "waktu_publikasi": waktu_publikasi.isoformat(),
        "jumlah_pembacaan": pembacaan,
        "jumlah_tong": jumlah_tong,
        "jumlah_terkelompok": jumlah_terkelompok,
        "jumlah_belum_terkelompok":
            jumlah_tong - jumlah_terkelompok,
    })

    expected_types = {
        "fisik": "fisik",
        "simulasi": "virtual",
    }

    groups = {
        group["cluster_id"]: group
        for group in overview["kelompok"]
    }

    for row in rows:

        (
            id_tong,
            kode_tong,
            jenis_tong,
            nama_lokasi,
            latitude,
            longitude,
            sumber_data,
            cluster_id,
            profil_cluster,
            fill,
            duration,
            status,
        ) = row

        if expected_types.get(sumber_data) != jenis_tong:
            raise RuntimeError(
                "Sumber hasil clustering tidak konsisten."
            )

        if sumber != "gabungan" and sumber_data != sumber:
            raise RuntimeError(
                "Sumber snapshot tidak konsisten."
            )

        item = {
            "id_tong": id_tong,
            "kode_tong": kode_tong,
            "jenis_tong": jenis_tong,
            "nama_lokasi": nama_lokasi,
            "latitude": as_number(latitude),
            "longitude": as_number(longitude),
            "sumber_data": sumber_data,
            "cluster_id": cluster_id,
            "profil_cluster": profil_cluster,
            "rata_rata_fill_waktu": as_number(fill),
            "durasi_valid_jam": as_number(duration),
            "status_clustering": status,
            "operasional_tervalidasi": False,
        }

        if status == "berhasil":

            if (
                cluster_id not in groups
                or PROFILES[cluster_id] != profil_cluster
            ):
                raise RuntimeError(
                    "Profil clustering tidak valid."
                )

            groups[cluster_id]["lokasi"].append(item)

        else:

            if cluster_id is not None or profil_cluster is not None:
                raise RuntimeError(
                    "Status hasil clustering tidak konsisten."
                )

            overview["belum_terkelompok"].append(item)

    clustered_count = sum(
        len(group["lokasi"])
        for group in groups.values()
    )

    if (
        clustered_count != jumlah_terkelompok
        or clustered_count < 3
        or any(not group["lokasi"] for group in groups.values())
    ):
        raise RuntimeError(
            "Distribusi clustering tidak konsisten."
        )

    for group in overview["kelompok"]:

        count = len(group["lokasi"])

        group["jumlah_tong"] = count

        group["persentase"] = round(
            count / clustered_count * 100,
            2,
        )

    return overview
