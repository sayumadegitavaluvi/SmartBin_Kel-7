from datetime import date

import pandas as pd

from monitoring.clustering_daily_source import load_daily_clustering_history
from ai_clustering.smartbin_clustering_harian import clustering_harian


def process_daily_clustering(tanggal, sumber="fisik"):
    """
    Membaca histori Supabase dan menjalankan K-Means harian.
    Tidak menyimpan hasil atau mengubah endpoint Django.
    """

    tanggal = date.fromisoformat(tanggal).isoformat()

    if sumber not in ("fisik", "simulasi", "gabungan"):
        raise ValueError("Sumber data tidak valid.")

    sumber_list = (
        ("fisik", "simulasi")
        if sumber == "gabungan"
        else (sumber,)
    )

    datasets = []

    for jenis in sumber_list:
        frame = load_daily_clustering_history(
            tanggal=tanggal,
            sumber=jenis,
        ).copy()

        frame["Sumber_Data"] = jenis
        datasets.append(frame)

    histori = pd.concat(datasets, ignore_index=True)

    sumber_per_tong = (
        histori[["Container_ID", "Sumber_Data"]]
        .drop_duplicates()
    )

    if sumber_per_tong["Container_ID"].duplicated().any():
        raise ValueError("Identitas tong tidak unik antar sumber.")

    sumber_per_tong = sumber_per_tong.set_index(
        "Container_ID"
    )["Sumber_Data"].to_dict()

    if histori.empty:
        return {
            "tanggal": tanggal,
            "sumber": sumber,
            "status": "tidak_ada_histori",
            "jumlah_pembacaan": 0,
            "jumlah_cluster_berhasil": 0,
            "hasil": [],
        }

    hasil = clustering_harian(
        data=histori,
        tanggal=tanggal,
        timezone="Asia/Jakarta",
        n_clusters=3,
        toleransi_interval_menit=15,
        minimal_durasi_valid_jam=0.0,
    )

    records = (
        hasil.astype(object)
        .where(hasil.notna(), None)
        .to_dict(orient="records")
    )

    for row in records:
        row["Sumber_Data"] = sumber_per_tong.get(
            row["Container_ID"]
        )

    berhasil = sum(
        row["Status_Clustering"] == "berhasil"
        for row in records
    )

    return {
        "tanggal": tanggal,
        "sumber": sumber,
        "status": "berhasil" if berhasil else "belum_memenuhi_syarat",
        "jumlah_pembacaan": len(histori),
        "jumlah_cluster_berhasil": berhasil,
        "hasil": records,
    }
