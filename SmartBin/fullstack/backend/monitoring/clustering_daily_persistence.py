from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from django.db import connection, transaction


MODEL_VERSION = "s7-daily-kmeans-v1"

PROFILES = {
    0: "Keterisian rendah",
    1: "Keterisian menengah",
    2: "Keterisian tinggi",
}

SOURCE_TYPES = {
    "fisik": "fisik",
    "simulasi": "virtual",
}


def validate_integer(value, field):

    if isinstance(value, bool):
        raise ValueError(f"{field} tidak valid.")

    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f"{field} tidak valid.")

    if (
        not number.is_finite()
        or number < 0
        or number != number.to_integral_value()
        or number > 2147483647
    ):
        raise ValueError(f"{field} tidak valid.")

    return int(number)


def validate_number(value, field, maximum):

    if isinstance(value, bool):
        raise ValueError(f"{field} tidak valid.")

    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f"{field} tidak valid.")

    if (
        not number.is_finite()
        or number < 0
        or number > maximum
    ):
        raise ValueError(f"{field} di luar rentang valid.")

    return number


def validate_daily_result(result):

    tanggal = date.fromisoformat(result["tanggal"])

    today = datetime.now(
        ZoneInfo("Asia/Jakarta")
    ).date()

    if tanggal >= today:
        raise ValueError(
            "Penyimpanan hanya untuk tanggal analisis "
            "yang telah berakhir."
        )

    sumber = result["sumber"]

    if sumber not in ("fisik", "simulasi", "gabungan"):
        raise ValueError("Sumber analisis tidak valid.")

    rows = result["hasil"]

    if not isinstance(rows, list):
        raise ValueError("Format hasil AI tidak valid.")

    jumlah_pembacaan = validate_integer(
        result["jumlah_pembacaan"],
        "Jumlah pembacaan",
    )

    jumlah_terkelompok = validate_integer(
        result["jumlah_cluster_berhasil"],
        "Jumlah terkelompok",
    )

    codes = set()
    normalized = []

    for item in rows:

        code = item["Container_ID"]

        if (
            not isinstance(code, str)
            or not code.strip()
            or code in codes
        ):
            raise ValueError(
                "Identitas tong kosong atau terduplikasi."
            )

        codes.add(code)

        if str(item["Tanggal_Analisis"]) != tanggal.isoformat():
            raise ValueError("Tanggal hasil AI tidak konsisten.")

        source = item["Sumber_Data"]

        if source not in SOURCE_TYPES:
            raise ValueError("Sumber hasil AI tidak valid.")

        if sumber != "gabungan" and source != sumber:
            raise ValueError("Sumber hasil tidak sesuai analisis.")

        duration = validate_number(
            item["Total_Durasi_Valid_Jam"],
            "Durasi valid",
            24,
        )

        valid_intervals = validate_integer(
            item["Jumlah_Interval_Valid"],
            "Interval valid",
        )

        rejected_intervals = validate_integer(
            item["Jumlah_Interval_Ditolak"],
            "Interval ditolak",
        )

        fill = item["Rata_rata_Fill_Waktu"]

        if fill is not None:
            fill = validate_number(
                fill,
                "Rata-rata Fill",
                100,
            )

        status = item["Status_Clustering"]
        feature_status = item["Status_Fitur"]
        cluster = item["cluster_id"]
        profile = item["profil_cluster"]
        interpretation = item["interpretasi"]

        if feature_status not in (
            "siap_clustering",
            "data_tidak_mencukupi",
        ):
            raise ValueError("Status fitur tidak valid.")

        if status == "berhasil":

            cluster = validate_integer(
                cluster,
                "Cluster ID",
            )

            if (
                cluster not in PROFILES
                or PROFILES[cluster] != profile
                or duration < 12
                or valid_intervals == 0
                or fill is None
                or feature_status != "siap_clustering"
            ):
                raise ValueError(
                    "Hasil pengelompokan tidak konsisten."
                )

        elif status in (
            "data_tidak_mencukupi",
            "tidak_diproses_kurang_dari_3_tong_eligible",
            "tidak_diproses_fitur_unik_kurang_dari_jumlah_cluster",
        ):

            if cluster is not None or profile is not None:
                raise ValueError(
                    "Tong yang belum terkelompok "
                    "tidak boleh memiliki profil cluster."
                )

        else:
            raise ValueError("Status clustering tidak dikenal.")

        if (
            interpretation is not None
            and not isinstance(interpretation, str)
        ):
            raise ValueError("Interpretasi AI tidak valid.")

        normalized.append({
            "code": code,
            "source": source,
            "cluster": cluster,
            "profile": profile,
            "interpretation": interpretation,
            "fill": fill,
            "duration": duration,
            "valid_intervals": valid_intervals,
            "rejected_intervals": rejected_intervals,
            "feature_status": feature_status,
            "status": status,
        })

    successful = [
        row for row in normalized
        if row["status"] == "berhasil"
    ]

    if len(successful) != jumlah_terkelompok:
        raise ValueError("Jumlah hasil clustering tidak konsisten.")

    if successful:

        if {row["cluster"] for row in successful} != {0, 1, 2}:
            raise ValueError("Tiga kelompok AI belum lengkap.")

    expected_status = (
        "berhasil" if successful
        else "tidak_ada_histori" if not normalized
        else "belum_memenuhi_syarat"
    )

    if result["status"] != expected_status:
        raise ValueError("Status snapshot tidak konsisten.")

    if bool(normalized) != bool(jumlah_pembacaan):
        raise ValueError("Jumlah histori tidak konsisten.")

    return {
        "tanggal": tanggal,
        "sumber": sumber,
        "jumlah_pembacaan": jumlah_pembacaan,
        "jumlah_terkelompok": jumlah_terkelompok,
        "status": expected_status,
        "rows": normalized,
    }


@transaction.atomic
def persist_daily_clustering(result):

    data = validate_daily_result(result)
    rows = data["rows"]

    with connection.cursor() as cursor:

        mapping = {}

        if rows:

            cursor.execute("""
                SELECT
                    id_tong,
                    kode_tong,
                    jenis_tong
                FROM public.tong_sampah
                WHERE kode_tong = ANY(%s)
                ORDER BY id_tong
                FOR SHARE
            """, [
                [row["code"] for row in rows]
            ])

            for id_tong, code, jenis in cursor.fetchall():

                if code in mapping:
                    raise ValueError(
                        "Identitas tong ambigu."
                    )

                mapping[code] = (id_tong, jenis)

        for row in rows:

            matched = mapping.get(row["code"])

            if matched is None:
                raise ValueError(
                    "Identitas tong tidak ditemukan."
                )

            if matched[1] != SOURCE_TYPES[row["source"]]:
                raise ValueError(
                    "Jenis tong dan sumber data tidak sesuai."
                )

        cursor.execute("""
            INSERT INTO public.clustering_daily_runs (
                tanggal_analisis,
                sumber_analisis,
                versi_model,
                jumlah_pembacaan,
                jumlah_tong,
                jumlah_terkelompok,
                status
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (
                tanggal_analisis,
                sumber_analisis,
                versi_model
            )
            DO UPDATE SET
                jumlah_pembacaan =
                    EXCLUDED.jumlah_pembacaan,
                jumlah_tong =
                    EXCLUDED.jumlah_tong,
                jumlah_terkelompok =
                    EXCLUDED.jumlah_terkelompok,
                status = EXCLUDED.status,
                waktu_analisis = now()
            WHERE clustering_daily_runs.status_publikasi
                = 'draft'
            RETURNING id_run
        """, [
            data["tanggal"],
            data["sumber"],
            MODEL_VERSION,
            data["jumlah_pembacaan"],
            len(rows),
            data["jumlah_terkelompok"],
            data["status"],
        ])

        saved_run = cursor.fetchone()

        if saved_run is None:
            raise ValueError(
                "Snapshot yang sudah dipublikasikan "
                "tidak dapat ditimpa."
            )

        run_id = saved_run[0]

        cursor.execute("""
            DELETE FROM public.clustering_daily_results
            WHERE id_run = %s
        """, [run_id])

        if rows:

            values = [
                (
                    run_id,
                    mapping[row["code"]][0],
                    row["source"],
                    row["cluster"],
                    row["profile"],
                    row["interpretation"],
                    row["fill"],
                    row["duration"],
                    row["valid_intervals"],
                    row["rejected_intervals"],
                    row["feature_status"],
                    row["status"],
                )
                for row in rows
            ]

            cursor.executemany("""
                INSERT INTO public.clustering_daily_results (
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
                VALUES (
                    %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s
                )
            """, values)

        cursor.execute("""
            SELECT
                COUNT(*),
                COUNT(*) FILTER (
                    WHERE status_clustering = 'berhasil'
                )
            FROM public.clustering_daily_results
            WHERE id_run = %s
        """, [run_id])

        saved_count, saved_clustered = cursor.fetchone()

        if (
            saved_count != len(rows)
            or saved_clustered != data["jumlah_terkelompok"]
        ):
            raise RuntimeError(
                "Verifikasi penyimpanan hasil AI gagal."
            )

    return {
        "id_run": run_id,
        "tanggal": data["tanggal"].isoformat(),
        "sumber": data["sumber"],
        "versi_model": MODEL_VERSION,
        "jumlah_hasil": saved_count,
        "jumlah_terkelompok": saved_clustered,
        "status_publikasi": "draft",
    }
