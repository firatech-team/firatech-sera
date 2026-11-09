"""Canlı hava: Open-Meteo "current" verisi (15 dakikalık çözünürlük) + son saatlerin dış sıcaklığı.

Konum başına kısa süreli önbellek tutulur (varsayılan 10 dk); internet kesilirse son başarılı değer
"onbellek" etiketiyle döner. Sensör okumalarına o anki dış sıcaklığı eklemek ve panelde "Şu an"
kartlarını doldurmak için kullanılır.
"""
from __future__ import annotations

import json
import time
from datetime import datetime

import httpx

from . import ag
from .veri import VERI_DIZINI

ADRES = "https://api.open-meteo.com/v1/forecast"
DEGISKENLER = ("temperature_2m", "relative_humidity_2m", "apparent_temperature", "dew_point_2m",
               "precipitation", "cloud_cover", "wind_speed_10m", "wind_gusts_10m", "weather_code", "is_day")
ONBELLEK_SN = 600
_onbellek: dict[tuple, tuple[float, dict]] = {}

HAVA_KODU = {0: "açık", 1: "çoğunlukla açık", 2: "parçalı bulutlu", 3: "kapalı", 45: "sis", 48: "kırağılı sis",
             51: "hafif çisenti", 53: "çisenti", 55: "yoğun çisenti", 61: "hafif yağmur", 63: "yağmur", 65: "kuvvetli yağmur",
             71: "hafif kar", 73: "kar", 75: "yoğun kar", 80: "sağanak", 81: "kuvvetli sağanak", 82: "şiddetli sağanak",
             95: "gök gürültülü fırtına", 96: "dolulu fırtına", 99: "kuvvetli dolulu fırtına"}


def _anahtar(enlem: float, boylam: float) -> tuple:
    return round(enlem, 2), round(boylam, 2)


def simdiki(enlem: float, boylam: float, onbellek_sn: int = ONBELLEK_SN, istemci=httpx) -> dict | None:
    """{"zaman", "sicaklik_c", "nem_yuzde", "hissedilen_c", "ciy_noktasi_c", "yagis_mm", "bulut_yuzde",
    "ruzgar_kmh", "hamle_kmh", "durum", "gunduz", "kaynak", "son_24_saat": [{saat, sicaklik_c}]}"""
    k = _anahtar(enlem, boylam)
    simdi = time.time()
    if k in _onbellek and simdi - _onbellek[k][0] < onbellek_sn:
        return _onbellek[k][1]
    disk = VERI_DIZINI / f"canli_{k[0]:.2f}_{k[1]:.2f}.json"
    try:
        if istemci is httpx and not ag.cevrimici():
            raise ConnectionError("çevrim dışı")
        r = istemci.get(ADRES, params={
            "latitude": k[0], "longitude": k[1], "current": ",".join(DEGISKENLER),
            "hourly": "temperature_2m", "past_days": 1, "forecast_days": 1, "timezone": "Europe/Istanbul",
        }, timeout=10)
        r.raise_for_status()
        j = r.json()
    except Exception:
        eski = _onbellek[k][1] if k in _onbellek else None
        if eski is None and disk.exists():               # servis yeniden başladıysa diskteki son değer
            try:
                eski = json.loads(disk.read_text(encoding="utf-8"))
            except Exception:
                eski = None
        return dict(eski, kaynak="onbellek") if eski else None
    c = j["current"]
    simdi_dt = datetime.fromisoformat(c["time"])
    saatler = [(datetime.fromisoformat(t), v) for t, v in zip(j["hourly"]["time"], j["hourly"]["temperature_2m"])]
    veri = {
        "zaman": c["time"], "sicaklik_c": c.get("temperature_2m"), "nem_yuzde": c.get("relative_humidity_2m"),
        "hissedilen_c": c.get("apparent_temperature"), "ciy_noktasi_c": c.get("dew_point_2m"),
        "yagis_mm": c.get("precipitation"), "bulut_yuzde": c.get("cloud_cover"),
        "ruzgar_kmh": c.get("wind_speed_10m"), "hamle_kmh": c.get("wind_gusts_10m"),
        "durum": HAVA_KODU.get(c.get("weather_code"), "—"), "gunduz": bool(c.get("is_day")), "kaynak": "canli",
        "son_24_saat": [{"saat": s.isoformat(timespec="minutes"), "sicaklik_c": v}
                        for s, v in saatler if 0 <= (simdi_dt - s).total_seconds() <= 24 * 3600],
    }
    _onbellek[k] = (simdi, veri)
    try:
        disk.parent.mkdir(parents=True, exist_ok=True)
        disk.write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return veri


def gecmis_saatlik(enlem: float, boylam: float, gun: int = 7, istemci=httpx) -> list[dict]:
    """Son `gun` günün saatlik dış sıcaklık ve bulutluluğu (Open-Meteo forecast past_days). Hata → []."""
    if istemci is httpx and not ag.cevrimici():
        return []
    try:
        r = istemci.get(ADRES, params={"latitude": round(enlem, 2), "longitude": round(boylam, 2),
                                       "hourly": "temperature_2m,cloud_cover", "past_days": gun, "forecast_days": 1,
                                       "timezone": "Europe/Istanbul"}, timeout=15)
        r.raise_for_status()
        h = r.json()["hourly"]
    except Exception:
        return []
    simdi = datetime.now()
    return [{"saat": datetime.fromisoformat(t), "sicaklik_c": v, "bulut_yuzde": b}
            for t, v, b in zip(h["time"], h["temperature_2m"], h["cloud_cover"])
            if v is not None and datetime.fromisoformat(t) <= simdi]
