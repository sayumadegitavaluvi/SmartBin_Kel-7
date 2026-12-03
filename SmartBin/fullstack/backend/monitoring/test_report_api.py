"""Unit test REST API laporan warga SmartBin Sprint 7."""

from unittest.mock import patch

from django.test import SimpleTestCase
from django.urls import reverse

from rest_framework.test import APIClient

from .report_service import (
    ReportBinNotFound,
    ReportStorageError,
)

from .report_validation import (
    validate_report_payload,
)


class ReportAPITests(SimpleTestCase):

    def setUp(self):
        # Isolate PostgreSQL rate counters during API unit tests.
        self.mock_rate_limit = self.enterContext(
            patch(
                "monitoring.report_throttles.consume_rate_limit",
                return_value=(True, None),
            )
        )

        self.client = APIClient()
        self.url = reverse("report-create")

        self.payload = {
            "id_tong": 1,
            "kategori": "sampah_penuh",
            "deskripsi": (
                "Sampah menumpuk dan perlu ditangani."
            ),
        }

        self.report_result = {
            "kode_pelacakan": (
                "550e8400-e29b-41d4-a716-446655440000"
            ),
            "id_tong": 1,
            "kategori": "sampah_penuh",
            "status": "menunggu",
            "created_at": "2026-11-30T11:00:00+00:00",
        }

    @patch("monitoring.report_views.create_report")
    def test_submit_report_without_login(self, mock_create):
        mock_create.return_value = self.report_result

        response = self.client.post(
            self.url,
            self.payload,
            format="json",
        )

        self.assertEqual(response.status_code, 201)

        self.assertEqual(
            response.data["message"],
            "Laporan berhasil dikirim.",
        )

        self.assertEqual(
            response.data["report"],
            self.report_result,
        )

        mock_create.assert_called_once_with(self.payload)

    @patch("monitoring.report_views.create_report")
    def test_invalid_payload(self, mock_create):
        mock_create.side_effect = validate_report_payload

        payload = {
            **self.payload,
            "deskripsi": "Pendek",
        }

        response = self.client.post(
            self.url,
            payload,
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("detail", response.data)

    @patch("monitoring.report_views.create_report")
    def test_internal_field_manipulation(self, mock_create):
        mock_create.side_effect = validate_report_payload

        payload = {
            **self.payload,
            "assigned_role": "admin",
            "status": "selesai",
        }

        response = self.client.post(
            self.url,
            payload,
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    @patch("monitoring.report_views.create_report")
    def test_bin_not_found(self, mock_create):
        mock_create.side_effect = ReportBinNotFound(
            "Tempat sampah tidak ditemukan."
        )

        response = self.client.post(
            self.url,
            self.payload,
            format="json",
        )

        self.assertEqual(response.status_code, 404)

    @patch("monitoring.report_views.create_report")
    def test_get_not_allowed(self, mock_create):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 405)
        mock_create.assert_not_called()

    @patch("monitoring.report_views.create_report")
    def test_unsupported_media_type(self, mock_create):
        response = self.client.post(
            self.url,
            "data laporan",
            content_type="text/plain",
        )

        self.assertEqual(response.status_code, 415)
        mock_create.assert_not_called()

    @patch("monitoring.report_views.create_report")
    def test_database_unavailable(self, mock_create):
        mock_create.side_effect = ReportStorageError(
            "Simulasi detail internal database"
        )

        response = self.client.post(
            self.url,
            self.payload,
            format="json",
        )

        self.assertEqual(response.status_code, 503)

        self.assertEqual(
            response.data["detail"],
            "Penyimpanan laporan sementara tidak tersedia.",
        )

        self.assertNotIn(
            "Simulasi detail internal database",
            str(response.data),
        )

    @patch("monitoring.report_views.create_report")
    def test_malformed_json(self, mock_create):
        response = self.client.post(
            self.url,
            '{"id_tong":',
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        mock_create.assert_not_called()

    @patch("monitoring.report_views.create_report")
    def test_response_security(self, mock_create):
        mock_create.return_value = self.report_result

        response = self.client.post(
            self.url,
            self.payload,
            format="json",
        )

        self.assertEqual(response.status_code, 201)

        self.assertIn(
            "no-store",
            response["Cache-Control"],
        )

        report = response.data["report"]

        for field in (
            "assigned_role",
            "ditangani_oleh",
            "catatan_penanganan",
            "nama_pelapor",
            "id_laporan",
        ):
            with self.subTest(field=field):
                self.assertNotIn(field, report)
