"""Isolated API tests for SmartBin collection endpoints."""

from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from rest_framework.test import APIRequestFactory, force_authenticate

from . import collection_service as service
from . import collection_views as views


ACTOR = "00000000-0000-4000-8000-000000000001"


class CollectionEndpointTests(SimpleTestCase):

    def setUp(self):

        self.factory = APIRequestFactory()

        self.user = SimpleNamespace(
            id=ACTOR,
            is_authenticated=True,
        )

        role_patch = patch(
            "monitoring.permissions.get_internal_role"
        )

        self.role_lookup = role_patch.start()

        self.role_lookup.return_value = "petugas"

        self.addCleanup(role_patch.stop)

    def confirm(
        self,
        payload=None,
        authenticated=True,
        query="",
    ):

        request = self.factory.post(
            "/api/collections/confirm/" + query,
            {"id_tong": 1}
            if payload is None else payload,
            format="json",
        )

        if authenticated:
            force_authenticate(
                request,
                user=self.user,
            )

        return views.collection_confirm(request)

    def history(
        self,
        query="",
        authenticated=True,
    ):

        request = self.factory.get(
            "/api/collections/history/" + query
        )

        if authenticated:
            force_authenticate(
                request,
                user=self.user,
            )

        return views.collection_history(request)

    def test_confirm_requires_authentication(self):

        with patch.object(
            views, "confirm_collection"
        ) as mocked:

            response = self.confirm(
                authenticated=False
            )

            self.assertEqual(
                response.status_code, 401
            )

            mocked.assert_not_called()

    def test_confirm_non_petugas_denied(self):

        for role in (
            "admin", "pengelola", None
        ):

            with self.subTest(role=role):

                self.role_lookup.return_value = role

                with patch.object(
                    views, "confirm_collection"
                ) as mocked:

                    response = self.confirm()

                    self.assertEqual(
                        response.status_code, 403
                    )

                    mocked.assert_not_called()

    def test_confirm_success(self):

        result = {
            "confirmation": {
                "id_konfirmasi": 10
            }
        }

        with patch.object(
            views,
            "confirm_collection",
            return_value=result,
        ) as mocked:

            response = self.confirm()

            self.assertEqual(
                response.status_code, 201
            )

            self.assertEqual(response.data, result)

            self.assertIn(
                "no-store",
                response["Cache-Control"],
            )

            mocked.assert_called_once_with(
                user_id=ACTOR,
                payload={"id_tong": 1},
            )

    def test_confirmation_error_mapping(self):

        scenarios = (
            (service.InvalidCollectionPayload, 400),
            (service.CollectionAccessDenied, 403),
            (service.CollectionBinNotFound, 404),
            (service.CollectionBinNotEligible, 409),
            (service.CollectionAlreadyConfirmed, 409),
            (service.CollectionDateChanged, 409),
            (service.CollectionStorageError, 503),
        )

        for error, expected in scenarios:

            with self.subTest(error=error):

                with patch.object(
                    views,
                    "confirm_collection",
                    side_effect=error("test"),
                ):

                    response = self.confirm()

                    self.assertEqual(
                        response.status_code,
                        expected,
                    )

                    self.assertIn(
                        "no-store",
                        response["Cache-Control"],
                    )

    def test_date_guard_conflict_response(self):

        message = (
            "Tanggal pengangkutan telah berubah. "
            "Silakan muat ulang halaman dan "
            "lakukan konfirmasi kembali."
        )

        with patch.object(
            views,
            "confirm_collection",
            side_effect=service.CollectionDateChanged(
                message
            ),
        ):

            response = self.confirm()

        self.assertEqual(
            response.status_code, 409
        )

        self.assertEqual(
            response.data,
            {
                "detail": message,
                "code": "collection_date_changed",
            },
        )

        self.assertIn(
            "no-store",
            response["Cache-Control"],
        )

    def test_confirmation_storage_error_is_sanitized(self):

        with patch.object(
            views,
            "confirm_collection",
            side_effect=service.CollectionStorageError(
                "Sensitive internal database detail"
            ),
        ):

            response = self.confirm()

        self.assertEqual(
            response.status_code, 503
        )

        self.assertNotIn(
            "Sensitive internal database detail",
            str(response.data),
        )

        self.assertNotIn(
            "collection_date_changed",
            str(response.data),
        )

        self.assertIn(
            "no-store",
            response["Cache-Control"],
        )


    def test_confirm_query_rejected(self):

        with patch.object(
            views, "confirm_collection"
        ) as mocked:

            response = self.confirm(
                query="?role=admin"
            )

            self.assertEqual(
                response.status_code, 400
            )

            mocked.assert_not_called()

    def test_history_requires_authentication(self):

        with patch.object(
            views, "list_collection_history"
        ) as mocked:

            response = self.history(
                authenticated=False
            )

            self.assertEqual(
                response.status_code, 401
            )

            mocked.assert_not_called()

    def test_history_internal_roles(self):

        for role in (
            "admin", "pengelola", "petugas"
        ):

            with self.subTest(role=role):

                self.role_lookup.return_value = role

                with patch.object(
                    views,
                    "list_collection_history",
                    return_value={
                        "role": role,
                        "results": [],
                    },
                ) as mocked:

                    response = self.history()

                    self.assertEqual(
                        response.status_code, 200
                    )

                    self.assertEqual(
                        response.data["role"],
                        role,
                    )

                    self.assertIn(
                        "no-store",
                        response["Cache-Control"],
                    )

                    mocked.assert_called_once_with(
                        user_id=ACTOR,
                        limit=50,
                        offset=0,
                    )

    def test_history_non_internal_denied(self):

        self.role_lookup.return_value = None

        with patch.object(
            views, "list_collection_history"
        ) as mocked:

            response = self.history()

            self.assertEqual(
                response.status_code, 403
            )

            mocked.assert_not_called()

    def test_history_invalid_query(self):

        for query in (
            "?limit=0",
            "?limit=101",
            "?offset=-1",
            "?offset=1000001",
            "?limit=abc",
            "?limit=1&limit=2",
            "?role=admin",
        ):

            with self.subTest(query=query):

                with patch.object(
                    views, "list_collection_history"
                ) as mocked:

                    response = self.history(query)

                    self.assertEqual(
                        response.status_code, 400
                    )

                    mocked.assert_not_called()

    def test_history_valid_pagination(self):

        with patch.object(
            views,
            "list_collection_history",
            return_value={"results": []},
        ) as mocked:

            response = self.history(
                "?limit=10&offset=20"
            )

            self.assertEqual(
                response.status_code, 200
            )

            mocked.assert_called_once_with(
                user_id=ACTOR,
                limit=10,
                offset=20,
            )

    def test_history_storage_error(self):

        with patch.object(
            views,
            "list_collection_history",
            side_effect=service.CollectionStorageError(
                "sensitive internal error"
            ),
        ):

            response = self.history()

            self.assertEqual(
                response.status_code, 503
            )

            self.assertNotIn(
                "sensitive internal error",
                str(response.data),
            )
