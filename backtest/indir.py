"""Geriye dönük test verisi: Open-Meteo Previous Runs (0–3 gün önceki tahminler) + Open-Meteo arşivi (models verilmeden; Kumluca'da ECMWF IFS 9 km analizi döner, ERA5 değil — #4).

    python backtest/indir.py --baslangic 2025-01-01 --bitis 2025-03-31 --cikti backtest/veri/kumluca_2025q1.csv

Çıktı sütunları: zaman, gozlem, ecmwf_d0..d3, gfs_d0..d3, icon_d0..d3
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import httpx
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app.veri import MODELLER  # noqa: E402

ONCEKI = "https://previous-runs-api.open-meteo.com/v1/forecast"
ARSIV = "https://archive-api.open-meteo.com/v1/archive"
GUNLER = (0, 1, 2, 3)


def indir(enlem: float, boylam: float, baslangic: str, bitis: str) -> pd.DataFrame:
    degiskenler = ["temperature_2m"] + [f"temperature_2m_previous_day{n}" for n in GUNLER if n]
    ortak = {"latitude": enlem, "longitude": boylam, "start_date": baslangic, "end_date": bitis,
             "timezone": "Europe/Istanbul"}
    t = httpx.get(ONCEKI, params={**ortak, "hourly": ",".join(degiskenler),
                                  "models": ",".join(MODELLER.values())}, timeout=120)
    t.raise_for_status()
    g = httpx.get(ARSIV, params={**ortak, "hourly": "temperature_2m"}, timeout=120)
    g.raise_for_status()
    th, gh = t.json()["hourly"], g.json()["hourly"]
    df = pd.DataFrame({"zaman": pd.to_datetime(th["time"])})
    for kisa, uzun in MODELLER.items():
        for n in GUNLER:
            ad = "temperature_2m" if n == 0 else f"temperature_2m_previous_day{n}"
            df[f"{kisa}_d{n}"] = th.get(f"{ad}_{uzun}")
    df["gozlem"] = df["zaman"].map(pd.Series(gh["temperature_2m"], index=pd.to_datetime(gh["time"])))
    return df


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--enlem", type=float, default=36.37)
    a.add_argument("--boylam", type=float, default=30.29)
    a.add_argument("--baslangic", required=True)
    a.add_argument("--bitis", required=True)
    a.add_argument("--cikti", type=Path, default=Path(__file__).parent / "veri" / "gecmis.csv")
    g = a.parse_args()
    df = indir(g.enlem, g.boylam, g.baslangic, g.bitis)
    g.cikti.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(g.cikti, index=False)
    print(f"{len(df)} saat → {g.cikti}")


if __name__ == "__main__":
    main()
