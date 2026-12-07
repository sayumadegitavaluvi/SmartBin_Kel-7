"""REST API laporan internal SmartBin Sprint 7."""

from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)

from rest_framework.response import Response

from .supabase_jwt_auth import SupabaseJWTAuthentication
from .permissions import IsSmartBinInternal

from .report_internal_service import (
    list_internal_reports,
    InternalReportAccessDenied,
    InvalidInternalReportQuery,
)

from .report_service import ReportStorageError

from .report_internal_service import (
    get_internal_report_detail,
    InternalReportNotFound,
)


def parse_pagination(query_params):
    """Memvalidasi parameter pagination dari HTTP request."""

    allowed_fields = {"limit", "offset"}

    if set(query_params) - allowed_fields:
        raise InvalidInternalReportQuery(
            "Parameter query tidak didukung."
        )

    for field in allowed_fields:
        if len(query_params.getlist(field)) > 1:
            raise InvalidInternalReportQuery(
                "Parameter query tidak boleh berulang."
            )

    try:
        limit = int(query_params.get("limit", "50"))
        offset = int(query_params.get("offset", "0"))

    except (ValueError, TypeError):
        raise InvalidInternalReportQuery(
            "Limit dan offset harus berupa bilangan bulat."
        ) from None

    if not 1 <= limit <= 100:
        raise InvalidInternalReportQuery(
            "Limit harus berada antara 1 dan 100."
        )

    if not 0 <= offset <= 1000000:
        raise InvalidInternalReportQuery(
            "Offset tidak valid."
        )

    return limit, offset


@api_view(["GET"])
@authentication_classes([SupabaseJWTAuthentication])
@permission_classes([IsSmartBinInternal])
def internal_report_list(request):
    """Menampilkan daftar laporan sesuai role pengguna."""

    try:
        limit, offset = parse_pagination(
            request.query_params
        )

        result = list_internal_reports(
            user_id=request.user.id,
            limit=limit,
            offset=offset,
        )

    except InvalidInternalReportQuery as exc:
        response = Response(
            {"detail": str(exc)},
            status=400,
        )

    except InternalReportAccessDenied:
        response = Response(
            {
                "detail": (
                    "Anda tidak memiliki akses "
                    "laporan internal."
                )
            },
            status=403,
        )

    except ReportStorageError:
        response = Response(
            {
                "detail": (
                    "Daftar laporan sementara "
                    "tidak tersedia."
                )
            },
            status=503,
        )

    else:
        response = Response(
            result,
            status=200,
        )

    response["Cache-Control"] = "no-store"

    return response


@api_view(["GET"])
@authentication_classes([SupabaseJWTAuthentication])
@permission_classes([IsSmartBinInternal])
def internal_report_detail(request, report_id):
    """Menampilkan detail laporan sesuai hak akses pengguna."""

    try:

        if request.query_params:
            raise InvalidInternalReportQuery(
                "Parameter query tidak didukung."
            )

        result = get_internal_report_detail(
            user_id=request.user.id,
            report_id=report_id,
        )

    except InvalidInternalReportQuery as exc:
        response = Response(
            {"detail": str(exc)},
            status=400,
        )

    except InternalReportAccessDenied:
        response = Response(
            {
                "detail": (
                    "Anda tidak memiliki akses "
                    "laporan internal."
                )
            },
            status=403,
        )

    except InternalReportNotFound:
        response = Response(
            {"detail": "Laporan tidak ditemukan."},
            status=404,
        )

    except ReportStorageError:
        response = Response(
            {
                "detail": (
                    "Detail laporan sementara "
                    "tidak tersedia."
                )
            },
            status=503,
        )

    else:
        response = Response(
            result,
            status=200,
        )

    response["Cache-Control"] = "no-store"

    return response

from django.views.decorators.cache import never_cache
from rest_framework.decorators import parser_classes
from rest_framework.parsers import JSONParser

from .report_handling_service import (
    handle_operational_report,
    review_internal_report,
)

from .report_handling_validation import (
    InvalidReportHandlingPayload,
)

from .report_transitions import InvalidReportTransition


def execute_report_handling(request, report_id, service):
    try:
        if request.query_params:
            raise InvalidInternalReportQuery(
                "Parameter query tidak didukung."
            )

        result = service(
            user_id=request.user.id,
            report_id=report_id,
            payload=request.data,
        )

    except (
        InvalidReportHandlingPayload,
        InvalidInternalReportQuery,
    ) as exc:
        response = Response(
            {"detail": str(exc)},
            status=400,
        )

    except InternalReportAccessDenied:
        response = Response(
            {"detail": "Anda tidak memiliki akses penanganan laporan."},
            status=403,
        )

    except InternalReportNotFound:
        response = Response(
            {"detail": "Laporan tidak ditemukan."},
            status=404,
        )

    except InvalidReportTransition as exc:
        response = Response(
            {"detail": str(exc)},
            status=409,
        )

    except ReportStorageError:
        response = Response(
            {"detail": "Penanganan laporan sementara tidak tersedia."},
            status=503,
        )

    else:
        response = Response(result, status=200)

    response["Cache-Control"] = "no-store"

    return response


@never_cache
@api_view(["PATCH"])
@authentication_classes([SupabaseJWTAuthentication])
@permission_classes([IsSmartBinInternal])
@parser_classes([JSONParser])
def internal_report_status(request, report_id):
    return execute_report_handling(
        request,
        report_id,
        handle_operational_report,
    )


@never_cache
@api_view(["PATCH"])
@authentication_classes([SupabaseJWTAuthentication])
@permission_classes([IsSmartBinInternal])
@parser_classes([JSONParser])
def internal_report_review(request, report_id):
    return execute_report_handling(
        request,
        report_id,
        review_internal_report,
    )
