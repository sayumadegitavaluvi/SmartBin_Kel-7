"""Validasi payload penanganan laporan SmartBin Sprint 7."""

from .report_routing import (
    determine_report_assignment,
    InvalidReportCategory,
)


MIN_HANDLING_NOTE_LENGTH = 10

MAX_HANDLING_NOTE_LENGTH = 1000


OPERATIONAL_TARGET_STATUSES = frozenset({
    "diproses",
    "selesai",
})


ADMIN_REVIEW_TARGET_STATUSES = frozenset({
    "menunggu",
    "ditolak",
})


class InvalidReportHandlingPayload(ValueError):
    """Payload penanganan laporan tidak valid."""


def validate_payload_fields(payload, allowed_fields):
    """Memastikan payload berupa objek dengan field yang diizinkan."""

    if not isinstance(payload, dict):
        raise InvalidReportHandlingPayload(
            "Payload harus berupa objek JSON."
        )

    if set(payload) - allowed_fields:
        raise InvalidReportHandlingPayload(
            "Payload mengandung field yang tidak diizinkan."
        )


def validate_target_status(status, allowed_statuses):
    """Memvalidasi status tujuan."""

    if (
        not isinstance(status, str)
        or status not in allowed_statuses
    ):
        raise InvalidReportHandlingPayload(
            "Status tujuan tidak valid."
        )

    return status


def validate_handling_note(note, required=False):
    """Memvalidasi dan membersihkan catatan penanganan."""

    if note is None:

        if required:
            raise InvalidReportHandlingPayload(
                "Catatan penanganan wajib diisi."
            )

        return None

    if not isinstance(note, str):
        raise InvalidReportHandlingPayload(
            "Catatan penanganan harus berupa teks."
        )

    if chr(0) in note:
        raise InvalidReportHandlingPayload(
            "Catatan penanganan mengandung karakter tidak valid."
        )

    try:
        note.encode("utf-8")

    except UnicodeEncodeError:
        raise InvalidReportHandlingPayload(
            "Catatan penanganan mengandung karakter tidak valid."
        ) from None

    note = note.strip()

    if not note:

        if required:
            raise InvalidReportHandlingPayload(
                "Catatan penanganan wajib diisi."
            )

        return None

    if not (
        MIN_HANDLING_NOTE_LENGTH
        <= len(note)
        <= MAX_HANDLING_NOTE_LENGTH
    ):
        raise InvalidReportHandlingPayload(
            "Catatan penanganan harus terdiri dari "
            "10 sampai 1000 karakter."
        )

    return note


def validate_operational_payload(payload):
    """Memvalidasi payload penanganan Petugas dan Pengelola."""

    allowed_fields = {
        "status",
        "catatan_penanganan",
    }

    validate_payload_fields(
        payload,
        allowed_fields,
    )

    status = validate_target_status(
        payload.get("status"),
        OPERATIONAL_TARGET_STATUSES,
    )

    note = validate_handling_note(
        payload.get("catatan_penanganan"),
        required=(status == "selesai"),
    )

    return {
        "status": status,
        "catatan_penanganan": note,
    }


def validate_admin_review_payload(payload):
    """Memvalidasi payload peninjauan laporan oleh Admin."""

    allowed_fields = {
        "status",
        "kategori_penanganan",
        "catatan_penanganan",
    }

    validate_payload_fields(
        payload,
        allowed_fields,
    )

    status = validate_target_status(
        payload.get("status"),
        ADMIN_REVIEW_TARGET_STATUSES,
    )

    note = validate_handling_note(
        payload.get("catatan_penanganan"),
        required=True,
    )

    if status == "ditolak":

        if "kategori_penanganan" in payload:
            raise InvalidReportHandlingPayload(
                "Kategori penanganan tidak diperbolehkan "
                "untuk laporan yang ditolak."
            )

        return {
            "status": "ditolak",
            "kategori_penanganan": None,
            "assigned_role": None,
            "catatan_penanganan": note,
        }

    category = payload.get("kategori_penanganan")

    if not isinstance(category, str):
        raise InvalidReportHandlingPayload(
            "Kategori penanganan wajib diisi."
        )

    try:
        routing = determine_report_assignment(category)

    except InvalidReportCategory:
        raise InvalidReportHandlingPayload(
            "Kategori penanganan tidak valid."
        ) from None

    assigned_role = routing["assigned_role"]

    if assigned_role not in ("petugas", "pengelola"):
        raise InvalidReportHandlingPayload(
            "Kategori penanganan harus dapat diteruskan "
            "kepada Petugas atau Pengelola."
        )

    return {
        "status": "menunggu",
        "kategori_penanganan": category,
        "assigned_role": assigned_role,
        "catatan_penanganan": note,
    }
