import re
import requests

from django.db import connection, DatabaseError
from django.http import HttpResponse
from django.views.decorators.cache import never_cache

from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.response import Response

from .supabase_jwt_auth import SupabaseJWTAuthentication
from .permissions import IsSmartBinInternal
from .role_service import get_internal_role, RoleLookupError
from .report_photo_service import storage_config, BUCKET
from .report_service import ReportStorageError


@never_cache
@api_view(["GET"])
@authentication_classes([SupabaseJWTAuthentication])
@permission_classes([IsSmartBinInternal])
def internal_report_photo(request, report_id):

    if not 1 <= report_id <= 9223372036854775807:
        return Response({"detail": "ID laporan tidak valid."}, status=400)

    try:
        role = get_internal_role(request.user.id)

        if role not in ("admin", "petugas", "pengelola"):
            return Response({"detail": "Akses ditolak."}, status=403)

        with connection.cursor() as cursor:

            cursor.execute(
                """
                SELECT foto_path
                FROM public.laporan_warga
                WHERE id_laporan = %s
                  AND (%s = 'admin' OR assigned_role = %s)
                LIMIT 1
                """,
                [report_id, role, role],
            )

            row = cursor.fetchone()

        if not row or not row[0]:
            return Response(
                {"detail": "Foto laporan tidak tersedia."},
                status=404,
            )

        path = row[0]

        if not re.fullmatch(r"reports/[a-f0-9]{32}[.]jpg", path):
            raise ReportStorageError("Path foto tidak valid.")

        url, key = storage_config()

        with requests.get(
            f"{url}/storage/v1/object/authenticated/{BUCKET}/{path}",
            headers={"apikey": key},
            timeout=(5, 20),
            allow_redirects=False,
            stream=True,
        ) as result:

            if result.status_code != 200:
                raise ReportStorageError("Foto tidak tersedia.")

            data = bytearray()

            for chunk in result.iter_content(65536):
                data.extend(chunk)

                if len(data) > 3 * 1024 * 1024:
                    raise ReportStorageError("Ukuran foto tidak valid.")

        if not data.startswith(bytes.fromhex("ffd8ff")):
            raise ReportStorageError("Format foto tidak valid.")

        response = HttpResponse(
            bytes(data),
            content_type="image/jpeg",
        )

        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"

        return response

    except (
        DatabaseError,
        RoleLookupError,
        ReportStorageError,
        requests.RequestException,
    ):
        return Response(
            {"detail": "Foto sementara tidak dapat diakses."},
            status=503,
        )
