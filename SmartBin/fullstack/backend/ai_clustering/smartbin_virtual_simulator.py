from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd


def generate_virtual_history(tanggal):
    tanggal = date.fromisoformat(tanggal)

    timezone = ZoneInfo("Asia/Jakarta")
    start = datetime(
        tanggal.year, tanggal.month, tanggal.day,
        6, 0, tzinfo=timezone
    )

    scenarios = {
        "SB-V001": (10, 25),
        "SB-V002": (15, 30),
        "SB-V003": (20, 35),
        "SB-V004": (35, 65),
        "SB-V005": (40, 70),
        "SB-V006": (45, 75),
        "SB-V007": (70, 95),
        "SB-V008": (75, 98),
    }

    records = []

    for kode, (awal, akhir) in scenarios.items():
        for step in range(145):
            timestamp = start + timedelta(minutes=step * 5)
            progress = step / 144
            fill = awal + (akhir - awal) * progress

            records.append({
                "Container_ID": kode,
                "Date": timestamp,
                "Fill": round(fill, 2),
            })

    return pd.DataFrame(
        records,
        columns=["Container_ID", "Date", "Fill"]
    )
