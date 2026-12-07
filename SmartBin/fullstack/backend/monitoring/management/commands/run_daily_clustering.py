from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand, CommandError

from monitoring.clustering_daily_service import process_daily_clustering


class Command(BaseCommand):
    help = "Menjalankan AI clustering harian SmartBin tanpa mengubah database."

    def add_arguments(self, parser):
        parser.add_argument("--tanggal", type=str, default=None)
        parser.add_argument(
            "--sumber",
            choices=["fisik", "simulasi", "gabungan"],
            default="gabungan",
        )

    def handle(self, *args, **options):
        tanggal = options["tanggal"]

        if tanggal is None:
            tanggal = (
                datetime.now(ZoneInfo("Asia/Jakarta")).date()
                - timedelta(days=1)
            ).isoformat()

        try:
            result = process_daily_clustering(
                tanggal=tanggal,
                sumber=options["sumber"],
            )
        except (ValueError, KeyError, TypeError) as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write("=== SMARTBIN AI CLUSTERING HARIAN ===")
        self.stdout.write(f"Tanggal: {result['tanggal']}")
        self.stdout.write(f"Sumber: {result['sumber']}")
        self.stdout.write(f"Status: {result['status']}")
        self.stdout.write(
            f"Pembacaan: {result['jumlah_pembacaan']}"
        )
        self.stdout.write(
            f"Cluster berhasil: {result['jumlah_cluster_berhasil']}"
        )

        for item in result["hasil"]:
            self.stdout.write(
                f"Tong: {item.get('Container_ID')} | "
                f"Status: {item.get('Status_Clustering')} | "
                f"Profil: {item.get('profil_cluster')}"
            )

        self.stdout.write("Database: tidak diubah")
