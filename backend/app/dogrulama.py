"""Doğrulama adımı: uyarı metnindeki her saat ve sıcaklık risk çıktısıyla birebir tutmalı."""
from __future__ import annotations

import re
from typing import Callable

SAAT = re.compile(r"\b([01]\d|2[0-3]):([0-5]\d)\b")  # yalnızca SS:DD; "15.01" gibi tarihler saat sayılmaz
SICAKLIK = re.compile(r"(-?\d+(?:[.,]\d+)?)\s*(?:°\s*C|°|derece)", re.IGNORECASE)
EN_FAZLA_DENEME = 3


def beklenen_degerler(risk: dict) -> tuple[set[str], set[float]]:
    saatler, sicakliklar = set(), set()
    for p in risk["pencereler"]:
        for alan in ("baslangic", "bitis", "en_dusuk_saat", "hazirlik_saati"):
            saatler.add(p[alan][11:16])
        sicakliklar.add(round(float(p["en_dusuk_c"]), 1))
    return saatler, sicakliklar


def dogrula(mesaj: str, risk: dict) -> tuple[bool, list[str]]:
    """Mesaj geçerliyse (True, []), değilse (False, sorunlar) döndürür."""
    sorunlar = []
    saatler, sicakliklar = beklenen_degerler(risk)
    bulunan_saatler = {f"{s}:{d}" for s, d in SAAT.findall(mesaj)}
    bulunan_sicakliklar = {round(float(x.replace(",", ".")), 1) for x in SICAKLIK.findall(mesaj)}

    for s in bulunan_saatler - saatler:
        sorunlar.append(f"risk çıktısında olmayan saat: {s}")
    for t in bulunan_sicakliklar - sicakliklar:
        sorunlar.append(f"risk çıktısında olmayan sıcaklık: {t}°C")
    p = risk["pencereler"][0]
    for zorunlu in (p["baslangic"][11:16], p["bitis"][11:16]):
        if zorunlu not in bulunan_saatler:
            sorunlar.append(f"eksik saat: {zorunlu}")
    for kelime in (risk["ilce"], risk["urun"]):
        if kelime.lower() not in mesaj.lower():
            sorunlar.append(f"eksik bilgi: {kelime}")
    return (not sorunlar, sorunlar)


def dogrulanmis_uyari(risk: dict, yazici: Callable[[dict], str], yedek: Callable[[dict], str]) -> dict:
    """En fazla üç deneme; hiçbiri geçmezse sabit şablon. Uyarı asla kaybolmaz."""
    denemeler = []
    for _ in range(EN_FAZLA_DENEME):
        try:
            mesaj = yazici(risk)
        except NotImplementedError as e:
            denemeler.append({"hata": str(e)})
            break
        gecerli, sorunlar = dogrula(mesaj, risk)
        denemeler.append({"mesaj": mesaj, "gecerli": gecerli, "sorunlar": sorunlar})
        if gecerli:
            return {"mesaj": mesaj, "kaynak": "dil_modeli", "denemeler": denemeler}
    return {"mesaj": yedek(risk), "kaynak": "sablon", "denemeler": denemeler}
