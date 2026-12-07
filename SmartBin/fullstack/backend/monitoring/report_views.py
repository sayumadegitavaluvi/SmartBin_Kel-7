"""REST API laporan warga SmartBin Sprint 7."""

from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    parser_classes,
    throttle_classes,
)

from rest_framework.permissions import AllowAny

from .report_throttles import (
    ReportSubmitMinuteThrottle,
    ReportSubmitHourThrottle,
    ReportTrackingThrottle,
)
from rest_framework.parsers import JSONParser, MultiPartParser
from .report_photo_service import create_report_with_photo
from rest_framework.response import Response

from .report_service import (
    create_report,
    ReportBinNotFound,
    ReportStorageError,
)

from .report_validation import InvalidReportPayload

from .report_service import (
    get_report_tracking,
    ReportNotFound,
    InvalidTrackingCode,
)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([
    ReportSubmitMinuteThrottle,
    ReportSubmitHourThrottle,
])
@parser_classes([JSONParser, MultiPartParser])
def submit_citizen_report(request):
    """Menerima laporan warga tanpa autentikasi."""

    try:
        if (request.content_type or "").startswith("multipart/form-data"):
            result = create_report_with_photo(request)
        else:
            result = create_report(request.data)

    except InvalidReportPayload as exc:
        return Response(
            {"detail": str(exc)},
            status=400,
        )

    except ReportBinNotFound as exc:
        return Response(
            {"detail": str(exc)},
            status=404,
        )

    except ReportStorageError:
        return Response(
            {
                "detail": (
                    "Penyimpanan laporan sementara "
                    "tidak tersedia."
                )
            },
            status=503,
        )

    response = Response(
        {
            "message": "Laporan berhasil dikirim.",
            "report": result,
        },
        status=201,
    )

    response["Cache-Control"] = "no-store"

    return response


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([ReportTrackingThrottle])
def track_citizen_report(request, tracking_code):
    """Menampilkan perkembangan laporan melalui UUID."""

    try:
        result = get_report_tracking(tracking_code)

    except (InvalidTrackingCode, ReportNotFound):
        response = Response(
            {"detail": "Laporan tidak ditemukan."},
            status=404,
        )

    except ReportStorageError:
        response = Response(
            {
                "detail": (
                    "Pelacakan laporan sementara "
                    "tidak tersedia."
                )
            },
            status=503,
        )

    else:
        response = Response(
            {"report": result},
            status=200,
        )

    response["Cache-Control"] = "no-store"

    return response
