"""Internal notification REST API for SmartBin Sprint 7."""

from django.views.decorators.cache import never_cache

from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    parser_classes,
)

from rest_framework.response import Response
from rest_framework.parsers import JSONParser
from rest_framework.exceptions import ParseError

from .supabase_jwt_auth import SupabaseJWTAuthentication

from .permissions import (
    IsSmartBinInternal,
    IsSmartBinNotificationRecipient,
)

from .collection_service import (
    InvalidCollectionPayload,
    CollectionAccessDenied,
)

from .collection_views import (
    parse_collection_pagination,
)

from .notification_service import (
    list_collection_notifications,
    InvalidNotificationQuery,
    NotificationStorageError,
)


from .notification_read_service import (
    mark_collection_notification_read,
    mark_all_collection_notifications_read,
    InvalidNotificationReadPayload,
    NotificationNotFound,
)


@never_cache
@api_view(["GET"])
@authentication_classes([SupabaseJWTAuthentication])
@permission_classes([IsSmartBinInternal])
def collection_notifications(request):
    """Return missed collection notifications for internal users."""

    try:

        limit, offset = parse_collection_pagination(
            request.query_params
        )

        result = list_collection_notifications(
            user_id=request.user.id,
            limit=limit,
            offset=offset,
        )

    except (
        InvalidCollectionPayload,
        InvalidNotificationQuery,
    ) as exc:

        response = Response(
            {"detail": str(exc)},
            status=400,
        )

    except CollectionAccessDenied:

        response = Response(
            {
                "detail": (
                    "Anda tidak memiliki akses "
                    "notifikasi pengangkutan."
                )
            },
            status=403,
        )

    except NotificationStorageError:

        response = Response(
            {
                "detail": (
                    "Notifikasi pengangkutan "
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


def notification_read_response(
    request,
    operation,
):
    """Execute a read receipt operation safely."""

    try:

        if request.query_params:

            raise InvalidNotificationReadPayload(
                "Parameter URL tidak diperbolehkan."
            )

        result = operation(
            user_id=request.user.id,
            payload=request.data,
        )

    except ParseError:

        response = Response(
            {
                "detail": (
                    "Format JSON tidak valid."
                ),
            },
            status=400,
        )

    except InvalidNotificationReadPayload as exc:

        response = Response(
            {"detail": str(exc)},
            status=400,
        )

    except CollectionAccessDenied:

        response = Response(
            {
                "detail": (
                    "Anda tidak memiliki akses "
                    "untuk menandai notifikasi."
                ),
            },
            status=403,
        )

    except NotificationNotFound:

        response = Response(
            {
                "detail": (
                    "Notifikasi pengangkutan "
                    "tidak ditemukan."
                ),
            },
            status=404,
        )

    except NotificationStorageError:

        response = Response(
            {
                "detail": (
                    "Status baca notifikasi sementara "
                    "tidak dapat disimpan."
                ),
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


@never_cache
@api_view(["POST"])
@authentication_classes([SupabaseJWTAuthentication])
@permission_classes([
    IsSmartBinNotificationRecipient,
])
@parser_classes([JSONParser])
def collection_notification_read(request):
    """Mark one collection notification as read."""

    return notification_read_response(
        request,
        mark_collection_notification_read,
    )


@never_cache
@api_view(["POST"])
@authentication_classes([SupabaseJWTAuthentication])
@permission_classes([
    IsSmartBinNotificationRecipient,
])
@parser_classes([JSONParser])
def collection_notifications_read_all(request):
    """Mark all available collection notifications as read."""

    return notification_read_response(
        request,
        mark_all_collection_notifications_read,
    )
