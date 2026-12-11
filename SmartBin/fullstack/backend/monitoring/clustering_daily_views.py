import logging
import math
from datetime import date
from zoneinfo import ZoneInfo

from django.utils import timezone
from rest_framework.decorators import (
    api_view, authentication_classes, permission_classes
)
from rest_framework.response import Response

from .supabase_jwt_auth import SupabaseJWTAuthentication
from .permissions import IsSmartBinAdmin
from .clustering_daily_service import process_daily_clustering

logger = logging.getLogger(__name__)


def safe_number(value, integer=False):
    try:
        if value is None:
            return None
        number = float(value)
        if not math.isfinite(number):
            return None
        return int(number) if integer else number
    except (TypeError, ValueError):
        return None


@api_view(["GET"])
@authentication_classes([SupabaseJWTAuthentication])
@permission_classes([IsSmartBinAdmin])
def clustering_daily_preview(request):
    tanggal = request.query_params.get("tanggal", "")

    try:
        parsed = date.fromisoformat(tanggal)
    except (TypeError, ValueError):
        return Response(
            {"detail": "Tanggal harus YYYY-MM-DD."},
            status=400,
        )

    hari_ini = timezone.localtime(
        timezone.now(), ZoneInfo("Asia/Jakarta")
    ).date()

    if parsed > hari_ini:
        return Response(
            {"detail": "Tanggal mendatang tidak dapat dianalisis."},
            status=400,
        )

    sumber = request.query_params.get("sumber", "fisik")

    if sumber not in ("fisik", "simulasi", "gabungan", "simulasi_lokal"):
        return Response(
            {"detail": "Sumber data tidak valid."},
            status=400,
        )

    try:
        if sumber == "simulasi_lokal":
            from ai_clustering.smartbin_virtual_simulator import generate_virtual_history
            from ai_clustering.smartbin_clustering_harian import clustering_harian

            histori = generate_virtual_history(parsed.isoformat())
            hasil_ai = clustering_harian(
                data=histori,
                tanggal=parsed.isoformat(),
                timezone="Asia/Jakarta",
                n_clusters=3,
                toleransi_interval_menit=15,
                minimal_durasi_valid_jam=0.0,
            )

            records = (
                hasil_ai.astype(object)
                .where(hasil_ai.notna(), None)
                .to_dict(orient="records")
            )

            data = {
                "tanggal": parsed.isoformat(),
                "status": "berhasil",
                "jumlah_pembacaan": len(histori),
                "jumlah_cluster_berhasil": sum(
                    row.get("Status_Clustering") == "berhasil"
                    for row in records
                ),
                "hasil": records,
            }
        else:
            data = process_daily_clustering(
                tanggal=parsed.isoformat(),
                sumber=sumber,
            )
    except Exception:
        logger.exception("Clustering harian gagal.")
        return Response(
            {"detail": "Analisis AI harian gagal diproses."},
            status=503,
        )

    hasil = []

    for row in data["hasil"]:
        hasil.append({
            "Container_ID": str(row.get("Container_ID", "")),
            "Sumber_Data": row.get(
                "Sumber_Data",
                "simulasi_lokal" if sumber == "simulasi_lokal" else sumber,
            ),
            "Status_Clustering": str(
                row.get("Status_Clustering", "")
            ),
            "profil_cluster": (
                str(row["profil_cluster"])
                if row.get("profil_cluster") is not None
                else None
            ),
            "Rata_rata_Fill_Waktu": safe_number(
                row.get("Rata_rata_Fill_Waktu")
            ),
            "Total_Durasi_Valid_Jam": safe_number(
                row.get("Total_Durasi_Valid_Jam")
            ),
            "Jumlah_Interval_Valid": safe_number(
                row.get("Jumlah_Interval_Valid"),
                integer=True,
            ),
        })

    return Response({
        "mode": "pengujian",
        "operasional_tervalidasi": False,
        "tanggal": data["tanggal"],
        "sumber": sumber,
        "status": data["status"],
        "jumlah_pembacaan": data["jumlah_pembacaan"],
        "jumlah_cluster_berhasil": data["jumlah_cluster_berhasil"],
        "hasil": hasil,
    })
