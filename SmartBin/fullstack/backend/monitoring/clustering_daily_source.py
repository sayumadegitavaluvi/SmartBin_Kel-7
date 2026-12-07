from datetime import date, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
from django.db import connection


def load_daily_clustering_history(tanggal, sumber="fisik"):
    """
    Membaca histori sensor satu tanggal untuk seluruh tong
    sesuai jenis sumber yang dipilih.

    Fungsi ini hanya membaca database.
    """

    tanggal = date.fromisoformat(tanggal)
    timezone = ZoneInfo("Asia/Jakarta")

    awal = pd.Timestamp(tanggal).tz_localize(timezone)
    akhir = awal + pd.Timedelta(days=1)

    if sumber not in ("fisik", "simulasi"):
        raise ValueError("Sumber data tidak valid.")

    jenis_tong = "fisik" if sumber == "fisik" else "virtual"

    query = """
        SELECT
            t.kode_tong,
            s.waktu_pembacaan,
            s.tingkat_kepenuhan
        FROM public.sensor_data AS s
        JOIN public.tong_sampah AS t
          ON t.id_tong = s.id_tong
        WHERE t.jenis_tong = %s
          AND s.sumber_data = %s
          AND s.waktu_pembacaan >= %s
          AND s.waktu_pembacaan < %s
        ORDER BY
            t.kode_tong,
            s.waktu_pembacaan,
            s.id_data
    """

    with connection.cursor() as cursor:
        cursor.execute(
            query,
            [jenis_tong, sumber, awal.to_pydatetime(), akhir.to_pydatetime()]
        )
        rows = cursor.fetchall()

    return pd.DataFrame(
        rows,
        columns=["Container_ID", "Date", "Fill"]
    )
