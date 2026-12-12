"""Per-user collection notification read receipts."""

from datetime import date
import re

from django.db import (
    connection,
    transaction,
    DatabaseError,
)

from .collection_service import (
    validate_collection_actor,
    CollectionAccessDenied,
)

from .notification_service import (
    NotificationStorageError,
)


OPERATIONAL_NOTIFICATION_ROLES = frozenset({
    "petugas",
    "pengelola",
})

MAX_BIGINT = 9223372036854775807

NOTIFICATION_ID_PATTERN = re.compile(
    r"collection-missed:"
    r"([0-9]{4}-[0-9]{2}-[0-9]{2}):"
    r"([1-9][0-9]{0,18})"
)


class InvalidNotificationReadPayload(Exception):
    pass


class NotificationNotFound(Exception):
    pass


def parse_notification_id(value):
    """Validate and decode a stable notification ID."""

    if not isinstance(value, str):

        raise InvalidNotificationReadPayload(
            "Identitas notifikasi tidak valid."
        )

    match = NOTIFICATION_ID_PATTERN.fullmatch(
        value
    )

    if match is None:

        raise InvalidNotificationReadPayload(
            "Identitas notifikasi tidak valid."
        )

    try:

        collection_date = date.fromisoformat(
            match.group(1)
        )

        bin_id = int(match.group(2))

    except ValueError as exc:

        raise InvalidNotificationReadPayload(
            "Identitas notifikasi tidak valid."
        ) from exc

    if (
        bin_id < 1
        or bin_id > MAX_BIGINT
    ):

        raise InvalidNotificationReadPayload(
            "Identitas notifikasi tidak valid."
        )

    return collection_date, bin_id


def validate_notification_read_payload(payload):
    """Reject unexpected fields and actor overrides."""

    if (
        not isinstance(payload, dict)
        or set(payload) != {"id_notifikasi"}
    ):

        raise InvalidNotificationReadPayload(
            "Data penandaan notifikasi tidak valid."
        )

    return parse_notification_id(
        payload["id_notifikasi"]
    )


def validate_notification_read_all_payload(payload):
    """Read-all does not accept actor or filter fields."""

    if (
        not isinstance(payload, dict)
        or payload
    ):

        raise InvalidNotificationReadPayload(
            "Data penandaan seluruh notifikasi tidak valid."
        )


def require_operational_notification_role(
    cursor,
    actor_id,
):
    """Revalidate and lock the current actor role."""

    cursor.execute("""
        SELECT role
        FROM public.user_roles
        WHERE user_id = %s
        FOR SHARE
    """, [actor_id])

    roles = cursor.fetchall()

    if (
        len(roles) != 1
        or roles[0][0]
            not in OPERATIONAL_NOTIFICATION_ROLES
    ):

        raise CollectionAccessDenied(
            "Anda tidak memiliki akses "
            "untuk menandai notifikasi."
        )

    return roles[0][0]


def mark_collection_notification_read(
    user_id,
    payload,
):
    """Insert an idempotent receipt for one notification."""

    actor_id = validate_collection_actor(
        user_id
    )

    collection_date, bin_id = (
        validate_notification_read_payload(
            payload
        )
    )

    try:

        with transaction.atomic():

            with connection.cursor() as cursor:

                role = (
                    require_operational_notification_role(
                        cursor,
                        actor_id,
                    )
                )

                # Insert only an existing missed obligation.
                cursor.execute("""
                    INSERT INTO
                        public.notifikasi_pengangkutan_dibaca (
                            user_id,
                            tanggal_pengangkutan,
                            id_tong
                        )
                    SELECT
                        %s,
                        k.tanggal_pengangkutan,
                        k.id_tong
                    FROM
                        public.kewajiban_pengangkutan_harian k
                    WHERE
                        k.tanggal_pengangkutan = %s
                        AND k.id_tong = %s
                        AND k.status_pemeriksaan = 'missed'
                        AND k.waktu_notifikasi IS NOT NULL
                    ON CONFLICT (
                        user_id,
                        tanggal_pengangkutan,
                        id_tong
                    )
                    DO NOTHING
                    RETURNING waktu_dibaca
                """, [
                    actor_id,
                    collection_date,
                    bin_id,
                ])

                inserted = cursor.fetchone()

                newly_read = inserted is not None

                if newly_read:

                    read_at = inserted[0]

                else:

                    # A separate statement can observe a
                    # concurrent receipt under Read Committed.
                    cursor.execute("""
                        SELECT r.waktu_dibaca
                        FROM
                            public.notifikasi_pengangkutan_dibaca r
                        JOIN
                            public.kewajiban_pengangkutan_harian k
                            ON k.tanggal_pengangkutan =
                                r.tanggal_pengangkutan
                            AND k.id_tong = r.id_tong
                        WHERE
                            r.user_id = %s
                            AND r.tanggal_pengangkutan = %s
                            AND r.id_tong = %s
                            AND k.status_pemeriksaan = 'missed'
                            AND k.waktu_notifikasi IS NOT NULL
                    """, [
                        actor_id,
                        collection_date,
                        bin_id,
                    ])

                    existing = cursor.fetchone()

                    if existing is None:

                        raise NotificationNotFound(
                            "Notifikasi pengangkutan "
                            "tidak ditemukan."
                        )

                    read_at = existing[0]

    except DatabaseError as exc:

        raise NotificationStorageError(
            "Status baca notifikasi sementara "
            "tidak dapat disimpan."
        ) from exc

    return {
        "role": role,
        "id_notifikasi": (
            f"collection-missed:"
            f"{collection_date.isoformat()}:{bin_id}"
        ),
        "sudah_dibaca": True,
        "waktu_dibaca": read_at.isoformat(),
        "baru_dibaca": newly_read,
    }


def mark_all_collection_notifications_read(
    user_id,
    payload,
):
    """Mark available missed notifications for one actor."""

    actor_id = validate_collection_actor(
        user_id
    )

    validate_notification_read_all_payload(
        payload
    )

    try:

        with transaction.atomic():

            with connection.cursor() as cursor:

                role = (
                    require_operational_notification_role(
                        cursor,
                        actor_id,
                    )
                )

                # Only obligations visible to this SQL
                # statement are included in this action.
                cursor.execute("""
                    WITH inserted AS (
                        INSERT INTO
                            public.notifikasi_pengangkutan_dibaca (
                                user_id,
                                tanggal_pengangkutan,
                                id_tong
                            )
                        SELECT
                            %s,
                            k.tanggal_pengangkutan,
                            k.id_tong
                        FROM
                            public.kewajiban_pengangkutan_harian k
                        WHERE
                            k.status_pemeriksaan = 'missed'
                            AND k.waktu_notifikasi IS NOT NULL
                        ORDER BY
                            k.tanggal_pengangkutan,
                            k.id_tong
                        ON CONFLICT (
                            user_id,
                            tanggal_pengangkutan,
                            id_tong
                        )
                        DO NOTHING
                        RETURNING id_tong
                    )
                    SELECT COUNT(*)
                    FROM inserted
                """, [actor_id])

                newly_read_count = (
                    cursor.fetchone()[0]
                )

    except DatabaseError as exc:

        raise NotificationStorageError(
            "Status baca notifikasi sementara "
            "tidak dapat disimpan."
        ) from exc

    return {
        "role": role,
        "jumlah_baru_dibaca": newly_read_count,
    }
