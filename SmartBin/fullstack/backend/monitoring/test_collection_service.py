"""Isolated tests for SmartBin collection services."""

from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import UUID

from django.test import SimpleTestCase
from django.db import DatabaseError

from . import collection_service as service


ACTOR = "00000000-0000-4000-8000-000000000001"

DAY = date(2026, 12, 7)

NOW = datetime(
    2026, 12, 7, 10, 0,
    tzinfo=timezone.utc,
)


class CollectionValidationTests(SimpleTestCase):

    def test_valid_actor(self):
        self.assertEqual(
            service.validate_collection_actor(UUID(ACTOR)),
            ACTOR,
        )

    def test_invalid_actor(self):
        for value in (None, "", "invalid", 123):
            with self.subTest(value=value):
                with self.assertRaises(
                    service.CollectionAccessDenied
                ):
                    service.validate_collection_actor(value)

    def test_valid_payload(self):
        self.assertEqual(
            service.validate_collection_payload(
                {"id_tong": 1}
            ),
            (1, None, None),
        )

    def test_invalid_payload_type(self):
        for payload in (None, [], "invalid", 123):
            with self.subTest(payload=payload):
                with self.assertRaises(
                    service.InvalidCollectionPayload
                ):
                    service.validate_collection_payload(
                        payload
                    )

    def test_invalid_bin_id(self):
        for value in (
            None, True, False, 0, -1,
            "1", 1.5, 9223372036854775808,
        ):
            with self.subTest(value=value):
                with self.assertRaises(
                    service.InvalidCollectionPayload
                ):
                    service.validate_collection_payload(
                        {"id_tong": value}
                    )

    def test_forbidden_fields(self):
        for field in (
            "id_petugas",
            "tanggal_pengangkutan",
            "waktu_konfirmasi",
            "status_konfirmasi",
            "id_konfirmasi",
            "role",
        ):
            with self.subTest(field=field):
                with self.assertRaises(
                    service.InvalidCollectionPayload
                ):
                    service.validate_collection_payload({
                        "id_tong": 1,
                        field: "invalid",
                    })

    def test_note_trimmed(self):
        self.assertEqual(
            service.validate_collection_payload({
                "id_tong": 1,
                "catatan": "  selesai  ",
            }),
            (1, "selesai", None),
        )

    def test_empty_note(self):
        self.assertEqual(
            service.validate_collection_payload({
                "id_tong": 1,
                "catatan": "   ",
            }),
            (1, None, None),
        )

    def test_invalid_note(self):
        for note in (123, [], "x" * 1001, chr(0)):
            with self.subTest(note=type(note)):
                with self.assertRaises(
                    service.InvalidCollectionPayload
                ):
                    service.validate_collection_payload({
                        "id_tong": 1,
                        "catatan": note,
                    })


class CollectionServiceTests(SimpleTestCase):

    def setUp(self):

        connection_patch = patch.object(
            service, "connection"
        )

        atomic_patch = patch.object(
            service.transaction,
            "atomic",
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

    def confirmation_row(self):
        return (
            10, 1, UUID(ACTOR),
            DAY, NOW, "selesai", None,
        )

    def test_confirmation_success(self):

        self.cursor.fetchone.side_effect = [
            (1, "SB-F001", "fisik", True),
            self.confirmation_row(),
        ]

        result = service.confirm_collection(
            ACTOR,
            {"id_tong": 1},
        )["confirmation"]

        self.assertEqual(
            result["id_konfirmasi"], 10
        )

        self.assertEqual(
            result["kode_tong"], "SB-F001"
        )

        self.assertEqual(
            result["id_petugas"], ACTOR
        )

        self.assertEqual(
            result["tanggal_pengangkutan"],
            DAY.isoformat(),
        )

        self.assertEqual(
            result["status_konfirmasi"],
            "selesai",
        )

        sql, params = (
            self.cursor.execute.call_args.args
        )

        self.assertIn(
            "ON CONFLICT ON CONSTRAINT",
            sql,
        )

        self.assertEqual(
            params, [1, ACTOR, None]
        )

    def test_non_petugas_rejected(self):
        for role in ("admin", "pengelola"):
            with self.subTest(role=role):

                self.cursor.reset_mock()

                self.cursor.fetchall.return_value = [
                    (role,)
                ]

                with self.assertRaises(
                    service.CollectionAccessDenied
                ):
                    service.confirm_collection(
                        ACTOR, {"id_tong": 1}
                    )

                self.assertEqual(
                    self.cursor.execute.call_count,
                    1,
                )

    def test_unknown_actor_rejected(self):

        self.cursor.fetchall.return_value = []

        with self.assertRaises(
            service.CollectionAccessDenied
        ):
            service.confirm_collection(
                ACTOR, {"id_tong": 1}
            )

    def test_bin_not_found(self):

        self.cursor.fetchone.return_value = None

        with self.assertRaises(
            service.CollectionBinNotFound
        ):
            service.confirm_collection(
                ACTOR, {"id_tong": 1}
            )

    def test_virtual_bin_rejected(self):

        self.cursor.fetchone.return_value = (
            2, "SB-V001", "virtual", True,
        )

        with self.assertRaises(
            service.CollectionBinNotEligible
        ):
            service.confirm_collection(
                ACTOR, {"id_tong": 2}
            )

    def test_inactive_bin_rejected(self):

        self.cursor.fetchone.return_value = (
            1, "SB-F001", "fisik", False,
        )

        with self.assertRaises(
            service.CollectionBinNotEligible
        ):
            service.confirm_collection(
                ACTOR, {"id_tong": 1}
            )

    def test_duplicate_confirmation(self):

        self.cursor.fetchone.side_effect = [
            (1, "SB-F001", "fisik", True),
            None,
        ]

        with self.assertRaises(
            service.CollectionAlreadyConfirmed
        ):
            service.confirm_collection(
                ACTOR, {"id_tong": 1}
            )

    def test_database_failure(self):

        self.cursor.execute.side_effect = (
            DatabaseError("internal database error")
        )

        with self.assertRaises(
            service.CollectionStorageError
        ):
            service.confirm_collection(
                ACTOR, {"id_tong": 1}
            )

    def test_date_guard_error_mapping(self):

        scenarios = (
            (
                "23514",
                "smartbin_collection_current_date",
                service.CollectionDateChanged,
            ),
            (
                "23514",
                "konfirmasi_pengangkutan_catatan_check",
                service.CollectionStorageError,
            ),
            (
                "23505",
                "smartbin_collection_current_date",
                service.CollectionStorageError,
            ),
            (
                "23514",
                None,
                service.CollectionStorageError,
            ),
        )

        for sqlstate, constraint, expected in scenarios:

            with self.subTest(
                sqlstate=sqlstate,
                constraint=constraint,
            ):

                driver_error = Exception(
                    "Sensitive internal database detail"
                )

                driver_error.sqlstate = sqlstate
                driver_error.diag = SimpleNamespace(
                    constraint_name=constraint
                )

                database_error = DatabaseError(
                    "Database write failed"
                )

                database_error.__cause__ = driver_error

                self.cursor.reset_mock()

                self.cursor.fetchall.return_value = [
                    ("petugas",)
                ]

                self.cursor.fetchone.return_value = (
                    1, "SB-F001", "fisik", True
                )

                self.cursor.execute.side_effect = [
                    None,
                    None,
                    database_error,
                ]

                with self.assertRaises(expected) as ctx:

                    service.confirm_collection(
                        ACTOR,
                        {"id_tong": 1},
                    )

                self.assertNotIn(
                    "Sensitive internal database detail",
                    str(ctx.exception),
                )

                self.assertEqual(
                    self.cursor.execute.call_count,
                    3,
                )

    def test_date_guard_without_driver_cause(self):

        self.cursor.fetchone.return_value = (
            1, "SB-F001", "fisik", True
        )

        self.cursor.execute.side_effect = [
            None,
            None,
            DatabaseError("Database write failed"),
        ]

        with self.assertRaises(
            service.CollectionStorageError
        ):

            service.confirm_collection(
                ACTOR,
                {"id_tong": 1},
            )


    def test_history_scope(self):

        row = (
            10, 1, "SB-F001",
            UUID(ACTOR), DAY, NOW,
            "selesai", None,
        )

        for role in (
            "admin", "pengelola", "petugas"
        ):
            with self.subTest(role=role):

                self.cursor.fetchall.side_effect = [
                    [(role,)],
                    [row],
                ]

                result = (
                    service.list_collection_history(
                        ACTOR
                    )
                )

                self.assertEqual(
                    result["role"], role
                )

                self.assertEqual(
                    result["jumlah_konfirmasi"], 1
                )

                sql, params = (
                    self.cursor.execute.call_args.args
                )

                if role == "petugas":

                    self.assertIn(
                        "WHERE k.id_petugas = %s",
                        sql,
                    )

                    self.assertEqual(
                        params, [ACTOR, 51, 0]
                    )

                else:

                    self.assertNotIn(
                        "WHERE k.id_petugas",
                        sql,
                    )

                    self.assertEqual(
                        params, [51, 0]
                    )

    def test_history_pagination(self):

        row = (
            10, 1, "SB-F001",
            UUID(ACTOR), DAY, NOW,
            "selesai", None,
        )

        self.cursor.fetchall.side_effect = [
            [("admin",)],
            [row, row],
        ]

        result = service.list_collection_history(
            ACTOR,
            limit=1,
            offset=0,
        )

        self.assertEqual(
            result["jumlah_konfirmasi"], 1
        )

        self.assertTrue(result["has_more"])

    def test_invalid_history_pagination(self):

        for limit, offset in (
            (0, 0), (101, 0), (True, 0),
            (50, -1), (50, 1000001),
        ):

            with self.subTest(
                limit=limit, offset=offset
            ):

                with self.assertRaises(
                    service.InvalidCollectionPayload
                ):
                    service.list_collection_history(
                        ACTOR,
                        limit=limit,
                        offset=offset,
                    )

    def test_history_unknown_actor(self):

        self.cursor.fetchall.return_value = []

        with self.assertRaises(
            service.CollectionAccessDenied
        ):
            service.list_collection_history(ACTOR)

    def test_history_database_failure(self):

        self.cursor.execute.side_effect = (
            DatabaseError("internal database error")
        )

        with self.assertRaises(
            service.CollectionStorageError
        ):
            service.list_collection_history(ACTOR)


class CollectionExpectedDateTests(SimpleTestCase):

    setUp = CollectionServiceTests.setUp
    confirmation_row = CollectionServiceTests.confirmation_row

    def test_expected_date_valid(self):
        self.assertEqual(
            service.validate_collection_payload({
                "id_tong": 1,
                "expected_collection_date": DAY.isoformat(),
            }),
            (1, None, DAY),
        )

    def test_expected_date_invalid(self):
        for value in (
            None, True, 123, "", [],
            "2026-02-30",
            "2026-12-7",
            "20261207",
            "2026-12-07T00:00:00",
        ):
            with self.subTest(value=value):
                with self.assertRaises(
                    service.InvalidCollectionPayload
                ):
                    service.validate_collection_payload({
                        "id_tong": 1,
                        "expected_collection_date": value,
                    })

    def test_matching_expected_date(self):
        self.cursor.fetchone.side_effect = [
            (1, "SB-F001", "fisik", True),
            (DAY, DAY),
            self.confirmation_row(),
        ]

        result = service.confirm_collection(
            ACTOR,
            {
                "id_tong": 1,
                "expected_collection_date": DAY.isoformat(),
            },
        )

        self.assertEqual(
            result["confirmation"]["tanggal_pengangkutan"],
            DAY.isoformat(),
        )

        self.assertEqual(
            self.cursor.execute.call_count, 4
        )

    def test_mismatched_expected_date_no_insert(self):
        for value in ("2026-12-06", "2026-12-08"):
            with self.subTest(value=value):
                self.cursor.reset_mock()

                self.cursor.fetchone.side_effect = [
                    (1, "SB-F001", "fisik", True),
                    (DAY, DAY),
                ]

                with self.assertRaises(
                    service.CollectionDateChanged
                ):
                    service.confirm_collection(
                        ACTOR,
                        {
                            "id_tong": 1,
                            "expected_collection_date": value,
                        },
                    )

                self.assertEqual(
                    self.cursor.execute.call_count, 3
                )

                for call in self.cursor.execute.call_args_list:
                    self.assertNotIn(
                        "INSERT INTO", call.args[0]
                    )

    def test_transaction_crossing_midnight(self):
        self.cursor.fetchone.side_effect = [
            (1, "SB-F001", "fisik", True),
            (DAY, date(2026, 12, 8)),
        ]

        with self.assertRaises(
            service.CollectionDateChanged
        ):
            service.confirm_collection(
                ACTOR,
                {
                    "id_tong": 1,
                    "expected_collection_date": DAY.isoformat(),
                },
            )

        self.assertEqual(
            self.cursor.execute.call_count, 3
        )

    def test_duplicate_with_matching_date(self):
        self.cursor.fetchone.side_effect = [
            (1, "SB-F001", "fisik", True),
            (DAY, DAY),
            None,
        ]

        with self.assertRaises(
            service.CollectionAlreadyConfirmed
        ):
            service.confirm_collection(
                ACTOR,
                {
                    "id_tong": 1,
                    "expected_collection_date": DAY.isoformat(),
                },
            )

    def test_non_petugas_with_expected_date(self):
        self.cursor.fetchall.return_value = [
            ("pengelola",)
        ]

        with self.assertRaises(
            service.CollectionAccessDenied
        ):
            service.confirm_collection(
                ACTOR,
                {
                    "id_tong": 1,
                    "expected_collection_date": DAY.isoformat(),
                },
            )

        self.assertEqual(
            self.cursor.execute.call_count, 1
        )
