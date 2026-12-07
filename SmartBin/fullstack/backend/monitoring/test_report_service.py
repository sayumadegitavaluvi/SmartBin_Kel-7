"""Unit test service laporan warga SmartBin Sprint 7."""

from datetime import datetime, timezone
from uuid import uuid4
from unittest.mock import patch

from django.db import DatabaseError
from django.test import SimpleTestCase

from .report_service import (
    create_report,
    ReportBinNotFound,
    ReportStorageError,
)

from .report_validation import InvalidReportPayload


class ReportServiceTests(SimpleTestCase):

    def setUp(self):
        self.payload = {
            "id_tong": 1,
            "kategori": "sampah_penuh",
            "deskripsi": "Sampah menumpuk dan perlu ditangani.",
        }

        self.kode = uuid4()
        self.created_at = datetime.now(timezone.utc)

        atomic_patch = patch(
            "monitoring.report_service.transaction.atomic"
        )

        connection_patch = patch(
            "monitoring.report_service.connection"
        )

        self.mock_atomic = atomic_patch.start()
        self.mock_connection = connection_patch.start()

        self.addCleanup(atomic_patch.stop)
        self.addCleanup(connection_patch.stop)

        self.cursor = (
            self.mock_connection.cursor
            .return_value.__enter__.return_value
        )

    def check_success(self, kategori, role, status):
        self.cursor.fetchone.side_effect = [
            (1,),
            (
                self.kode,
                1,
                kategori,
                status,
                self.created_at,
            ),
        ]

        payload = {
            **self.payload,
            "kategori": kategori,
        }

        result = create_report(payload)

        self.assertEqual(
            result["kode_pelacakan"],
            str(self.kode),
        )

        self.assertEqual(result["id_tong"], 1)
        self.assertEqual(result["kategori"], kategori)
        self.assertEqual(result["status"], status)

        self.assertEqual(
            result["created_at"],
            self.created_at.isoformat(),
        )

        self.assertEqual(
            self.cursor.execute.call_count,
            2,
        )

        self.mock_atomic.assert_called_once()

        insert_call = self.cursor.execute.call_args_list[1]
        sql, params = insert_call.args

        self.assertIn(
            "INSERT INTO public.laporan_warga",
            sql,
        )

        self.assertEqual(
            params,
            [
                1,
                None,
                kategori,
                self.payload["deskripsi"],
                role,
                status,
            ],
        )

        self.assertNotIn("ditangani_oleh", result)
        self.assertNotIn("assigned_role", result)

    def test_create_report_petugas(self):
        self.check_success(
            "sampah_penuh",
            "petugas",
            "menunggu",
        )

    def test_create_report_pengelola(self):
        self.check_success(
            "sensor_rusak",
            "pengelola",
            "menunggu",
        )

    def test_create_report_perlu_tinjauan(self):
        self.check_success(
            "lainnya",
            None,
            "perlu_tinjauan",
        )

    def test_tong_tidak_ditemukan(self):
        self.cursor.fetchone.return_value = None

        with self.assertRaises(ReportBinNotFound):
            create_report(self.payload)

        self.assertEqual(
            self.cursor.execute.call_count,
            1,
        )

    def test_payload_tidak_valid(self):
        payload = {
            **self.payload,
            "deskripsi": "Pendek",
        }

        with self.assertRaises(InvalidReportPayload):
            create_report(payload)

        self.mock_connection.cursor.assert_not_called()
        self.mock_atomic.assert_not_called()

    def test_manipulasi_field_internal(self):
        payload = {
            **self.payload,
            "assigned_role": "admin",
            "status": "selesai",
        }

        with self.assertRaises(InvalidReportPayload):
            create_report(payload)

        self.mock_connection.cursor.assert_not_called()

    def test_database_error(self):
        self.cursor.execute.side_effect = DatabaseError(
            "Simulasi gangguan database"
        )

        with self.assertRaises(ReportStorageError):
            create_report(self.payload)
