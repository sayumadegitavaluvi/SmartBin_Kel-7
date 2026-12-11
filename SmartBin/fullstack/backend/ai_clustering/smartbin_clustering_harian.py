
"""SmartBin: K-Means clustering harian berbasis centroid.

Satu fitur clustering: rata-rata Fill berbobot waktu.
Tidak ada batas Fill manual untuk menentukan cluster.

K-Means di-fit ulang setiap hari pada semua tong eligible.
Jika tanggal tidak diberikan, dipakai hari kalender sebelumnya.

Tidak ada persyaratan minimum durasi histori secara default.
Toleransi interval 15 menit tetap digunakan untuk validasi data.
Tong dapat mengikuti clustering apabila memiliki interval valid
dan menghasilkan fitur numerik yang dapat digunakan.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler


FITUR_MODEL = ["Rata_rata_Fill_Waktu"]


# Menentukan tanggal analisis default
def tanggal_sebelumnya(timezone="Asia/Jakarta"):
    now = pd.Timestamp.now(tz=timezone)
    return (now.normalize() - pd.Timedelta(days=1)).date().isoformat()


# Normalisasi waktu pembacaan sensor
def _parse_waktu(series, timezone):
    parsed = pd.to_datetime(series, errors="coerce")

    if isinstance(parsed.dtype, pd.DatetimeTZDtype):
        return parsed.dt.tz_convert(timezone)

    if pd.api.types.is_datetime64_dtype(parsed.dtype):
        return parsed.dt.tz_localize(
            timezone,
            ambiguous="NaT",
            nonexistent="NaT"
        )

    return pd.to_datetime(
        series,
        errors="coerce",
        utc=True
    ).dt.tz_convert(timezone)


# Menghitung fitur clustering harian
def hitung_fitur_harian(
    data,
    tanggal=None,
    id_col="Container_ID",
    waktu_col="Date",
    fill_col="Fill",
    timezone="Asia/Jakarta",
    toleransi_interval_menit=15,
    minimal_durasi_valid_jam=0.0
):

    # Validasi dataset
    if not isinstance(data, pd.DataFrame) or data.empty:
        raise ValueError(
            "Data sensor harus berupa DataFrame yang tidak kosong."
        )

    required = {id_col, waktu_col, fill_col}
    missing = required - set(data.columns)

    if missing:
        raise ValueError(
            f"Kolom wajib tidak tersedia: {sorted(missing)}"
        )

    if (
        toleransi_interval_menit <= 0
        or minimal_durasi_valid_jam < 0
    ):
        raise ValueError("Parameter interval/durasi tidak valid.")

    # Menentukan periode analisis harian
    tanggal = tanggal or tanggal_sebelumnya(timezone)

    start = pd.Timestamp(tanggal)

    start = (
        start.tz_localize(timezone)
        if start.tzinfo is None
        else start.tz_convert(timezone)
    )

    start = start.normalize()
    end = start + pd.Timedelta(days=1)

    # Preprocessing data sensor
    df = data[[id_col, waktu_col, fill_col]].copy()

    df["_waktu"] = _parse_waktu(
        df[waktu_col],
        timezone
    )

    df["_fill"] = pd.to_numeric(
        df[fill_col],
        errors="coerce"
    )

    df = df.dropna(
        subset=[id_col, "_waktu", "_fill"]
    )

    # Validasi nilai keterisian sensor
    df = df[df["_fill"].between(0, 100)]

    # Seleksi data berdasarkan periode analisis
    df = df[
        (df["_waktu"] >= start)
        & (df["_waktu"] <= end)
    ]

    columns = [
        id_col,
        "Tanggal_Analisis",
        *FITUR_MODEL,
        "Total_Durasi_Valid_Jam",
        "Jumlah_Interval_Valid",
        "Jumlah_Interval_Ditolak",
        "Status_Fitur"
    ]

    if df.empty:
        return pd.DataFrame(columns=columns)

    # Menangani pembacaan dengan timestamp yang sama
    df = (
        df.groupby(
            [id_col, "_waktu"],
            as_index=False
        )["_fill"]
        .mean()
        .sort_values([id_col, "_waktu"])
    )

    bins = df.loc[
        (df["_waktu"] >= start)
        & (df["_waktu"] < end),
        id_col
    ].drop_duplicates()

    rows = []

    max_gap = toleransi_interval_menit / 60.0

    # Perhitungan fitur setiap tong
    for bin_id in bins:

        g = (
            df[df[id_col] == bin_id]
            .sort_values("_waktu")
            .copy()
        )

        g["_next_time"] = g["_waktu"].shift(-1)
        g["_next_fill"] = g["_fill"].shift(-1)

        g["_hours"] = (
            g["_next_time"] - g["_waktu"]
        ).dt.total_seconds() / 3600

        # Menentukan interval pembacaan
        candidate = (
            (g["_waktu"] >= start)
            & (g["_waktu"] < end)
            & g["_next_time"].notna()
            & (g["_next_time"] <= end)
            & (g["_hours"] > 0)
        )

        # Validasi interval maksimal 15 menit
        valid = candidate & (
            g["_hours"] <= max_gap
        )

        intervals = g.loc[valid]

        # Menghitung total durasi histori valid
        duration = float(
            intervals["_hours"].sum()
        )

        # Menghitung rata-rata Fill berbobot waktu
        avg_fill = (
            float(
                (
                    (
                        intervals["_fill"]
                        + intervals["_next_fill"]
                    ) / 2
                    * intervals["_hours"]
                ).sum() / duration
            )
            if duration > 0
            else np.nan
        )

        # Validasi kelayakan tanpa minimum histori 12 jam
        enough = (
            duration > 0
            and np.isfinite(avg_fill)
            and duration >= minimal_durasi_valid_jam
        )

        rows.append({
            id_col: bin_id,
            "Tanggal_Analisis": start.date().isoformat(),
            "Rata_rata_Fill_Waktu": avg_fill,
            "Total_Durasi_Valid_Jam": duration,
            "Jumlah_Interval_Valid": int(valid.sum()),
            "Jumlah_Interval_Ditolak": int(
                candidate.sum() - valid.sum()
            ),
            "Status_Fitur": (
                "siap_clustering"
                if enough
                else "data_tidak_mencukupi"
            )
        })

    return pd.DataFrame(rows, columns=columns)


# Proses utama Daily K-Means Clustering
def clustering_harian(
    data,
    tanggal=None,
    id_col="Container_ID",
    waktu_col="Date",
    fill_col="Fill",
    timezone="Asia/Jakarta",
    n_clusters=3,
    toleransi_interval_menit=15,
    minimal_durasi_valid_jam=0.0,
    random_state=42
):

    if n_clusters < 2:
        raise ValueError("n_clusters minimal 2.")

    # Feature extraction
    features = hitung_fitur_harian(
        data,
        tanggal,
        id_col,
        waktu_col,
        fill_col,
        timezone,
        toleransi_interval_menit,
        minimal_durasi_valid_jam
    )

    if features.empty:
        return features

    # Inisialisasi hasil clustering
    features["cluster_id"] = pd.Series(
        pd.NA,
        index=features.index,
        dtype="Int64"
    )

    features["profil_cluster"] = pd.NA
    features["interpretasi"] = pd.NA

    features["Status_Clustering"] = (
        "data_tidak_mencukupi"
    )

    # Seleksi tong dengan fitur valid
    eligible_mask = features["Status_Fitur"].eq(
        "siap_clustering"
    )

    eligible = features.loc[eligible_mask].copy()

    # Validasi jumlah sampel terhadap jumlah cluster
    if len(eligible) < n_clusters:

        features.loc[
            eligible_mask,
            "Status_Clustering"
        ] = (
            f"tidak_diproses_kurang_dari_"
            f"{n_clusters}_tong_eligible"
        )

        return features

    # Dataset fitur untuk K-Means
    X = eligible[FITUR_MODEL].astype(float)

    if not np.isfinite(X.to_numpy()).all():
        raise ValueError(
            "Fitur clustering mengandung nilai kosong/tidak valid."
        )

    # Memastikan variasi fitur mencukupi
    if X.drop_duplicates().shape[0] < n_clusters:

        features.loc[
            eligible_mask,
            "Status_Clustering"
        ] = (
            "tidak_diproses_fitur_unik_"
            "kurang_dari_jumlah_cluster"
        )

        return features

    # Standardisasi fitur
    scaler = StandardScaler()

    X_scaled = scaler.fit_transform(X)

    # K-Means tanpa label pelatihan dan ambang Fill manual
    model = KMeans(
        n_clusters=n_clusters,
        random_state=random_state,
        n_init=10
    )

    labels = model.fit_predict(X_scaled)

    eligible["_label"] = labels

    # Mengurutkan cluster berdasarkan centroid relatif
    ordered_labels = list(
        eligible.groupby("_label")[FITUR_MODEL[0]]
        .mean()
        .sort_values()
        .index
    )

    # Profil hanya sebagai interpretasi setelah clustering
    profile_names = [
        "Keterisian rendah",
        "Keterisian menengah",
        "Keterisian tinggi"
    ]

    # Menyusun hasil clustering setiap tong
    for idx, label in zip(eligible.index, labels):

        pos = ordered_labels.index(int(label))

        profile = (
            profile_names[pos]
            if n_clusters == 3
            else f"Kelompok {pos + 1}"
        )

        features.at[idx, "cluster_id"] = pos

        features.at[idx, "profil_cluster"] = profile

        features.at[idx, "interpretasi"] = (
            "Nama relatif berdasarkan urutan centroid "
            "rata-rata Fill pada hari analisis."
        )

        features.at[idx, "Status_Clustering"] = (
            "berhasil"
        )

    return features


if __name__ == "__main__":

    print(
        "Tanggal analisis otomatis:",
        tanggal_sebelumnya()
    )

    print(
        "Modul siap dipanggil oleh scheduler Backend."
    )
