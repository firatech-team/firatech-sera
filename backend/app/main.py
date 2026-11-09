"""Fıratech servisi: hattı çalıştırır, cihazla konuşur, günlüğü sunar.

Çalıştırma:  uvicorn app.main:app --reload   (backend/ klasöründen)
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import yaml
from fastapi import FastAPI
from pydantic import BaseModel

from . import aksiyon, dogrulama, gunluk, risk, uyari, veri

AYAR = yaml.safe_load((Path(__file__).resolve().parent.parent / "config" / "esikler.yaml").read_text())
risk.TEMKIN_PAYI = AYAR["ayarlar"]["temkin_payi_c"]
risk.BOSLUK_TOLERANSI = AYAR["ayarlar"]["bosluk_toleransi_saat"]
risk.EN_KISA_SURE = AYAR["ayarlar"]["en_kisa_sure_saat"]
risk.HAZIRLIK_SURESI = AYAR["ayarlar"]["hazirlik_suresi_saat"]

app = FastAPI(title="Fıratech", description="Sera don erken uyarı ve otomasyon servisi")
DURUM = aksiyon.Durum()
SON_RISK: dict = {"pencereler": []}
SON_UYARI: dict = {}


def esik_bilgisi(urun: str) -> tuple[float, bool]:
    """(eşik, temsili_mi). Kaynaklı eşik yoksa temsili eşik kullanılır ve işaretlenir."""
    u = AYAR["urunler"][urun]
    if u.get("esik_c") is not None and u.get("kaynak"):
        return float(u["esik_c"]), False
    return float(AYAR["temsili_esik_c"]), True


def kalibrasyon_farki() -> float:
    # TODO: son gecelerin (iç ölçüm - dış tahmin) ortalaması. Sensör verisi birikene kadar 0.
    return 0.0


def calistir(urun: str = "domates") -> dict:
    global SON_RISK, SON_UYARI
    k = AYAR["konum"]
    tahmin = veri.tahmin_cek(k["enlem"], k["boylam"])
    esik, temsili = esik_bilgisi(urun)
    fark = kalibrasyon_farki()
    modeller = {ad: [None if t is None else t + fark for t in d] for ad, d in tahmin["modeller"].items()}
    pencereler = risk.risk_pencereleri(tahmin["saatler"], modeller, esik)
    SON_RISK = {
        "ilce": k["ilce"],
        "urun": urun,
        "esik_c": esik,
        "temsili_esik": temsili,
        "esik_surumu": AYAR["surum"],
        "kalibrasyon_farki_c": fark,
        "veri_kaynagi": tahmin["kaynak"],
        "veri_uyarilari": tahmin["uyarilar"],
        "pencereler": [
            {
                "baslangic": p.baslangic.isoformat(timespec="minutes"),
                "bitis": p.bitis.isoformat(timespec="minutes"),
                "sure_saat": p.sure_saat,
                "en_dusuk_c": p.en_dusuk,
                "en_dusuk_saat": p.en_dusuk_saat.isoformat(timespec="minutes"),
                "model_sayisi": p.model_sayisi,
                "guven": p.guven,
                "hazirlik_saati": p.hazirlik_saati.isoformat(timespec="minutes"),
            }
            for p in pencereler
        ],
    }
    SON_UYARI = (
        dogrulama.dogrulanmis_uyari(SON_RISK, uyari.uyari_yaz, uyari.sablon_mesaj)
        if pencereler
        else {"mesaj": f"{k['ilce']} {urun}: önümüzdeki günlerde don riski görünmüyor.", "kaynak": "risk_yok"}
    )
    gunluk.yaz("calistirma", {"risk": SON_RISK, "uyari": SON_UYARI})
    return {"risk": SON_RISK, "uyari": SON_UYARI}


class Okuma(BaseModel):
    cihaz_id: str
    zaman: str | None = None
    ic_sicaklik_c: float
    ic_nem_yuzde: float | None = None
    toprak_nemi_yuzde: float | None = None
    isitici_acik: bool | None = None
    pompa_acik: bool | None = None


class Mod(BaseModel):
    otomatik_mod: bool | None = None
    elle_kapatma: bool | None = None


@app.post("/calistir")
def calistir_uc(urun: str = "domates"):
    return calistir(urun)


@app.post("/okumalar")
def okuma_al(o: Okuma):
    DURUM.son_okuma, DURUM.son_okuma_zamani = o.model_dump(), datetime.now()
    gunluk.yaz("okuma", DURUM.son_okuma)
    return {"tamam": True}


@app.get("/cihaz/durum")
def cihaz_durumu():
    simdi = datetime.now()
    esik, _ = esik_bilgisi(SON_RISK.get("urun", "domates"))
    isitici = aksiyon.isitici_karari(DURUM, SON_RISK, esik, simdi)
    pompa_sn = aksiyon.pompa_karari(DURUM, SON_RISK, simdi)
    p = SON_RISK["pencereler"][0] if SON_RISK["pencereler"] else None
    ic = DURUM.son_okuma["ic_sicaklik_c"] if DURUM.son_okuma else None
    oled = [
        aksiyon.ascii(f"DON RISKI: {p['guven'].upper()}" if p else "Don riski yok"),
        f"{p['baslangic'][11:16]}-{p['bitis'][11:16]}" if p else "",
        aksiyon.ascii(f"Ic: {ic}C  Isitici: {isitici}" if ic is not None else "Sensor bekleniyor"),
    ]
    karar = {"oled": oled, "isitici": isitici, "pompa_sn": pompa_sn,
             "otomatik_mod": DURUM.otomatik_mod, "gerekceler": DURUM.gerekceler}
    if isitici == "acik" or pompa_sn:
        gunluk.yaz("aksiyon", karar)
    return karar


@app.post("/mod")
def mod_degistir(m: Mod):
    if m.otomatik_mod is not None:
        DURUM.otomatik_mod = m.otomatik_mod
    if m.elle_kapatma is not None:
        DURUM.elle_kapatma = m.elle_kapatma
    gunluk.yaz("mod", m.model_dump())
    return {"otomatik_mod": DURUM.otomatik_mod, "elle_kapatma": DURUM.elle_kapatma}


@app.get("/gunluk")
def gunluk_oku(adet: int = 20):
    return gunluk.son(adet)
