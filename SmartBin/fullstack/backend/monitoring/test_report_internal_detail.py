"""Unit test detail laporan internal SmartBin Sprint 7."""

from datetime import datetime, timezone
from uuid import uuid4
from unittest.mock import patch

from django.db import DatabaseError
from django.test import SimpleTestCase

from .role_service import RoleLookupError
from .report_service import ReportStorageError

from .report_internal_service import (
    get_internal_report_detail,
    InternalReportNotFound,
    InternalReportAccessDenied,
    InvalidInternalReportQuery,
)


class InternalReportDetailTests(SimpleTestCase):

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
        self.cursor.fetchone.return_value = None

    def prepare_report(
        self,
        report_id=1,
        role="petugas",
        kategori="sampah_penuh",
        status="menunggu",
        handler=None,
        has_photo=False,
    ):
        self.cursor.fetchone.return_value = (
            report_id,
            1,
            kategori,
            None,
            "Pengujian detail laporan SMARTBIN.",
            role,
            status,
            handler,
            None,
            self.now,
            self.now,
            has_photo,
        )

    def test_admin_access(self):
        scenarios = (
            (1, "petugas", "sampah_penuh", "menunggu"),
            (2, "pengelola", "sensor_rusak", "menunggu"),
            (3, None, "lainnya", "perlu_tinjauan"),
        )

        for report_id, role, kategori, status in scenarios:

            with self.subTest(kategori=kategori):

                self.prepare_report(
                    report_id,
                    role,
                    kategori,
                    status,
                )

                result = get_internal_report_detail(
                    self.user_id,
                    report_id,
                )

                self.assertEqual(result["role"], "admin")

                self.assertEqual(
                    result["report"]["id_laporan"],
                    report_id,
                )

                sql, params = (
                    self.cursor.execute.call_args.args
                )

                self.assertNotIn(
                    "AND assigned_role",
                    sql,
                )

                self.assertEqual(params, [report_id])

    def test_petugas_access(self):
        self.mock_role.return_value = "petugas"

        self.prepare_report()

        result = get_internal_report_detail(
            self.user_id,
            1,
        )

        self.assertEqual(result["role"], "petugas")

        self.assertEqual(
            result["report"]["assigned_role"],
            "petugas",
        )

        sql, params = self.cursor.execute.call_args.args

        self.assertIn("AND assigned_role = %s", sql)
        self.assertEqual(params, [1, "petugas"])

    def test_pengelola_access(self):
        self.mock_role.return_value = "pengelola"

        self.prepare_report(
            2,
            "pengelola",
            "sensor_rusak",
        )

        result = get_internal_report_detail(
            self.user_id,
            2,
        )

        self.assertEqual(result["role"], "pengelola")

        self.assertEqual(
            result["report"]["assigned_role"],
            "pengelola",
        )

        sql, params = self.cursor.execute.call_args.args

        self.assertIn("AND assigned_role = %s", sql)
        self.assertEqual(params, [2, "pengelola"])

    def test_petugas_cross_role_rejected(self):
        self.mock_role.return_value = "petugas"

        self.cursor.fetchone.return_value = None

        for report_id in (2, 3):

            with self.subTest(report_id=report_id):

                with self.assertRaises(
                    InternalReportNotFound
                ):
                    get_internal_report_detail(
                        self.user_id,
                        report_id,
                    )

                sql, params = (
                    self.cursor.execute.call_args.args
                )

                self.assertIn(
                    "AND assigned_role = %s",
                    sql,
                )

                self.assertEqual(
                    params,
                    [report_id, "petugas"],
                )

    def test_pengelola_cross_role_rejected(self):
        self.mock_role.return_value = "pengelola"

        self.cursor.fetchone.return_value = None

        for report_id in (1, 3):

            with self.subTest(report_id=report_id):

                with self.assertRaises(
                    InternalReportNotFound
                ):
                    get_internal_report_detail(
                        self.user_id,
                        report_id,
                    )

                sql, params = (
                    self.cursor.execute.call_args.args
                )

                self.assertIn(
                    "AND assigned_role = %s",
                    sql,
                )

                self.assertEqual(
                    params,
                    [report_id, "pengelola"],
                )

    def test_report_not_found(self):
        self.cursor.fetchone.return_value = None

        with self.assertRaisesMessage(
            InternalReportNotFound,
            "Laporan tidak ditemukan.",
        ):
            get_internal_report_detail(
                self.user_id,
                999999,
            )

    def test_invalid_role_rejected(self):
        for role in (None, "", "warga", "superuser"):

            with self.subTest(role=role):

                self.mock_role.return_value = role

                with self.assertRaises(
                    InternalReportAccessDenied
                ):
                    get_internal_report_detail(
                        self.user_id,
                        1,
                    )

        self.mock_connection.cursor.assert_not_called()

    def test_role_lookup_failure(self):
        self.mock_role.side_effect = RoleLookupError(
            "Simulasi gangguan verifikasi role."
        )

        with self.assertRaises(
            InternalReportAccessDenied
        ):
            get_internal_report_detail(
                self.user_id,
                1,
            )

        self.mock_connection.cursor.assert_not_called()

    def test_invalid_report_id(self):
        for report_id in (
            0, -1, True, False, "1", 1.5, None
        ):

            with self.subTest(report_id=report_id):

                with self.assertRaises(
                    InvalidInternalReportQuery
                ):
                    get_internal_report_detail(
                        self.user_id,
                        report_id,
                    )

        self.mock_role.assert_not_called()
        self.mock_connection.cursor.assert_not_called()

    def test_bigint_boundary(self):
        max_id = 9223372036854775807

        self.prepare_report(report_id=max_id)

        result = get_internal_report_detail(
            self.user_id,
            max_id,
        )

        self.assertEqual(
            result["report"]["id_laporan"],
            max_id,
        )

        self.mock_role.reset_mock()
        self.mock_connection.reset_mock()

        for report_id in (max_id + 1, 10 ** 30):

            with self.subTest(report_id=report_id):

                with self.assertRaises(
                    InvalidInternalReportQuery
                ):
                    get_internal_report_detail(
                        self.user_id,
                        report_id,
                    )

        self.mock_role.assert_not_called()
        self.mock_connection.cursor.assert_not_called()

    def test_response_fields_security(self):
        handler = uuid4()

        self.prepare_report(
            status="diproses",
            handler=handler,
        )

        result = get_internal_report_detail(
            self.user_id,
            1,
        )

        self.assertEqual(
            set(result),
            {"role", "report"},
        )

        report = result["report"]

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
            set(report),
            allowed_fields,
        )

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

    def test_parameterized_sql(self):
        self.mock_role.return_value = "petugas"

        self.prepare_report(report_id=7)

        get_internal_report_detail(
            self.user_id,
            7,
        )

        sql, params = self.cursor.execute.call_args.args

        self.assertIn(
            "FROM public.laporan_warga",
            sql,
        )

        self.assertIn(
            "WHERE id_laporan = %s",
            sql,
        )

        self.assertIn(
            "AND assigned_role = %s",
            sql,
        )

        self.assertIn("LIMIT 1", sql)

        self.assertEqual(
            params,
            [7, "petugas"],
        )

        self.mock_role.assert_called_once_with(
            self.user_id
        )

    def test_database_error(self):
        self.cursor.execute.side_effect = DatabaseError(
            "Simulasi gangguan database laporan."
        )

        with self.assertRaises(ReportStorageError):
            get_internal_report_detail(
                self.user_id,
                1,
            )


    def test_photo_availability(self):
        for has_photo in (True, False):
            with self.subTest(has_photo=has_photo):
                self.prepare_report(has_photo=has_photo)

                result = get_internal_report_detail(
                    self.user_id,
                    1,
                )

                report = result["report"]

                self.assertIs(
                    report["has_photo"],
                    has_photo,
                )

                self.assertNotIn("foto_path", report)
                self.assertNotIn("kode_pelacakan", report)

                sql, _ = self.cursor.execute.call_args.args

                self.assertIn("AS has_photo", sql)
