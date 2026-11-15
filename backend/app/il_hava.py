"""Türkiye il/ilçe canlı hava durumu: statik koordinat listesi + Open-Meteo toplu "current" çağrısı.

Halka açık ana sayfadaki "Şu an Türkiye'de hava" kutusu için. Kullanıcı bir il seçince o ilin ve
ilçelerinin o anki sıcaklık + hava durumu tek bir toplu Open-Meteo çağrısıyla alınır; il bazında
~15 dk önbellekte tutulur, internet kesilirse son başarılı değer döner. Veritabanı gerektirmez.

Koordinat kaynağı: nejdetkadir/turkish_cities (MIT). Hava: Open-Meteo (CC BY 4.0).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import httpx

from . import ag
from .canli import HAVA_KODU

STATIK = Path(__file__).resolve().parent / "statik" / "tr_il_ilce.json"
ADRES = "https://api.open-meteo.com/v1/forecast"
ONBELLEK_SN = 900  # 15 dk
_veri: dict | None = None
_onbellek: dict[int, tuple[float, dict]] = {}


def _yukle() -> dict:
    global _veri
    if _veri is None:
        _veri = json.loads(STATIK.read_text(encoding="utf-8"))
    return _veri


def il_listesi() -> list[dict]:
    """[{plaka, ad}] — açılır kutu için, plakaya göre sıralı."""
    return [{"plaka": il["plaka"], "ad": il["ad"]} for il in _yukle()["iller"]]


def _il_bul(plaka: int) -> dict | None:
    for il in _yukle()["iller"]:
        if il["plaka"] == plaka:
            return il
    return None


def _hava(cur: dict) -> dict:
    kod = cur.get("weather_code")
    return {"sicaklik_c": cur.get("temperature_2m"), "durum": HAVA_KODU.get(kod, "—"),
            "durum_kodu": kod, "gunduz": bool(cur.get("is_day"))}


def il_hava(plaka: int, onbellek_sn: int = ONBELLEK_SN, istemci=httpx) -> dict | None:
    """{"il": {plaka, ad, enlem, boylam, sicaklik_c, durum, durum_kodu, gunduz},
        "ilceler": [aynı alanlar], "guncelleme": "HH:MM", "kaynak": "canli"|"onbellek"}.
    İl bulunamazsa None; veri hiç alınamazsa (ilk çağrı + internet yok) None."""
    il = _il_bul(plaka)
    if il is None:
        return None
    simdi = time.time()
    if plaka in _onbellek and simdi - _onbellek[plaka][0] < onbellek_sn:
        return _onbellek[plaka][1]

    # İlk nokta il merkezi, sonrakiler ilçeler — sıra Open-Meteo yanıtıyla birebir eşleşir.
    noktalar = [(il["ad"], il["enlem"], il["boylam"], True)]
    noktalar += [(ic["ad"], ic["enlem"], ic["boylam"], False) for ic in il["ilceler"]]
    enlemler = ",".join(str(n[1]) for n in noktalar)
    boylamlar = ",".join(str(n[2]) for n in noktalar)
    try:
        if istemci is httpx and not ag.cevrimici():
            raise ConnectionError("çevrim dışı")
        r = istemci.get(ADRES, params={"latitude": enlemler, "longitude": boylamlar,
                                       "current": "temperature_2m,weather_code,is_day",
                                       "timezone": "Europe/Istanbul"}, timeout=15)
        r.raise_for_status()
        j = r.json()
    except Exception:
        eski = _onbellek[plaka][1] if plaka in _onbellek else None
        return dict(eski, kaynak="onbellek") if eski else None

    dizi = j if isinstance(j, list) else [j]        # çok konum → liste, tek konum → sözlük
    il_kaydi: dict | None = None
    ilceler: list[dict] = []
    for (ad, en, bo, il_mi), konum in zip(noktalar, dizi):
        kayit = {"ad": ad, "enlem": en, "boylam": bo, **_hava(konum.get("current", {}))}
        if il_mi:
            il_kaydi = {"plaka": il["plaka"], **kayit}
        else:
            ilceler.append(kayit)

    sonuc = {"il": il_kaydi, "ilceler": ilceler,
             "guncelleme": time.strftime("%H:%M"), "kaynak": "canli"}
    _onbellek[plaka] = (simdi, sonuc)
    return sonuc
