"""Doğrulama adımı: uyarı metnindeki her saat, sıcaklık ve sayı risk çıktısıyla birebir tutmalı.

Kontroller
- SS:DD biçimindeki her saat risk çıktısında olmalı; pencerenin başlangıç ve bitişi metinde geçmeli.
- "°C", "°" ya da "derece" ile yazılan her sıcaklık risk çıktısındaki bir değer olmalı
  (pencerenin en düşük değeri ya da ürün eşiği). "−" (Unicode eksi) ve "eksi 1.5" doğru okunur.
- Bunların dışında kalan her sayı da risk çıktısında bulunmalı (süre, model sayısı, pencere günleri GG.AA).
  Böylece "saat 3'te" ya da "%40" gibi SS:DD/°C kalıbına uymayan uydurma sayılar da yakalanır.
- İlçe ve ürün adı metinde geçmeli.
"""
from __future__ import annotations

import re
from typing import Callable

SAAT = re.compile(r"\b([01]\d|2[0-3]):([0-5]\d)\b")  # yalnızca SS:DD; "15.01" gibi tarihler saat sayılmaz
SICAKLIK = re.compile(r"(-?\d+(?:[.,]\d+)?)\s*(?:°\s*C|°|derece)", re.IGNORECASE)
TARIH = re.compile(r"\b(\d{1,2})[./](\d{1,2})\b")
SURE = re.compile(r"\b(\d+)\s*saat", re.IGNORECASE)                       # "5 saat boyunca" (ama "saat 3'te" değil)
MODEL = re.compile(r"\b(\d+)\s*(?:/\s*(\d+)\s*)?(?:hava\s+)?model", re.IGNORECASE)   # "3 model", "3/3 model"
SAYI = re.compile(r"\d+(?:[.,]\d+)?")
EN_FAZLA_DENEME = 3


def _normalle(mesaj: str) -> str:
    """Unicode eksi işaretini ve "eksi 2" yazımını "-2" yapar (en uzun tire "–" aralık işaretidir, dokunulmaz)."""
    mesaj = mesaj.replace("−", "-")
    return re.sub(r"\beksi\s+(?=\d)", "-", mesaj, flags=re.IGNORECASE)


def beklenen_degerler(risk: dict) -> tuple[set[str], set[float]]:
    saatler, sicakliklar = set(), set()
    for p in risk["pencereler"]:
        for alan in ("baslangic", "bitis", "en_dusuk_saat", "hazirlik_saati"):
            saatler.add(p[alan][11:16])
        sicakliklar.add(round(float(p["en_dusuk_c"]), 1))
    if risk.get("esik_c") is not None:
        sicakliklar.add(round(float(risk["esik_c"]), 1))
    return saatler, sicakliklar


def _izinliler(risk: dict) -> tuple[set[int], set[int], set[tuple[int, int]]]:
    """SS:DD ve °C dışında metinde geçebilecek sayılar: süre ("N saat"), model sayısı ("N model"),
    pencere günleri (gün, ay). Başka bağlamda yazılan aynı sayı izinli değildir."""
    sureler, modeller, gunler = set(), set(), set()
    for p in risk["pencereler"]:
        if p.get("sure_saat") is not None:
            sureler.add(int(p["sure_saat"]))
        if p.get("model_sayisi") is not None:
            modeller.add(int(p["model_sayisi"]))
        for alan in ("baslangic", "bitis", "en_dusuk_saat", "hazirlik_saati"):
            gunler.add((int(p[alan][8:10]), int(p[alan][5:7])))
    return sureler, modeller, gunler


def dogrula(mesaj: str, risk: dict) -> tuple[bool, list[str]]:
    """Mesaj geçerliyse (True, []), değilse (False, sorunlar) döndürür."""
    sorunlar = []
    metin = _normalle(mesaj)
    saatler, sicakliklar = beklenen_degerler(risk)
    bulunan_saatler = {f"{s}:{d}" for s, d in SAAT.findall(metin)}
    bulunan_sicakliklar = {round(float(x.replace(",", ".")), 1) for x in SICAKLIK.findall(metin)}

    for s in sorted(bulunan_saatler - saatler):
        sorunlar.append(f"risk çıktısında olmayan saat: {s}")
    for t in sorted(bulunan_sicakliklar - sicakliklar):
        sorunlar.append(f"risk çıktısında olmayan sıcaklık: {t}°C")

    # saat, sıcaklık ve izinli tarihler çıkarıldıktan sonra kalan her sayı risk çıktısında olmalı
    sureler, modeller, gunler = _izinliler(risk)
    def model_izinli(m: re.Match) -> bool:
        # "3 model" ya da "2/3 model": pay risk çıktısındaki model sayısı, payda en fazla 3 (ECMWF, GFS, ICON)
        return int(m[1]) in modeller and (m[2] is None or int(m[1]) <= int(m[2]) <= 3)

    kalan = SICAKLIK.sub(" ", SAAT.sub(" ", metin))
    kalan = TARIH.sub(lambda m: " " if (int(m[1]), int(m[2])) in gunler else m[0], kalan)
    kalan = SURE.sub(lambda m: " " if int(m[1]) in sureler else m[0], kalan)
    kalan = MODEL.sub(lambda m: " " if model_izinli(m) else m[0], kalan)
    for x in SAYI.findall(kalan):
        sorunlar.append(f"risk çıktısında olmayan sayı: {x}")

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
