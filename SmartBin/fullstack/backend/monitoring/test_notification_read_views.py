"""Isolated REST API tests for collection read receipts."""

from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase
from django.urls import resolve

from rest_framework.test import (
    APIRequestFactory,
    force_authenticate,
)

from . import notification_views as views

from .notification_read_service import (
    validate_notification_read_payload,
    validate_notification_read_all_payload,
    InvalidNotificationReadPayload,
    NotificationNotFound,
)

from .notification_service import (
    NotificationStorageError,
)

from .collection_service import (
    CollectionAccessDenied,
)

from .role_service import RoleLookupError


ACTOR = "00000000-0000-4000-8000-000000000001"

OTHER_ACTOR = "00000000-0000-4000-8000-000000000002"

NOTIFICATION_ID = "collection-missed:2026-12-10:1"

READ_AT = "2026-12-11T08:30:00+07:00"

READ_URL = "/api/notifications/collections/read/"

READ_ALL_URL = "/api/notifications/collections/read-all/"


def read_payload():
    return {
        "id_notifikasi": NOTIFICATION_ID,
    }


def individual_response(
    role="petugas",
    newly_read=True,
):
    return {
        "role": role,
        "id_notifikasi": NOTIFICATION_ID,
        "sudah_dibaca": True,
        "waktu_dibaca": READ_AT,
        "baru_dibaca": newly_read,
    }


def read_all_response(
    role="petugas",
    count=3,
):
    return {
        "role": role,
        "jumlah_baru_dibaca": count,
    }


class NotificationReadEndpointTests(SimpleTestCase):

    def setUp(self):

        self.factory = APIRequestFactory()

        self.user = SimpleNamespace(
            id=ACTOR,
            is_authenticated=True,
        )

        role_patch = patch(
            "monitoring.permissions.get_internal_role"
        )

        read_patch = patch.object(
            views,
            "mark_collection_notification_read",
        )

        read_all_patch = patch.object(
            views,
            "mark_all_collection_notifications_read",
        )

        self.role_lookup = role_patch.start()
        self.read_service = read_patch.start()
        self.read_all_service = read_all_patch.start()

        self.addCleanup(role_patch.stop)
        self.addCleanup(read_patch.stop)
        self.addCleanup(read_all_patch.stop)

        self.role_lookup.return_value = "petugas"

        self.read_service.return_value = (
            individual_response()
        )

        self.read_all_service.return_value = (
            read_all_response()
        )

    def request(
        self,
        endpoint="read",
        payload=None,
        authenticated=True,
        method="post",
        query="",
        actor=ACTOR,
        raw=False,
        content_type="application/json",
    ):

        if endpoint == "read":

            url = READ_URL

            handler = views.collection_notification_read

            if payload is None and not raw:
                payload = read_payload()

        elif endpoint == "read-all":

            url = READ_ALL_URL

            handler = (
                views.collection_notifications_read_all
            )

            if payload is None and not raw:
                payload = {}

        else:

            raise ValueError(
                "Unknown test endpoint."
            )

        if method == "post":

            if raw:

                request = self.factory.post(
                    url + query,
                    data=payload,
                    content_type=content_type,
                )

            else:

                request = self.factory.post(
                    url + query,
                    data=payload,
                    format="json",
                )

        else:

            request = getattr(
                self.factory,
                method,
            )(url + query)

        if authenticated:

            user = SimpleNamespace(
                id=actor,
                is_authenticated=True,
            )

            force_authenticate(
                request,
                user=user,
            )

        return handler(request)

    def assert_no_operations(self):

        self.read_service.assert_not_called()
        self.read_all_service.assert_not_called()

    def assert_individual_success(self, role):

        self.role_lookup.return_value = role

        expected = individual_response(
            role=role,
        )

        self.read_service.return_value = expected

        response = self.request()

        self.assertEqual(
            response.status_code, 200
        )

        self.assertEqual(
            response.data, expected
        )

        self.read_service.assert_called_once_with(
            user_id=ACTOR,
            payload=read_payload(),
        )

        self.read_all_service.assert_not_called()

    def assert_read_all_success(self, role):

        self.role_lookup.return_value = role

        expected = read_all_response(
            role=role,
        )

        self.read_all_service.return_value = expected

        response = self.request(
            endpoint="read-all"
        )

        self.assertEqual(
            response.status_code, 200
        )

        self.assertEqual(
            response.data, expected
        )

        self.read_all_service.assert_called_once_with(
            user_id=ACTOR,
            payload={},
        )

        self.read_service.assert_not_called()

    def test_individual_requires_authentication(self):

        response = self.request(
            authenticated=False
        )

        self.assertEqual(
            response.status_code, 401
        )

        self.role_lookup.assert_not_called()
        self.assert_no_operations()

    def test_read_all_requires_authentication(self):

        response = self.request(
            endpoint="read-all",
            authenticated=False,
        )

        self.assertEqual(
            response.status_code, 401
        )

        self.role_lookup.assert_not_called()
        self.assert_no_operations()

    def test_petugas_individual_read_allowed(self):

        self.assert_individual_success(
            "petugas"
        )

    def test_pengelola_individual_read_allowed(self):

        self.assert_individual_success(
            "pengelola"
        )

    def test_petugas_read_all_allowed(self):

        self.assert_read_all_success(
            "petugas"
        )

    def test_pengelola_read_all_allowed(self):

        self.assert_read_all_success(
            "pengelola"
        )

    def test_admin_individual_read_denied(self):

        self.role_lookup.return_value = "admin"

        response = self.request()

        self.assertEqual(
            response.status_code, 403
        )

        self.assert_no_operations()

    def test_admin_read_all_denied(self):

        self.role_lookup.return_value = "admin"

        response = self.request(
            endpoint="read-all"
        )

        self.assertEqual(
            response.status_code, 403
        )

        self.assert_no_operations()

    def test_non_internal_roles_denied(self):

        for role in (
            None,
            "masyarakat",
            "unknown",
        ):

            for endpoint in (
                "read",
                "read-all",
            ):

                with self.subTest(
                    role=role,
                    endpoint=endpoint,
                ):

                    self.role_lookup.return_value = role

                    response = self.request(
                        endpoint=endpoint
                    )

                    self.assertEqual(
                        response.status_code,
                        403,
                    )

                    self.assert_no_operations()

    def test_role_lookup_failure_denied(self):

        self.role_lookup.side_effect = (
            RoleLookupError(
                "Sensitive role lookup failure"
            )
        )

        for endpoint in (
            "read",
            "read-all",
        ):

            with self.subTest(
                endpoint=endpoint
            ):

                response = self.request(
                    endpoint=endpoint
                )

                self.assertEqual(
                    response.status_code, 403
                )

                self.assertNotIn(
                    "Sensitive role lookup failure",
                    str(response.data),
                )

                self.assert_no_operations()

    def test_authenticated_actor_forwarding(self):

        response = self.request(
            actor=OTHER_ACTOR
        )

        self.assertEqual(
            response.status_code, 200
        )

        self.role_lookup.assert_called_with(
            OTHER_ACTOR
        )

        self.read_service.assert_called_once_with(
            user_id=OTHER_ACTOR,
            payload=read_payload(),
        )

        response = self.request(
            endpoint="read-all",
            actor=OTHER_ACTOR,
        )

        self.assertEqual(
            response.status_code, 200
        )

        self.read_all_service.assert_called_once_with(
            user_id=OTHER_ACTOR,
            payload={},
        )

    def test_actor_override_payload_rejected(self):

        def validate_individual(
            user_id,
            payload,
        ):
            self.assertEqual(
                user_id, ACTOR
            )

            validate_notification_read_payload(
                payload
            )

            self.fail(
                "Actor override was accepted."
            )

        def validate_all(
            user_id,
            payload,
        ):
            self.assertEqual(
                user_id, ACTOR
            )

            validate_notification_read_all_payload(
                payload
            )

            self.fail(
                "Actor override was accepted."
            )

        self.read_service.side_effect = (
            validate_individual
        )

        self.read_all_service.side_effect = (
            validate_all
        )

        for field in (
            "user_id",
            "actor_id",
            "id_petugas",
            "role",
        ):

            with self.subTest(field=field):

                response = self.request(
                    payload={
                        **read_payload(),
                        field: OTHER_ACTOR,
                    }
                )

                self.assertEqual(
                    response.status_code, 400
                )

                response = self.request(
                    endpoint="read-all",
                    payload={
                        field: OTHER_ACTOR
                    },
                )

                self.assertEqual(
                    response.status_code, 400
                )

    def test_invalid_individual_payload(self):

        def validate(
            user_id,
            payload,
        ):
            validate_notification_read_payload(
                payload
            )

            self.fail(
                "Invalid payload was accepted."
            )

        self.read_service.side_effect = validate

        for payload in (
            {},
            [],
            {"id_notifikasi": "invalid"},
            {"id_notifikasi": None},
            {
                **read_payload(),
                "sudah_dibaca": True,
            },
        ):

            with self.subTest(
                payload=payload
            ):

                response = self.request(
                    payload=payload
                )

                self.assertEqual(
                    response.status_code, 400
                )

    def test_invalid_read_all_payload(self):

        def validate(
            user_id,
            payload,
        ):
            validate_notification_read_all_payload(
                payload
            )

            self.fail(
                "Invalid read-all payload accepted."
            )

        self.read_all_service.side_effect = (
            validate
        )

        for payload in (
            [],
            {"limit": 1},
            {"offset": 0},
            {"role": "admin"},
            read_payload(),
        ):

            with self.subTest(
                payload=payload
            ):

                response = self.request(
                    endpoint="read-all",
                    payload=payload,
                )

                self.assertEqual(
                    response.status_code, 400
                )

    def test_query_parameters_rejected(self):

        for endpoint in (
            "read",
            "read-all",
        ):

            for query in (
                "?role=admin",
                "?limit=1",
                "?user_id=" + OTHER_ACTOR,
            ):

                with self.subTest(
                    endpoint=endpoint,
                    query=query,
                ):

                    response = self.request(
                        endpoint=endpoint,
                        query=query,
                    )

                    self.assertEqual(
                        response.status_code,
                        400,
                    )

                    self.assert_no_operations()

    def test_malformed_json_rejected(self):

        for endpoint in (
            "read",
            "read-all",
        ):

            with self.subTest(
                endpoint=endpoint
            ):

                response = self.request(
                    endpoint=endpoint,
                    payload='{"invalid":',
                    raw=True,
                )

                self.assertEqual(
                    response.status_code, 400
                )

                self.assert_no_operations()

    def test_unsupported_content_type(self):

        for endpoint in (
            "read",
            "read-all",
        ):

            with self.subTest(
                endpoint=endpoint
            ):

                response = self.request(
                    endpoint=endpoint,
                    payload="invalid content",
                    raw=True,
                    content_type="text/plain",
                )

                self.assertEqual(
                    response.status_code, 415
                )

                self.assert_no_operations()

    def test_notification_not_found(self):

        self.read_service.side_effect = (
            NotificationNotFound(
                "Sensitive internal object detail"
            )
        )

        response = self.request()

        self.assertEqual(
            response.status_code, 404
        )

        self.assertEqual(
            response.data,
            {
                "detail": (
                    "Notifikasi pengangkutan "
                    "tidak ditemukan."
                ),
            },
        )

    def test_service_access_denied(self):

        for endpoint, operation in (
            ("read", self.read_service),
            ("read-all", self.read_all_service),
        ):

            with self.subTest(
                endpoint=endpoint
            ):

                operation.side_effect = (
                    CollectionAccessDenied(
                        "Sensitive internal role detail"
                    )
                )

                response = self.request(
                    endpoint=endpoint
                )

                self.assertEqual(
                    response.status_code, 403
                )

                self.assertNotIn(
                    "Sensitive internal role detail",
                    str(response.data),
                )

    def test_storage_failure_sanitized(self):

        for endpoint, operation in (
            ("read", self.read_service),
            ("read-all", self.read_all_service),
        ):

            with self.subTest(
                endpoint=endpoint
            ):

                operation.side_effect = (
                    NotificationStorageError(
                        "Sensitive database detail"
                    )
                )

                response = self.request(
                    endpoint=endpoint
                )

                self.assertEqual(
                    response.status_code, 503
                )

                self.assertEqual(
                    response.data,
                    {
                        "detail": (
                            "Status baca notifikasi "
                            "sementara tidak dapat disimpan."
                        ),
                    },
                )

                self.assertNotIn(
                    "Sensitive database detail",
                    str(response.data),
                )

    def test_existing_read_receipt_response(self):

        self.read_service.return_value = (
            individual_response(
                newly_read=False
            )
        )

        response = self.request()

        self.assertEqual(
            response.status_code, 200
        )

        self.assertIs(
            response.data["sudah_dibaca"],
            True,
        )

        self.assertIs(
            response.data["baru_dibaca"],
            False,
        )

        self.assertEqual(
            response.data["waktu_dibaca"],
            READ_AT,
        )

    def test_read_all_no_new_receipts(self):

        self.read_all_service.return_value = (
            read_all_response(count=0)
        )

        response = self.request(
            endpoint="read-all"
        )

        self.assertEqual(
            response.status_code, 200
        )

        self.assertEqual(
            response.data["jumlah_baru_dibaca"],
            0,
        )

    def test_unsupported_http_methods(self):

        for endpoint in (
            "read",
            "read-all",
        ):

            for method in (
                "get",
                "put",
                "patch",
                "delete",
                "head",
            ):

                with self.subTest(
                    endpoint=endpoint,
                    method=method,
                ):

                    response = self.request(
                        endpoint=endpoint,
                        method=method,
                    )

                    self.assertEqual(
                        response.status_code,
                        405,
                    )

                    self.assert_no_operations()

    def test_cache_protection(self):

        for endpoint, operation in (
            ("read", self.read_service),
            ("read-all", self.read_all_service),
        ):

            scenarios = [
                (None, 200),
                (
                    InvalidNotificationReadPayload(
                        "invalid"
                    ),
                    400,
                ),
                (
                    CollectionAccessDenied(
                        "denied"
                    ),
                    403,
                ),
                (
                    NotificationStorageError(
                        "unavailable"
                    ),
                    503,
                ),
            ]

            if endpoint == "read":

                scenarios.append(
                    (
                        NotificationNotFound(
                            "not found"
                        ),
                        404,
                    )
                )

            for error, status in scenarios:

                with self.subTest(
                    endpoint=endpoint,
                    status=status,
                ):

                    operation.side_effect = error

                    response = self.request(
                        endpoint=endpoint
                    )

                    self.assertEqual(
                        response.status_code,
                        status,
                    )

                    self.assertIn(
                        "no-store",
                        response["Cache-Control"],
                    )

            operation.side_effect = None

            response = self.request(
                endpoint=endpoint,
                authenticated=False,
            )

            self.assertEqual(
                response.status_code, 401
            )

            self.assertIn(
                "no-store",
                response["Cache-Control"],
            )

    def test_notification_read_url_resolution(self):

        for url, handler, name in (
            (
                READ_URL,
                views.collection_notification_read,
                "collection-notification-read",
            ),
            (
                READ_ALL_URL,
                views.collection_notifications_read_all,
                "collection-notifications-read-all",
            ),
        ):

            with self.subTest(url=url):

                resolved = resolve(url)

                self.assertEqual(
                    resolved.func,
                    handler,
                )

                self.assertEqual(
                    resolved.url_name,
                    name,
                )
