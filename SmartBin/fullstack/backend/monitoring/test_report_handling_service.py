"""Unit test penanganan laporan SmartBin Sprint 7."""

from datetime import datetime, timezone
from uuid import uuid4
from unittest.mock import patch

from django.db import DatabaseError
from django.test import SimpleTestCase

from .report_service import ReportStorageError

from .report_internal_service import (
    InternalReportAccessDenied,
    InternalReportNotFound,
    InvalidInternalReportQuery,
)

from .report_handling_validation import (
    InvalidReportHandlingPayload,
)

from .report_transitions import (
    InvalidReportTransition,
)

from .report_handling_service import (
    handle_operational_report,
    review_internal_report,
)


class ReportHandlingServiceTests(SimpleTestCase):

    def setUp(self):
        self.user_id = str(uuid4())
        self.other_user_id = str(uuid4())
        self.report_id = 1
        self.now = datetime.now(timezone.utc)

        self.note = (
            "Laporan telah diperiksa dan ditangani."
        )

        connection_patch = patch(
            "monitoring.report_handling_service.connection"
        )

        transaction_patch = patch(
            "monitoring.report_handling_service."
            "transaction.atomic"
        )

        self.mock_connection = connection_patch.start()
        self.mock_atomic = transaction_patch.start()

        self.addCleanup(connection_patch.stop)
        self.addCleanup(transaction_patch.stop)

        self.cursor = (
            self.mock_connection.cursor
            .return_value.__enter__.return_value
        )

        self.cursor.fetchall.return_value = [
            ("petugas",),
        ]

    def report_row(
        self,
        kategori="sampah_penuh",
        kategori_penanganan=None,
        assigned_role="petugas",
        status="diproses",
        handler=None,
        note=None,
    ):
        return (
            self.report_id,
            1,
            kategori,
            kategori_penanganan,
            "Pengujian penanganan SMARTBIN.",
            assigned_role,
            status,
            handler,
            note,
            self.now,
            self.now,
        )

    def prepare_operational(
        self,
        role="petugas",
        current="menunggu",
        target="diproses",
        handler=None,
        note=None,
    ):
        self.cursor.fetchall.return_value = [
            (role,),
        ]

        kategori = (
            "sampah_penuh"
            if role == "petugas"
            else "sensor_rusak"
        )

        self.cursor.fetchone.side_effect = [
            (role, current, handler),
            self.report_row(
                kategori=kategori,
                assigned_role=role,
                status=target,
                handler=self.user_id,
                note=note,
            ),
        ]

    def prepare_review(
        self,
        category=None,
        assigned_role=None,
        status="menunggu",
    ):
        self.cursor.fetchall.return_value = [
            ("admin",),
        ]

        handler = (
            self.user_id
            if status == "ditolak"
            else None
        )

        self.cursor.fetchone.side_effect = [
            ("lainnya", None, "perlu_tinjauan"),
            self.report_row(
                kategori="lainnya",
                kategori_penanganan=category,
                assigned_role=assigned_role,
                status=status,
                handler=handler,
                note=self.note,
            ),
        ]

    def assert_no_update(self):
        for call in self.cursor.execute.call_args_list:

            sql = call.args[0].strip().upper()

            self.assertFalse(
                sql.startswith("UPDATE"),
                "UPDATE tidak boleh dijalankan.",
            )

    def test_petugas_start(self):
        self.prepare_operational()

        result = handle_operational_report(
            self.user_id,
            self.report_id,
            {"status": "diproses"},
        )

        self.assertEqual(result["role"], "petugas")

        self.assertEqual(
            result["report"]["status"],
            "diproses",
        )

        self.assertEqual(
            result["report"]["ditangani_oleh"],
            self.user_id,
        )

        sql, params = self.cursor.execute.call_args.args

        self.assertIn("COALESCE", sql)

        self.assertEqual(
            params,
            [
                "diproses",
                self.user_id,
                None,
                self.report_id,
                "petugas",
                "menunggu",
            ],
        )

    def test_pengelola_start(self):
        self.prepare_operational(
            role="pengelola",
        )

        result = handle_operational_report(
            self.user_id,
            self.report_id,
            {"status": "diproses"},
        )

        self.assertEqual(
            result["role"],
            "pengelola",
        )

        self.assertEqual(
            result["report"]["status"],
            "diproses",
        )

        self.assertEqual(
            result["report"]["assigned_role"],
            "pengelola",
        )

    def test_original_handler_completion(self):
        self.prepare_operational(
            current="diproses",
            target="selesai",
            handler=self.user_id,
            note=self.note,
        )

        result = handle_operational_report(
            self.user_id,
            self.report_id,
            {
                "status": "selesai",
                "catatan_penanganan": self.note,
            },
        )

        self.assertEqual(
            result["report"]["status"],
            "selesai",
        )

        self.assertEqual(
            result["report"]["catatan_penanganan"],
            self.note,
        )

        sql, params = self.cursor.execute.call_args.args

        self.assertEqual(
            params,
            [
                "selesai",
                self.user_id,
                self.note,
                self.report_id,
                "petugas",
                "diproses",
            ],
        )

    def test_handler_takeover_rejected(self):
        self.cursor.fetchone.return_value = (
            "petugas",
            "diproses",
            self.other_user_id,
        )

        with self.assertRaises(
            InternalReportAccessDenied
        ):
            handle_operational_report(
                self.user_id,
                self.report_id,
                {
                    "status": "selesai",
                    "catatan_penanganan": self.note,
                },
            )

        self.assert_no_update()

    def test_missing_handler_rejected(self):
        self.cursor.fetchone.return_value = (
            "petugas",
            "diproses",
            None,
        )

        with self.assertRaises(
            InternalReportAccessDenied
        ):
            handle_operational_report(
                self.user_id,
                self.report_id,
                {
                    "status": "selesai",
                    "catatan_penanganan": self.note,
                },
            )

        self.assert_no_update()

    def test_cross_role_access_rejected(self):
        self.cursor.fetchone.return_value = None

        with self.assertRaises(
            InternalReportNotFound
        ):
            handle_operational_report(
                self.user_id,
                self.report_id,
                {"status": "diproses"},
            )

        sql, params = self.cursor.execute.call_args.args

        self.assertIn("AND assigned_role = %s", sql)

        self.assertEqual(
            params,
            [self.report_id, "petugas"],
        )

        self.assert_no_update()

    def test_admin_operational_access_rejected(self):
        self.cursor.fetchall.return_value = [
            ("admin",),
        ]

        with self.assertRaises(
            InternalReportAccessDenied
        ):
            handle_operational_report(
                self.user_id,
                self.report_id,
                {"status": "diproses"},
            )

        self.cursor.fetchone.assert_not_called()
        self.assert_no_update()

    def test_invalid_status_transition(self):
        self.cursor.fetchone.return_value = (
            "petugas",
            "menunggu",
            None,
        )

        with self.assertRaises(
            InvalidReportTransition
        ):
            handle_operational_report(
                self.user_id,
                self.report_id,
                {
                    "status": "selesai",
                    "catatan_penanganan": self.note,
                },
            )

        self.assert_no_update()

    def test_terminal_status_protection(self):
        for current in ("selesai", "ditolak"):

            with self.subTest(current=current):

                self.cursor.fetchone.return_value = (
                    "petugas",
                    current,
                    self.user_id,
                )

                with self.assertRaises(
                    InvalidReportTransition
                ):
                    handle_operational_report(
                        self.user_id,
                        self.report_id,
                        {"status": "diproses"},
                    )

        self.assert_no_update()

    def test_admin_route_to_petugas(self):
        self.prepare_review(
            category="sampah_penuh",
            assigned_role="petugas",
        )

        result = review_internal_report(
            self.user_id,
            self.report_id,
            {
                "status": "menunggu",
                "kategori_penanganan": "sampah_penuh",
                "catatan_penanganan": self.note,
            },
        )

        self.assertEqual(
            result["report"]["assigned_role"],
            "petugas",
        )

        self.assertEqual(
            result["report"]["kategori"],
            "lainnya",
        )

        self.assertIsNone(
            result["report"]["ditangani_oleh"]
        )

        sql, params = self.cursor.execute.call_args.args

        self.assertEqual(
            params,
            [
                "menunggu",
                "sampah_penuh",
                "petugas",
                None,
                self.note,
                self.report_id,
                "perlu_tinjauan",
            ],
        )

    def test_admin_route_to_pengelola(self):
        self.prepare_review(
            category="sensor_rusak",
            assigned_role="pengelola",
        )

        result = review_internal_report(
            self.user_id,
            self.report_id,
            {
                "status": "menunggu",
                "kategori_penanganan": "sensor_rusak",
                "catatan_penanganan": self.note,
            },
        )

        self.assertEqual(
            result["report"]["assigned_role"],
            "pengelola",
        )

        self.assertEqual(
            result["report"]["status"],
            "menunggu",
        )

        self.assertIsNone(
            result["report"]["ditangani_oleh"]
        )

    def test_admin_report_rejection(self):
        self.prepare_review(status="ditolak")

        result = review_internal_report(
            self.user_id,
            self.report_id,
            {
                "status": "ditolak",
                "catatan_penanganan": self.note,
            },
        )

        report = result["report"]

        self.assertEqual(report["status"], "ditolak")
        self.assertIsNone(report["assigned_role"])
        self.assertIsNone(report["kategori_penanganan"])

        self.assertEqual(
            report["ditangani_oleh"],
            self.user_id,
        )

        sql, params = self.cursor.execute.call_args.args

        self.assertEqual(
            params,
            [
                "ditolak",
                None,
                None,
                self.user_id,
                self.note,
                self.report_id,
                "perlu_tinjauan",
            ],
        )

    def test_operational_review_rejected(self):
        for role in ("petugas", "pengelola"):

            with self.subTest(role=role):

                self.cursor.fetchall.return_value = [
                    (role,),
                ]

                with self.assertRaises(
                    InternalReportAccessDenied
                ):
                    review_internal_report(
                        self.user_id,
                        self.report_id,
                        {
                            "status": "ditolak",
                            "catatan_penanganan": self.note,
                        },
                    )

        self.cursor.fetchone.assert_not_called()
        self.assert_no_update()

    def test_admin_invalid_original_category(self):
        self.cursor.fetchall.return_value = [
            ("admin",),
        ]

        self.cursor.fetchone.return_value = (
            "sampah_penuh",
            "petugas",
            "menunggu",
        )

        with self.assertRaises(
            InternalReportAccessDenied
        ):
            review_internal_report(
                self.user_id,
                self.report_id,
                {
                    "status": "ditolak",
                    "catatan_penanganan": self.note,
                },
            )

        self.assert_no_update()

    def test_admin_duplicate_review_rejected(self):
        self.cursor.fetchall.return_value = [
            ("admin",),
        ]

        self.cursor.fetchone.return_value = (
            "lainnya",
            "pengelola",
            "menunggu",
        )

        with self.assertRaises(
            InternalReportAccessDenied
        ):
            review_internal_report(
                self.user_id,
                self.report_id,
                {
                    "status": "ditolak",
                    "catatan_penanganan": self.note,
                },
            )

        self.assert_no_update()

    def test_admin_report_not_found(self):
        self.cursor.fetchall.return_value = [
            ("admin",),
        ]

        self.cursor.fetchone.return_value = None

        with self.assertRaises(
            InternalReportNotFound
        ):
            review_internal_report(
                self.user_id,
                self.report_id,
                {
                    "status": "ditolak",
                    "catatan_penanganan": self.note,
                },
            )

        self.assert_no_update()

    def test_invalid_role_rejected(self):
        for rows in (
            [],
            [("warga",)],
            [(None,)],
            [("petugas",), ("admin",)],
        ):

            with self.subTest(rows=rows):

                self.cursor.fetchall.return_value = rows

                with self.assertRaises(
                    InternalReportAccessDenied
                ):
                    handle_operational_report(
                        self.user_id,
                        self.report_id,
                        {"status": "diproses"},
                    )

        self.cursor.fetchone.assert_not_called()
        self.assert_no_update()

    def test_invalid_actor_identity(self):
        for user_id in (
            None, "", "fake-user", 123
        ):

            with self.subTest(user_id=user_id):

                with self.assertRaises(
                    InternalReportAccessDenied
                ):
                    handle_operational_report(
                        user_id,
                        self.report_id,
                        {"status": "diproses"},
                    )

        self.mock_atomic.assert_not_called()
        self.mock_connection.cursor.assert_not_called()

    def test_invalid_report_id(self):
        for report_id in (
            0, -1, True, "1", None,
            9223372036854775808,
        ):

            with self.subTest(report_id=report_id):

                with self.assertRaises(
                    InvalidInternalReportQuery
                ):
                    handle_operational_report(
                        self.user_id,
                        report_id,
                        {"status": "diproses"},
                    )

        self.mock_atomic.assert_not_called()
        self.mock_connection.cursor.assert_not_called()

    def test_payload_manipulation_rejected(self):
        for field in (
            "assigned_role",
            "ditangani_oleh",
            "user_id",
            "kode_pelacakan",
        ):

            with self.subTest(field=field):

                with self.assertRaises(
                    InvalidReportHandlingPayload
                ):
                    handle_operational_report(
                        self.user_id,
                        self.report_id,
                        {
                            "status": "diproses",
                            field: "manipulasi",
                        },
                    )

                with self.assertRaises(
                    InvalidReportHandlingPayload
                ):
                    review_internal_report(
                        self.user_id,
                        self.report_id,
                        {
                            "status": "ditolak",
                            "catatan_penanganan": self.note,
                            field: "manipulasi",
                        },
                    )

        self.mock_atomic.assert_not_called()
        self.mock_connection.cursor.assert_not_called()

    def test_atomic_transaction_and_locking(self):
        self.prepare_operational()

        handle_operational_report(
            self.user_id,
            self.report_id,
            {"status": "diproses"},
        )

        self.mock_atomic.assert_called_once_with()

        atomic_context = self.mock_atomic.return_value

        atomic_context.__enter__.assert_called_once()

        atomic_context.__exit__.assert_called_once_with(
            None, None, None
        )

        calls = self.cursor.execute.call_args_list

        self.assertEqual(len(calls), 3)

        role_sql, role_params = calls[0].args
        report_sql, report_params = calls[1].args
        update_sql, update_params = calls[2].args

        self.assertIn("public.user_roles", role_sql)
        self.assertIn("FOR SHARE", role_sql)

        self.assertEqual(
            role_params,
            [self.user_id],
        )

        self.assertIn("FOR UPDATE", report_sql)
        self.assertIn("AND assigned_role = %s", report_sql)

        self.assertEqual(
            report_params,
            [self.report_id, "petugas"],
        )

        self.assertIn("UPDATE public.laporan_warga", update_sql)
        self.assertIn("AND status = %s", update_sql)
        self.assertIn("RETURNING", update_sql)

        self.assertEqual(
            update_params[-1],
            "menunggu",
        )

    def test_conditional_update_failure(self):
        self.cursor.fetchone.side_effect = [
            ("petugas", "menunggu", None),
            None,
        ]

        with self.assertRaises(
            InvalidReportTransition
        ):
            handle_operational_report(
                self.user_id,
                self.report_id,
                {"status": "diproses"},
            )

        exit_args = (
            self.mock_atomic.return_value
            .__exit__.call_args.args
        )

        self.assertIs(
            exit_args[0],
            InvalidReportTransition,
        )

    def test_operational_database_error(self):
        self.cursor.execute.side_effect = DatabaseError(
            "Simulasi detail internal database."
        )

        with self.assertRaisesMessage(
            ReportStorageError,
            "Penanganan laporan sementara tidak tersedia.",
        ):
            handle_operational_report(
                self.user_id,
                self.report_id,
                {"status": "diproses"},
            )

    def test_review_database_error(self):
        self.cursor.execute.side_effect = DatabaseError(
            "Simulasi detail internal database."
        )

        with self.assertRaisesMessage(
            ReportStorageError,
            "Peninjauan laporan sementara tidak tersedia.",
        ):
            review_internal_report(
                self.user_id,
                self.report_id,
                {
                    "status": "ditolak",
                    "catatan_penanganan": self.note,
                },
            )

    def test_response_fields_security(self):
        self.prepare_operational()

        result = handle_operational_report(
            self.user_id,
            self.report_id,
            {"status": "diproses"},
        )

        self.assertEqual(
            set(result),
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
        }

        self.assertEqual(
            set(result["report"]),
            allowed_fields,
        )

        self.assertEqual(
            result["report"]["created_at"],
            self.now.isoformat(),
        )

        self.assertEqual(
            result["report"]["updated_at"],
            self.now.isoformat(),
        )
