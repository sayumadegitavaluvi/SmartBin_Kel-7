"""Isolated API tests for SmartBin notifications."""

from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase
from django.urls import resolve

from rest_framework.test import (
    APIRequestFactory,
    force_authenticate,
)

from . import notification_views as views

from .notification_service import (
    InvalidNotificationQuery,
    NotificationStorageError,
)

from .collection_service import (
    CollectionAccessDenied,
)


ACTOR = "00000000-0000-4000-8000-000000000001"

URL = "/api/notifications/collections/"


def notification_payload(
    role="petugas",
    read_at=None,
):

    return {
        "id_notifikasi":
            "collection-missed:2026-12-12:1",
        "jenis_notifikasi": "collection_missed",
        "id_tong": 1,
        "kode_tong": "TEST-F001",
        "tanggal_pengangkutan": "2026-12-12",
        "status_pemeriksaan": "missed",
        "waktu_notifikasi":
            "2026-12-13T00:05:00+07:00",
        "sudah_dibaca": (
            None
            if role == "admin"
            else read_at is not None
        ),
        "waktu_dibaca": (
            None
            if role == "admin"
            else read_at
        ),
        "judul": "Konfirmasi Pengangkutan Terlewat",
        "pesan": (
            "Belum terdapat konfirmasi pengangkutan "
            "untuk tong TEST-F001 pada tanggal "
            "12 Desember 2026."
        ),
    }


def response_payload(
    role="petugas",
    limit=50,
    offset=0,
    empty=False,
    read_at=None,
):

    results = [] if empty else [
        notification_payload(role, read_at)
    ]

    return {
        "role": role,
        "jumlah_notifikasi": len(results),
        "total_notifikasi": len(results),
        "jumlah_belum_dibaca": (
            None
            if role == "admin"
            else sum(
                item["sudah_dibaca"] is False
                for item in results
            )
        ),
        "limit": limit,
        "offset": offset,
        "has_more": False,
        "results": results,
    }


class NotificationEndpointTests(SimpleTestCase):

    def setUp(self):

        self.factory = APIRequestFactory()

        self.user = SimpleNamespace(
            id=ACTOR,
            is_authenticated=True,
        )

        role_patch = patch(
            "monitoring.permissions.get_internal_role"
        )

        service_patch = patch.object(
            views,
            "list_collection_notifications",
        )

        self.role_lookup = role_patch.start()

        self.mocked_service = service_patch.start()

        self.addCleanup(role_patch.stop)
        self.addCleanup(service_patch.stop)

        self.role_lookup.return_value = "petugas"

        self.mocked_service.return_value = (
            response_payload()
        )

    def request(
        self,
        query="",
        authenticated=True,
        method="get",
    ):

        request = getattr(
            self.factory,
            method,
        )(URL + query)

        if authenticated:

            force_authenticate(
                request,
                user=self.user,
            )

        return views.collection_notifications(
            request
        )

    def test_requires_authentication(self):

        response = self.request(
            authenticated=False
        )

        self.assertEqual(
            response.status_code, 401
        )

        self.mocked_service.assert_not_called()

    def test_non_internal_roles_denied(self):

        for role in (
            None,
            "masyarakat",
            "unknown",
        ):

            with self.subTest(role=role):

                self.role_lookup.return_value = role

                response = self.request()

                self.assertEqual(
                    response.status_code, 403
                )

                self.mocked_service.assert_not_called()

    def assert_internal_role(self, role):

        self.role_lookup.return_value = role

        self.mocked_service.return_value = (
            response_payload(role=role)
        )

        response = self.request()

        self.assertEqual(
            response.status_code, 200
        )

        self.assertEqual(
            response.data["role"], role
        )

        self.mocked_service.assert_called_once_with(
            user_id=ACTOR,
            limit=50,
            offset=0,
        )

    def test_admin_access(self):

        self.assert_internal_role("admin")

    def test_pengelola_access(self):

        self.assert_internal_role("pengelola")

    def test_petugas_access(self):

        self.assert_internal_role("petugas")

    def test_notification_response_contract(self):

        expected = response_payload()

        self.mocked_service.return_value = expected

        response = self.request()

        self.assertEqual(
            response.status_code, 200
        )

        self.assertEqual(
            response.data, expected
        )

        self.assertEqual(
            response.data["results"][0][
                "jenis_notifikasi"
            ],
            "collection_missed",
        )

    def test_empty_notification_response(self):

        self.mocked_service.return_value = (
            response_payload(empty=True)
        )

        response = self.request()

        self.assertEqual(
            response.status_code, 200
        )

        self.assertEqual(
            response.data["results"], []
        )

        self.assertEqual(
            response.data["total_notifikasi"], 0
        )

        self.assertFalse(
            response.data["has_more"]
        )

    def test_default_pagination(self):

        response = self.request()

        self.assertEqual(
            response.status_code, 200
        )

        self.mocked_service.assert_called_once_with(
            user_id=ACTOR,
            limit=50,
            offset=0,
        )

    def test_custom_pagination(self):

        self.mocked_service.return_value = (
            response_payload(
                limit=10,
                offset=20,
                empty=True,
            )
        )

        response = self.request(
            query="?limit=10&offset=20"
        )

        self.assertEqual(
            response.status_code, 200
        )

        self.mocked_service.assert_called_once_with(
            user_id=ACTOR,
            limit=10,
            offset=20,
        )

    def test_invalid_query_parameters(self):

        for query in (
            "?limit=0",
            "?limit=101",
            "?limit=abc",
            "?limit=1.5",
            "?offset=-1",
            "?offset=1000001",
            "?offset=abc",
            "?role=admin",
            "?id_petugas=invalid",
        ):

            with self.subTest(query=query):

                response = self.request(
                    query=query
                )

                self.assertEqual(
                    response.status_code, 400
                )

                self.mocked_service.assert_not_called()

    def test_repeated_query_parameters(self):

        for query in (
            "?limit=1&limit=2",
            "?offset=0&offset=1",
        ):

            with self.subTest(query=query):

                response = self.request(
                    query=query
                )

                self.assertEqual(
                    response.status_code, 400
                )

                self.mocked_service.assert_not_called()

    def test_service_pagination_error(self):

        self.mocked_service.side_effect = (
            InvalidNotificationQuery(
                "Pagination tidak valid."
            )
        )

        response = self.request()

        self.assertEqual(
            response.status_code, 400
        )

        self.assertEqual(
            response.data,
            {"detail": "Pagination tidak valid."},
        )

    def test_service_access_denied(self):

        self.mocked_service.side_effect = (
            CollectionAccessDenied(
                "Sensitive internal role detail"
            )
        )

        response = self.request()

        self.assertEqual(
            response.status_code, 403
        )

        self.assertNotIn(
            "Sensitive internal role detail",
            str(response.data),
        )

    def test_storage_error_sanitization(self):

        self.mocked_service.side_effect = (
            NotificationStorageError(
                "Sensitive internal database detail"
            )
        )

        response = self.request()

        self.assertEqual(
            response.status_code, 503
        )

        self.assertEqual(
            response.data,
            {
                "detail": (
                    "Notifikasi pengangkutan "
                    "sementara tidak tersedia."
                )
            },
        )

        self.assertNotIn(
            "Sensitive internal database detail",
            str(response.data),
        )

    def test_unsupported_methods(self):

        for method in (
            "post",
            "put",
            "patch",
            "delete",
        ):

            with self.subTest(method=method):

                response = self.request(
                    method=method
                )

                self.assertEqual(
                    response.status_code, 405
                )

                self.mocked_service.assert_not_called()

    def test_cache_protection(self):

        scenarios = (
            (None, 200),
            (
                InvalidNotificationQuery("invalid"),
                400,
            ),
            (
                CollectionAccessDenied("denied"),
                403,
            ),
            (
                NotificationStorageError("unavailable"),
                503,
            ),
        )

        for error, expected in scenarios:

            with self.subTest(status=expected):

                self.mocked_service.side_effect = error

                response = self.request()

                self.assertEqual(
                    response.status_code,
                    expected,
                )

                self.assertIn(
                    "no-store",
                    response["Cache-Control"],
                )

    def test_notification_url_resolution(self):

        resolved = resolve(URL)

        self.assertEqual(
            resolved.func,
            views.collection_notifications,
        )

        self.assertEqual(
            resolved.url_name,
            "collection-notifications",
        )

    def test_unread_response_contract(self):

        response = self.request()

        self.assertEqual(
            response.status_code, 200
        )

        self.assertEqual(
            response.data["jumlah_belum_dibaca"],
            1,
        )

        item = response.data["results"][0]

        self.assertIs(
            item["sudah_dibaca"], False
        )

        self.assertIsNone(
            item["waktu_dibaca"]
        )

        self.assertEqual(
            item["id_notifikasi"],
            "collection-missed:2026-12-12:1",
        )

    def test_read_response_preserves_history(self):

        read_at = "2026-12-13T08:30:00+07:00"

        self.mocked_service.return_value = (
            response_payload(
                read_at=read_at
            )
        )

        response = self.request()

        self.assertEqual(
            response.status_code, 200
        )

        self.assertEqual(
            response.data["total_notifikasi"], 1
        )

        self.assertEqual(
            response.data["jumlah_belum_dibaca"], 0
        )

        item = response.data["results"][0]

        self.assertIs(
            item["sudah_dibaca"], True
        )

        self.assertEqual(
            item["waktu_dibaca"],
            read_at,
        )

        self.assertEqual(
            item["status_pemeriksaan"],
            "missed",
        )

    def test_admin_audit_response_has_no_read_state(self):

        self.role_lookup.return_value = "admin"

        self.mocked_service.return_value = (
            response_payload(role="admin")
        )

        response = self.request()

        self.assertEqual(
            response.status_code, 200
        )

        self.assertIsNone(
            response.data["jumlah_belum_dibaca"]
        )

        self.assertEqual(
            response.data["total_notifikasi"],
            1,
        )

        item = response.data["results"][0]

        self.assertIsNone(
            item["sudah_dibaca"]
        )

        self.assertIsNone(
            item["waktu_dibaca"]
        )
