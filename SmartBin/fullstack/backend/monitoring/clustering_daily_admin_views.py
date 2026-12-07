import logging
import hashlib
import hmac
import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

from django.db import connection, transaction

from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    parser_classes,
)
from rest_framework.parsers import JSONParser
from rest_framework.response import Response

from .supabase_jwt_auth import SupabaseJWTAuthentication
from .permissions import IsSmartBinAdmin

from .clustering_daily_service import (
    process_daily_clustering,
)

from .clustering_daily_persistence import (
    persist_daily_clustering,
    MODEL_VERSION,
)


from .clustering_daily_publication import (
    publish_daily_clustering,
)


logger = logging.getLogger(__name__)

ALLOWED_SOURCES = {
    "fisik",
    "simulasi",
    "gabungan",
}


def admin_response(payload, status=200):

    response = Response(payload, status=status)
    response["Cache-Control"] = "no-store"

    return response


@api_view(["POST"])
@authentication_classes([SupabaseJWTAuthentication])
@permission_classes([IsSmartBinAdmin])
@parser_classes([JSONParser])
def clustering_daily_save(request):

    body = request.data

    if (
        not isinstance(body, dict)
        or set(body) != {"tanggal", "sumber"}
    ):
        return admin_response(
            {
                "detail":
                    "Request hanya menerima tanggal "
                    "dan sumber analisis."
            },
            status=400,
        )

    raw_date = body.get("tanggal")
    sumber = body.get("sumber")

    try:

        if not isinstance(raw_date, str):
            raise ValueError()

        parsed = date.fromisoformat(raw_date)

        if parsed.isoformat() != raw_date:
            raise ValueError()

    except (ValueError, TypeError):

        return admin_response(
            {"detail": "Tanggal harus YYYY-MM-DD."},
            status=400,
        )

    today = datetime.now(
        ZoneInfo("Asia/Jakarta")
    ).date()

    if parsed >= today:

        return admin_response(
            {
                "detail":
                    "Penyimpanan hanya diperbolehkan "
                    "untuk tanggal yang telah berakhir."
            },
            status=400,
        )

    if (
        not isinstance(sumber, str)
        or sumber not in ALLOWED_SOURCES
    ):

        return admin_response(
            {
                "detail":
                    "Sumber penyimpanan harus berupa "
                    "histori fisik, simulasi, atau gabungan."
            },
            status=400,
        )

    try:

        with transaction.atomic():

            with connection.cursor() as cursor:

                if not connection.savepoint_ids:

                    cursor.execute(
                        "SET TRANSACTION "
                        "ISOLATION LEVEL REPEATABLE READ"
                    )

                cursor.execute(
                    "SET LOCAL lock_timeout = '5s'"
                )

                cursor.execute(
                    "SET LOCAL statement_timeout = '30s'"
                )

                cursor.execute("""
                    SELECT id_run, status_publikasi
                    FROM public.clustering_daily_runs
                    WHERE tanggal_analisis = %s
                      AND sumber_analisis = %s
                      AND versi_model = %s
                """, [
                    parsed,
                    sumber,
                    MODEL_VERSION,
                ])

                existing = cursor.fetchone()

            if (
                existing is not None
                and existing[1] == "publikasi_pengujian"
            ):

                return admin_response(
                    {
                        "detail":
                            "Snapshot telah dipublikasikan "
                            "dan tidak dapat ditimpa.",
                        "id_run": existing[0],
                        "status_publikasi":
                            "publikasi_pengujian",
                    },
                    status=409,
                )

            # AI output is generated on the server.
            # Never trust clustering results from the browser.

            result = process_daily_clustering(
                tanggal=parsed.isoformat(),
                sumber=sumber,
            )

            saved = persist_daily_clustering(result)

    except ValueError as exc:

        if "tidak dapat ditimpa" in str(exc):

            return admin_response(
                {
                    "detail":
                        "Snapshot telah dipublikasikan "
                        "dan tidak dapat ditimpa."
                },
                status=409,
            )

        logger.exception(
            "Daily clustering persistence validation failed"
        )

        return admin_response(
            {
                "detail":
                    "Hasil analisis belum dapat disimpan."
            },
            status=503,
        )

    except Exception as exc:

        sqlstate = getattr(
            getattr(exc, "__cause__", None),
            "sqlstate",
            None,
        )

        if sqlstate in ("40001", "40P01", "55P03"):

            return admin_response(
                {
                    "detail":
                        "Analisis sedang diproses oleh "
                        "transaksi lain. Silakan coba kembali."
                },
                status=409,
            )

        logger.exception(
            "Admin daily clustering save failed"
        )

        return admin_response(
            {
                "detail":
                    "Penyimpanan hasil AI gagal diproses."
            },
            status=503,
        )

    return admin_response({
        "mode": "pengujian",
        "operasional_tervalidasi": False,
        "status_analisis": result["status"],
        **saved,
    })



@api_view(["POST"])
@authentication_classes([SupabaseJWTAuthentication])
@permission_classes([IsSmartBinAdmin])
@parser_classes([JSONParser])
def clustering_daily_publish(request):

    body = request.data

    if (
        not isinstance(body, dict)
        or set(body) != {"id_run", "revision"}
    ):
        return admin_response(
            {
                "detail":
                    "Request harus berisi identitas "
                    "dan revision snapshot analisis."
            },
            status=400,
        )

    run_id = body.get("id_run")
    revision = body.get("revision")

    if (
        not isinstance(revision, str)
        or len(revision) != 64
        or any(
            char not in "0123456789abcdef"
            for char in revision
        )
    ):

        return admin_response(
            {
                "detail":
                    "Revision snapshot tidak valid."
            },
            status=400,
        )

    if (
        isinstance(run_id, bool)
        or not isinstance(run_id, int)
        or run_id <= 0
        or run_id > 9223372036854775807
    ):
        return admin_response(
            {
                "detail":
                    "Identitas snapshot tidak valid."
            },
            status=400,
        )

    try:

        with transaction.atomic():

            with connection.cursor() as cursor:

                cursor.execute(
                    "SET LOCAL lock_timeout = '5s'"
                )

                cursor.execute(
                    "SET LOCAL statement_timeout = '30s'"
                )

                cursor.execute("""
                    SELECT id_run, versi_model
                    FROM public.clustering_daily_runs
                    WHERE id_run = %s
                    FOR UPDATE
                """, [run_id])

                snapshot = cursor.fetchone()

            if snapshot is None:

                return admin_response(
                    {
                        "detail":
                            "Snapshot analisis "
                            "tidak ditemukan."
                    },
                    status=404,
                )

            if snapshot[1] != MODEL_VERSION:

                return admin_response(
                    {
                        "detail":
                            "Versi model snapshot tidak "
                            "sesuai dengan versi aktif."
                    },
                    status=409,
                )

            reviewed = read_daily_snapshot(run_id)

            if reviewed is None:

                return admin_response(
                    {
                        "detail":
                            "Snapshot analisis tidak ditemukan."
                    },
                    status=404,
                )

            if not hmac.compare_digest(
                reviewed["revision"],
                revision,
            ):

                return admin_response(
                    {
                        "detail":
                            "Snapshot berubah setelah diperiksa. "
                            "Silakan periksa hasil terbaru "
                            "sebelum melakukan publikasi.",
                        "code": "snapshot_revision_conflict",
                    },
                    status=409,
                )

            if (
                reviewed["sumber"] != "gabungan"
                and reviewed["status_publikasi"] != "publikasi_pengujian"
            ):

                return admin_response(
                    {
                        "detail":
                            "Hanya analisis Semua Tong Sampah "
                            "yang dapat dipublikasikan ke dashboard.",
                        "code": "publication_source_not_allowed",
                    },
                    status=409,
                )

            published = publish_daily_clustering(
                run_id
            )

    except ValueError:

        return admin_response(
            {
                "detail":
                    "Snapshot belum memenuhi "
                    "persyaratan publikasi."
            },
            status=409,
        )

    except Exception as exc:

        sqlstate = getattr(
            getattr(exc, "__cause__", None),
            "sqlstate",
            None,
        )

        if sqlstate in (
            "40001",
            "40P01",
            "55P03",
        ):

            return admin_response(
                {
                    "detail":
                        "Snapshot sedang diproses. "
                        "Silakan coba kembali."
                },
                status=409,
            )

        logger.exception(
            "Admin daily clustering publication failed"
        )

        return admin_response(
            {
                "detail":
                    "Publikasi hasil AI "
                    "gagal diproses."
            },
            status=503,
        )

    return admin_response({
        "mode": "pengujian",
        **published,
        "operasional_tervalidasi": False,
    })


def snapshot_revision(snapshot):

    content = {
        key: value
        for key, value in snapshot.items()
        if key not in {
            "revision",
            "status_publikasi",
            "waktu_publikasi",
        }
    }

    canonical = json.dumps(
        content,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )

    return hashlib.sha256(
        canonical.encode("utf-8")
    ).hexdigest()


def read_daily_snapshot(run_id):

    with connection.cursor() as cursor:

        cursor.execute("""
            SELECT id_run,
                   tanggal_analisis,
                   sumber_analisis,
                   versi_model,
                   jumlah_pembacaan,
                   jumlah_tong,
                   jumlah_terkelompok,
                   status,
                   waktu_analisis,
                   status_publikasi,
                   waktu_publikasi
            FROM public.clustering_daily_runs
            WHERE id_run = %s
        """, [run_id])

        run = cursor.fetchone()

        if run is None:
            return None

        cursor.execute("""
            SELECT t.kode_tong,
                   t.jenis_tong,
                   r.sumber_data,
                   r.cluster_id,
                   r.profil_cluster,
                   r.rata_rata_fill_waktu,
                   r.durasi_valid_jam,
                   r.jumlah_interval_valid,
                   r.jumlah_interval_ditolak,
                   r.status_fitur,
                   r.status_clustering,
                   r.interpretasi
            FROM public.clustering_daily_results r
            JOIN public.tong_sampah t
              ON t.id_tong = r.id_tong
            WHERE r.id_run = %s
            ORDER BY t.kode_tong
        """, [run_id])

        rows = cursor.fetchall()

    if len(rows) != run[5]:
        raise ValueError("Snapshot result count mismatch")

    if sum(row[10] == "berhasil" for row in rows) != run[6]:
        raise ValueError("Snapshot clustered count mismatch")

    hasil = []

    for row in rows:

        hasil.append({
            "Container_ID": row[0],
            "jenis_tong": row[1],
            "Sumber_Data": row[2],
            "cluster_id": row[3],
            "profil_cluster": row[4],
            "Rata_rata_Fill_Waktu": (
                float(row[5])
                if row[5] is not None
                else None
            ),
            "Total_Durasi_Valid_Jam": float(row[6]),
            "Jumlah_Interval_Valid": row[7],
            "Jumlah_Interval_Ditolak": row[8],
            "Status_Fitur": row[9],
            "Status_Clustering": row[10],
            "interpretasi": row[11],
        })

    snapshot = {
        "mode": "pengujian",
        "operasional_tervalidasi": False,
        "id_run": run[0],
        "tanggal": run[1].isoformat(),
        "sumber": run[2],
        "versi_model": run[3],
        "jumlah_pembacaan": run[4],
        "jumlah_tong": run[5],
        "jumlah_terkelompok": run[6],
        "jumlah_belum_terkelompok": run[5] - run[6],
        "status_analisis": run[7],
        "waktu_analisis": run[8].isoformat(),
        "status_publikasi": run[9],
        "waktu_publikasi": (
            run[10].isoformat()
            if run[10] is not None
            else None
        ),
        "hasil": hasil,
    }

    snapshot["revision"] = snapshot_revision(
        snapshot
    )

    return snapshot


@api_view(["GET"])
@authentication_classes([SupabaseJWTAuthentication])
@permission_classes([IsSmartBinAdmin])
def clustering_daily_snapshot(request, run_id):

    if run_id <= 0 or run_id > 9223372036854775807:

        return admin_response(
            {"detail": "Identitas snapshot tidak valid."},
            status=400,
        )

    try:

        with transaction.atomic():

            with connection.cursor() as cursor:

                if not connection.savepoint_ids:

                    cursor.execute(
                        "SET TRANSACTION "
                        "ISOLATION LEVEL REPEATABLE READ, "
                        "READ ONLY"
                    )

                cursor.execute(
                    "SET LOCAL statement_timeout = '15s'"
                )

            snapshot = read_daily_snapshot(run_id)

    except Exception:

        logger.exception(
            "Admin daily snapshot detail failed"
        )

        return admin_response(
            {
                "detail":
                    "Detail snapshot belum dapat ditampilkan."
            },
            status=503,
        )

    if snapshot is None:

        return admin_response(
            {"detail": "Snapshot analisis tidak ditemukan."},
            status=404,
        )

    return admin_response(snapshot)


def read_daily_analysis_history(
    tanggal=None,
    sumber=None,
    status_publikasi=None,
    limit=20,
    offset=0,
):

    conditions = ["versi_model = %s"]
    params = [MODEL_VERSION]

    if tanggal is not None:
        conditions.append("tanggal_analisis = %s")
        params.append(tanggal)

    if sumber is not None:
        conditions.append("sumber_analisis = %s")
        params.append(sumber)

    if status_publikasi is not None:
        conditions.append("status_publikasi = %s")
        params.append(status_publikasi)

    where_sql = " AND ".join(conditions)

    with connection.cursor() as cursor:

        cursor.execute(
            "SELECT COUNT(*) "
            "FROM public.clustering_daily_runs "
            "WHERE " + where_sql,
            params,
        )

        total = cursor.fetchone()[0]

        cursor.execute(
            """
            SELECT id_run,
                   tanggal_analisis,
                   sumber_analisis,
                   versi_model,
                   jumlah_pembacaan,
                   jumlah_tong,
                   jumlah_terkelompok,
                   status,
                   waktu_analisis,
                   status_publikasi,
                   waktu_publikasi
            FROM public.clustering_daily_runs
            WHERE
            """ + where_sql + """
            ORDER BY tanggal_analisis DESC,
                     waktu_analisis DESC,
                     id_run DESC
            LIMIT %s OFFSET %s
            """,
            [*params, limit, offset],
        )

        rows = cursor.fetchall()

    hasil = []

    for row in rows:

        hasil.append({
            "id_run": row[0],
            "tanggal": row[1].isoformat(),
            "sumber": row[2],
            "versi_model": row[3],
            "jumlah_pembacaan": row[4],
            "jumlah_tong": row[5],
            "jumlah_terkelompok": row[6],
            "jumlah_belum_terkelompok": row[5] - row[6],
            "status_analisis": row[7],
            "waktu_analisis": row[8].isoformat(),
            "status_publikasi": row[9],
            "waktu_publikasi": (
                row[10].isoformat()
                if row[10] is not None
                else None
            ),
        })

    return {
        "mode": "pengujian",
        "operasional_tervalidasi": False,
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(hasil) < total,
        "hasil": hasil,
    }


@api_view(["GET"])
@authentication_classes([SupabaseJWTAuthentication])
@permission_classes([IsSmartBinAdmin])
def clustering_daily_history(request):

    query = request.query_params

    allowed = {
        "tanggal",
        "sumber",
        "status",
        "limit",
        "offset",
    }

    if (
        set(query.keys()) - allowed
        or any(
            len(query.getlist(key)) != 1
            for key in query.keys()
        )
    ):

        return admin_response(
            {"detail": "Filter riwayat tidak valid."},
            status=400,
        )

    tanggal = query.get("tanggal")
    sumber = query.get("sumber")
    status_publikasi = query.get("status")

    if tanggal is not None:

        try:

            parsed = date.fromisoformat(tanggal)

            if parsed.isoformat() != tanggal:
                raise ValueError()

            tanggal = parsed

        except (ValueError, TypeError):

            return admin_response(
                {"detail": "Tanggal harus YYYY-MM-DD."},
                status=400,
            )

    if (
        sumber is not None
        and sumber not in ALLOWED_SOURCES
    ):

        return admin_response(
            {"detail": "Jenis tong sampah tidak valid."},
            status=400,
        )

    if (
        status_publikasi is not None
        and status_publikasi not in {
            "draft",
            "publikasi_pengujian",
        }
    ):

        return admin_response(
            {"detail": "Status publikasi tidak valid."},
            status=400,
        )

    try:

        limit = int(query.get("limit", "20"))
        offset = int(query.get("offset", "0"))

        if not 1 <= limit <= 100:
            raise ValueError()

        if not 0 <= offset <= 100000:
            raise ValueError()

    except (ValueError, TypeError):

        return admin_response(
            {"detail": "Parameter halaman tidak valid."},
            status=400,
        )

    try:

        with transaction.atomic():

            with connection.cursor() as cursor:

                if not connection.savepoint_ids:

                    cursor.execute(
                        "SET TRANSACTION "
                        "ISOLATION LEVEL REPEATABLE READ, "
                        "READ ONLY"
                    )

                cursor.execute(
                    "SET LOCAL statement_timeout = '15s'"
                )

            history = read_daily_analysis_history(
                tanggal=tanggal,
                sumber=sumber,
                status_publikasi=status_publikasi,
                limit=limit,
                offset=offset,
            )

    except Exception:

        logger.exception(
            "Admin daily analysis history failed"
        )

        return admin_response(
            {
                "detail":
                    "Riwayat analisis belum dapat ditampilkan."
            },
            status=503,
        )

    return admin_response(history)
