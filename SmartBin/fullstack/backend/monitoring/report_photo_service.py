"""Private photo storage for SmartBin citizen reports."""

import os
import logging
from io import BytesIO
from uuid import uuid4

import requests

from PIL import Image, ImageOps, UnidentifiedImageError

from django.db import connection, transaction, DatabaseError

from .report_service import (
    create_report,
    ReportStorageError,
)

from .report_validation import (
    validate_report_payload,
    InvalidReportPayload,
)


logger = logging.getLogger(__name__)

BUCKET = "laporan-warga"

MAX_UPLOAD_BYTES = 3 * 1024 * 1024
MAX_IMAGE_PIXELS = 20000000

ALLOWED_FORMATS = {
    "JPEG",
    "PNG",
    "WEBP",
}


def prepare_report_image(upload):

    if not 0 < upload.size <= MAX_UPLOAD_BYTES:
        raise InvalidReportPayload(
            "Ukuran foto unggahan maksimal 3 MB."
        )

    try:
        upload.seek(0)

        with Image.open(upload) as image:

            if image.format not in ALLOWED_FORMATS:
                raise InvalidReportPayload(
                    "Gunakan gambar JPEG, PNG, atau WebP."
                )

            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise InvalidReportPayload(
                    "Resolusi foto terlalu besar."
                )

            image.verify()

        upload.seek(0)

        with Image.open(upload) as image:

            image = ImageOps.exif_transpose(image)
            image.thumbnail((1600, 1600))
            image = image.convert("RGB")

            # Encoding ulang untuk membuang metadata asli.
            clean = Image.new("RGB", image.size)
            clean.paste(image)

            output = BytesIO()

            clean.save(
                output,
                format="JPEG",
                quality=82,
                optimize=True,
            )

            data = output.getvalue()

    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        ValueError,
    ) as exc:

        if isinstance(exc, InvalidReportPayload):
            raise

        raise InvalidReportPayload(
            "File foto rusak atau tidak valid."
        ) from None

    if len(data) > MAX_UPLOAD_BYTES:
        raise InvalidReportPayload(
            "Foto masih terlalu besar setelah diproses."
        )

    return data


def storage_config():

    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    key = os.getenv("SUPABASE_SECRET_KEY", "")

    if not url.startswith("https://") or not key.startswith("sb_secret_"):
        raise ReportStorageError(
            "Konfigurasi penyimpanan foto belum tersedia."
        )

    return url, key


def upload_photo(path, data):

    url, key = storage_config()

    try:
        response = requests.post(
            f"{url}/storage/v1/object/{BUCKET}/{path}",
            headers={
                "apikey": key,
                "Content-Type": "image/jpeg",
                "x-upsert": "false",
            },
            data=data,
            timeout=(5, 20),
            allow_redirects=False,
        )

        if not 200 <= response.status_code < 300:
            raise ReportStorageError(
                "Foto belum dapat disimpan."
            )

    except requests.RequestException:
        raise ReportStorageError(
            "Penyimpanan foto sementara tidak tersedia."
        ) from None


def remove_photo(path):

    url, key = storage_config()

    try:
        response = requests.delete(
            f"{url}/storage/v1/object/{BUCKET}/{path}",
            headers={"apikey": key},
            timeout=(5, 15),
            allow_redirects=False,
        )

        return response.status_code in (200, 204, 404)

    except requests.RequestException:
        return False


def create_report_with_photo(request):

    fields = request.data

    allowed = {
        "id_tong",
        "nama_pelapor",
        "kategori",
        "deskripsi",
        "foto",
    }

    if set(fields) - allowed:
        raise InvalidReportPayload(
            "Payload mengandung field tidak diizinkan."
        )

    for field in fields:
        if len(fields.getlist(field)) != 1:
            raise InvalidReportPayload(
                "Field laporan tidak boleh berulang."
            )

    if set(request.FILES) - {"foto"}:
        raise InvalidReportPayload(
            "Field lampiran tidak valid."
        )

    raw_id = fields.get("id_tong", "")

    if (
        not isinstance(raw_id, str)
        or not raw_id.isascii()
        or not raw_id.isdecimal()
        or len(raw_id) > 19
    ):
        raise InvalidReportPayload(
            "ID tempat sampah tidak valid."
        )

    bin_id = int(raw_id)

    if not 1 <= bin_id <= 9223372036854775807:
        raise InvalidReportPayload(
            "ID tempat sampah tidak valid."
        )

    payload = {
        "id_tong": bin_id,
        "nama_pelapor": fields.get("nama_pelapor"),
        "kategori": fields.get("kategori"),
        "deskripsi": fields.get("deskripsi"),
    }

    validate_report_payload(payload)

    photo = request.FILES.get("foto")

    if photo is None:
        if "foto" in fields:
            raise InvalidReportPayload(
                "Lampiran foto tidak valid."
            )

        return create_report(payload)

    image_data = prepare_report_image(photo)

    path = f"reports/{uuid4().hex}.jpg"

    upload_attempted = False

    try:
        with transaction.atomic():

            report = create_report(payload)

            upload_attempted = True
            upload_photo(path, image_data)

            with connection.cursor() as cursor:

                cursor.execute(
                    """
                    UPDATE public.laporan_warga
                    SET foto_path = %s
                    WHERE kode_pelacakan = %s
                    """,
                    [path, report["kode_pelacakan"]],
                )

                if cursor.rowcount != 1:
                    raise ReportStorageError(
                        "Lampiran gagal dikaitkan dengan laporan."
                    )

    except Exception as exc:

        if upload_attempted:
            try:
                if not remove_photo(path):
                    logger.warning(
                        "Report photo cleanup requires review: %s",
                        path,
                    )
            except Exception:
                logger.warning(
                    "Report photo cleanup requires review: %s",
                    path,
                )

        if isinstance(exc, DatabaseError):
            raise ReportStorageError(
                "Penyimpanan laporan sementara tidak tersedia."
            ) from None

        raise

    return report
