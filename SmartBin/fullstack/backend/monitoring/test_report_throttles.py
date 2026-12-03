"""Unit tests for SMARTBIN shared database rate limiting."""

from unittest.mock import patch
from uuid import uuid4

from django.db import DatabaseError
from django.test import SimpleTestCase
from django.urls import reverse

from rest_framework.test import APIClient, APIRequestFactory

from .report_throttles import (
    normalize_identity,
    hash_identity,
    ReportSubmitMinuteThrottle,
    ReportSubmitHourThrottle,
    ReportTrackingThrottle,
    RateLimitUnavailable,
)


class ReportThrottleTests(SimpleTestCase):

    def setUp(self):
        self.factory = APIRequestFactory()
        self.request = self.factory.get(
            "/",
            REMOTE_ADDR="192.0.2.10",
        )

    def test_ipv4_normalization(self):
        self.assertEqual(
            normalize_identity("192.0.2.10"),
            "192.0.2.10",
        )

    def test_ipv4_mapped_ipv6(self):
        self.assertEqual(
            normalize_identity("::ffff:192.0.2.10"),
            "192.0.2.10",
        )

    def test_ipv6_prefix_normalization(self):
        self.assertEqual(
            normalize_identity("2001:db8:1:2::1234"),
            "2001:db8:1:2::",
        )

    def test_invalid_identity(self):
        for value in (None, "", "invalid-address"):
            with self.subTest(value=value):
                self.assertEqual(
                    normalize_identity(value),
                    "unknown",
                )

    def test_identity_hash_stability(self):
        first = hash_identity("192.0.2.10")
        second = hash_identity("192.0.2.10")

        self.assertEqual(first, second)
        self.assertRegex(first, r"^[0-9a-f]{64}$")
        self.assertNotEqual(
            first,
            hash_identity("192.0.2.11"),
        )

    def test_throttle_configuration(self):
        scenarios = (
            (
                ReportSubmitMinuteThrottle,
                "report_submit_minute",
                5,
                60,
            ),
            (
                ReportSubmitHourThrottle,
                "report_submit_hour",
                30,
                3600,
            ),
            (
                ReportTrackingThrottle,
                "report_tracking",
                60,
                60,
            ),
        )

        for cls, scope, limit, duration in scenarios:
            with self.subTest(scope=scope):
                self.assertEqual(cls.scope, scope)
                self.assertEqual(cls.limit, limit)
                self.assertEqual(cls.duration, duration)

    @patch(
        "monitoring.report_throttles.consume_rate_limit"
    )
    def test_request_allowed(self, mock_consume):
        mock_consume.return_value = (True, None)

        throttle = ReportSubmitMinuteThrottle()

        self.assertTrue(
            throttle.allow_request(self.request, None)
        )

        self.assertIsNone(throttle.wait())

        mock_consume.assert_called_once_with(
            "report_submit_minute",
            hash_identity("192.0.2.10"),
            5,
            60,
        )

    @patch(
        "monitoring.report_throttles.consume_rate_limit"
    )
    def test_request_blocked(self, mock_consume):
        mock_consume.return_value = (False, 25)

        throttle = ReportSubmitMinuteThrottle()

        self.assertFalse(
            throttle.allow_request(self.request, None)
        )

        self.assertEqual(throttle.wait(), 25)

    @patch(
        "monitoring.report_throttles.consume_rate_limit"
    )
    def test_database_failure_is_fail_closed(
        self,
        mock_consume,
    ):
        mock_consume.side_effect = DatabaseError(
            "Sensitive internal error"
        )

        throttle = ReportSubmitMinuteThrottle()

        with self.assertRaises(
            RateLimitUnavailable
        ) as error:
            throttle.allow_request(
                self.request,
                None,
            )

        self.assertEqual(
            error.exception.status_code,
            503,
        )

        self.assertNotIn(
            "Sensitive internal error",
            str(error.exception.detail),
        )

    def test_forwarded_header_not_trusted(self):
        request = self.factory.get(
            "/",
            REMOTE_ADDR="192.0.2.10",
            HTTP_X_FORWARDED_FOR="198.51.100.20",
        )

        throttle = ReportSubmitMinuteThrottle()

        self.assertEqual(
            throttle.get_ident(request),
            "192.0.2.10",
        )


class ReportThrottleAPITests(SimpleTestCase):

    def setUp(self):
        self.client = APIClient()
        self.submit_url = reverse("report-create")
        self.track_url = reverse(
            "report-track",
            kwargs={"tracking_code": uuid4()},
        )

    @patch("monitoring.report_views.create_report")
    @patch(
        "monitoring.report_throttles.consume_rate_limit"
    )
    def test_submit_rate_limit_response(
        self,
        mock_consume,
        mock_create,
    ):
        mock_consume.return_value = (False, 30)

        response = self.client.post(
            self.submit_url,
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response["Retry-After"], "30")
        mock_create.assert_not_called()

    @patch("monitoring.report_views.get_report_tracking")
    @patch(
        "monitoring.report_throttles.consume_rate_limit"
    )
    def test_tracking_rate_limit_response(
        self,
        mock_consume,
        mock_tracking,
    ):
        mock_consume.return_value = (False, 20)

        response = self.client.get(self.track_url)

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response["Retry-After"], "20")
        mock_tracking.assert_not_called()

    @patch("monitoring.report_views.create_report")
    @patch(
        "monitoring.report_throttles.consume_rate_limit"
    )
    def test_submit_database_failure(
        self,
        mock_consume,
        mock_create,
    ):
        mock_consume.side_effect = DatabaseError(
            "Sensitive database error"
        )

        response = self.client.post(
            self.submit_url,
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 503)

        self.assertNotIn(
            "Sensitive database error",
            str(response.data),
        )

        mock_create.assert_not_called()

    @patch("monitoring.report_views.get_report_tracking")
    @patch(
        "monitoring.report_throttles.consume_rate_limit"
    )
    def test_tracking_database_failure(
        self,
        mock_consume,
        mock_tracking,
    ):
        mock_consume.side_effect = DatabaseError(
            "Sensitive database error"
        )

        response = self.client.get(self.track_url)

        self.assertEqual(response.status_code, 503)

        self.assertNotIn(
            "Sensitive database error",
            str(response.data),
        )

        mock_tracking.assert_not_called()
