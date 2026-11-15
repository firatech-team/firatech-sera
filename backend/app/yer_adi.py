"""Koordinattan yerleşim adı (ör. 38.69, 39.17 → "Elazığ"), uyarı mesajında "Elazığ'daki biber seranızda" için.

OpenStreetMap Nominatim ters kodlama; konum başına bir kez sorulur, sonuç diske yazılır (çevrim dışı sunumda da
çalışır). Nominatim kullanım kuralı: tanıtıcı User-Agent, saniyede en fazla 1 istek — sera başına tek istek
bunun çok altında. Ulaşılamazsa None döner ve mesaj yer adı olmadan gider.
"""
from __future__ import annotations

import json
import logging
import time

import httpx

from . import ag
from .veri import VERI_DIZINI

log = logging.getLogger("firatech.yer_adi")
ADRES = "https://nominatim.openstreetmap.org/reverse"
BASLIK = {"User-Agent": "firatech-sera/1.0 (+https://github.com/firatech-team/firatech-sera)"}
ONBELLEK = VERI_DIZINI / "yer_adlari_v2.json"   # v2: mahalle adı yerine ilçe/il (v1 yanlış seviyedeydi)
_bellek: dict[str, str | None] | None = None
# Başarısız sorgular (429, 403, zaman aşımı) diske yazılmaz ama bu süre boyunca yeniden denenmez: yer adı panel ve
# bot isteklerinin içinde çağrılır; her istekte sera başına 10 sn beklemek paneli yavaşlatırdı.
HATA_BEKLEME_SN = 600
_hatali: dict[str, float] = {}


def _anahtar(enlem: float, boylam: float) -> str:
    return f"{enlem:.2f},{boylam:.2f}"     # ~1 km: aynı yerleşimdeki seralar tek istek


def _oku() -> dict:
    global _bellek
    if _bellek is None:
        try:
            _bellek = json.loads(ONBELLEK.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _bellek = {}
    return _bellek


def adres_adi(adres: dict) -> str | None:
    """Nominatim adresinden kısa yer adı. Türkiye'de il 'province', ilçe 'county' / 'town' / 'city'
    ("Kumluca", "Elâzığ Merkez"), mahalle 'city_district' / 'suburb' (kullanılmaz).
    İlçe merkez değilse ilçe adı ("Kumluca"), merkez ise il adı ("Elazığ")."""
    il = adres.get("province") or adres.get("state")
    ilce = adres.get("county") or adres.get("town") or adres.get("city")
    for ek in (" İlçesi", " ilçesi", " İli", " ili"):
        il = il[: -len(ek)] if il and il.endswith(ek) else il
        ilce = ilce[: -len(ek)] if ilce and ilce.endswith(ek) else ilce
    if ilce and "merkez" not in ilce.lower() and "mahalle" not in ilce.lower() and ilce != il:
        return ilce
    return il or (ilce if ilce and "mahalle" not in ilce.lower() else None)


def bul(enlem: float, boylam: float) -> str | None:
    onbellek = _oku()
    k = _anahtar(enlem, boylam)
    if k in onbellek:
        return onbellek[k]
    if time.monotonic() - _hatali.get(k, float("-inf")) < HATA_BEKLEME_SN:
        return None
    if not ag.cevrimici("nominatim.openstreetmap.org"):
        return None                          # kalıcı yazılmaz: internet gelince tekrar denenir
    try:
        r = httpx.get(ADRES, headers=BASLIK, timeout=10, params={
            "lat": enlem, "lon": boylam, "format": "jsonv2", "zoom": 10, "accept-language": "tr"})
        r.raise_for_status()
        ad = adres_adi(r.json().get("address") or {})
    except Exception as e:  # noqa: BLE001 — yer adı yoksa mesaj yine gider
        log.warning("yer adı alınamadı (%s): %s; %s sn yeniden denenmeyecek", k, e, HATA_BEKLEME_SN)
        _hatali[k] = time.monotonic()
        return None
    onbellek[k] = ad
    try:
        ONBELLEK.parent.mkdir(parents=True, exist_ok=True)
        ONBELLEK.write_text(json.dumps(onbellek, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return ad
