"""Service penanganan laporan SmartBin Sprint 7."""

from uuid import UUID

from django.db import (
    connection,
    transaction,
    DatabaseError,
)

from .report_service import ReportStorageError

from .report_internal_service import (
    InternalReportAccessDenied,
    InternalReportNotFound,
    InvalidInternalReportQuery,
)

from .report_handling_validation import (
    validate_operational_payload,
    validate_admin_review_payload,
)

from .report_transitions import (
    validate_status_transition,
    InvalidReportTransition,
    ReportTransitionAccessDenied,
)


OPERATIONAL_ROLES = frozenset({
    "petugas",
    "pengelola",
})


REPORT_RETURNING_FIELDS = """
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
"""


def validate_report_id(report_id):
    """Memvalidasi ID laporan dalam rentang PostgreSQL BIGINT."""

    if (
        type(report_id) is not int
        or not 1 <= report_id <= 9223372036854775807
    ):
        raise InvalidInternalReportQuery(
            "ID laporan tidak valid."
        )

    return report_id


def validate_actor_id(user_id):
    """Memastikan identitas penangan berupa UUID valid."""

    try:
        return str(UUID(str(user_id)))

    except (ValueError, TypeError, AttributeError):
        raise InternalReportAccessDenied(
            "Identitas pengguna tidak valid."
        ) from None


def get_locked_actor_role(cursor, user_id):
    """Membaca dan mengunci role selama transaksi."""

    cursor.execute(
        """
        SELECT role
        FROM public.user_roles
        WHERE user_id = %s
        FOR SHARE
        """,
        [user_id],
    )

    rows = cursor.fetchall()

    if len(rows) != 1:
        raise InternalReportAccessDenied(
            "Hak akses pengguna tidak dapat diverifikasi."
        )

    role = rows[0][0]

    if role not in ("admin", "petugas", "pengelola"):
        raise InternalReportAccessDenied(
            "Anda tidak memiliki akses penanganan laporan."
        )

    return role


def serialize_handled_report(role, row):
    """Mengembalikan field laporan internal yang diizinkan."""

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
        },
    }


def handle_operational_report(user_id, report_id, payload):
    """Menangani laporan oleh Petugas atau Pengelola."""

    report_id = validate_report_id(report_id)
    actor_id = validate_actor_id(user_id)
    data = validate_operational_payload(payload)

    try:

        with transaction.atomic():

            with connection.cursor() as cursor:

                role = get_locked_actor_role(
                    cursor,
                    actor_id,
                )

                if role not in OPERATIONAL_ROLES:
                    raise InternalReportAccessDenied(
                        "Hanya Petugas dan Pengelola "
                        "yang dapat menangani laporan."
                    )

                cursor.execute(
                    """
                    SELECT
                        assigned_role,
                        status,
                        ditangani_oleh
                    FROM public.laporan_warga
                    WHERE id_laporan = %s
                    AND assigned_role = %s
                    FOR UPDATE
                    """,
                    [report_id, role],
                )

                row = cursor.fetchone()

                if row is None:
                    raise InternalReportNotFound(
                        "Laporan tidak ditemukan."
                    )

                assigned_role = row[0]
                current_status = row[1]
                current_handler = row[2]

                validate_status_transition(
                    actor_role=role,
                    assigned_role=assigned_role,
                    current_status=current_status,
                    target_status=data["status"],
                )

                if current_status == "diproses":

                    if (
                        current_handler is None
                        or str(current_handler) != actor_id
                    ):
                        raise InternalReportAccessDenied(
                            "Laporan sedang ditangani "
                            "oleh pengguna lain."
                        )

                cursor.execute(
                    """
                    UPDATE public.laporan_warga
                    SET
                        status = %s,
                        ditangani_oleh = %s,
                        catatan_penanganan = COALESCE(
                            %s,
                            catatan_penanganan
                        )
                    WHERE id_laporan = %s
                    AND assigned_role = %s
                    AND status = %s
                    RETURNING
                    """ + REPORT_RETURNING_FIELDS,
                    [
                        data["status"],
                        actor_id,
                        data["catatan_penanganan"],
                        report_id,
                        role,
                        current_status,
                    ],
                )

                updated_row = cursor.fetchone()

                if updated_row is None:
                    raise InvalidReportTransition(
                        "Kondisi laporan telah berubah."
                    )

                result = serialize_handled_report(
                    role,
                    updated_row,
                )

    except ReportTransitionAccessDenied as exc:
        raise InternalReportAccessDenied(
            "Anda tidak memiliki akses penanganan laporan."
        ) from exc

    except DatabaseError as exc:
        raise ReportStorageError(
            "Penanganan laporan sementara tidak tersedia."
        ) from exc

    return result


def review_internal_report(user_id, report_id, payload):
    """Meninjau dan mendistribusikan laporan oleh Admin."""

    report_id = validate_report_id(report_id)
    actor_id = validate_actor_id(user_id)
    data = validate_admin_review_payload(payload)

    try:

        with transaction.atomic():

            with connection.cursor() as cursor:

                role = get_locked_actor_role(
                    cursor,
                    actor_id,
                )

                if role != "admin":
                    raise InternalReportAccessDenied(
                        "Hanya Admin yang dapat "
                        "meninjau laporan."
                    )

                cursor.execute(
                    """
                    SELECT
                        kategori,
                        assigned_role,
                        status
                    FROM public.laporan_warga
                    WHERE id_laporan = %s
                    FOR UPDATE
                    """,
                    [report_id],
                )

                row = cursor.fetchone()

                if row is None:
                    raise InternalReportNotFound(
                        "Laporan tidak ditemukan."
                    )

                original_category = row[0]
                assigned_role = row[1]
                current_status = row[2]

                if original_category not in (
                    "masalah_aplikasi",
                    "lainnya",
                ):
                    raise InternalReportAccessDenied(
                        "Laporan tidak termasuk "
                        "kategori peninjauan Admin."
                    )

                validate_status_transition(
                    actor_role=role,
                    assigned_role=assigned_role,
                    current_status=current_status,
                    target_status=data["status"],
                )

                handler_id = (
                    actor_id
                    if data["status"] == "ditolak"
                    else None
                )

                cursor.execute(
                    """
                    UPDATE public.laporan_warga
                    SET
                        status = %s,
                        kategori_penanganan = %s,
                        assigned_role = %s,
                        ditangani_oleh = %s,
                        catatan_penanganan = %s
                    WHERE id_laporan = %s
                    AND assigned_role IS NULL
                    AND status = %s
                    RETURNING
                    """ + REPORT_RETURNING_FIELDS,
                    [
                        data["status"],
                        data["kategori_penanganan"],
                        data["assigned_role"],
                        handler_id,
                        data["catatan_penanganan"],
                        report_id,
                        current_status,
                    ],
                )

                updated_row = cursor.fetchone()

                if updated_row is None:
                    raise InvalidReportTransition(
                        "Kondisi laporan telah berubah."
                    )

                result = serialize_handled_report(
                    role,
                    updated_row,
                )

    except ReportTransitionAccessDenied as exc:
        raise InternalReportAccessDenied(
            "Anda tidak memiliki akses peninjauan laporan."
        ) from exc

    except DatabaseError as exc:
        raise ReportStorageError(
            "Peninjauan laporan sementara tidak tersedia."
        ) from exc

    return result
