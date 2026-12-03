import unittest
import pandas as pd
from ai_clustering.smartbin_clustering_harian import hitung_fitur_harian, clustering_harian, tanggal_sebelumnya

class TestSmartBinKMeansHarian(unittest.TestCase):
    def data(self):
        rows=[]
        for bid, fill in {"SB-A":10, "SB-B":50, "SB-C":90}.items():
            for ts in pd.date_range("2026-11-29", "2026-11-30", freq="5min"):
                rows.append({"Container_ID":bid,"Date":ts,"Fill":fill})
        return pd.DataFrame(rows)
    def test_fitur_tanpa_batas_ge80_le20(self):
        out=hitung_fitur_harian(self.data(),"2026-11-29")
        self.assertIn("Rata_rata_Fill_Waktu",out.columns)
        self.assertNotIn("Persen_Waktu_GE80",out.columns)
        self.assertNotIn("Persen_Waktu_LE20",out.columns)
        self.assertAlmostEqual(out.loc[out.Container_ID=="SB-A","Rata_rata_Fill_Waktu"].iloc[0],10,places=4)
    def test_kmeans_tiga_kelompok(self):
        out=clustering_harian(self.data(),"2026-11-29")
        self.assertEqual(out.Status_Clustering.eq("berhasil").sum(),3)
        prof=dict(zip(out.Container_ID,out.profil_cluster))
        self.assertEqual(prof["SB-A"],"Keterisian rendah")
        self.assertEqual(prof["SB-C"],"Keterisian tinggi")
    def test_kurang_tong_tidak_dipaksa(self):
        df=self.data().query("Container_ID == 'SB-A'")
        out=clustering_harian(df,"2026-11-29")
        self.assertFalse(out.Status_Clustering.eq("berhasil").any())
    def test_tanggal_otomatis(self):
        self.assertRegex(tanggal_sebelumnya(),r"^\d{4}-\d{2}-\d{2}$")

if __name__=="__main__":
    unittest.main()
