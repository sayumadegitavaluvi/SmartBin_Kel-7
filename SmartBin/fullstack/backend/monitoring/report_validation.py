"""Validasi payload laporan warga SmartBin Sprint 7."""

from .report_routing import determine_report_assignment


class InvalidReportPayload(ValueError):
    """Data laporan tidak memenuhi ketentuan."""


def validate_report_payload(payload):
    if not isinstance(payload, dict):
        raise InvalidReportPayload(
            "Format laporan tidak valid."
        )

    allowed_fields = frozenset({
        "id_tong",
        "nama_pelapor",
        "kategori",
        "deskripsi",
    })

    if set(payload) - allowed_fields:
        raise InvalidReportPayload(
            "Laporan mengandung field yang tidak diizinkan."
        )

    id_tong = payload.get("id_tong")

    if type(id_tong) is not int or id_tong <= 0:
        raise InvalidReportPayload(
            "Tempat sampah tidak valid."
        )

    kategori = payload.get("kategori")

    try:
        routing = determine_report_assignment(kategori)
    except (ValueError, TypeError):
        raise InvalidReportPayload(
            "Kategori laporan tidak valid."
        ) from None

    deskripsi = payload.get("deskripsi")

    if not isinstance(deskripsi, str):
        raise InvalidReportPayload(
            "Deskripsi wajib diisi."
        )

    deskripsi = deskripsi.strip()

    if not 10 <= len(deskripsi) <= 1000:
        raise InvalidReportPayload(
            "Deskripsi harus berisi 10 sampai 1000 karakter."
        )

    nama = payload.get("nama_pelapor", "")

    if nama is None:
        nama = ""

    if not isinstance(nama, str) or len(nama.strip()) > 100:
        raise InvalidReportPayload(
            "Nama pelapor tidak valid."
        )

    return {
        "id_tong": id_tong,
        "nama_pelapor": nama.strip() or None,
        "deskripsi": deskripsi,
        **routing,
    }
