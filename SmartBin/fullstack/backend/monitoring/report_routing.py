"""Aturan routing laporan warga SmartBin Sprint 7.

Sumber keputusan kategori -> role berada di backend.
Tidak menerima assigned_role dari frontend.
"""

CATEGORY_ROUTING = {
    "sampah_penuh": "petugas",
    "belum_diangkut": "petugas",
    "berserakan": "petugas",
    "sensor_rusak": "pengelola",
    "tong_rusak": "pengelola",
    "masalah_aplikasi": None,
    "lainnya": None,
}

VALID_CATEGORIES = frozenset(CATEGORY_ROUTING)


class InvalidReportCategory(ValueError):
    """Kategori laporan tidak dikenali."""


def determine_report_assignment(category):
    """Menghasilkan assigned_role dan status awal."""
    if category not in VALID_CATEGORIES:
        raise InvalidReportCategory(
            "Kategori laporan tidak valid."
        )

    assigned_role = CATEGORY_ROUTING[category]
    status = (
        "menunggu"
        if assigned_role is not None
        else "perlu_tinjauan"
    )

    return {
        "kategori": category,
        "assigned_role": assigned_role,
        "status": status,
    }
