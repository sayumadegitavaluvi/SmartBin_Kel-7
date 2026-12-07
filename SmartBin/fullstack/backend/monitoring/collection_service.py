"""Waste collection service for SmartBin Sprint 7."""

from uuid import UUID

from django.db import (
    connection,
    transaction,
    DatabaseError,
)


class InvalidCollectionPayload(Exception):
    pass


class CollectionAccessDenied(Exception):
    pass


class CollectionBinNotFound(Exception):
    pass


class CollectionBinNotEligible(Exception):
    pass


class CollectionAlreadyConfirmed(Exception):
    pass


class CollectionStorageError(Exception):
    pass


def validate_collection_actor(user_id):
    """Validate authenticated actor identity."""

    try:
        return str(UUID(str(user_id)))

    except (ValueError, TypeError, AttributeError):
        raise CollectionAccessDenied(
            "Identitas pengguna tidak valid."
        ) from None


def validate_collection_payload(payload):
    """Accept only bin identity and optional note."""

    if not isinstance(payload, dict):
        raise InvalidCollectionPayload(
            "Data konfirmasi harus berupa objek JSON."
        )

    if set(payload) - {"id_tong", "catatan"}:
        raise InvalidCollectionPayload(
            "Terdapat parameter yang tidak didukung."
        )

    bin_id = payload.get("id_tong")

    if (
        type(bin_id) is not int
        or not 1 <= bin_id <= 9223372036854775807
    ):
        raise InvalidCollectionPayload(
            "ID tong tidak valid."
        )

    note = payload.get("catatan")

    if note is not None:

        if not isinstance(note, str):
            raise InvalidCollectionPayload(
                "Catatan harus berupa teks."
            )

        if len(note) > 1000 or chr(0) in note:
            raise InvalidCollectionPayload(
                "Catatan tidak valid atau melebihi 1000 karakter."
            )

        note = note.strip() or None

    return bin_id, note


def confirm_collection(user_id, payload):
    """Record one daily physical collection confirmation."""

    actor_id = validate_collection_actor(user_id)

    bin_id, note = validate_collection_payload(
        payload
    )

    try:

        with transaction.atomic():

            with connection.cursor() as cursor:

                cursor.execute("""
                    SELECT role
                    FROM public.user_roles
                    WHERE user_id = %s
                    FOR SHARE
                """, [actor_id])

                roles = cursor.fetchall()

                if roles != [("petugas",)]:
                    raise CollectionAccessDenied(
                        "Hanya Petugas yang dapat "
                        "mengonfirmasi pengangkutan."
                    )

                cursor.execute("""
                    SELECT
                        id_tong,
                        kode_tong,
                        jenis_tong,
                        status_aktif
                    FROM public.tong_sampah
                    WHERE id_tong = %s
                    FOR SHARE
                """, [bin_id])

                bin_row = cursor.fetchone()

                if bin_row is None:
                    raise CollectionBinNotFound(
                        "Tong sampah tidak ditemukan."
                    )

                if (
                    bin_row[2] != "fisik"
                    or bin_row[3] is not True
                ):
                    raise CollectionBinNotEligible(
                        "Konfirmasi hanya tersedia "
                        "untuk tong fisik aktif."
                    )

                cursor.execute("""
                    INSERT INTO
                        public.konfirmasi_pengangkutan (
                            id_tong,
                            id_petugas,
                            tanggal_pengangkutan,
                            catatan
                        )
                    VALUES (
                        %s,
                        %s,
                        (
                            CURRENT_TIMESTAMP
                            AT TIME ZONE 'Asia/Jakarta'
                        )::date,
                        %s
                    )
                    ON CONFLICT ON CONSTRAINT
                        konfirmasi_pengangkutan_unik_harian
                    DO NOTHING
                    RETURNING
                        id_konfirmasi,
                        id_tong,
                        id_petugas,
                        tanggal_pengangkutan,
                        waktu_konfirmasi,
                        status_konfirmasi,
                        catatan
                """, [
                    bin_id,
                    actor_id,
                    note,
                ])

                row = cursor.fetchone()

                if row is None:
                    raise CollectionAlreadyConfirmed(
                        "Pengangkutan tong ini sudah "
                        "dikonfirmasi hari ini."
                    )

                result = {
                    "id_konfirmasi": row[0],
                    "id_tong": row[1],
                    "kode_tong": bin_row[1],
                    "id_petugas": str(row[2]),
                    "tanggal_pengangkutan": (
                        row[3].isoformat()
                    ),
                    "waktu_konfirmasi": (
                        row[4].isoformat()
                    ),
                    "status_konfirmasi": row[5],
                    "catatan": row[6],
                }

    except DatabaseError as exc:

        raise CollectionStorageError(
            "Konfirmasi pengangkutan sementara "
            "tidak tersedia."
        ) from exc

    return {
        "confirmation": result,
    }


def list_collection_history(
    user_id,
    limit=50,
    offset=0,
):
    """Read collection history according to actor role."""

    actor_id = validate_collection_actor(user_id)

    if type(limit) is not int or not 1 <= limit <= 100:
        raise InvalidCollectionPayload(
            "Limit harus berada antara 1 dan 100."
        )

    if type(offset) is not int or not 0 <= offset <= 1000000:
        raise InvalidCollectionPayload(
            "Offset tidak valid."
        )

    try:

        with transaction.atomic():

            with connection.cursor() as cursor:

                cursor.execute("""
                    SELECT role
                    FROM public.user_roles
                    WHERE user_id = %s
                    FOR SHARE
                """, [actor_id])

                roles = cursor.fetchall()

                if (
                    len(roles) != 1
                    or roles[0][0] not in (
                        "admin",
                        "pengelola",
                        "petugas",
                    )
                ):
                    raise CollectionAccessDenied(
                        "Anda tidak memiliki akses "
                        "riwayat pengangkutan."
                    )

                role = roles[0][0]

                sql = """
                    SELECT
                        k.id_konfirmasi,
                        k.id_tong,
                        t.kode_tong,
                        k.id_petugas,
                        k.tanggal_pengangkutan,
                        k.waktu_konfirmasi,
                        k.status_konfirmasi,
                        k.catatan
                    FROM public.konfirmasi_pengangkutan k
                    JOIN public.tong_sampah t
                        ON t.id_tong = k.id_tong
                """

                params = []

                if role == "petugas":

                    sql += """
                        WHERE k.id_petugas = %s
                    """

                    params.append(actor_id)

                sql += """
                    ORDER BY
                        k.waktu_konfirmasi DESC,
                        k.id_konfirmasi DESC
                    LIMIT %s OFFSET %s
                """

                params.extend([
                    limit + 1,
                    offset,
                ])

                cursor.execute(sql, params)

                rows = cursor.fetchall()

    except DatabaseError as exc:

        raise CollectionStorageError(
            "Riwayat pengangkutan sementara "
            "tidak tersedia."
        ) from exc

    results = []

    for row in rows[:limit]:

        results.append({
            "id_konfirmasi": row[0],
            "id_tong": row[1],
            "kode_tong": row[2],
            "id_petugas": str(row[3]),
            "tanggal_pengangkutan": (
                row[4].isoformat()
            ),
            "waktu_konfirmasi": (
                row[5].isoformat()
            ),
            "status_konfirmasi": row[6],
            "catatan": row[7],
        })

    return {
        "role": role,
        "jumlah_konfirmasi": len(results),
        "limit": limit,
        "offset": offset,
        "has_more": len(rows) > limit,
        "results": results,
    }
