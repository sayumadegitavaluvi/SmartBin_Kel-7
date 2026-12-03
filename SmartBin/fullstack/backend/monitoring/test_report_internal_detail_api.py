"""Unit test API detail laporan internal SmartBin Sprint 7."""

from datetime import datetime, timezone
from uuid import uuid4
from unittest.mock import patch

from django.test import SimpleTestCase
from django.urls import reverse

from rest_framework.test import APIClient

from .supabase_jwt_auth import SupabasePrincipal
from .role_service import RoleLookupError
from .report_service import ReportStorageError

from .report_internal_service import (
    InternalReportNotFound,
    InternalReportAccessDenied,
    InvalidInternalReportQuery,
)


class InternalReportDetailAPITests(SimpleTestCase):

    def setUp(self):
        self.client = APIClient()
        self.user_id = str(uuid4())

        self.user = SupabasePrincipal(
            user_id=self.user_id
        )

        self.url = reverse(
            "report-internal-detail",
            kwargs={"report_id": 1},
        )

        role_patch = patch(
            "monitoring.permissions.get_internal_role"
        )

        service_patch = patch(
            "monitoring.report_internal_views."
            "get_internal_report_detail"
        )

        self.mock_role = role_patch.start()
        self.mock_service = service_patch.start()

        self.addCleanup(role_patch.stop)
        self.addCleanup(service_patch.stop)

        self.mock_role.return_value = "admin"

        self.mock_service.return_value = (
            self.report_result("admin")
        )

    def authenticate(self, role="admin"):
        self.client.force_authenticate(
            user=self.user
        )

        self.mock_role.return_value = role

    def report_result(self, role):
        now = datetime.now(
            timezone.utc
        ).isoformat()

        assigned_role = (
            "pengelola"
            if role == "pengelola"
            else "petugas"
        )

        kategori = (
            "sensor_rusak"
            if assigned_role == "pengelola"
            else "sampah_penuh"
        )

        return {
            "role": role,
            "report": {
                "id_laporan": 1,
                "id_tong": 1,
                "kategori": kategori,
                "kategori_penanganan": None,
                "deskripsi": (
                    "Pengujian detail API SMARTBIN."
                ),
                "assigned_role": assigned_role,
                "status": "menunggu",
                "ditangani_oleh": None,
                "catatan_penanganan": None,
                "created_at": now,
                "updated_at": now,
                "has_photo": False,
            },
        }

    def assert_role_access(self, role):
        self.authenticate(role)

        self.mock_service.return_value = (
            self.report_result(role)
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["role"], role)

        self.assertEqual(
            response.data["report"]["id_laporan"],
            1,
        )

        self.mock_role.assert_called_once_with(
            self.user_id
        )

        self.mock_service.assert_called_once_with(
            user_id=self.user_id,
            report_id=1,
        )

    def test_unauthenticated_rejected(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 401)

        self.mock_role.assert_not_called()
        self.mock_service.assert_not_called()

    def test_invalid_authorization(self):
        response = self.client.get(
            self.url,
            HTTP_AUTHORIZATION="Invalid token",
        )

        self.assertEqual(response.status_code, 401)

        self.mock_role.assert_not_called()
        self.mock_service.assert_not_called()

    def test_admin_access(self):
        self.assert_role_access("admin")

    def test_petugas_access(self):
        self.assert_role_access("petugas")

    def test_pengelola_access(self):
        self.assert_role_access("pengelola")

    def test_user_without_role(self):
        self.authenticate()

        self.mock_role.return_value = None

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

        self.mock_service.assert_not_called()

    def test_role_lookup_failure(self):
        self.authenticate()

        self.mock_role.side_effect = RoleLookupError(
            "Simulasi gangguan verifikasi role."
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

        self.mock_service.assert_not_called()

    def assert_cross_role_rejection(self, role, report_ids):
        self.authenticate(role)

        self.mock_service.side_effect = (
            InternalReportNotFound(
                "Laporan tidak ditemukan."
            )
        )

        for report_id in report_ids:

            with self.subTest(report_id=report_id):

                url = reverse(
                    "report-internal-detail",
                    kwargs={"report_id": report_id},
                )

                response = self.client.get(url)

                self.assertEqual(
                    response.status_code,
                    404,
                )

                self.assertEqual(
                    response.data,
                    {
                        "detail": (
                            "Laporan tidak ditemukan."
                        )
                    },
                )

                self.mock_service.assert_called_with(
                    user_id=self.user_id,
                    report_id=report_id,
                )

    def test_petugas_cross_role_rejected(self):
        self.assert_cross_role_rejection(
            "petugas",
            (2, 3),
        )

    def test_pengelola_cross_role_rejected(self):
        self.assert_cross_role_rejection(
            "pengelola",
            (1, 3),
        )

    def test_report_not_found(self):
        self.authenticate()

        self.mock_service.side_effect = (
            InternalReportNotFound(
                "Laporan tidak ditemukan."
            )
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 404)

        self.assertEqual(
            response.data,
            {"detail": "Laporan tidak ditemukan."},
        )

    def test_invalid_id_format(self):
        self.authenticate()

        for report_id in ("abc", "-1", "1.5"):

            with self.subTest(report_id=report_id):

                response = self.client.get(
                    f"/api/reports/internal/{report_id}/"
                )

                self.assertEqual(
                    response.status_code,
                    404,
                )

        self.mock_service.assert_not_called()

    def test_invalid_id_boundary(self):
        self.authenticate()

        self.mock_service.side_effect = (
            InvalidInternalReportQuery(
                "ID laporan tidak valid."
            )
        )

        for report_id in (
            0,
            9223372036854775808,
        ):

            with self.subTest(report_id=report_id):

                url = reverse(
                    "report-internal-detail",
                    kwargs={"report_id": report_id},
                )

                response = self.client.get(url)

                self.assertEqual(
                    response.status_code,
                    400,
                )

                self.mock_service.assert_called_with(
                    user_id=self.user_id,
                    report_id=report_id,
                )

    def test_identity_manipulation(self):
        self.authenticate("petugas")

        scenarios = (
            {"role": "admin"},
            {"assigned_role": "pengelola"},
            {"user_id": str(uuid4())},
            {"id_laporan": 2},
            {"status": "selesai"},
            {"limit": 10},
        )

        for params in scenarios:

            with self.subTest(params=params):

                response = self.client.get(
                    self.url,
                    params,
                )

                self.assertEqual(
                    response.status_code,
                    400,
                )

        self.mock_service.assert_not_called()

    def test_service_access_denied(self):
        self.authenticate()

        self.mock_service.side_effect = (
            InternalReportAccessDenied(
                "Simulasi penolakan akses service."
            )
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

        self.assertEqual(
            response.data["detail"],
            "Anda tidak memiliki akses laporan internal.",
        )

    def test_database_unavailable(self):
        self.authenticate()

        self.mock_service.side_effect = (
            ReportStorageError(
                "Simulasi detail internal database."
            )
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 503)

        self.assertEqual(
            response.data["detail"],
            "Detail laporan sementara tidak tersedia.",
        )

        self.assertNotIn(
            "Simulasi detail internal database",
            str(response.data),
        )

    def test_http_method_not_allowed(self):
        self.authenticate()

        for method in (
            "post",
            "put",
            "patch",
            "delete",
        ):

            with self.subTest(method=method):

                response = getattr(
                    self.client,
                    method,
                )(self.url)

                self.assertEqual(
                    response.status_code,
                    405,
                )

        self.mock_service.assert_not_called()

    def test_response_security(self):
        self.authenticate()

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            set(response.data),
            {"role", "report"},
        )

        allowed_fields = {
            "id_laporan",
            "id_tong",
            "kategori",
            "kategori_penanganan",
            "deskripsi",
            "assigned_role",
            "status",
            "ditangani_oleh",
            "catatan_penanganan",
            "created_at",
            "updated_at",
            "has_photo",
        }

        self.assertEqual(
            set(response.data["report"]),
            allowed_fields,
        )

        self.assertIn(
            "no-store",
            response["Cache-Control"],
        )

        scenarios = (
            (
                400,
                InvalidInternalReportQuery(
                    "ID laporan tidak valid."
                ),
            ),
            (
                403,
                InternalReportAccessDenied(
                    "Akses ditolak."
                ),
            ),
            (
                404,
                InternalReportNotFound(
                    "Laporan tidak ditemukan."
                ),
            ),
            (
                503,
                ReportStorageError(
                    "Database error."
                ),
            ),
        )

        for expected_status, error in scenarios:

            with self.subTest(status=expected_status):

                self.mock_service.side_effect = error

                response = self.client.get(self.url)

                self.assertEqual(
                    response.status_code,
                    expected_status,
                )

                self.assertIn(
                    "no-store",
                    response["Cache-Control"],
                )


    def test_photo_availability_response(self):
        self.authenticate()

        for has_photo in (True, False):
            with self.subTest(has_photo=has_photo):
                result = self.report_result("admin")

                result["report"]["has_photo"] = has_photo

                self.mock_service.return_value = result

                response = self.client.get(self.url)

                self.assertEqual(response.status_code, 200)

                report = response.data["report"]

                self.assertIs(
                    report["has_photo"],
                    has_photo,
                )

                self.assertNotIn("foto_path", report)
                self.assertNotIn("kode_pelacakan", report)
