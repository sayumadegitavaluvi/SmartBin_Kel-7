"""Shared PostgreSQL rate limiting for SmartBin public reports."""

import hashlib
import hmac
import ipaddress
import logging
import math

from datetime import timedelta

from django.conf import settings
from django.db import connection, DatabaseError

from rest_framework.exceptions import APIException
from rest_framework.throttling import BaseThrottle


logger = logging.getLogger(__name__)


class RateLimitUnavailable(APIException):
    status_code = 503
    default_detail = (
        "Layanan laporan sementara tidak tersedia. "
        "Silakan coba kembali nanti."
    )
    default_code = "rate_limit_unavailable"


def normalize_identity(value):
    try:
        address = ipaddress.ip_address(value)

        if isinstance(address, ipaddress.IPv6Address):
            if address.ipv4_mapped:
                address = address.ipv4_mapped
            else:
                address = ipaddress.ip_network(
                    f"{address}/64",
                    strict=False,
                ).network_address

        return str(address)

    except (ValueError, TypeError):
        return "unknown"


def hash_identity(identity):
    secret = settings.SECRET_KEY.encode("utf-8")

    return hmac.new(
        secret,
        ("smartbin-report-rate-v1:" + identity).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def consume_rate_limit(scope, identity_hash, limit, duration):
    with connection.cursor() as cursor:

        cursor.execute("SELECT clock_timestamp()")
        now = cursor.fetchone()[0]

        timestamp = int(now.timestamp())
        window_epoch = timestamp - (timestamp % duration)

        window_start = now.replace(
            microsecond=0
        ) - timedelta(seconds=timestamp - window_epoch)

        expires_at = window_start + timedelta(seconds=duration)

        cursor.execute(
            """
            INSERT INTO public.report_rate_limits AS counters (
                scope,
                identity_hash,
                window_start,
                expires_at,
                request_count
            )
            VALUES (%s, %s, %s, %s, 1)

            ON CONFLICT (
                scope,
                identity_hash,
                window_start
            )
            DO UPDATE SET
                request_count = counters.request_count + 1

            WHERE counters.request_count < %s

            RETURNING request_count
            """,
            [
                scope,
                identity_hash,
                window_start,
                expires_at,
                limit,
            ],
        )

        row = cursor.fetchone()

        if row is not None:
            return True, None

        cursor.execute("SELECT clock_timestamp()")
        current_time = cursor.fetchone()[0]

        wait = max(
            1,
            math.ceil(
                (expires_at - current_time).total_seconds()
            ),
        )

        return False, wait


class PublicReportThrottle(BaseThrottle):

    scope = None
    limit = None
    duration = None

    def get_ident(self, request):
        return normalize_identity(
            request.META.get("REMOTE_ADDR")
        )

    def allow_request(self, request, view):

        self.retry_after = None

        identity = self.get_ident(request)
        identity_hash = hash_identity(identity)

        try:
            allowed, wait = consume_rate_limit(
                self.scope,
                identity_hash,
                self.limit,
                self.duration,
            )

        except DatabaseError:
            logger.warning(
                "SmartBin rate limiting database unavailable."
            )

            raise RateLimitUnavailable() from None

        self.retry_after = wait

        return allowed

    def wait(self):
        return self.retry_after


class ReportSubmitMinuteThrottle(PublicReportThrottle):
    scope = "report_submit_minute"
    limit = 5
    duration = 60


class ReportSubmitHourThrottle(PublicReportThrottle):
    scope = "report_submit_hour"
    limit = 30
    duration = 3600


class ReportTrackingThrottle(PublicReportThrottle):
    scope = "report_tracking"
    limit = 60
    duration = 60
