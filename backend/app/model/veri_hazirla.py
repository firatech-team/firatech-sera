"""Eğitim verisi indirme: Open-Meteo geçmiş tahminleri (3 model) + arşiv analizi (Kumluca'da ECMWF IFS 9 km, ERA5 değil — #4) → tek CSV.

Kullanım (backend/ klasöründen, internet gerekir):
    python -m app.model.veri_hazirla --enlem 36.37 --boylam 30.29 --baslangic 2022-01-01 --bitis 2026-10-31 \\
        --cikti veri/kumluca.csv
    python -m app.model.egitim --veri veri/kumluca.csv --olay don --algoritma hepsi --etkin

Notlar
- Historical Forecast API her saat için en taze tahmini birleştirir; bu, uzun ufuktaki hatayı olduğundan
  küçük gösterir. Model ilk sürüm için yeterli; "kaç saat önce" sorusu backtest/ ile Previous Runs üzerinden ölçülür.
- Modellerin arşivi farklı tarihlerde başlar; eksik model değerleri NaN kalır, özellik adımı ortalamayla doldurur.
- Arşiv analizi ölçüm değildir, ızgara noktasına göre gece minimumu birkaç °C değişir; istasyon verisi bulunursa `gozlem` sütunu onunla değiştirilmeli.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import httpx
import pandas as pd

from ..veri import MODELLER

GECMIS_TAHMIN = "https://historical-forecast-api.open-meteo.com/v1/forecast"
ARSIV = "https://archive-api.open-meteo.com/v1/archive"


def _parcalar(bas: str, bit: str, ay: int = 6):
    """Uzun aralıkları API sınırlarına takılmamak için parçalara böler."""
    t = pd.Timestamp(bas)
    son = pd.Timestamp(bit)
    while t <= son:
        u = min(t + pd.DateOffset(months=ay) - pd.Timedelta(days=1), son)
        yield t.strftime("%Y-%m-%d"), u.strftime("%Y-%m-%d")
        t = u + pd.Timedelta(days=1)


def indir(enlem: float, boylam: float, baslangic: str, bitis: str) -> pd.DataFrame:
    parcalar = []
    for b, s in _parcalar(baslangic, bitis):
        ortak = {"latitude": enlem, "longitude": boylam, "start_date": b, "end_date": s,
                 "hourly": "temperature_2m", "timezone": "Europe/Istanbul"}
        t = httpx.get(GECMIS_TAHMIN, params={**ortak, "models": ",".join(MODELLER.values())}, timeout=60)
        t.raise_for_status()
        g = httpx.get(ARSIV, params=ortak, timeout=60)
        g.raise_for_status()
        th, gh = t.json()["hourly"], g.json()["hourly"]
        df = pd.DataFrame({"zaman": pd.to_datetime(th["time"])})
        for kisa, uzun in MODELLER.items():
            df[kisa] = th.get(f"temperature_2m_{uzun}")
        gozlem = pd.Series(gh["temperature_2m"], index=pd.to_datetime(gh["time"]))
        df["gozlem"] = df["zaman"].map(gozlem)
        parcalar.append(df)
        print(f"  {b} – {s}: {len(df)} saat")
    return pd.concat(parcalar, ignore_index=True).dropna(subset=["gozlem"])


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--enlem", type=float, default=36.37)
    a.add_argument("--boylam", type=float, default=30.29)
    a.add_argument("--baslangic", default="2022-01-01")
    a.add_argument("--bitis", default="2026-10-31")
    a.add_argument("--cikti", type=Path, default=Path("veri/egitim.csv"))
    g = a.parse_args(argv)
    df = indir(g.enlem, g.boylam, g.baslangic, g.bitis)
    g.cikti.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(g.cikti, index=False)
    print(f"{len(df)} satır → {g.cikti}")


if __name__ == "__main__":
    main()
