"""Isolated tests for collection notification read receipts."""

from datetime import date, datetime, timezone
from unittest.mock import MagicMock, patch

from django.db import DatabaseError
from django.test import SimpleTestCase

from . import notification_read_service as service
from .collection_service import CollectionAccessDenied


ACTOR = "00000000-0000-4000-8000-000000000001"

OTHER_ACTOR = "00000000-0000-4000-8000-000000000002"

DAY = date(2026, 12, 10)

NOTIFICATION_ID = "collection-missed:2026-12-10:1"

READ_AT = datetime(
    2026, 12, 11, 1, 30,
    tzinfo=timezone.utc,
)


def read_payload():
    return {
        "id_notifikasi": NOTIFICATION_ID,
    }


class NotificationReadValidationTests(SimpleTestCase):

    def test_valid_notification_id(self):

        self.assertEqual(
            service.parse_notification_id(
                NOTIFICATION_ID
            ),
            (DAY, 1),
        )

    def test_invalid_notification_id(self):

        cases = (
            None,
            True,
            123,
            [],
            {},
            "",
            "invalid",
            "collection-missed:2026-02-30:1",
            "collection-missed:2026-13-01:1",
            "collection-missed:0000-01-01:1",
            "collection-missed:2026-12-10:0",
            "collection-missed:2026-12-10:-1",
            "collection-missed:2026-12-10:01",
            "collection-missed:2026-12-10:+1",
            "collection-missed:2026-12-10:1.5",
            "collection-missed:2026-12-10:1 ",
            "collection-missed:2026-12-10:1\n",
            "collection-missed:2026-12-10:1:2",
            "collection-missed:2026-12-10:1 OR 1=1",
            "collection-missed:2026-12-10",
            "collection-missed:2026-2-1:1",
        )

        for value in cases:
            with self.subTest(value=value):

                with self.assertRaises(
                    service.InvalidNotificationReadPayload
                ):
                    service.parse_notification_id(
                        value
                    )

    def test_notification_id_bigint_boundary(self):

        maximum = 9223372036854775807

        self.assertEqual(
            service.parse_notification_id(
                f"collection-missed:2026-12-10:{maximum}"
            ),
            (DAY, maximum),
        )

        for number in (
            maximum + 1,
            10 ** 19,
            10 ** 100,
        ):
            with self.subTest(number=number):

                with self.assertRaises(
                    service.InvalidNotificationReadPayload
                ):
                    service.parse_notification_id(
                        f"collection-missed:2026-12-10:{number}"
                    )

    def test_valid_individual_payload(self):

        self.assertEqual(
            service.validate_notification_read_payload(
                read_payload()
            ),
            (DAY, 1),
        )

    def test_invalid_individual_payload(self):

        cases = (
            None,
            [],
            "",
            {},
            {"id_notifikasi": None},
            {"id_notifikasi": "invalid"},
            {
                "id_notifikasi": NOTIFICATION_ID,
                "sudah_dibaca": True,
            },
            {
                "id_notifikasi": NOTIFICATION_ID,
                "waktu_dibaca": READ_AT.isoformat(),
            },
        )

        for payload in cases:

            with self.subTest(payload=payload):

                with self.assertRaises(
                    service.InvalidNotificationReadPayload
                ):
                    service.validate_notification_read_payload(
                        payload
                    )

    def test_actor_override_rejected(self):

        for field in (
            "user_id",
            "id_petugas",
            "actor_id",
            "role",
        ):

            payload = {
                **read_payload(),
                field: OTHER_ACTOR,
            }

            with self.subTest(field=field):

                with self.assertRaises(
                    service.InvalidNotificationReadPayload
                ):
                    service.validate_notification_read_payload(
                        payload
                    )

    def test_valid_read_all_payload(self):

        self.assertIsNone(
            service.validate_notification_read_all_payload(
                {}
            )
        )

    def test_invalid_read_all_payload(self):

        cases = (
            None,
            [],
            "",
            True,
            {"user_id": OTHER_ACTOR},
            {"role": "admin"},
            {"limit": 1},
            {"offset": 0},
            {"id_notifikasi": NOTIFICATION_ID},
            {"tanggal_pengangkutan": DAY.isoformat()},
        )

        for payload in cases:

            with self.subTest(payload=payload):

                with self.assertRaises(
                    service.InvalidNotificationReadPayload
                ):
                    service.validate_notification_read_all_payload(
                        payload
                    )


class NotificationReadServiceTests(SimpleTestCase):

    def setUp(self):

        connection_patch = patch.object(
            service, "connection"
        )

        atomic_patch = patch.object(
            service.transaction, "atomic"
        )

        self.connection = connection_patch.start()
        self.atomic = atomic_patch.start()

        self.addCleanup(connection_patch.stop)
        self.addCleanup(atomic_patch.stop)

        self.cursor = MagicMock()

        self.connection.cursor.return_value.__enter__.return_value = (
            self.cursor
        )

        self.cursor.fetchall.return_value = [
            ("petugas",)
        ]

    def test_invalid_actor_rejected_before_database(self):

        for actor in (
            None, "", "invalid", 123,
        ):

            with self.subTest(actor=actor):

                with self.assertRaises(
                    CollectionAccessDenied
                ):
                    service.mark_collection_notification_read(
                        actor,
                        read_payload(),
                    )

        self.connection.cursor.assert_not_called()
        self.atomic.assert_not_called()

    def test_invalid_payload_rejected_before_database(self):

        for payload in (
            {},
            {"id_notifikasi": "invalid"},
            {
                **read_payload(),
                "user_id": OTHER_ACTOR,
            },
        ):

            with self.subTest(payload=payload):

                with self.assertRaises(
                    service.InvalidNotificationReadPayload
                ):
                    service.mark_collection_notification_read(
                        ACTOR,
                        payload,
                    )

        self.connection.cursor.assert_not_called()
        self.atomic.assert_not_called()

    def test_operational_roles_allowed(self):

        for role in (
            "petugas",
            "pengelola",
        ):

            with self.subTest(role=role):

                self.cursor.fetchall.return_value = [
                    (role,)
                ]

                result = (
                    service.require_operational_notification_role(
                        self.cursor,
                        ACTOR,
                    )
                )

                self.assertEqual(result, role)

    def test_non_operational_roles_rejected(self):

        for roles in (
            [],
            [("admin",)],
            [("masyarakat",)],
            [(None,)],
            [("unknown",)],
            [("petugas",), ("pengelola",)],
        ):

            with self.subTest(roles=roles):

                self.cursor.reset_mock()
                self.cursor.fetchall.return_value = roles

                with self.assertRaises(
                    CollectionAccessDenied
                ):
                    service.mark_collection_notification_read(
                        ACTOR,
                        read_payload(),
                    )

                self.assertEqual(
                    self.cursor.execute.call_count,
                    1,
                )

                self.cursor.fetchone.assert_not_called()

    def test_role_query_contract(self):

        service.require_operational_notification_role(
            self.cursor,
            ACTOR,
        )

        sql, params = (
            self.cursor.execute.call_args.args
        )

        normalized = " ".join(sql.split())

        self.assertIn(
            "FROM public.user_roles",
            normalized,
        )

        self.assertIn(
            "WHERE user_id = %s",
            normalized,
        )

        self.assertIn("FOR SHARE", normalized)

        self.assertEqual(params, [ACTOR])

    def test_individual_read_success(self):

        self.cursor.fetchone.return_value = (
            READ_AT,
        )

        result = (
            service.mark_collection_notification_read(
                ACTOR,
                read_payload(),
            )
        )

        self.assertEqual(
            result,
            {
                "role": "petugas",
                "id_notifikasi": NOTIFICATION_ID,
                "sudah_dibaca": True,
                "waktu_dibaca": READ_AT.isoformat(),
                "baru_dibaca": True,
            },
        )

        self.atomic.assert_called_once_with()

        self.assertEqual(
            self.cursor.execute.call_count,
            2,
        )

    def test_existing_read_receipt_is_idempotent(self):

        self.cursor.fetchone.side_effect = [
            None,
            (READ_AT,),
        ]

        result = (
            service.mark_collection_notification_read(
                ACTOR,
                read_payload(),
            )
        )

        self.assertIs(result["sudah_dibaca"], True)
        self.assertIs(result["baru_dibaca"], False)

        self.assertEqual(
            result["waktu_dibaca"],
            READ_AT.isoformat(),
        )

        self.assertEqual(
            self.cursor.execute.call_count,
            3,
        )

        sql, params = (
            self.cursor.execute.call_args_list[2].args
        )

        normalized = " ".join(sql.split())

        self.assertIn(
            "r.user_id = %s",
            normalized,
        )

        self.assertIn(
            "r.tanggal_pengangkutan = %s",
            normalized,
        )

        self.assertIn(
            "r.id_tong = %s",
            normalized,
        )

        self.assertIn(
            "k.status_pemeriksaan = 'missed'",
            normalized,
        )

        self.assertEqual(
            params,
            [ACTOR, DAY, 1],
        )

    def test_notification_not_found(self):

        self.cursor.fetchone.side_effect = [
            None,
            None,
        ]

        with self.assertRaises(
            service.NotificationNotFound
        ):

            service.mark_collection_notification_read(
                ACTOR,
                read_payload(),
            )

        self.assertEqual(
            self.cursor.execute.call_count,
            3,
        )

    def test_individual_sql_contract(self):

        self.cursor.fetchone.return_value = (
            READ_AT,
        )

        service.mark_collection_notification_read(
            OTHER_ACTOR,
            read_payload(),
        )

        role_call, insert_call = (
            self.cursor.execute.call_args_list
        )

        self.assertEqual(
            role_call.args[1],
            [OTHER_ACTOR],
        )

        sql, params = insert_call.args

        normalized = " ".join(sql.split())

        for fragment in (
            "INSERT INTO public.notifikasi_pengangkutan_dibaca",
            "FROM public.kewajiban_pengangkutan_harian k",
            "k.tanggal_pengangkutan = %s",
            "k.id_tong = %s",
            "k.status_pemeriksaan = 'missed'",
            "k.waktu_notifikasi IS NOT NULL",
            "ON CONFLICT ( user_id, tanggal_pengangkutan, id_tong )",
            "DO NOTHING",
            "RETURNING waktu_dibaca",
        ):

            with self.subTest(fragment=fragment):

                self.assertIn(
                    fragment,
                    normalized,
                )

        self.assertEqual(
            params,
            [OTHER_ACTOR, DAY, 1],
        )

        for forbidden in (
            "DO UPDATE",
            "DELETE FROM",
            "UPDATE PUBLIC.",
            "TRUNCATE",
        ):
            self.assertNotIn(
                forbidden,
                normalized.upper(),
            )

    def test_read_all_success(self):

        self.cursor.fetchall.return_value = [
            ("pengelola",)
        ]

        self.cursor.fetchone.return_value = (
            3,
        )

        result = (
            service.mark_all_collection_notifications_read(
                ACTOR,
                {},
            )
        )

        self.assertEqual(
            result,
            {
                "role": "pengelola",
                "jumlah_baru_dibaca": 3,
            },
        )

        self.atomic.assert_called_once_with()

        self.assertEqual(
            self.cursor.execute.call_count,
            2,
        )

    def test_read_all_no_new_receipts(self):

        self.cursor.fetchone.return_value = (
            0,
        )

        result = (
            service.mark_all_collection_notifications_read(
                ACTOR,
                {},
            )
        )

        self.assertEqual(
            result,
            {
                "role": "petugas",
                "jumlah_baru_dibaca": 0,
            },
        )

    def test_read_all_sql_contract(self):

        self.cursor.fetchone.return_value = (
            2,
        )

        service.mark_all_collection_notifications_read(
            OTHER_ACTOR,
            {},
        )

        role_call, insert_call = (
            self.cursor.execute.call_args_list
        )

        self.assertEqual(
            role_call.args[1],
            [OTHER_ACTOR],
        )

        sql, params = insert_call.args

        normalized = " ".join(sql.split())

        for fragment in (
            "WITH inserted AS",
            "INSERT INTO public.notifikasi_pengangkutan_dibaca",
            "FROM public.kewajiban_pengangkutan_harian k",
            "k.status_pemeriksaan = 'missed'",
            "k.waktu_notifikasi IS NOT NULL",
            "ORDER BY k.tanggal_pengangkutan, k.id_tong",
            "ON CONFLICT ( user_id, tanggal_pengangkutan, id_tong )",
            "DO NOTHING",
            "SELECT COUNT(*) FROM inserted",
        ):

            with self.subTest(fragment=fragment):

                self.assertIn(
                    fragment,
                    normalized,
                )

        self.assertEqual(
            params,
            [OTHER_ACTOR],
        )

        for forbidden in (
            "DO UPDATE",
            "DELETE FROM",
            "UPDATE PUBLIC.",
            "TRUNCATE",
        ):

            self.assertNotIn(
                forbidden,
                normalized.upper(),
            )

    def test_individual_database_error_sanitized(self):

        self.cursor.execute.side_effect = [
            None,
            DatabaseError(
                "Sensitive internal database detail"
            ),
        ]

        with self.assertRaises(
            service.NotificationStorageError
        ) as ctx:

            service.mark_collection_notification_read(
                ACTOR,
                read_payload(),
            )

        self.assertEqual(
            str(ctx.exception),
            "Status baca notifikasi sementara "
            "tidak dapat disimpan.",
        )

        self.assertNotIn(
            "Sensitive internal database detail",
            str(ctx.exception),
        )

    def test_read_all_database_error_sanitized(self):

        self.cursor.execute.side_effect = [
            None,
            DatabaseError(
                "Sensitive internal database detail"
            ),
        ]

        with self.assertRaises(
            service.NotificationStorageError
        ) as ctx:

            service.mark_all_collection_notifications_read(
                ACTOR,
                {},
            )

        self.assertEqual(
            str(ctx.exception),
            "Status baca notifikasi sementara "
            "tidak dapat disimpan.",
        )

        self.assertNotIn(
            "Sensitive internal database detail",
            str(ctx.exception),
        )

    def test_transaction_failure_sanitized(self):

        self.atomic.side_effect = DatabaseError(
            "Sensitive transaction failure"
        )

        for operation, payload in (
            (
                service.mark_collection_notification_read,
                read_payload(),
            ),
            (
                service.mark_all_collection_notifications_read,
                {},
            ),
        ):

            with self.subTest(
                operation=operation.__name__
            ):

                with self.assertRaises(
                    service.NotificationStorageError
                ) as ctx:

                    operation(
                        ACTOR,
                        payload,
                    )

                self.assertNotIn(
                    "Sensitive transaction failure",
                    str(ctx.exception),
                )

        self.connection.cursor.assert_not_called()

    def test_read_all_invalid_actor_and_payload(self):

        with self.assertRaises(
            CollectionAccessDenied
        ):

            service.mark_all_collection_notifications_read(
                "invalid",
                {},
            )

        with self.assertRaises(
            service.InvalidNotificationReadPayload
        ):

            service.mark_all_collection_notifications_read(
                ACTOR,
                {"user_id": OTHER_ACTOR},
            )

        self.connection.cursor.assert_not_called()
        self.atomic.assert_not_called()

    def test_read_all_unauthorized_role(self):

        for roles in (
            [],
            [("admin",)],
            [("masyarakat",)],
            [("petugas",), ("pengelola",)],
        ):

            with self.subTest(roles=roles):

                self.cursor.reset_mock()
                self.cursor.fetchall.return_value = roles

                with self.assertRaises(
                    CollectionAccessDenied
                ):

                    service.mark_all_collection_notifications_read(
                        ACTOR,
                        {},
                    )

                self.assertEqual(
                    self.cursor.execute.call_count,
                    1,
                )

                self.cursor.fetchone.assert_not_called()
