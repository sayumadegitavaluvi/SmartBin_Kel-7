"""Service laporan warga SmartBin Sprint 7."""

from django.db import (
    connection,
    transaction,
    DatabaseError,
)

from .report_validation import validate_report_payload


class ReportBinNotFound(ValueError):
    """Tong sampah tujuan laporan tidak ditemukan."""


class ReportStorageError(Exception):
    """Penyimpanan laporan tidak dapat dilakukan."""


def create_report(payload):
    """Memvalidasi dan menyimpan laporan warga."""

    data = validate_report_payload(payload)

    try:
        with transaction.atomic():
            with connection.cursor() as cursor:

                cursor.execute(
                    """
                    SELECT id_tong
                    FROM public.tong_sampah
                    WHERE id_tong = %s
                    FOR KEY SHARE
                    """,
                    [data["id_tong"]],
                )

                if cursor.fetchone() is None:
                    raise ReportBinNotFound(
                        "Tempat sampah tidak ditemukan."
                    )

                cursor.execute(
                    """
                    INSERT INTO public.laporan_warga (
                        id_tong,
                        nama_pelapor,
                        kategori,
                        deskripsi,
                        assigned_role,
                        status
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING
                        kode_pelacakan,
                        id_tong,
                        kategori,
                        status,
                        created_at
                    """,
                    [
                        data["id_tong"],
                        data["nama_pelapor"],
                        data["kategori"],
                        data["deskripsi"],
                        data["assigned_role"],
                        data["status"],
                    ],
                )

                row = cursor.fetchone()

    except DatabaseError as exc:
        raise ReportStorageError(
            "Penyimpanan laporan sementara tidak tersedia."
        ) from exc

    return {
        "kode_pelacakan": str(row[0]),
        "id_tong": row[1],
        "kategori": row[2],
        "status": row[3],
        "created_at": row[4].isoformat(),
    }


class ReportNotFound(LookupError):
    """Laporan dengan kode pelacakan tidak ditemukan."""


class InvalidTrackingCode(ValueError):
    """Format kode pelacakan tidak valid."""


def get_report_tracking(tracking_code):
    """Membaca perkembangan laporan melalui UUID."""

    from uuid import UUID

    try:
        valid_code = UUID(str(tracking_code))

    except (ValueError, TypeError, AttributeError):
        raise InvalidTrackingCode(
            "Kode pelacakan tidak valid."
        ) from None

    try:
        with connection.cursor() as cursor:

            cursor.execute(
                """
                SELECT
                    kode_pelacakan,
                    id_tong,
                    kategori,
                    status,
                    created_at,
                    updated_at
                FROM public.laporan_warga
                WHERE kode_pelacakan = %s
                LIMIT 1
                """,
                [str(valid_code)],
            )

            row = cursor.fetchone()

    except DatabaseError as exc:
        raise ReportStorageError(
            "Pelacakan laporan sementara tidak tersedia."
        ) from exc

    if row is None:
        raise ReportNotFound(
            "Laporan tidak ditemukan."
        )

    return {
        "kode_pelacakan": str(row[0]),
        "id_tong": row[1],
        "kategori": row[2],
        "status": row[3],
        "created_at": row[4].isoformat(),
        "updated_at": row[5].isoformat(),
    }
