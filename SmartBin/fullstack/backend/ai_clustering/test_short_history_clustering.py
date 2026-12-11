
"""Regression test untuk clustering tanpa minimum histori 12 jam."""

import unittest

import numpy as np
import pandas as pd

from ai_clustering.smartbin_clustering_harian import (
    hitung_fitur_harian,
    clustering_harian,
)


class TestShortHistoryClustering(unittest.TestCase):

    TANGGAL = "2026-12-10"

    def make_data(self, bin_id, fill, minutes):
        timestamps = pd.date_range(
            start=f"{self.TANGGAL} 08:00:00",
            periods=(minutes // 5) + 1,
            freq="5min"
        )

        return pd.DataFrame({
            "Container_ID": bin_id,
            "Date": timestamps,
            "Fill": fill
        })

    # Histori pendek tetap menghasilkan fitur valid
    def test_short_history_eligibility(self):

        for minutes in [5, 15, 30, 60, 120, 360, 720]:

            with self.subTest(minutes=minutes):

                result = hitung_fitur_harian(
                    self.make_data("TEST-F001", 35, minutes),
                    tanggal=self.TANGGAL
                ).iloc[0]

                self.assertEqual(
                    result["Status_Fitur"],
                    "siap_clustering"
                )

                self.assertTrue(
                    np.isfinite(
                        result["Rata_rata_Fill_Waktu"]
                    )
                )

                self.assertAlmostEqual(
                    result["Total_Durasi_Valid_Jam"],
                    minutes / 60,
                    places=6
                )

    # Clustering gabungan fisik dan virtual
    def test_mixed_physical_virtual_clustering(self):

        data = pd.concat([
            self.make_data("TEST-F001", 35, 30),
            self.make_data("TEST-V001", 10, 60),
            self.make_data("TEST-V002", 50, 120),
            self.make_data("TEST-V003", 90, 720),
        ], ignore_index=True)

        result = clustering_harian(
            data,
            tanggal=self.TANGGAL,
            n_clusters=3
        )

        physical = result.loc[
            result["Container_ID"] == "TEST-F001"
        ].iloc[0]

        self.assertEqual(
            physical["Status_Clustering"],
            "berhasil"
        )

        self.assertTrue(
            result["Status_Clustering"]
            .eq("berhasil").all()
        )

        self.assertEqual(
            result["cluster_id"].nunique(),
            3
        )

    # Satu pembacaan tanpa interval tidak valid
    def test_single_reading_rejected(self):

        result = hitung_fitur_harian(
            self.make_data("TEST-F001", 35, 0),
            tanggal=self.TANGGAL
        ).iloc[0]

        self.assertEqual(
            result["Status_Fitur"],
            "data_tidak_mencukupi"
        )

    # Interval melebihi toleransi tetap ditolak
    def test_invalid_interval_rejected(self):

        data = pd.DataFrame({
            "Container_ID": ["TEST-F001", "TEST-F001"],
            "Date": [
                f"{self.TANGGAL} 08:00:00",
                f"{self.TANGGAL} 09:00:00"
            ],
            "Fill": [35, 40]
        })

        result = hitung_fitur_harian(
            data,
            tanggal=self.TANGGAL
        ).iloc[0]

        self.assertEqual(
            result["Status_Fitur"],
            "data_tidak_mencukupi"
        )

    # Nilai keterisian di luar rentang ditolak
    def test_invalid_fill_rejected(self):

        result = hitung_fitur_harian(
            self.make_data("TEST-F001", 150, 30),
            tanggal=self.TANGGAL
        )

        self.assertTrue(result.empty)

    # Satu tong tidak dipaksa membentuk tiga cluster
    def test_insufficient_samples(self):

        result = clustering_harian(
            self.make_data("TEST-F001", 35, 30),
            tanggal=self.TANGGAL,
            n_clusters=3
        )

        self.assertFalse(
            result["Status_Clustering"]
            .eq("berhasil").any()
        )

    # Fitur identik tidak dipaksa menjadi tiga cluster
    def test_identical_features(self):

        data = pd.concat([
            self.make_data("TEST-A", 35, 30),
            self.make_data("TEST-B", 35, 30),
            self.make_data("TEST-C", 35, 30),
        ], ignore_index=True)

        result = clustering_harian(
            data,
            tanggal=self.TANGGAL,
            n_clusters=3
        )

        self.assertFalse(
            result["Status_Clustering"]
            .eq("berhasil").any()
        )


if __name__ == "__main__":
    unittest.main()
