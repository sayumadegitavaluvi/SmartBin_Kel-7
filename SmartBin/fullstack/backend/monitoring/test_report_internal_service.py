"""Unit test daftar laporan internal SmartBin Sprint 7."""

from datetime import datetime, timezone
from uuid import uuid4
from unittest.mock import patch

from django.db import DatabaseError
from django.test import SimpleTestCase

from .role_service import RoleLookupError
from .report_service import ReportStorageError

from .report_internal_service import (
    list_internal_reports,
    InternalReportAccessDenied,
    InvalidInternalReportQuery,
)


class InternalReportServiceTests(SimpleTestCase):

    def setUp(self):
        self.user_id = str(uuid4())
        self.now = datetime.now(timezone.utc)

        role_patch = patch(
            "monitoring.report_internal_service.get_internal_role"
        )

        connection_patch = patch(
            "monitoring.report_internal_service.connection"
        )

        self.mock_role = role_patch.start()
        self.mock_connection = connection_patch.start()

        self.addCleanup(role_patch.stop)
        self.addCleanup(connection_patch.stop)

        self.cursor = (
            self.mock_connection.cursor
            .return_value.__enter__.return_value
        )

        self.mock_role.return_value = "admin"
        self.cursor.fetchall.return_value = []

    def report_row(
        self,
        report_id=1,
        role="petugas",
        kategori="sampah_penuh",
        status="menunggu",
        handler=None,
    ):
        return (
            report_id,
            1,
            kategori,
            None,
            "Pengujian laporan internal SMARTBIN.",
            role,
            status,
            handler,
            None,
            self.now,
            self.now,
        )

    def test_admin_access(self):
        self.mock_role.return_value = "admin"

        self.cursor.fetchall.return_value = [
            self.report_row(1),
            self.report_row(
                2,
                "pengelola",
                "sensor_rusak",
            ),
            self.report_row(
                3,
                None,
                "lainnya",
                "perlu_tinjauan",
            ),
        ]

        result = list_internal_reports(self.user_id)

        self.assertEqual(result["role"], "admin")
        self.assertEqual(result["jumlah_laporan"], 3)

        sql, params = self.cursor.execute.call_args.args

        self.assertNotIn("WHERE assigned_role", sql)
        self.assertEqual(params, [51, 0])

        self.mock_role.assert_called_once_with(
            self.user_id
        )

    def test_petugas_role_scope(self):
        self.mock_role.return_value = "petugas"

        self.cursor.fetchall.return_value = [
            self.report_row(1, "petugas"),
        ]

        result = list_internal_reports(self.user_id)

        sql, params = self.cursor.execute.call_args.args

        self.assertIn(
            "WHERE assigned_role = %s",
            sql,
        )

        self.assertEqual(
            params,
            ["petugas", 51, 0],
        )

        self.assertEqual(result["role"], "petugas")
        self.assertEqual(result["jumlah_laporan"], 1)

    def test_pengelola_role_scope(self):
        self.mock_role.return_value = "pengelola"

        self.cursor.fetchall.return_value = [
            self.report_row(
                2,
                "pengelola",
                "sensor_rusak",
            ),
        ]

        result = list_internal_reports(self.user_id)

        sql, params = self.cursor.execute.call_args.args

        self.assertIn(
            "WHERE assigned_role = %s",
            sql,
        )

        self.assertEqual(
            params,
            ["pengelola", 51, 0],
        )

        self.assertEqual(result["role"], "pengelola")
        self.assertEqual(result["jumlah_laporan"], 1)

    def test_invalid_role_rejected(self):
        for role in (None, "", "warga", "superuser"):

            with self.subTest(role=role):

                self.mock_role.return_value = role

                with self.assertRaises(
                    InternalReportAccessDenied
                ):
                    list_internal_reports(self.user_id)

        self.mock_connection.cursor.assert_not_called()

    def test_role_lookup_failure(self):
        self.mock_role.side_effect = RoleLookupError(
            "Simulasi gangguan role database."
        )

        with self.assertRaises(
            InternalReportAccessDenied
        ):
            list_internal_reports(self.user_id)

        self.mock_connection.cursor.assert_not_called()

    def test_invalid_limit(self):
        for limit in (
            0, -1, 101, True, "50", 2.5, None
        ):

            with self.subTest(limit=limit):

                with self.assertRaises(
                    InvalidInternalReportQuery
                ):
                    list_internal_reports(
                        self.user_id,
                        limit=limit,
                    )

        self.mock_role.assert_not_called()
        self.mock_connection.cursor.assert_not_called()

    def test_invalid_offset(self):
        for offset in (
            -1, 1000001, True, "0", 1.5, None
        ):

            with self.subTest(offset=offset):

                with self.assertRaises(
                    InvalidInternalReportQuery
                ):
                    list_internal_reports(
                        self.user_id,
                        offset=offset,
                    )

        self.mock_role.assert_not_called()
        self.mock_connection.cursor.assert_not_called()

    def test_empty_report_list(self):
        self.cursor.fetchall.return_value = []

        result = list_internal_reports(self.user_id)

        self.assertEqual(result["jumlah_laporan"], 0)
        self.assertEqual(result["results"], [])
        self.assertFalse(result["has_more"])

    def test_pagination(self):
        self.cursor.fetchall.return_value = [
            self.report_row(3),
            self.report_row(2),
            self.report_row(1),
        ]

        result = list_internal_reports(
            self.user_id,
            limit=2,
            offset=5,
        )

        self.assertEqual(result["jumlah_laporan"], 2)
        self.assertEqual(result["limit"], 2)
        self.assertEqual(result["offset"], 5)
        self.assertTrue(result["has_more"])

        self.assertEqual(
            [row["id_laporan"] for row in result["results"]],
            [3, 2],
        )

        sql, params = self.cursor.execute.call_args.args

        self.assertEqual(params, [3, 5])

        self.cursor.fetchall.return_value = [
            self.report_row(1),
        ]

        result = list_internal_reports(
            self.user_id,
            limit=2,
        )

        self.assertFalse(result["has_more"])

    def test_response_fields_security(self):
        handler = uuid4()

        self.cursor.fetchall.return_value = [
            self.report_row(
                handler=handler,
                status="diproses",
            ),
        ]

        result = list_internal_reports(self.user_id)

        report = result["results"][0]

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

        self.assertEqual(set(report), allowed_fields)

        self.assertEqual(
            report["ditangani_oleh"],
            str(handler),
        )

        self.assertEqual(
            report["created_at"],
            self.now.isoformat(),
        )

        self.assertEqual(
            report["updated_at"],
            self.now.isoformat(),
        )

    def test_parameterized_sql_and_ordering(self):
        self.mock_role.return_value = "petugas"

        list_internal_reports(
            self.user_id,
            limit=10,
            offset=20,
        )

        sql, params = self.cursor.execute.call_args.args

        self.assertIn(
            "FROM public.laporan_warga",
            sql,
        )

        self.assertIn(
            "WHERE assigned_role = %s",
            sql,
        )

        self.assertIn(
            "ORDER BY created_at DESC, id_laporan DESC",
            sql,
        )

        self.assertIn(
            "LIMIT %s OFFSET %s",
            sql,
        )

        self.assertEqual(
            params,
            ["petugas", 11, 20],
        )

    def test_database_error(self):
        self.cursor.execute.side_effect = DatabaseError(
            "Simulasi gangguan database laporan."
        )

        with self.assertRaises(ReportStorageError):
            list_internal_reports(self.user_id)
