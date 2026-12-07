"""Unit test validasi penanganan laporan SmartBin Sprint 7."""

from django.test import SimpleTestCase

from .report_handling_validation import (
    validate_handling_note,
    validate_operational_payload,
    validate_admin_review_payload,
    InvalidReportHandlingPayload,
)


class ReportHandlingValidationTests(SimpleTestCase):

    def setUp(self):
        self.note = (
            "Laporan telah diperiksa dan ditangani."
        )

    def test_start_without_note(self):
        for payload in (
            {"status": "diproses"},
            {
                "status": "diproses",
                "catatan_penanganan": None,
            },
            {
                "status": "diproses",
                "catatan_penanganan": "   ",
            },
        ):

            with self.subTest(payload=payload):

                result = validate_operational_payload(
                    payload
                )

                self.assertEqual(
                    result,
                    {
                        "status": "diproses",
                        "catatan_penanganan": None,
                    },
                )

    def test_start_with_note(self):
        result = validate_operational_payload({
            "status": "diproses",
            "catatan_penanganan": self.note,
        })

        self.assertEqual(
            result["status"],
            "diproses",
        )

        self.assertEqual(
            result["catatan_penanganan"],
            self.note,
        )

    def test_complete_with_note(self):
        result = validate_operational_payload({
            "status": "selesai",
            "catatan_penanganan": (
                "  " + self.note + "  "
            ),
        })

        self.assertEqual(
            result["status"],
            "selesai",
        )

        self.assertEqual(
            result["catatan_penanganan"],
            self.note,
        )

    def test_complete_without_note(self):
        for note in (None, "", "   "):

            with self.subTest(note=note):

                with self.assertRaises(
                    InvalidReportHandlingPayload
                ):
                    validate_operational_payload({
                        "status": "selesai",
                        "catatan_penanganan": note,
                    })

        with self.assertRaises(
            InvalidReportHandlingPayload
        ):
            validate_operational_payload({
                "status": "selesai",
            })

    def test_invalid_payload_structure(self):
        for validator in (
            validate_operational_payload,
            validate_admin_review_payload,
        ):

            for payload in (
                None, [], "payload", 123, True
            ):

                with self.subTest(
                    validator=validator.__name__,
                    payload=payload,
                ):

                    with self.assertRaises(
                        InvalidReportHandlingPayload
                    ):
                        validator(payload)

    def test_invalid_operational_status(self):
        for status in (
            None,
            "",
            "menunggu",
            "perlu_tinjauan",
            "ditolak",
            "SELESAI",
            True,
            [],
            {},
        ):

            with self.subTest(status=status):

                with self.assertRaises(
                    InvalidReportHandlingPayload
                ):
                    validate_operational_payload({
                        "status": status,
                        "catatan_penanganan": self.note,
                    })

    def test_invalid_note_type(self):
        for note in (123, True, [], {}):

            with self.subTest(note=note):

                with self.assertRaises(
                    InvalidReportHandlingPayload
                ):
                    validate_handling_note(note)

    def test_note_length_boundary(self):
        for length in (10, 1000):

            with self.subTest(length=length):

                result = validate_handling_note(
                    "a" * length,
                    required=True,
                )

                self.assertEqual(
                    len(result),
                    length,
                )

        for length in (1, 9, 1001, 2000):

            with self.subTest(length=length):

                with self.assertRaises(
                    InvalidReportHandlingPayload
                ):
                    validate_handling_note(
                        "a" * length,
                        required=True,
                    )

    def test_nul_character_rejected(self):
        notes = (
            chr(0) + self.note,
            self.note + chr(0),
            "Catatan" + chr(0) + "penanganan.",
        )

        for note in notes:

            with self.subTest(note=repr(note)):

                with self.assertRaises(
                    InvalidReportHandlingPayload
                ):
                    validate_handling_note(note)

        with self.assertRaises(
            InvalidReportHandlingPayload
        ):
            validate_operational_payload({
                "status": "diproses",
                "catatan_penanganan": (
                    self.note + chr(0)
                ),
            })

        with self.assertRaises(
            InvalidReportHandlingPayload
        ):
            validate_admin_review_payload({
                "status": "ditolak",
                "catatan_penanganan": (
                    self.note + chr(0)
                ),
            })

    def test_invalid_unicode_rejected(self):
        for codepoint in (
            0xD800,
            0xDFFF,
        ):

            with self.subTest(codepoint=codepoint):

                with self.assertRaises(
                    InvalidReportHandlingPayload
                ):
                    validate_handling_note(
                        self.note + chr(codepoint)
                    )

    def test_literal_text_distinction(self):
        note = self.note + chr(92) + "x00"

        self.assertNotIn(chr(0), note)

        self.assertEqual(
            validate_handling_note(note),
            note,
        )

    def test_operational_field_manipulation(self):
        forbidden_fields = (
            "assigned_role",
            "ditangani_oleh",
            "user_id",
            "role",
            "id_laporan",
            "id_tong",
            "kategori",
            "kategori_penanganan",
            "kode_pelacakan",
            "created_at",
            "updated_at",
            "foto_path",
        )

        for field in forbidden_fields:

            with self.subTest(field=field):

                with self.assertRaises(
                    InvalidReportHandlingPayload
                ):
                    validate_operational_payload({
                        "status": "diproses",
                        field: "manipulasi",
                    })

    def test_admin_category_routing(self):
        expected = {
            "sampah_penuh": "petugas",
            "belum_diangkut": "petugas",
            "berserakan": "petugas",
            "sensor_rusak": "pengelola",
            "tong_rusak": "pengelola",
        }

        for category, role in expected.items():

            with self.subTest(category=category):

                result = validate_admin_review_payload({
                    "status": "menunggu",
                    "kategori_penanganan": category,
                    "catatan_penanganan": self.note,
                })

                self.assertEqual(
                    result["status"],
                    "menunggu",
                )

                self.assertEqual(
                    result["assigned_role"],
                    role,
                )

                self.assertEqual(
                    result["kategori_penanganan"],
                    category,
                )

    def test_admin_report_rejection(self):
        result = validate_admin_review_payload({
            "status": "ditolak",
            "catatan_penanganan": self.note,
        })

        self.assertEqual(
            result,
            {
                "status": "ditolak",
                "kategori_penanganan": None,
                "assigned_role": None,
                "catatan_penanganan": self.note,
            },
        )

    def test_invalid_admin_status(self):
        for status in (
            None,
            "",
            "diproses",
            "selesai",
            "perlu_tinjauan",
            True,
            [],
            {},
        ):

            with self.subTest(status=status):

                with self.assertRaises(
                    InvalidReportHandlingPayload
                ):
                    validate_admin_review_payload({
                        "status": status,
                        "catatan_penanganan": self.note,
                    })

    def test_admin_note_required(self):
        for status in ("menunggu", "ditolak"):

            for note in (None, "", "   "):

                with self.subTest(
                    status=status,
                    note=note,
                ):

                    payload = {
                        "status": status,
                        "catatan_penanganan": note,
                    }

                    if status == "menunggu":
                        payload[
                            "kategori_penanganan"
                        ] = "sensor_rusak"

                    with self.assertRaises(
                        InvalidReportHandlingPayload
                    ):
                        validate_admin_review_payload(
                            payload
                        )

    def test_invalid_admin_category(self):
        for category in (
            None,
            "",
            "kategori_palsu",
            "lainnya",
            "masalah_aplikasi",
            True,
            123,
            [],
            {},
        ):

            with self.subTest(category=category):

                with self.assertRaises(
                    InvalidReportHandlingPayload
                ):
                    validate_admin_review_payload({
                        "status": "menunggu",
                        "kategori_penanganan": category,
                        "catatan_penanganan": self.note,
                    })

        with self.assertRaises(
            InvalidReportHandlingPayload
        ):
            validate_admin_review_payload({
                "status": "menunggu",
                "catatan_penanganan": self.note,
            })

    def test_rejected_report_category_forbidden(self):
        for category in (
            None,
            "",
            "sensor_rusak",
            "sampah_penuh",
        ):

            with self.subTest(category=category):

                with self.assertRaises(
                    InvalidReportHandlingPayload
                ):
                    validate_admin_review_payload({
                        "status": "ditolak",
                        "kategori_penanganan": category,
                        "catatan_penanganan": self.note,
                    })

    def test_admin_field_manipulation(self):
        forbidden_fields = (
            "assigned_role",
            "ditangani_oleh",
            "user_id",
            "role",
            "id_laporan",
            "id_tong",
            "kategori",
            "kode_pelacakan",
            "created_at",
            "updated_at",
            "foto_path",
        )

        for field in forbidden_fields:

            with self.subTest(field=field):

                with self.assertRaises(
                    InvalidReportHandlingPayload
                ):
                    validate_admin_review_payload({
                        "status": "menunggu",
                        "kategori_penanganan": (
                            "sensor_rusak"
                        ),
                        "catatan_penanganan": self.note,
                        field: "manipulasi",
                    })

    def test_validated_response_fields(self):
        operational = validate_operational_payload({
            "status": "diproses",
        })

        self.assertEqual(
            set(operational),
            {
                "status",
                "catatan_penanganan",
            },
        )

        review = validate_admin_review_payload({
            "status": "menunggu",
            "kategori_penanganan": "sensor_rusak",
            "catatan_penanganan": self.note,
        })

        self.assertEqual(
            set(review),
            {
                "status",
                "kategori_penanganan",
                "assigned_role",
                "catatan_penanganan",
            },
        )
