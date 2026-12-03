"""Pengujian routing laporan warga SmartBin Sprint 7."""

import unittest

from monitoring.report_routing import (
    InvalidReportCategory,
    determine_report_assignment,
)


class ReportRoutingTests(unittest.TestCase):

    def test_kategori_petugas(self):
        for kategori in (
            "sampah_penuh",
            "belum_diangkut",
            "berserakan",
        ):
            with self.subTest(kategori=kategori):
                result = determine_report_assignment(kategori)
                self.assertEqual(result["assigned_role"], "petugas")
                self.assertEqual(result["status"], "menunggu")

    def test_kategori_pengelola(self):
        for kategori in ("sensor_rusak", "tong_rusak"):
            with self.subTest(kategori=kategori):
                result = determine_report_assignment(kategori)
                self.assertEqual(result["assigned_role"], "pengelola")
                self.assertEqual(result["status"], "menunggu")

    def test_kategori_perlu_tinjauan(self):
        for kategori in ("masalah_aplikasi", "lainnya"):
            with self.subTest(kategori=kategori):
                result = determine_report_assignment(kategori)
                self.assertIsNone(result["assigned_role"])
                self.assertEqual(result["status"], "perlu_tinjauan")

    def test_kategori_tidak_dikenal_ditolak(self):
        for kategori in ("", "admin", "kategori_palsu", None):
            with self.subTest(kategori=kategori):
                with self.assertRaises(InvalidReportCategory):
                    determine_report_assignment(kategori)


if __name__ == "__main__":
    unittest.main()
