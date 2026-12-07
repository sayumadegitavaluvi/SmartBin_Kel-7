"""Aturan transisi status laporan SmartBin Sprint 7."""


VALID_REPORT_STATUSES = frozenset({
    "menunggu",
    "perlu_tinjauan",
    "diproses",
    "selesai",
    "ditolak",
})


OPERATIONAL_ROLES = frozenset({
    "petugas",
    "pengelola",
})


OPERATIONAL_TRANSITIONS = frozenset({
    ("menunggu", "diproses"),
    ("diproses", "selesai"),
})


ADMIN_REVIEW_TRANSITIONS = frozenset({
    ("perlu_tinjauan", "menunggu"),
    ("perlu_tinjauan", "ditolak"),
})


TERMINAL_REPORT_STATUSES = frozenset({
    "selesai",
    "ditolak",
})


class ReportTransitionAccessDenied(PermissionError):
    """Pengguna tidak berwenang mengubah status laporan."""


class InvalidReportTransition(ValueError):
    """Perubahan status laporan tidak diizinkan."""


def validate_status_transition(
    actor_role,
    assigned_role,
    current_status,
    target_status,
):
    """Memvalidasi perubahan status berdasarkan role dan kondisi laporan."""

    if actor_role not in ("admin", "petugas", "pengelola"):
        raise ReportTransitionAccessDenied(
            "Pengguna tidak memiliki hak akses penanganan."
        )

    if actor_role in OPERATIONAL_ROLES:

        if assigned_role != actor_role:
            raise ReportTransitionAccessDenied(
                "Laporan berada di luar hak akses pengguna."
            )

        allowed_transitions = OPERATIONAL_TRANSITIONS

    else:

        if assigned_role is not None:
            raise ReportTransitionAccessDenied(
                "Admin hanya dapat meninjau laporan "
                "yang belum didistribusikan."
            )

        allowed_transitions = ADMIN_REVIEW_TRANSITIONS

    for status in (current_status, target_status):

        if (
            not isinstance(status, str)
            or status not in VALID_REPORT_STATUSES
        ):
            raise InvalidReportTransition(
                "Status laporan tidak valid."
            )

    if current_status in TERMINAL_REPORT_STATUSES:
        raise InvalidReportTransition(
            "Laporan dengan status akhir tidak dapat diubah."
        )

    transition = (current_status, target_status)

    if transition not in allowed_transitions:
        raise InvalidReportTransition(
            "Transisi status laporan tidak diizinkan."
        )

    return target_status
