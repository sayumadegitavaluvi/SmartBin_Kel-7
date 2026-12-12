"""Waste collection REST API for SmartBin Sprint 7."""

from django.views.decorators.cache import never_cache

from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    parser_classes,
)

from rest_framework.parsers import JSONParser
from rest_framework.response import Response

from .supabase_jwt_auth import SupabaseJWTAuthentication
from .permissions import (
    IsSmartBinPetugas,
    IsSmartBinInternal,
)

from .collection_service import (
    confirm_collection,
    list_collection_history,
    InvalidCollectionPayload,
    CollectionAccessDenied,
    CollectionBinNotFound,
    CollectionBinNotEligible,
    CollectionAlreadyConfirmed,
    CollectionDateChanged,
    CollectionStorageError,
)


@never_cache
@api_view(["POST"])
@authentication_classes([SupabaseJWTAuthentication])
@permission_classes([IsSmartBinPetugas])
@parser_classes([JSONParser])
def collection_confirm(request):
    """Record a collection confirmation by Petugas."""

    try:

        if request.query_params:
            raise InvalidCollectionPayload(
                "Parameter query tidak didukung."
            )

        result = confirm_collection(
            user_id=request.user.id,
            payload=request.data,
        )

    except InvalidCollectionPayload as exc:

        response = Response(
            {"detail": str(exc)},
            status=400,
        )

    except CollectionAccessDenied:

        response = Response(
            {
                "detail": (
                    "Anda tidak memiliki hak akses "
                    "konfirmasi pengangkutan."
                )
            },
            status=403,
        )

    except CollectionBinNotFound as exc:

        response = Response(
            {"detail": str(exc)},
            status=404,
        )

    except CollectionBinNotEligible as exc:

        response = Response(
            {
                "detail": str(exc),
                "code": "collection_bin_not_eligible",
            },
            status=409,
        )

    except CollectionAlreadyConfirmed as exc:

        response = Response(
            {
                "detail": str(exc),
                "code": "collection_already_confirmed",
            },
            status=409,
        )

    except CollectionDateChanged as exc:

        response = Response(
            {
                "detail": str(exc),
                "code": "collection_date_changed",
            },
            status=409,
        )

    except CollectionStorageError:

        response = Response(
            {
                "detail": (
                    "Konfirmasi pengangkutan "
                    "sementara tidak tersedia."
                )
            },
            status=503,
        )

    else:

        response = Response(
            result,
            status=201,
        )

    response["Cache-Control"] = "no-store"

    return response


def parse_collection_pagination(query_params):
    """Validate collection history pagination."""

    allowed_fields = {"limit", "offset"}

    if set(query_params) - allowed_fields:
        raise InvalidCollectionPayload(
            "Parameter query tidak didukung."
        )

    for field in allowed_fields:

        if len(query_params.getlist(field)) > 1:
            raise InvalidCollectionPayload(
                "Parameter query tidak boleh berulang."
            )

    try:

        limit = int(
            query_params.get("limit", "50")
        )

        offset = int(
            query_params.get("offset", "0")
        )

    except (ValueError, TypeError):

        raise InvalidCollectionPayload(
            "Limit dan offset harus berupa bilangan bulat."
        ) from None

    if not 1 <= limit <= 100:
        raise InvalidCollectionPayload(
            "Limit harus berada antara 1 dan 100."
        )

    if not 0 <= offset <= 1000000:
        raise InvalidCollectionPayload(
            "Offset tidak valid."
        )

    return limit, offset


@never_cache
@api_view(["GET"])
@authentication_classes([SupabaseJWTAuthentication])
@permission_classes([IsSmartBinInternal])
def collection_history(request):
    """Return authorized collection history."""

    try:

        limit, offset = parse_collection_pagination(
            request.query_params
        )

        result = list_collection_history(
            user_id=request.user.id,
            limit=limit,
            offset=offset,
        )

    except InvalidCollectionPayload as exc:

        response = Response(
            {"detail": str(exc)},
            status=400,
        )

    except CollectionAccessDenied:

        response = Response(
            {
                "detail": (
                    "Anda tidak memiliki akses "
                    "riwayat pengangkutan."
                )
            },
            status=403,
        )

    except CollectionStorageError:

        response = Response(
            {
                "detail": (
                    "Riwayat pengangkutan "
                    "sementara tidak tersedia."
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
