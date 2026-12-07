"""Unit test pelacakan laporan warga SmartBin Sprint 7."""

from datetime import datetime, timezone
from uuid import uuid4
from unittest.mock import patch

from django.db import DatabaseError
from django.test import SimpleTestCase

from .report_service import (
    get_report_tracking,
    ReportNotFound,
    InvalidTrackingCode,
    ReportStorageError,
)


class ReportTrackingTests(SimpleTestCase):

    def setUp(self):
        self.kode = uuid4()

        self.created_at = datetime.now(timezone.utc)
        self.updated_at = self.created_at

        connection_patch = patch(
            "monitoring.report_service.connection"
        )

        self.mock_connection = connection_patch.start()

        self.addCleanup(connection_patch.stop)

        self.cursor = (
            self.mock_connection.cursor
            .return_value.__enter__.return_value
        )

    def prepare_report(self, status="menunggu"):
        self.cursor.fetchone.return_value = (
            self.kode,
            1,
            "sampah_penuh",
            status,
            self.created_at,
            self.updated_at,
        )

    def test_tracking_valid(self):
        self.prepare_report()

        result = get_report_tracking(str(self.kode))

        self.assertEqual(
            result["kode_pelacakan"],
            str(self.kode),
        )

        self.assertEqual(result["id_tong"], 1)
        self.assertEqual(result["kategori"], "sampah_penuh")
        self.assertEqual(result["status"], "menunggu")

        self.assertEqual(
            result["created_at"],
            self.created_at.isoformat(),
        )

        self.assertEqual(
            result["updated_at"],
            self.updated_at.isoformat(),
        )

    def test_tracking_semua_status(self):
        statuses = (
            "menunggu",
            "perlu_tinjauan",
            "diproses",
            "selesai",
            "ditolak",
        )

        for status in statuses:
            with self.subTest(status=status):
                self.prepare_report(status)

                result = get_report_tracking(self.kode)

                self.assertEqual(result["status"], status)

    def test_tracking_uuid_tidak_valid(self):
        invalid_codes = (
            "",
            "kode-palsu",
            "123",
            None,
            "not-a-uuid",
        )

        for code in invalid_codes:
            with self.subTest(code=code):
                with self.assertRaises(InvalidTrackingCode):
                    get_report_tracking(code)

        self.mock_connection.cursor.assert_not_called()

    def test_tracking_laporan_tidak_ditemukan(self):
        self.cursor.fetchone.return_value = None

        with self.assertRaises(ReportNotFound):
            get_report_tracking(self.kode)

    def test_tracking_database_error(self):
        self.cursor.execute.side_effect = DatabaseError(
            "Simulasi gangguan database"
        )

        with self.assertRaises(ReportStorageError):
            get_report_tracking(self.kode)

    def test_tracking_keamanan_informasi(self):
        self.prepare_report()

        result = get_report_tracking(self.kode)

        allowed_fields = {
            "kode_pelacakan",
            "id_tong",
            "kategori",
            "status",
            "created_at",
            "updated_at",
        }

        self.assertEqual(
            set(result),
            allowed_fields,
        )

    def test_tracking_parameterized_sql(self):
        self.prepare_report()

        get_report_tracking(self.kode)

        self.cursor.execute.assert_called_once()

        sql, params = self.cursor.execute.call_args.args

        self.assertIn(
            "FROM public.laporan_warga",
            sql,
        )

        self.assertIn(
            "WHERE kode_pelacakan = %s",
            sql,
        )

        self.assertEqual(
            params,
            [str(self.kode)],
        )

        self.assertNotIn(str(self.kode), sql)
