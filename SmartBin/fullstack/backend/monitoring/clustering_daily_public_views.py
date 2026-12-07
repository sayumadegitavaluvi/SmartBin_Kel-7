import logging

from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from monitoring.clustering_daily_public_service import (
    get_public_daily_clustering,
)


logger = logging.getLogger(__name__)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def daily_public_clustering(request):

    try:

        payload = get_public_daily_clustering()

    except Exception:

        logger.exception(
            "Public daily clustering overview failed"
        )

        response = Response(
            {
                "detail":
                    "Ringkasan analisis AI sementara "
                    "tidak dapat ditampilkan."
            },
            status=503,
        )

    else:

        response = Response(payload)

    response["Cache-Control"] = "no-store"

    return response
