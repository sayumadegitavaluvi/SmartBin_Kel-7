"""Internal collection notifications for SmartBin Sprint 7."""

from django.db import (
    connection,
    transaction,
    DatabaseError,
)

from .collection_service import (
    validate_collection_actor,
    CollectionAccessDenied,
)


class InvalidNotificationQuery(Exception):
    pass


class NotificationStorageError(Exception):
    pass


INTERNAL_ROLES = frozenset({
    "admin",
    "pengelola",
    "petugas",
})


INDONESIAN_MONTHS = (
    "Januari",
    "Februari",
    "Maret",
    "April",
    "Mei",
    "Juni",
    "Juli",
    "Agustus",
    "September",
    "Oktober",
    "November",
    "Desember",
)


def format_notification_date(value):
    """Format an operational date in Indonesian."""

    month = INDONESIAN_MONTHS[value.month - 1]

    return f"{value.day} {month} {value.year}"


def validate_notification_pagination(limit, offset):
    """Validate notification pagination."""

    if type(limit) is not int or not 1 <= limit <= 100:
        raise InvalidNotificationQuery(
            "Limit harus berada antara 1 dan 100."
        )

    if type(offset) is not int or not 0 <= offset <= 1000000:
        raise InvalidNotificationQuery(
            "Offset tidak valid."
        )


def serialize_collection_notification(row):
    """Build a stable notification response."""

    (
        collection_date,
        bin_id,
        bin_code,
        status,
        notified_at,
    ) = row

    date_label = format_notification_date(
        collection_date
    )

    return {
        "id_notifikasi": (
            f"collection-missed:"
            f"{collection_date.isoformat()}:{bin_id}"
        ),
        "jenis_notifikasi": "collection_missed",
        "id_tong": bin_id,
        "kode_tong": bin_code,
        "tanggal_pengangkutan": (
            collection_date.isoformat()
        ),
        "status_pemeriksaan": status,
        "waktu_notifikasi": (
            notified_at.isoformat()
        ),
        "judul": "Konfirmasi Pengangkutan Terlewat",
        "pesan": (
            "Belum terdapat konfirmasi pengangkutan "
            f"untuk tong {bin_code} pada tanggal "
            f"{date_label}."
        ),
    }


OPERATIONAL_NOTIFICATION_ROLES = frozenset({
    "petugas",
    "pengelola",
})


def serialize_notification_with_read_state(
    row,
    operational,
):
    """Extend the existing notification with read state."""

    item = serialize_collection_notification(
        row[:5]
    )

    read_at = row[5]

    item["sudah_dibaca"] = (
        read_at is not None
        if operational
        else None
    )

    item["waktu_dibaca"] = (
        read_at.isoformat()
        if operational and read_at is not None
        else None
    )

    return item


def list_collection_notifications(
    user_id,
    limit=50,
    offset=0,
):
    """Read notification history and per-user read state."""

    actor_id = validate_collection_actor(
        user_id
    )

    validate_notification_pagination(
        limit,
        offset,
    )

    try:

        with transaction.atomic():

            with connection.cursor() as cursor:

                # Revalidate and lock the current role.
                cursor.execute("""
                    SELECT role
                    FROM public.user_roles
                    WHERE user_id = %s
                    FOR SHARE
                """, [actor_id])

                roles = cursor.fetchall()

                if (
                    len(roles) != 1
                    or roles[0][0] not in INTERNAL_ROLES
                ):

                    raise CollectionAccessDenied(
                        "Anda tidak memiliki akses notifikasi."
                    )

                role = roles[0][0]

                operational = (
                    role in OPERATIONAL_NOTIFICATION_ROLES
                )

                # Count and page use one statement snapshot.
                # Admin audit does not expose read receipts.
                cursor.execute("""
                    WITH scoped_notifications AS (
                        SELECT
                            k.tanggal_pengangkutan,
                            k.id_tong,
                            k.kode_tong,
                            k.status_pemeriksaan,
                            k.waktu_notifikasi,
                            r.waktu_dibaca
                        FROM
                            public.kewajiban_pengangkutan_harian k
                        LEFT JOIN
                            public.notifikasi_pengangkutan_dibaca r
                            ON r.user_id = %s
                            AND %s
                            AND r.tanggal_pengangkutan =
                                k.tanggal_pengangkutan
                            AND r.id_tong = k.id_tong
                        WHERE
                            k.status_pemeriksaan = 'missed'
                            AND k.waktu_notifikasi IS NOT NULL
                    ),
                    page AS (
                        SELECT
                            tanggal_pengangkutan,
                            id_tong,
                            kode_tong,
                            status_pemeriksaan,
                            waktu_notifikasi,
                            waktu_dibaca
                        FROM scoped_notifications
                        ORDER BY
                            tanggal_pengangkutan DESC,
                            id_tong ASC
                        LIMIT %s OFFSET %s
                    ),
                    totals AS (
                        SELECT
                            COUNT(*) AS total,
                            COUNT(*) FILTER (
                                WHERE waktu_dibaca IS NULL
                            ) AS unread_total
                        FROM scoped_notifications
                    )
                    SELECT
                        totals.total,
                        totals.unread_total,
                        page.tanggal_pengangkutan,
                        page.id_tong,
                        page.kode_tong,
                        page.status_pemeriksaan,
                        page.waktu_notifikasi,
                        page.waktu_dibaca
                    FROM totals
                    LEFT JOIN page ON TRUE
                    ORDER BY
                        page.tanggal_pengangkutan DESC,
                        page.id_tong ASC
                """, [
                    actor_id,
                    operational,
                    limit,
                    offset,
                ])

                rows = cursor.fetchall()

    except DatabaseError as exc:

        raise NotificationStorageError(
            "Notifikasi pengangkutan sementara "
            "tidak tersedia."
        ) from exc

    total = rows[0][0] if rows else 0

    unread_total = (
        rows[0][1]
        if rows
        else 0
    )

    results = [
        serialize_notification_with_read_state(
            row[2:],
            operational,
        )
        for row in rows
        if row[2] is not None
    ]

    return {
        "role": role,
        "jumlah_notifikasi": len(results),
        "total_notifikasi": total,
        "jumlah_belum_dibaca": (
            unread_total
            if operational
            else None
        ),
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(results) < total,
        "results": results,
    }
