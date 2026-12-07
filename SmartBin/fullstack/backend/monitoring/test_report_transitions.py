"""Unit test transisi status laporan SmartBin Sprint 7."""

from itertools import product

from django.test import SimpleTestCase

from .report_transitions import (
    VALID_REPORT_STATUSES,
    OPERATIONAL_TRANSITIONS,
    ADMIN_REVIEW_TRANSITIONS,
    TERMINAL_REPORT_STATUSES,
    validate_status_transition,
    ReportTransitionAccessDenied,
    InvalidReportTransition,
)


class ReportTransitionTests(SimpleTestCase):

    def test_valid_status_definitions(self):
        self.assertEqual(
            VALID_REPORT_STATUSES,
            {
                "menunggu",
                "perlu_tinjauan",
                "diproses",
                "selesai",
                "ditolak",
            },
        )

        self.assertEqual(
            OPERATIONAL_TRANSITIONS,
            {
                ("menunggu", "diproses"),
                ("diproses", "selesai"),
            },
        )

        self.assertEqual(
            ADMIN_REVIEW_TRANSITIONS,
            {
                ("perlu_tinjauan", "menunggu"),
                ("perlu_tinjauan", "ditolak"),
            },
        )

        self.assertEqual(
            TERMINAL_REPORT_STATUSES,
            {"selesai", "ditolak"},
        )

    def test_petugas_valid_transitions(self):
        for current, target in (
            ("menunggu", "diproses"),
            ("diproses", "selesai"),
        ):
            with self.subTest(current=current, target=target):

                self.assertEqual(
                    validate_status_transition(
                        "petugas",
                        "petugas",
                        current,
                        target,
                    ),
                    target,
                )

    def test_pengelola_valid_transitions(self):
        for current, target in (
            ("menunggu", "diproses"),
            ("diproses", "selesai"),
        ):
            with self.subTest(current=current, target=target):

                self.assertEqual(
                    validate_status_transition(
                        "pengelola",
                        "pengelola",
                        current,
                        target,
                    ),
                    target,
                )

    def test_admin_valid_transitions(self):
        for target in ("menunggu", "ditolak"):

            with self.subTest(target=target):

                self.assertEqual(
                    validate_status_transition(
                        "admin",
                        None,
                        "perlu_tinjauan",
                        target,
                    ),
                    target,
                )

    def test_petugas_cross_role_rejected(self):
        for assigned in ("pengelola", None):

            with self.subTest(assigned=assigned):

                with self.assertRaises(
                    ReportTransitionAccessDenied
                ):
                    validate_status_transition(
                        "petugas",
                        assigned,
                        "menunggu",
                        "diproses",
                    )

    def test_pengelola_cross_role_rejected(self):
        for assigned in ("petugas", None):

            with self.subTest(assigned=assigned):

                with self.assertRaises(
                    ReportTransitionAccessDenied
                ):
                    validate_status_transition(
                        "pengelola",
                        assigned,
                        "menunggu",
                        "diproses",
                    )

    def test_admin_operational_handling_rejected(self):
        for assigned in ("petugas", "pengelola"):

            with self.subTest(assigned=assigned):

                with self.assertRaises(
                    ReportTransitionAccessDenied
                ):
                    validate_status_transition(
                        "admin",
                        assigned,
                        "menunggu",
                        "diproses",
                    )

    def test_invalid_actor_role(self):
        for role in (None, "", "warga", "superuser"):

            with self.subTest(role=role):

                with self.assertRaises(
                    ReportTransitionAccessDenied
                ):
                    validate_status_transition(
                        role,
                        "petugas",
                        "menunggu",
                        "diproses",
                    )

    def test_invalid_status_values(self):
        for invalid in (
            None, "", "pending", "SELESAI",
            True, 123, [], {}
        ):

            with self.subTest(status=invalid):

                with self.assertRaises(
                    InvalidReportTransition
                ):
                    validate_status_transition(
                        "petugas",
                        "petugas",
                        invalid,
                        "diproses",
                    )

                with self.assertRaises(
                    InvalidReportTransition
                ):
                    validate_status_transition(
                        "petugas",
                        "petugas",
                        "menunggu",
                        invalid,
                    )

    def test_status_skipping_rejected(self):
        for role in ("petugas", "pengelola"):

            with self.subTest(role=role):

                with self.assertRaises(
                    InvalidReportTransition
                ):
                    validate_status_transition(
                        role,
                        role,
                        "menunggu",
                        "selesai",
                    )

    def test_same_status_rejected(self):
        for role in ("petugas", "pengelola", "admin"):

            assigned = None if role == "admin" else role

            for status in VALID_REPORT_STATUSES:

                with self.subTest(role=role, status=status):

                    with self.assertRaises(
                        InvalidReportTransition
                    ):
                        validate_status_transition(
                            role,
                            assigned,
                            status,
                            status,
                        )

    def test_terminal_status_protection(self):
        for role in ("petugas", "pengelola", "admin"):

            assigned = None if role == "admin" else role

            for current, target in product(
                TERMINAL_REPORT_STATUSES,
                VALID_REPORT_STATUSES,
            ):

                with self.subTest(
                    role=role,
                    current=current,
                    target=target,
                ):

                    with self.assertRaises(
                        InvalidReportTransition
                    ):
                        validate_status_transition(
                            role,
                            assigned,
                            current,
                            target,
                        )

    def test_complete_operational_transition_matrix(self):
        expected = {
            ("menunggu", "diproses"),
            ("diproses", "selesai"),
        }

        for role in ("petugas", "pengelola"):

            for current, target in product(
                VALID_REPORT_STATUSES,
                repeat=2,
            ):

                with self.subTest(
                    role=role,
                    current=current,
                    target=target,
                ):

                    if (current, target) in expected:

                        self.assertEqual(
                            validate_status_transition(
                                role,
                                role,
                                current,
                                target,
                            ),
                            target,
                        )

                    else:

                        with self.assertRaises(
                            InvalidReportTransition
                        ):
                            validate_status_transition(
                                role,
                                role,
                                current,
                                target,
                            )

    def test_complete_admin_transition_matrix(self):
        expected = {
            ("perlu_tinjauan", "menunggu"),
            ("perlu_tinjauan", "ditolak"),
        }

        for current, target in product(
            VALID_REPORT_STATUSES,
            repeat=2,
        ):

            with self.subTest(
                current=current,
                target=target,
            ):

                if (current, target) in expected:

                    self.assertEqual(
                        validate_status_transition(
                            "admin",
                            None,
                            current,
                            target,
                        ),
                        target,
                    )

                else:

                    with self.assertRaises(
                        InvalidReportTransition
                    ):
                        validate_status_transition(
                            "admin",
                            None,
                            current,
                            target,
                        )
