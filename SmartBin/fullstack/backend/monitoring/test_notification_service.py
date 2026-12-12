"""Isolated tests for SmartBin collection notifications."""

from datetime import date, datetime, timezone
from unittest.mock import MagicMock, patch

from django.db import DatabaseError
from django.test import SimpleTestCase

from . import notification_service as service

from .collection_service import CollectionAccessDenied


ACTOR = "00000000-0000-4000-8000-000000000001"

DAY = date(2026, 12, 12)

NOTIFIED_AT = datetime(
    2026, 12, 12, 17, 5,
    tzinfo=timezone.utc,
)


def notification_row(
    total=1,
    bin_id=1,
    bin_code="TEST-F001",
):
    return (
        total,
        DAY,
        bin_id,
        bin_code,
        "missed",
        NOTIFIED_AT,
    )


def notification_query_row(
    total=1,
    unread=None,
    bin_id=1,
    bin_code="TEST-F001",
    read_at=None,
):
    """Build the enhanced SQL result fixture."""

    if unread is None:
        unread = total if read_at is None else total - 1

    old_row = notification_row(
        total=total,
        bin_id=bin_id,
        bin_code=bin_code,
    )

    return (
        total,
        unread,
        *old_row[1:],
        read_at,
    )


class NotificationValidationTests(SimpleTestCase):

    def test_valid_pagination(self):

        for limit, offset in (
            (1, 0),
            (50, 0),
            (100, 1000000),
        ):
            with self.subTest(
                limit=limit,
                offset=offset,
            ):
                service.validate_notification_pagination(
                    limit, offset
                )

    def test_invalid_pagination(self):

        for limit, offset in (
            (0, 0),
            (101, 0),
            (True, 0),
            ("50", 0),
            (50, -1),
            (50, 1000001),
            (50, False),
            (50, "0"),
            (50, None),
        ):
            with self.subTest(
                limit=limit,
                offset=offset,
            ):
                with self.assertRaises(
                    service.InvalidNotificationQuery
                ):
                    service.validate_notification_pagination(
                        limit, offset
                    )

    def test_indonesian_date_format(self):

        cases = (
            (date(2026, 1, 1), "1 Januari 2026"),
            (date(2026, 8, 17), "17 Agustus 2026"),
            (DAY, "12 Desember 2026"),
        )

        for value, expected in cases:

            with self.subTest(value=value):

                self.assertEqual(
                    service.format_notification_date(
                        value
                    ),
                    expected,
                )

    def test_notification_serialization(self):

        result = (
            service.serialize_collection_notification(
                notification_row()[1:]
            )
        )

        self.assertEqual(
            result,
            {
                "id_notifikasi":
                    "collection-missed:2026-12-12:1",
                "jenis_notifikasi":
                    "collection_missed",
                "id_tong": 1,
                "kode_tong": "TEST-F001",
                "tanggal_pengangkutan":
                    "2026-12-12",
                "status_pemeriksaan": "missed",
                "waktu_notifikasi":
                    NOTIFIED_AT.isoformat(),
                "judul":
                    "Konfirmasi Pengangkutan Terlewat",
                "pesan": (
                    "Belum terdapat konfirmasi "
                    "pengangkutan untuk tong "
                    "TEST-F001 pada tanggal "
                    "12 Desember 2026."
                ),
            },
        )

    def test_stable_notification_identity(self):

        first = (
            service.serialize_collection_notification(
                notification_row()[1:]
            )
        )

        second = (
            service.serialize_collection_notification(
                notification_row(
                    bin_code="TEST-RENAMED"
                )[1:]
            )
        )

        another = (
            service.serialize_collection_notification(
                notification_row(
                    bin_id=2
                )[1:]
            )
        )

        self.assertEqual(
            first["id_notifikasi"],
            second["id_notifikasi"],
        )

        self.assertNotEqual(
            first["id_notifikasi"],
            another["id_notifikasi"],
        )


class NotificationServiceTests(SimpleTestCase):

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

    def prepare_rows(
        self,
        role="petugas",
        rows=None,
    ):

        if rows is None:
            rows = [notification_query_row()]

        self.cursor.reset_mock()

        self.cursor.fetchall.side_effect = [
            [(role,)],
            rows,
        ]

    def test_all_internal_roles(self):

        for role in (
            "admin",
            "pengelola",
            "petugas",
        ):

            with self.subTest(role=role):

                self.prepare_rows(role)

                result = (
                    service.list_collection_notifications(
                        ACTOR
                    )
                )

                self.assertEqual(
                    result["role"], role
                )

                self.assertEqual(
                    result["jumlah_notifikasi"], 1
                )

                self.assertEqual(
                    result["total_notifikasi"], 1
                )

                self.assertFalse(
                    result["has_more"]
                )

                self.assertEqual(
                    self.cursor.execute.call_count,
                    2,
                )

    def test_invalid_role_rejected(self):

        for roles in (
            [],
            [("masyarakat",)],
            [(None,)],
            [
                ("admin",),
                ("petugas",),
            ],
        ):

            with self.subTest(roles=roles):

                self.cursor.reset_mock()

                self.cursor.fetchall.side_effect = [
                    roles
                ]

                with self.assertRaises(
                    CollectionAccessDenied
                ):

                    service.list_collection_notifications(
                        ACTOR
                    )

                self.assertEqual(
                    self.cursor.execute.call_count,
                    1,
                )

    def test_invalid_actor_rejected(self):

        for actor in (None, "", "invalid", 123):

            with self.subTest(actor=actor):

                with self.assertRaises(
                    CollectionAccessDenied
                ):

                    service.list_collection_notifications(
                        actor
                    )

        self.connection.cursor.assert_not_called()

    def test_empty_notifications(self):

        self.prepare_rows(
            rows=[
                (0, 0, None, None, None, None, None, None)
            ]
        )

        result = (
            service.list_collection_notifications(
                ACTOR
            )
        )

        self.assertEqual(
            result["results"], []
        )

        self.assertEqual(
            result["jumlah_notifikasi"], 0
        )

        self.assertEqual(
            result["total_notifikasi"], 0
        )

        self.assertFalse(result["has_more"])

    def test_pagination_has_more(self):

        self.prepare_rows(
            rows=[notification_query_row(total=3)]
        )

        result = (
            service.list_collection_notifications(
                ACTOR,
                limit=1,
                offset=0,
            )
        )

        self.assertEqual(
            result["jumlah_notifikasi"], 1
        )

        self.assertEqual(
            result["total_notifikasi"], 3
        )

        self.assertTrue(result["has_more"])

    def test_last_page(self):

        self.prepare_rows(
            rows=[notification_query_row(total=3)]
        )

        result = (
            service.list_collection_notifications(
                ACTOR,
                limit=1,
                offset=2,
            )
        )

        self.assertFalse(result["has_more"])

        self.assertEqual(
            result["total_notifikasi"], 3
        )

    def test_offset_beyond_total(self):

        self.prepare_rows(
            rows=[
                (3, 2, None, None, None, None, None, None)
            ]
        )

        result = (
            service.list_collection_notifications(
                ACTOR,
                limit=10,
                offset=20,
            )
        )

        self.assertEqual(
            result["results"], []
        )

        self.assertEqual(
            result["total_notifikasi"], 3
        )

        self.assertFalse(result["has_more"])

    def test_notification_query_contract(self):

        self.prepare_rows()

        service.list_collection_notifications(
            ACTOR,
            limit=10,
            offset=5,
        )

        calls = self.cursor.execute.call_args_list

        role_sql, role_params = calls[0].args

        query_sql, query_params = calls[1].args

        self.assertIn(
            "FOR SHARE", role_sql
        )

        self.assertEqual(
            role_params, [ACTOR]
        )

        normalized = " ".join(
            query_sql.split()
        )

        self.assertIn(
            "public.kewajiban_pengangkutan_harian",
            normalized,
        )

        self.assertIn(
            "status_pemeriksaan = 'missed'",
            normalized,
        )

        self.assertIn(
            "waktu_notifikasi IS NOT NULL",
            normalized,
        )

        self.assertIn(
            "ORDER BY tanggal_pengangkutan DESC, "
            "id_tong ASC",
            normalized,
        )

        self.assertIn(
            "COUNT(*)", normalized
        )

        self.assertEqual(
            query_params, [ACTOR, True, 10, 5]
        )

        self.assertIn(
            "public.notifikasi_pengangkutan_dibaca",
            normalized,
        )

        self.assertIn(
            "r.user_id = %s",
            normalized,
        )

        self.assertIn(
            "AND %s",
            normalized,
        )

        self.assertIn(
            "WHERE waktu_dibaca IS NULL",
            normalized,
        )

        self.assertIn(
            "COUNT(*) FILTER",
            normalized,
        )

        self.assertIn(
            "LEFT JOIN page ON TRUE",
            normalized,
        )

        self.assertIn(
            "ORDER BY page.tanggal_pengangkutan DESC, "
            "page.id_tong ASC",
            normalized,
        )

        for forbidden in (
            "INSERT INTO",
            "UPDATE PUBLIC.",
            "DELETE FROM",
            "TRUNCATE",
        ):

            self.assertNotIn(
                forbidden,
                normalized.upper(),
            )

    def test_database_failure(self):

        self.cursor.fetchall.return_value = [
            ("petugas",)
        ]

        self.cursor.execute.side_effect = [
            None,
            DatabaseError(
                "Sensitive internal database detail"
            ),
        ]

        with self.assertRaises(
            service.NotificationStorageError
        ) as ctx:

            service.list_collection_notifications(
                ACTOR
            )

        self.assertEqual(
            str(ctx.exception),
            "Notifikasi pengangkutan sementara "
            "tidak tersedia.",
        )

    def test_database_error_sanitization(self):

        self.cursor.execute.side_effect = (
            DatabaseError(
                "Sensitive internal database detail"
            )
        )

        with self.assertRaises(
            service.NotificationStorageError
        ) as ctx:

            service.list_collection_notifications(
                ACTOR
            )

        self.assertNotIn(
            "Sensitive internal database detail",
            str(ctx.exception),
        )

    def test_unread_notification_state(self):

        self.prepare_rows(
            rows=[
                notification_query_row(
                    total=1,
                    unread=1,
                )
            ]
        )

        result = service.list_collection_notifications(
            ACTOR
        )

        self.assertEqual(
            result["jumlah_belum_dibaca"], 1
        )

        self.assertIs(
            result["results"][0]["sudah_dibaca"],
            False,
        )

        self.assertIsNone(
            result["results"][0]["waktu_dibaca"]
        )

    def test_read_notification_state(self):

        read_at = datetime(
            2026, 12, 13, 1, 0,
            tzinfo=timezone.utc,
        )

        self.prepare_rows(
            rows=[
                notification_query_row(
                    total=1,
                    unread=0,
                    read_at=read_at,
                )
            ]
        )

        result = service.list_collection_notifications(
            ACTOR
        )

        self.assertEqual(
            result["jumlah_belum_dibaca"], 0
        )

        self.assertEqual(
            result["total_notifikasi"], 1
        )

        self.assertIs(
            result["results"][0]["sudah_dibaca"],
            True,
        )

        self.assertEqual(
            result["results"][0]["waktu_dibaca"],
            read_at.isoformat(),
        )

    def test_unread_total_not_limited_to_page(self):

        self.prepare_rows(
            rows=[
                notification_query_row(
                    total=7,
                    unread=4,
                    read_at=NOTIFIED_AT,
                )
            ]
        )

        result = service.list_collection_notifications(
            ACTOR,
            limit=1,
            offset=0,
        )

        self.assertEqual(
            result["jumlah_notifikasi"], 1
        )

        self.assertEqual(
            result["total_notifikasi"], 7
        )

        self.assertEqual(
            result["jumlah_belum_dibaca"], 4
        )

        self.assertTrue(result["has_more"])

        self.assertIs(
            result["results"][0]["sudah_dibaca"],
            True,
        )

    def test_empty_page_preserves_unread_total(self):

        for total, unread, offset in (
            (0, 0, 0),
            (5, 3, 20),
        ):

            with self.subTest(
                total=total,
                offset=offset,
            ):

                self.prepare_rows(
                    rows=[
                        (
                            total,
                            unread,
                            None,
                            None,
                            None,
                            None,
                            None,
                            None,
                        )
                    ]
                )

                result = (
                    service.list_collection_notifications(
                        ACTOR,
                        limit=10,
                        offset=offset,
                    )
                )

                self.assertEqual(
                    result["results"], []
                )

                self.assertEqual(
                    result["total_notifikasi"],
                    total,
                )

                self.assertEqual(
                    result["jumlah_belum_dibaca"],
                    unread,
                )

                self.assertFalse(
                    result["has_more"]
                )

    def test_admin_audit_has_no_read_state(self):

        self.prepare_rows(
            role="admin",
            rows=[
                notification_query_row(
                    total=1,
                    unread=1,
                )
            ],
        )

        result = service.list_collection_notifications(
            ACTOR
        )

        self.assertEqual(
            result["role"], "admin"
        )

        self.assertEqual(
            result["total_notifikasi"], 1
        )

        self.assertIsNone(
            result["jumlah_belum_dibaca"]
        )

        self.assertIsNone(
            result["results"][0]["sudah_dibaca"]
        )

        self.assertIsNone(
            result["results"][0]["waktu_dibaca"]
        )

        self.assertEqual(
            self.cursor.execute.call_args_list[1].args[1],
            [ACTOR, False, 50, 0],
        )

        # Defensive serialization: do not expose a
        # receipt even if an unexpected row contains it.

        item = (
            service.serialize_notification_with_read_state(
                notification_query_row(
                    read_at=NOTIFIED_AT
                )[2:],
                False,
            )
        )

        self.assertIsNone(item["sudah_dibaca"])
        self.assertIsNone(item["waktu_dibaca"])

    def test_read_query_scoped_to_authenticated_actor(self):

        another_actor = (
            "00000000-0000-4000-8000-000000000002"
        )

        for actor, role, read_at, unread in (
            (
                ACTOR,
                "petugas",
                NOTIFIED_AT,
                0,
            ),
            (
                another_actor,
                "pengelola",
                None,
                1,
            ),
        ):

            with self.subTest(actor=actor):

                self.prepare_rows(
                    role=role,
                    rows=[
                        notification_query_row(
                            unread=unread,
                            read_at=read_at,
                        )
                    ],
                )

                result = (
                    service.list_collection_notifications(
                        actor
                    )
                )

                calls = (
                    self.cursor.execute.call_args_list
                )

                self.assertEqual(
                    calls[0].args[1],
                    [actor],
                )

                self.assertEqual(
                    calls[1].args[1],
                    [actor, True, 50, 0],
                )

                self.assertEqual(
                    result["jumlah_belum_dibaca"],
                    unread,
                )

                self.assertIs(
                    result["results"][0]["sudah_dibaca"],
                    read_at is not None,
                )
