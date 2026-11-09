"""Kurum paneli ve bot için REST uç noktaları (/api/...). PostGIS gerektirir (DATABASE_URL)."""
from __future__ import annotations

import json
import logging
import os
from zoneinfo import ZoneInfo
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select, text

from . import bildirim, db, hesaplama, zamanlayici
from .model import cikarim, duzeltme
from .ayar import AYAR, URUN_ADLARI, urun_tablosu



def _veritabani_gerekli():
    if not db.veritabani_adresi():
        raise HTTPException(503, "Veritabanı tanımlı değil (DATABASE_URL)")


log = logging.getLogger("firatech.api")
TZ = ZoneInfo("Europe/Istanbul")


def _yerel(dt) -> str:
    """Veritabanındaki zaman damgasını Europe/Istanbul yerel saatine çevirir (panel ve bot yerel saat gösterir)."""
    if dt.tzinfo is None:
        return dt.isoformat(timespec="minutes")
    return dt.astimezone(TZ).isoformat(timespec="minutes")
router = APIRouter(prefix="/api", tags=["api"], dependencies=[Depends(_veritabani_gerekli)])

SON_RISK_SQL = text("""
    SELECT DISTINCT ON (sera_id, olay)
           sera_id, olay, en_yuksek_skor, seviye, pencereler, hesaplama_zamani,
           temsili_esik, senaryo, veri_kaynagi, esik_c, dinamik_esik_var, model_var
    FROM risk_kayitlari
    ORDER BY sera_id, olay, hesaplama_zamani DESC, id DESC
""")


def _son_riskler(s) -> dict[int, dict[str, dict]]:
    sonuc: dict[int, dict[str, dict]] = {}
    for r in s.execute(SON_RISK_SQL).mappings():
        pencereler = r["pencereler"] or []
        sonuc.setdefault(r["sera_id"], {})[r["olay"]] = {
            "skor": r["en_yuksek_skor"], "seviye": r["seviye"],
            "ilk_pencere": pencereler[0] if pencereler else None,
            "pencere_sayisi": len(pencereler),
            "hesaplama_zamani": _yerel(r["hesaplama_zamani"]),
            "temsili_esik": r["temsili_esik"], "senaryo": r["senaryo"],
            "veri_kaynagi": r["veri_kaynagi"], "esik_c": r["esik_c"],
            "dinamik_esik_var": r["dinamik_esik_var"], "model_var": r["model_var"],
        }
    return sonuc


def _sera_satirlari(s, ciftci_id: int | None = None):
    q = (select(db.Sera.id, db.Sera.ad, db.Sera.urun, db.Sera.ilce, db.Sera.temsili,
                db.Ciftci.id, db.Ciftci.ad,
                func.ST_AsGeoJSON(func.coalesce(
                    db.Sera.alan, func.geometry(func.ST_Buffer(func.geography(db.Sera.konum), 25)))),
                func.ST_Y(db.Sera.konum), func.ST_X(db.Sera.konum))
         .join(db.Ciftci, db.Sera.ciftci_id == db.Ciftci.id).order_by(db.Sera.id))
    if ciftci_id is not None:
        q = q.where(db.Sera.ciftci_id == ciftci_id)
    return s.execute(q).all()


# ------------------------------------------------------------------ genel
@router.get("/saglik")
def saglik():
    with db.oturum() as s:
        s.execute(text("SELECT 1"))
    return {"durum": "tamam", "veritabani": "bagli", "sonraki_calisma": zamanlayici.sonraki_calisma()}


@router.get("/urunler")
def urunler():
    """Ürün kritik sıcaklık eşikleri ve kaynak durumu."""
    return urun_tablosu()


@router.get("/model")
def model_durumu():
    """Etkin modeller (don / sıcak) ve tahmin düzeltme tablosunun test sonuçları. Yoksa null."""
    d = cikarim.durum()
    d["duzeltme"] = None
    if duzeltme.yukle() is not None:
        d["duzeltme"] = duzeltme._onbellek["veri"].get("test")
    return d


@router.get("/veri-durumu")
def veri_durumu():
    """Geçmiş (eğitim) verisinin son tarihi, son haftalık güncelleme ve sıradaki çalışma."""
    from .model import guncelle
    son = guncelle.son_durum()
    v = AYAR.get("veri", {})
    return {"tahmin_gun": v.get("tahmin_gun"), "gecmis_gun": v.get("gecmis_gun"),
            "egitim_verisi_son": (son or {}).get("veri", {}).get("yeni_son"),
            "son_guncelleme": (son or {}).get("zaman"),
            "sonraki_guncelleme": zamanlayici.sonraki_calisma("haftalik_guncelleme")}


@router.post("/veri-guncelle", status_code=202)
def veri_guncelle(arka: BackgroundTasks, sadece_veri: bool = False):
    """Geçmiş veriyi bugüne kadar uzatır; tahmin düzeltme ve modelleri yeniler (arka planda, ~1 dk)."""
    from .model import guncelle
    arka.add_task(lambda: (guncelle.calistir(sadece_veri), hesaplama.calistir(bildir=False)))
    return {"durum": "basladi"}


@router.get("/ozet")
def ozet():
    """Panel üst bilgisi: seviye sayıları, son hesaplama, bildirim modu, son bildirimler."""
    with db.oturum() as s:
        riskler = _son_riskler(s)
        sera_sayisi = s.scalar(select(func.count(db.Sera.id)))
        ciftci_sayisi = s.scalar(select(func.count(db.Ciftci.id)))
        son_bildirimler = s.execute(
            select(db.Bildirim.gonderim_zamani, db.Bildirim.olay, db.Bildirim.durum, db.Bildirim.mesaj, db.Sera.ad)
            .join(db.Sera, db.Bildirim.sera_id == db.Sera.id)
            .order_by(db.Bildirim.id.desc()).limit(8)).all()
    sayim = {o: {"yüksek": 0, "orta": 0, "düşük": 0} for o in ("don", "sicak")}
    zamanlar, senaryolar, kaynaklar, temsili, dinamik, model = [], set(), set(), False, False, False
    for olaylar in riskler.values():
        for olay, r in olaylar.items():
            sayim[olay][r["seviye"]] += 1
            zamanlar.append(r["hesaplama_zamani"])
            senaryolar.add(r["senaryo"])
            kaynaklar.add(r["veri_kaynagi"])
            temsili |= r["temsili_esik"]
            dinamik |= r["dinamik_esik_var"]
            model |= bool(r["model_var"])
    return {
        "ilce": AYAR["konum"]["ilce"], "sera_sayisi": sera_sayisi, "ciftci_sayisi": ciftci_sayisi,
        "seviyeler": sayim, "son_hesaplama": max(zamanlar, default=None),
        "sonraki_calisma": zamanlayici.sonraki_calisma(),
        "senaryo": next((x for x in senaryolar if x), None),
        "veri_kaynaklari": sorted(k for k in kaynaklar if k),
        "temsili_esik": temsili, "dinamik_esik": dinamik, "model": model,
        "bildirim_modu": "gercek" if bildirim.token() else "kuru_calisma",
        "son_bildirimler": [
            {"zaman": _yerel(z), "olay": o, "durum": d, "mesaj": m, "sera": a}
            for z, o, d, m, a in son_bildirimler
        ],
    }


# ------------------------------------------------------------------ harita
@router.get("/risk-map")
def risk_haritasi(olay: Literal["hepsi", "don", "sicak"] = "hepsi"):
    """GeoJSON FeatureCollection: her sera poligonu + son risk skoru ve seviyesi."""
    with db.oturum() as s:
        riskler = _son_riskler(s)
        satirlar = _sera_satirlari(s)
    ozellikler = []
    for sid, ad, urun, ilce, temsili, cid, cad, geojson, enlem, boylam in satirlar:
        r = riskler.get(sid, {})
        secili = [r[o] for o in (("don", "sicak") if olay == "hepsi" else (olay,)) if o in r]
        en = max(secili, key=lambda x: x["skor"], default=None)
        ozellikler.append({
            "type": "Feature",
            "geometry": json.loads(geojson),
            "properties": {
                "id": sid, "ad": ad, "urun": urun, "urun_adi": URUN_ADLARI.get(urun, urun), "ilce": ilce,
                "ciftci": cad, "ciftci_id": cid, "temsili_konum": temsili,
                "merkez": [enlem, boylam],
                "skor": en["skor"] if en else None,
                "seviye": en["seviye"] if en else "veri_yok",
                "riskli": bool(en and en["seviye"] == "yüksek"),
                "don": r.get("don"), "sicak": r.get("sicak"),
            },
        })
    return {"type": "FeatureCollection", "features": ozellikler}


ZAMAN_SQL = text("""
    SELECT DISTINCT ON (sera_id, olay) sera_id, olay, saatlik
    FROM risk_kayitlari
    ORDER BY sera_id, olay, hesaplama_zamani DESC, id DESC
""")


@router.get("/zaman-cizelgesi")
def zaman_cizelgesi(esik: float = Query(0.6, ge=0, le=1)):
    """Bölge zaman çizelgesi: her saat için skoru `esik` üstündeki sera sayısı ve en yüksek skor (don / sıcak)."""
    saatler: dict[str, dict] = {}
    with db.oturum() as s:
        for r in s.execute(ZAMAN_SQL).mappings():
            for h in r["saatlik"] or []:
                k = saatler.setdefault(h["saat"], {"saat": h["saat"], "don": 0, "sicak": 0,
                                                   "don_en_yuksek": 0.0, "sicak_en_yuksek": 0.0})
                k[f"{r['olay']}_en_yuksek"] = max(k[f"{r['olay']}_en_yuksek"], h["skor"])
                if h["skor"] >= esik:
                    k[r["olay"]] += 1
    simdi = hesaplama.simdi_yerel().replace(minute=0).isoformat(timespec="minutes")
    return [v for k, v in sorted(saatler.items()) if k >= simdi]


@router.get("/seralar/yakin")
def yakin_seralar(enlem: float, boylam: float, km: float = Query(2.0, gt=0, le=50)):
    """PostGIS ST_DWithin: verilen noktaya km yarıçapındaki seralar (ör. sensör kalibrasyonu için)."""
    nokta = func.ST_SetSRID(func.ST_MakePoint(boylam, enlem), 4326)
    with db.oturum() as s:
        satirlar = s.execute(
            select(db.Sera.id, db.Sera.ad, db.Sera.urun,
                   func.ST_Distance(func.geography(db.Sera.konum), func.geography(nokta)))
            .where(func.ST_DWithin(func.geography(db.Sera.konum), func.geography(nokta), km * 1000))
            .order_by(text("4"))).all()
    return [{"id": i, "ad": a, "urun": u, "mesafe_m": round(m)} for i, a, u, m in satirlar]


@router.get("/seralar/{sera_id}/risk")
def sera_riski(sera_id: int):
    """Seranın son don ve sıcak değerlendirmesi, saatlik sıcaklık ve skor serisi (grafik için)."""
    with db.oturum() as s:
        sera = s.get(db.Sera, sera_id)
        if not sera:
            raise HTTPException(404, "Sera bulunamadı")
        cevap = {"id": sera.id, "ad": sera.ad, "urun": sera.urun,
                 "urun_adi": URUN_ADLARI.get(sera.urun, sera.urun), "ilce": sera.ilce, "olaylar": {}}
        for olay in ("don", "sicak"):
            k = s.scalars(select(db.RiskKaydi).where(db.RiskKaydi.sera_id == sera_id, db.RiskKaydi.olay == olay)
                          .order_by(db.RiskKaydi.hesaplama_zamani.desc(), db.RiskKaydi.id.desc()).limit(1)).first()
            if k:
                cevap["olaylar"][olay] = {
                    "skor": k.en_yuksek_skor, "seviye": k.seviye, "esik_c": k.esik_c,
                    "temsili_esik": k.temsili_esik, "senaryo": k.senaryo,
                    "hesaplama_zamani": _yerel(k.hesaplama_zamani),
                    "pencereler": k.pencereler, "saatlik": k.saatlik,
                }
    return cevap


# ------------------------------------------------------------------ kayıt
class SeraGirdi(BaseModel):
    ad: str = Field(min_length=1, max_length=200)
    urun: str
    enlem: float | None = Field(None, ge=35, le=43)    # Türkiye sınırları
    boylam: float | None = Field(None, ge=25, le=45)
    poligon: dict | None = Field(None, description="GeoJSON Polygon (EPSG:4326)")
    ilce: str = "Kumluca"

    @field_validator("urun")
    @classmethod
    def urun_gecerli(cls, v: str) -> str:
        v = v.lower().replace("ı", "i")
        if v not in db.URUNLER:
            raise ValueError(f"ürün şunlardan biri olmalı: {', '.join(db.URUNLER)}")
        return v

    @field_validator("poligon")
    @classmethod
    def poligon_gecerli(cls, v):
        if v is not None and v.get("type") != "Polygon":
            raise ValueError("poligon GeoJSON 'Polygon' olmalı")
        return v


class CiftciKayit(BaseModel):
    ad: str = Field(min_length=1, max_length=200)
    telefon: str | None = None
    telegram_chat_id: str | None = None
    kurum_id: int | None = None
    seralar: list[SeraGirdi] = Field(default_factory=list)


def _sera_ekle(s, ciftci: db.Ciftci, g: SeraGirdi) -> db.Sera:
    if g.poligon is None and (g.enlem is None or g.boylam is None):
        raise HTTPException(422, f"'{g.ad}': enlem/boylam ya da poligon gerekli")
    alan = func.ST_SetSRID(func.ST_GeomFromGeoJSON(json.dumps(g.poligon)), 4326) if g.poligon else None
    konum = (func.ST_SetSRID(func.ST_MakePoint(g.boylam, g.enlem), 4326)
             if g.enlem is not None and g.boylam is not None else func.ST_Centroid(alan))
    sera = db.Sera(ad=g.ad, urun=g.urun, ilce=g.ilce, ciftci=ciftci, alan=alan, konum=konum)
    s.add(sera)
    return sera


def _ilk_hesap(sera_idleri: list[int]) -> None:
    """Yeni seranın riski saat başını beklemeden hesaplanır (arka planda)."""
    if sera_idleri:
        try:
            hesaplama.calistir(sera_idleri=sera_idleri)
        except Exception:
            log.exception("ilk risk hesabı başarısız")


@router.post("/register-farmer", status_code=201)
def ciftci_kaydet(k: CiftciKayit, arka: BackgroundTasks):
    """Çiftçi ve seralarını kaydeder. Dönen kayit_kodu ile çiftçi Telegram'da /start KOD yazar."""
    with db.oturum() as s:
        if k.kurum_id is not None and not s.get(db.Kurum, k.kurum_id):
            raise HTTPException(404, "Kurum bulunamadı")
        c = db.Ciftci(ad=k.ad, telefon=k.telefon, telegram_chat_id=k.telegram_chat_id, kurum_id=k.kurum_id)
        s.add(c)
        seralar = [_sera_ekle(s, c, g) for g in k.seralar]
        s.flush()
        idler = [x.id for x in seralar]
    arka.add_task(_ilk_hesap, idler)
    return {"ciftci_id": c.id, "kayit_kodu": c.kayit_kodu, "sera_idleri": idler,
            "bot_talimati": f"Telegram'da botu açıp şunu yazın: /start {c.kayit_kodu}"}


@router.post("/ciftciler/{ciftci_id}/seralar", status_code=201)
def sera_kaydet(ciftci_id: int, g: SeraGirdi, arka: BackgroundTasks):
    with db.oturum() as s:
        c = s.get(db.Ciftci, ciftci_id)
        if not c:
            raise HTTPException(404, "Çiftçi bulunamadı")
        sera = _sera_ekle(s, c, g)
        s.flush()
        sera_id = sera.id
    arka.add_task(_ilk_hesap, [sera_id])
    return {"sera_id": sera_id}


class KurumGirdi(BaseModel):
    ad: str = Field(min_length=1, max_length=200)
    tur: Literal["kooperatif", "belediye", "sigorta", "diger"] = "kooperatif"


@router.post("/kurumlar", status_code=201)
def kurum_kaydet(k: KurumGirdi):
    with db.oturum() as s:
        kurum = db.Kurum(ad=k.ad, tur=k.tur)
        s.add(kurum)
        s.flush()
        return {"kurum_id": kurum.id}


# ------------------------------------------------------------------ hat
@router.post("/hesapla")
def hesapla(senaryo: Literal["don", "sicak"] | None = None, bildir: bool = True):
    """Hattı hemen çalıştırır. senaryo=don|sicak canlı tahmine demo amaçlı olay ekler (çıktıda işaretli)."""
    return hesaplama.calistir(senaryo=senaryo, bildir=bildir)


# ------------------------------------------------------------------ bot
def _bot_yetkisi(anahtar: str | None):
    beklenen = os.getenv("BOT_API_ANAHTARI")
    if beklenen and anahtar != beklenen:
        raise HTTPException(401, "Geçersiz bot anahtarı")


class Baglama(BaseModel):
    kayit_kodu: str
    chat_id: str


@router.post("/telegram/bagla")
def telegram_bagla(b: Baglama, x_bot_anahtari: str | None = Header(None)):
    """Bot, /start KOD mesajında çiftçinin sohbet kimliğini kayda bağlar."""
    _bot_yetkisi(x_bot_anahtari)
    with db.oturum() as s:
        c = s.scalars(select(db.Ciftci).where(db.Ciftci.kayit_kodu == b.kayit_kodu.strip().upper())).first()
        if not c:
            raise HTTPException(404, "Kayıt kodu bulunamadı")
        c.telegram_chat_id = b.chat_id
        return {"ciftci_id": c.id, "ad": c.ad, "sera_sayisi": len(c.seralar)}


@router.get("/telegram/durum")
def telegram_durum(chat_id: str, x_bot_anahtari: str | None = Header(None)):
    """Bot /durum komutu: çiftçinin seralarının güncel risk özeti."""
    _bot_yetkisi(x_bot_anahtari)
    with db.oturum() as s:
        c = s.scalars(select(db.Ciftci).where(db.Ciftci.telegram_chat_id == chat_id)).first()
        if not c:
            raise HTTPException(404, "Bu sohbet bir çiftçi kaydına bağlı değil")
        riskler = _son_riskler(s)
        seralar = [{"id": x[0], "ad": x[1], "urun": URUN_ADLARI.get(x[2], x[2]), "ilce": x[3],
                    "don": riskler.get(x[0], {}).get("don"), "sicak": riskler.get(x[0], {}).get("sicak")}
                   for x in _sera_satirlari(s, c.id)]
    return {"ciftci": c.ad, "ciftci_id": c.id, "seralar": seralar}
