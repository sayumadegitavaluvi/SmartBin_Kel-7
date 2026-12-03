"""Pengelolaan laporan internal SmartBin Sprint 7."""

from django.db import connection, DatabaseError

from .role_service import (
    get_internal_role,
    RoleLookupError,
)

from .report_service import ReportStorageError


class InternalReportAccessDenied(PermissionError):
    """Pengguna tidak memiliki akses laporan internal."""


class InvalidInternalReportQuery(ValueError):
    """Parameter pembacaan laporan tidak valid."""


def list_internal_reports(user_id, limit=50, offset=0):
    """Membaca daftar laporan berdasarkan role dari database."""

    if type(limit) is not int or not 1 <= limit <= 100:
        raise InvalidInternalReportQuery(
            "Limit harus berada antara 1 dan 100."
        )

    if type(offset) is not int or not 0 <= offset <= 1000000:
        raise InvalidInternalReportQuery(
            "Offset tidak valid."
        )

    try:
        role = get_internal_role(user_id)

    except RoleLookupError as exc:
        raise InternalReportAccessDenied(
            "Hak akses pengguna tidak dapat diverifikasi."
        ) from exc

    if role not in ("admin", "petugas", "pengelola"):
        raise InternalReportAccessDenied(
            "Anda tidak memiliki akses laporan internal."
        )

    sql = """
        SELECT
            id_laporan,
            id_tong,
            kategori,
            kategori_penanganan,
            deskripsi,
            assigned_role,
            status,
            ditangani_oleh,
            catatan_penanganan,
            created_at,
            updated_at
        FROM public.laporan_warga
    """

    params = []

    if role != "admin":
        sql += " WHERE assigned_role = %s"
        params.append(role)

    sql += """
        ORDER BY created_at DESC, id_laporan DESC
        LIMIT %s OFFSET %s
    """

    params.extend([limit + 1, offset])

    try:
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            rows = cursor.fetchall()

    except DatabaseError as exc:
        raise ReportStorageError(
            "Daftar laporan sementara tidak tersedia."
        ) from exc

    has_more = len(rows) > limit

    reports = []

    for row in rows[:limit]:
        reports.append({
            "id_laporan": row[0],
            "id_tong": row[1],
            "kategori": row[2],
            "kategori_penanganan": row[3],
            "deskripsi": row[4],
            "assigned_role": row[5],
            "status": row[6],
            "ditangani_oleh": (
                str(row[7]) if row[7] is not None else None
            ),
            "catatan_penanganan": row[8],
            "created_at": row[9].isoformat(),
            "updated_at": row[10].isoformat(),
        })

    return {
        "role": role,
        "jumlah_laporan": len(reports),
        "limit": limit,
        "offset": offset,
        "has_more": has_more,
        "results": reports,
    }


class InternalReportNotFound(LookupError):
    """Laporan tidak ditemukan dalam cakupan akses pengguna."""


def get_internal_report_detail(user_id, report_id):
    """Membaca detail laporan berdasarkan ID dan role pengguna."""

    if (
        type(report_id) is not int
        or not 1 <= report_id <= 9223372036854775807
    ):
        raise InvalidInternalReportQuery(
            "ID laporan tidak valid."
        )

    try:
        role = get_internal_role(user_id)

    except RoleLookupError as exc:
        raise InternalReportAccessDenied(
            "Hak akses pengguna tidak dapat diverifikasi."
        ) from exc

    if role not in ("admin", "petugas", "pengelola"):
        raise InternalReportAccessDenied(
            "Anda tidak memiliki akses laporan internal."
        )

    sql = """
        SELECT
            id_laporan,
            id_tong,
            kategori,
            kategori_penanganan,
            deskripsi,
            assigned_role,
            status,
            ditangani_oleh,
            catatan_penanganan,
            created_at,
            updated_at,
            (foto_path IS NOT NULL
             AND BTRIM(foto_path) <> '') AS has_photo
        FROM public.laporan_warga
        WHERE id_laporan = %s
    """

    params = [report_id]

    if role != "admin":
        sql += " AND assigned_role = %s"
        params.append(role)

    sql += " LIMIT 1"

    try:
        with connection.cursor() as cursor:

            cursor.execute(sql, params)

            row = cursor.fetchone()

    except DatabaseError as exc:
        raise ReportStorageError(
            "Detail laporan sementara tidak tersedia."
        ) from exc

    if row is None:
        raise InternalReportNotFound(
            "Laporan tidak ditemukan."
        )

    return {
        "role": role,
        "report": {
            "id_laporan": row[0],
            "id_tong": row[1],
            "kategori": row[2],
            "kategori_penanganan": row[3],
            "deskripsi": row[4],
            "assigned_role": row[5],
            "status": row[6],
            "ditangani_oleh": (
                str(row[7]) if row[7] is not None else None
            ),
            "catatan_penanganan": row[8],
            "created_at": row[9].isoformat(),
            "updated_at": row[10].isoformat(),
            "has_photo": bool(row[11]),
        },
    }
