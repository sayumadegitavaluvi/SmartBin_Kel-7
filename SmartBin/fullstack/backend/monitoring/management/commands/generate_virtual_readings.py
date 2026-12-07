import hashlib
import random
from datetime import datetime, timedelta, timezone, time
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction


JAKARTA = ZoneInfo("Asia/Jakarta")
EXPECTED_BINS = [f"SB-V{i:03d}" for i in range(1, 9)]


def current_slot():
    now = datetime.now(timezone.utc)
    return now.replace(
        minute=(now.minute // 5) * 5,
        second=0,
        microsecond=0,
    )


def pickup_schedule(day):
    """
    Jadwal pengangkutan bergantian setiap hari.

    V001 mulai pukul 07.00 WIB.
    Tujuh tong lainnya menggunakan slot acak unik
    dengan jarak minimal 10 menit.
    """
    seed = int.from_bytes(
        hashlib.sha256(day.isoformat().encode()).digest()[:8],
        "big",
    )
    rng = random.Random(seed)

    offsets = rng.sample(
        list(range(10, 121, 10)),
        7,
    )

    schedule = {"SB-V001": 0}

    for code, offset in zip(EXPECTED_BINS[1:], offsets):
        schedule[code] = offset

    base = datetime.combine(
        day,
        time(7, 0),
        tzinfo=JAKARTA,
    )

    return {
        code: base + timedelta(minutes=offset)
        for code, offset in schedule.items()
    }


def next_fill(previous, index, slot):
    """
    Kenaikan bertahap pada setiap pembacaan.
    Tidak mengosongkan tong secara otomatis
    hanya karena kepenuhan mencapai 95%.
    """
    if previous is None:
        return round(12 + index * 9, 2)

    slot_number = int(slot.timestamp() // 300)

    increment = 0.15 + index * 0.045
    increment += (
        (slot_number + index * 3) % 5
    ) * 0.035

    return round(min(100, previous + increment), 2)


class Command(BaseCommand):
    help = (
        "Pembacaan virtual 5 menit dengan "
        "pengangkutan bergantian setiap hari."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--write",
            action="store_true",
            help="Simpan pembacaan ke Supabase.",
        )

    def handle(self, *args, **options):
        write = options["write"]
        slot = current_slot()

        self.stdout.write(
            "=== SMARTBIN VIRTUAL SENSOR ==="
        )
        self.stdout.write(
            f"Mode: {'WRITE' if write else 'DRY RUN'}"
        )

        with transaction.atomic():
            with connection.cursor() as cursor:

                if write:
                    cursor.execute(
                        "SELECT pg_advisory_xact_lock(%s, %s)",
                        [271828, 314159],
                    )
                    slot = current_slot()

                end = slot + timedelta(minutes=5)
                local_day = slot.astimezone(JAKARTA).date()
                schedule = pickup_schedule(local_day)

                self.stdout.write(
                    f"Tanggal WIB: {local_day}"
                )
                self.stdout.write(
                    f"Slot WIB: {slot.astimezone(JAKARTA)}"
                )

                cursor.execute("""
                    SELECT id_tong, kode_tong
                    FROM public.tong_sampah
                    WHERE jenis_tong = 'virtual'
                      AND status_aktif IS TRUE
                      AND kode_tong = ANY(%s)
                    ORDER BY kode_tong
                """, [EXPECTED_BINS])

                bins = cursor.fetchall()

                if [row[1] for row in bins] != EXPECTED_BINS:
                    raise CommandError(
                        "Delapan tong virtual tidak lengkap."
                    )

                inserted = 0

                for index, (bin_id, code) in enumerate(bins, 1):

                    pickup_at = schedule[code]
                    pickup_utc = pickup_at.astimezone(timezone.utc)

                    cursor.execute("""
                        SELECT tingkat_kepenuhan,
                               waktu_pembacaan
                        FROM public.sensor_data
                        WHERE id_tong = %s
                          AND sumber_data = 'simulasi'
                        ORDER BY waktu_pembacaan DESC,
                                 id_data DESC
                        LIMIT 1
                    """, [bin_id])

                    latest = cursor.fetchone()

                    self.stdout.write(
                        f"{code} | Jadwal angkut: "
                        f"{pickup_at:%H:%M} WIB"
                    )

                    if latest and latest[1] >= slot:
                        self.stdout.write(
                            "  LEWATI: slot sudah terisi "
                            "atau ada data lebih baru"
                        )
                        continue

                    previous = (
                        float(latest[0]) if latest else None
                    )

                    # Pengosongan hanya ketika jadwal
                    # hari ini sudah tercapai dan belum
                    # tercermin dalam pembacaan terbaru.
                    due_for_pickup = (
                        slot >= pickup_utc
                        and (
                            latest is None
                            or latest[1] < pickup_utc
                        )
                    )

                    if due_for_pickup:
                        fill = 0.0
                        event = "PENGOSONGAN"
                    else:
                        fill = next_fill(
                            previous, index, slot
                        )
                        event = "PENGISIAN"

                    if write:
                        cursor.execute("""
                            INSERT INTO public.sensor_data (
                                id_tong,
                                id_perangkat,
                                jarak_sensor,
                                tingkat_kepenuhan,
                                waktu_pembacaan,
                                sumber_data
                            )
                            SELECT
                                %s, NULL, NULL, %s, %s,
                                'simulasi'
                            WHERE NOT EXISTS (
                                SELECT 1
                                FROM public.sensor_data
                                WHERE id_tong = %s
                                  AND sumber_data = 'simulasi'
                                  AND waktu_pembacaan >= %s
                                  AND waktu_pembacaan < %s
                            )
                            RETURNING id_data
                        """, [
                            bin_id,
                            fill,
                            slot,
                            bin_id,
                            slot,
                            end,
                        ])

                        result = cursor.fetchone()

                        if result:
                            inserted += 1
                            self.stdout.write(
                                f"  TERSIMPAN {fill:.2f}% "
                                f"({event})"
                            )
                        else:
                            self.stdout.write(
                                "  LEWATI: sudah ada"
                            )
                    else:
                        self.stdout.write(
                            f"  PREVIEW {fill:.2f}% "
                            f"({event})"
                        )

        if write:
            self.stdout.write(
                f"Total pembacaan baru: {inserted}"
            )
        else:
            self.stdout.write(
                "Tidak ada data yang ditulis."
            )

        self.stdout.write("=== SELESAI ===")
