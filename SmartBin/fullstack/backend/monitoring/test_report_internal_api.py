"""Unit test API laporan internal SmartBin Sprint 7."""

from uuid import uuid4
from unittest.mock import patch

from django.test import SimpleTestCase
from django.urls import reverse

from rest_framework.test import APIClient

from .supabase_jwt_auth import SupabasePrincipal
from .role_service import RoleLookupError
from .report_service import ReportStorageError

from .report_internal_service import (
    InternalReportAccessDenied,
)


class InternalReportAPITests(SimpleTestCase):

    def setUp(self):
        self.client = APIClient()
        self.url = reverse("report-internal-list")

        self.user_id = str(uuid4())

        self.user = SupabasePrincipal(
            user_id=self.user_id
        )

        role_patch = patch(
            "monitoring.permissions.get_internal_role"
        )

        service_patch = patch(
            "monitoring.report_internal_views.list_internal_reports"
        )

        self.mock_role = role_patch.start()
        self.mock_service = service_patch.start()

        self.addCleanup(role_patch.stop)
        self.addCleanup(service_patch.stop)

        self.mock_role.return_value = "admin"

        self.mock_service.return_value = (
            self.report_result("admin")
        )

    def authenticate(self):
        self.client.force_authenticate(
            user=self.user
        )

    def report_result(
        self,
        role,
        limit=50,
        offset=0,
    ):
        return {
            "role": role,
            "jumlah_laporan": 0,
            "limit": limit,
            "offset": offset,
            "has_more": False,
            "results": [],
        }

    def assert_role_access(self, role):
        self.authenticate()

        self.mock_role.return_value = role

        self.mock_service.return_value = (
            self.report_result(role)
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        self.assertEqual(response.data["role"], role)

        self.mock_role.assert_called_once_with(
            self.user_id
        )

        self.mock_service.assert_called_once_with(
            user_id=self.user_id,
            limit=50,
            offset=0,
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
            "Simulasi gangguan role database."
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

        self.mock_service.assert_not_called()

    def test_valid_pagination(self):
        self.authenticate()

        self.mock_service.return_value = (
            self.report_result(
                "admin",
                limit=10,
                offset=20,
            )
        )

        response = self.client.get(
            self.url,
            {"limit": 10, "offset": 20},
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(response.data["limit"], 10)
        self.assertEqual(response.data["offset"], 20)

        self.mock_service.assert_called_once_with(
            user_id=self.user_id,
            limit=10,
            offset=20,
        )

    def test_invalid_pagination(self):
        self.authenticate()

        scenarios = (
            {"limit": 0},
            {"limit": -1},
            {"limit": 101},
            {"limit": "abc"},
            {"limit": "2.5"},
            {"offset": -1},
            {"offset": 1000001},
            {"offset": "abc"},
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

    def test_duplicate_query_parameters(self):
        self.authenticate()

        for query in (
            "?limit=10&limit=20",
            "?offset=0&offset=10",
        ):

            with self.subTest(query=query):

                response = self.client.get(
                    self.url + query
                )

                self.assertEqual(
                    response.status_code,
                    400,
                )

        self.mock_service.assert_not_called()

    def test_identity_manipulation(self):
        self.authenticate()

        scenarios = (
            {"role": "admin"},
            {"assigned_role": "pengelola"},
            {"user_id": str(uuid4())},
            {"status": "selesai"},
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
            "Daftar laporan sementara tidak tersedia.",
        )

        self.assertNotIn(
            "Simulasi detail internal database",
            str(response.data),
        )

    def test_post_not_allowed(self):
        self.authenticate()

        response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 405)

        self.mock_service.assert_not_called()

    def test_cache_control_security(self):
        self.authenticate()

        scenarios = (
            (200, None),
            (
                403,
                InternalReportAccessDenied(
                    "Akses ditolak."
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

        self.mock_service.side_effect = None

        response = self.client.get(
            self.url,
            {"limit": 101},
        )

        self.assertEqual(response.status_code, 400)

        self.assertIn(
            "no-store",
            response["Cache-Control"],
        )
