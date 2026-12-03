"""
Contoh menjalankan clustering harian SmartBin dari CSV hasil ekspor Backend.

Sesuaikan NAMA_FILE dan TANGGAL_ANALISIS sebelum menjalankan.
Kolom CSV mengikuti struktur data sensor Backend:
kode_tong, waktu_pembacaan, tingkat_kepenuhan.
"""

import pandas as pd
from smartbin_clustering_harian import clustering_harian

NAMA_FILE = "sensor_harian.csv"
TANGGAL_ANALISIS = "2026-11-29"

data = pd.read_csv(NAMA_FILE)

hasil = clustering_harian(
    data=data,
    tanggal=TANGGAL_ANALISIS,
    id_col="kode_tong",
    waktu_col="waktu_pembacaan",
    fill_col="tingkat_kepenuhan",
    timezone="Asia/Jakarta",
    n_clusters=3,
    interval_sensor_menit=5,
    toleransi_interval_menit=15,
    minimal_durasi_valid_jam=12,
)

nama_output = f"hasil_clustering_{TANGGAL_ANALISIS}.csv"
hasil.to_csv(nama_output, index=False)

print(hasil.to_string(index=False))
print(f"\\nHasil disimpan ke: {nama_output}")
