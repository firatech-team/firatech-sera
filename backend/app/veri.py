"""Veri adımı: Open-Meteo'dan üç modelin saatlik sıcaklık tahminini çeker ve kalite kontrolü yapar."""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

import httpx

MODELLER = {"ecmwf": "ecmwf_ifs025", "gfs": "gfs_seamless", "icon": "icon_seamless"}
VERI_DIZINI = Path(os.getenv("VERI_DIZINI", Path(__file__).resolve().parent.parent))
ONBELLEK = VERI_DIZINI / "onbellek_tahmin.json"
ADRES = "https://api.open-meteo.com/v1/forecast"


def onbellek_yolu(enlem: float, boylam: float) -> Path:
    """Konuma özel önbellek dosyası (birden çok sera bölgesi için)."""
    return VERI_DIZINI / f"onbellek_tahmin_{enlem:.3f}_{boylam:.3f}.json"


def tahmin_cek(enlem: float, boylam: float, gun: int = 3, onbellek: Path | None = None, gecmis_gun: int = 0) -> dict:
    """Canlı tahmini çeker; başarısız olursa son önbelleği döndürür (final günü internet kesilirse)."""
    onbellek = onbellek or ONBELLEK
    parametreler = {
        "latitude": enlem,
        "longitude": boylam,
        "hourly": "temperature_2m",
        "models": ",".join(MODELLER.values()),
        "timezone": "Europe/Istanbul",
        "forecast_days": gun,
        "past_days": gecmis_gun,
    }
    from . import ag
    try:
        if not ag.cevrimici():
            raise ConnectionError("çevrim dışı")
        cevap = httpx.get(ADRES, params=parametreler, timeout=15)
        cevap.raise_for_status()
        ham = cevap.json()
        onbellek.parent.mkdir(parents=True, exist_ok=True)
        onbellek.write_text(json.dumps(ham))
        kaynak = "canli"
    except Exception:
        if not onbellek.exists():
            raise
        ham = json.loads(onbellek.read_text())
        kaynak = "onbellek"
    sonuc = ayristir(ham)
    sonuc["kaynak"] = kaynak
    sonuc["onbellek_zamani"] = datetime.fromtimestamp(onbellek.stat().st_mtime).isoformat(timespec="minutes")
    return sonuc


def ayristir(ham: dict) -> dict:
    saatlik = ham["hourly"]
    saatler = [datetime.fromisoformat(s) for s in saatlik["time"]]
    modeller = {kisa: saatlik.get(f"temperature_2m_{uzun}") for kisa, uzun in MODELLER.items()}
    modeller = {k: v for k, v in modeller.items() if v is not None}
    return {"saatler": saatler, "modeller": modeller, "uyarilar": kalite_kontrol(saatler, modeller)}


def kalite_kontrol(saatler, modeller) -> list[str]:
    """Eksik, fiziksel olarak imkânsız ve ani sıçrayan değerleri işaretler. Veriyi değiştirmez."""
    notlar = []
    for ad, degerler in modeller.items():
        for i, t in enumerate(degerler):
            if t is None:
                notlar.append(f"{ad}: {saatler[i]:%d.%m %H:%M} eksik")
            elif not -40 <= t <= 55:
                notlar.append(f"{ad}: {saatler[i]:%d.%m %H:%M} imkânsız değer {t}")
            elif i and degerler[i - 1] is not None and abs(t - degerler[i - 1]) > 8:
                notlar.append(f"{ad}: {saatler[i]:%d.%m %H:%M} ani sıçrama")
    return notlar
