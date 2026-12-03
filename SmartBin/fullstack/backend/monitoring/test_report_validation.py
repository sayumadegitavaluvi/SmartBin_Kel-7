"""Unit test validasi laporan warga SmartBin."""

from django.test import SimpleTestCase

from .report_validation import (
    InvalidReportPayload,
    validate_report_payload,
)


class ReportValidationTests(SimpleTestCase):

    def setUp(self):
        self.payload = {
            "id_tong": 1,
            "kategori": "sampah_penuh",
            "deskripsi": "Sampah menumpuk dan perlu ditangani.",
        }

    def test_laporan_valid(self):
        result = validate_report_payload(self.payload)

        self.assertEqual(result["assigned_role"], "petugas")
        self.assertEqual(result["status"], "menunggu")
        self.assertEqual(result["id_tong"], 1)

    def test_role_tidak_boleh_ditentukan_warga(self):
        data = {**self.payload, "assigned_role": "admin"}

        with self.assertRaises(InvalidReportPayload):
            validate_report_payload(data)

    def test_status_tidak_boleh_ditentukan_warga(self):
        data = {**self.payload, "status": "selesai"}

        with self.assertRaises(InvalidReportPayload):
            validate_report_payload(data)

    def test_penangan_tidak_boleh_ditentukan_warga(self):
        data = {**self.payload, "ditangani_oleh": "admin"}

        with self.assertRaises(InvalidReportPayload):
            validate_report_payload(data)

    def test_id_tong_tidak_valid(self):
        for value in (-1, 0, True, "1", None):
            with self.subTest(value=value):
                data = {**self.payload, "id_tong": value}

                with self.assertRaises(InvalidReportPayload):
                    validate_report_payload(data)

    def test_kategori_tidak_valid(self):
        data = {**self.payload, "kategori": "kategori_palsu"}

        with self.assertRaises(InvalidReportPayload):
            validate_report_payload(data)

    def test_deskripsi_terlalu_pendek(self):
        data = {**self.payload, "deskripsi": "Pendek"}

        with self.assertRaises(InvalidReportPayload):
            validate_report_payload(data)

    def test_deskripsi_terlalu_panjang(self):
        data = {**self.payload, "deskripsi": "A" * 1001}

        with self.assertRaises(InvalidReportPayload):
            validate_report_payload(data)

    def test_nama_opsional(self):
        result = validate_report_payload(self.payload)
        self.assertIsNone(result["nama_pelapor"])

    def test_kategori_pengelola(self):
        data = {**self.payload, "kategori": "sensor_rusak"}
        result = validate_report_payload(data)

        self.assertEqual(result["assigned_role"], "pengelola")

    def test_laporan_perlu_tinjauan(self):
        data = {**self.payload, "kategori": "lainnya"}
        result = validate_report_payload(data)

        self.assertIsNone(result["assigned_role"])
        self.assertEqual(result["status"], "perlu_tinjauan")



    def test_field_internal_ditolak(self):
        forbidden_fields = (
            "id_laporan",
            "kode_pelacakan",
            "kategori_penanganan",
            "assigned_role",
            "status",
            "ditangani_oleh",
            "catatan_penanganan",
            "foto_path",
            "created_at",
            "updated_at",
            "field_palsu",
        )

        for field in forbidden_fields:
            with self.subTest(field=field):
                data = {
                    **self.payload,
                    field: "test",
                }

                with self.assertRaises(InvalidReportPayload):
                    validate_report_payload(data)
