"""Unit test API pelacakan laporan SmartBin Sprint 7."""

from uuid import uuid4
from unittest.mock import patch

from django.test import SimpleTestCase
from django.urls import reverse

from rest_framework.test import APIClient

from .report_service import (
    ReportNotFound,
    InvalidTrackingCode,
    ReportStorageError,
)


class ReportTrackingAPITests(SimpleTestCase):

    def setUp(self):
        # Isolate PostgreSQL rate counters during API unit tests.
        self.mock_rate_limit = self.enterContext(
            patch(
                "monitoring.report_throttles.consume_rate_limit",
                return_value=(True, None),
            )
        )

        self.client = APIClient()
        self.kode = uuid4()

        self.url = reverse(
            "report-track",
            kwargs={"tracking_code": self.kode},
        )

        self.report_result = {
            "kode_pelacakan": str(self.kode),
            "id_tong": 1,
            "kategori": "sampah_penuh",
            "status": "menunggu",
            "created_at": "2026-11-30T11:00:00+00:00",
            "updated_at": "2026-11-30T11:00:00+00:00",
        }

    @patch("monitoring.report_views.get_report_tracking")
    def test_tracking_without_login(self, mock_tracking):
        mock_tracking.return_value = self.report_result

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.data["report"],
            self.report_result,
        )

        mock_tracking.assert_called_once_with(self.kode)

    @patch("monitoring.report_views.get_report_tracking")
    def test_report_not_found(self, mock_tracking):
        mock_tracking.side_effect = ReportNotFound(
            "Laporan tidak ditemukan."
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 404)

        self.assertEqual(
            response.data["detail"],
            "Laporan tidak ditemukan.",
        )

    @patch("monitoring.report_views.get_report_tracking")
    def test_invalid_uuid_format(self, mock_tracking):
        response = self.client.get(
            "/api/reports/track/kode-palsu/"
        )

        self.assertEqual(response.status_code, 404)
        mock_tracking.assert_not_called()

    @patch("monitoring.report_views.get_report_tracking")
    def test_invalid_tracking_code(self, mock_tracking):
        mock_tracking.side_effect = InvalidTrackingCode(
            "Kode pelacakan tidak valid."
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 404)

        self.assertEqual(
            response.data["detail"],
            "Laporan tidak ditemukan.",
        )

    @patch("monitoring.report_views.get_report_tracking")
    def test_database_unavailable(self, mock_tracking):
        mock_tracking.side_effect = ReportStorageError(
            "Simulasi detail internal database"
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 503)

        self.assertEqual(
            response.data["detail"],
            "Pelacakan laporan sementara tidak tersedia.",
        )

        self.assertNotIn(
            "Simulasi detail internal database",
            str(response.data),
        )

    @patch("monitoring.report_views.get_report_tracking")
    def test_post_not_allowed(self, mock_tracking):
        response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 405)
        mock_tracking.assert_not_called()

    @patch("monitoring.report_views.get_report_tracking")
    def test_public_response_fields(self, mock_tracking):
        mock_tracking.return_value = self.report_result

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        allowed_fields = {
            "kode_pelacakan",
            "id_tong",
            "kategori",
            "status",
            "created_at",
            "updated_at",
        }

        self.assertEqual(
            set(response.data["report"]),
            allowed_fields,
        )

    @patch("monitoring.report_views.get_report_tracking")
    def test_cache_control_security(self, mock_tracking):

        scenarios = (
            (200, None),
            (404, ReportNotFound("Tidak ditemukan")),
            (503, ReportStorageError("Database error")),
        )

        for expected_status, error in scenarios:
            with self.subTest(status=expected_status):

                mock_tracking.side_effect = error
                mock_tracking.return_value = self.report_result

                response = self.client.get(self.url)

                self.assertEqual(
                    response.status_code,
                    expected_status,
                )

                self.assertIn(
                    "no-store",
                    response["Cache-Control"],
                )
