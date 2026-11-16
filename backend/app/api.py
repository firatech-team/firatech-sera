"""Kurum paneli ve bot için REST uç noktaları (/api/...). PostGIS gerektirir (DATABASE_URL)."""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select, text

from . import asistan, bildirim, canli, db, gunluk, hesap, hesaplama, il_hava, sensor, yetki, zamanlayici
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

# Veritabanı gerektirmeyen, herkese açık uçlar (ana sayfadaki il/ilçe hava kutusu).
genel_router = APIRouter(prefix="/api", tags=["genel"])


@genel_router.get("/hava/iller")
def hava_iller():
    """Açılır kutu için il listesi: {"iller": [{plaka, ad}, ...]}."""
    return {"iller": il_hava.il_listesi()}


@genel_router.get("/hava/il/{plaka}")
def hava_il(plaka: int):
    """Seçilen ilin ve ilçelerinin o anki havası. İl yoksa 404, veri alınamazsa 503."""
    sonuc = il_hava.il_hava(plaka)
    if sonuc is None and not (1 <= plaka <= 81):
        raise HTTPException(404, "il bulunamadı")
    if sonuc is None:
        raise HTTPException(503, "hava verisi şu an alınamadı")
    return sonuc


class AsistanSor(BaseModel):
    soru: str = Field(min_length=1, max_length=asistan.SORU_SINIRI)


@genel_router.post("/asistan")
def asistan_sor(g: AsistanSor, istek: Request):
    """Girişli kullanıcı için tarım asistanı (Gemini). DB gerektirmez; giriş ara katmanda zorunlu
    (ACIK listesinde değil). Kullanıcı başına 15 dk'da en çok ASISTAN_SINIR soru."""
    o = hesap.istek_oturumu(istek)                      # giriş kapalıysa 401
    if not asistan.etkin():
        raise HTTPException(503, "Asistan şu an kapalı")
    soru = g.soru.strip()
    if not soru:
        raise HTTPException(422, "Soru boş olamaz")
    anahtar = f"asistan:{o.kullanici_id or o.kimlik}"
    hesap.sinir(anahtar, int(os.getenv("ASISTAN_SINIR", "20")))   # her soru (başarılı da olsa) sayılır
    try:
        yanit = asistan.yanitla(soru)
    except Exception as hata:                           # noqa: BLE001 — dışarıya ayrıntı sızdırma
        log.warning("asistan hatası: %s", hata)
        hesap.hata_say(anahtar)
        raise HTTPException(502, "Asistana şu an ulaşılamadı. Lütfen biraz sonra deneyin.") from None
    hesap.hata_say(anahtar)
    return {"yanit": yanit}

SON_RISK_SQL = text("""
    SELECT DISTINCT ON (sera_id, olay)
           sera_id, olay, en_yuksek_skor, seviye, pencereler, hesaplama_zamani,
           temsili_esik, senaryo, veri_kaynagi, esik_c, dinamik_esik_var, model_var
    FROM risk_kayitlari
    ORDER BY sera_id, olay, hesaplama_zamani DESC, id DESC
""")


def _son_riskler(s, kapsam: set[int] | None = None) -> dict[int, dict[str, dict]]:
    """kapsam: görülebilecek sera kimlikleri (None = hepsi)."""
    sonuc: dict[int, dict[str, dict]] = {}
    for r in s.execute(SON_RISK_SQL).mappings():
        if kapsam is not None and r["sera_id"] not in kapsam:
            continue
        pencereler = r["pencereler"] or []
        # Telegram mesajıyla aynı kural: en az bir "önlem" penceresi → önlem; yalnızca takip → takip; yoksa yok.
        # kademe alanı olmayan eski kayıtlar önlem sayılır (hesaplama.onceki_bildirim ile aynı).
        onlem = [p for p in pencereler if p.get("kademe", "onlem") == "onlem"]
        sonuc.setdefault(r["sera_id"], {})[r["olay"]] = {
            "skor": r["en_yuksek_skor"], "seviye": r["seviye"],
            "durum": "onlem" if onlem else ("takip" if pencereler else "yok"),
            "ilk_pencere": pencereler[0] if pencereler else None,
            "pencere_sayisi": len(pencereler),
            "pencereler": [{k: p.get(k) for k in ("baslangic", "bitis", "kademe", "uc_deger_c", "uc_saat",
                                                  "guven", "model_sayisi")} for p in pencereler],
            "hesaplama_zamani": _yerel(r["hesaplama_zamani"]),
            "temsili_esik": r["temsili_esik"], "senaryo": r["senaryo"],
            "veri_kaynagi": r["veri_kaynagi"], "esik_c": r["esik_c"],
            "dinamik_esik_var": r["dinamik_esik_var"], "model_var": r["model_var"],
        }
    return sonuc


def _anlik_dis_sicaklik(s, sera_idleri: list[int]) -> dict[int, dict]:
    """Seraların ŞU ANKİ saatine ait dış hava sıcaklığı: son risk kaydındaki saatlik tahminden (üç modelin
    ortalaması, dis_c). Ölçüm değil tahmindir; bot bunu "tahmin" diye gösterir. Demo senaryosu kaydıysa işaretlenir.
    Kayıt yoksa ya da şu anki saat kayıtta yoksa o sera sonuçta yer almaz."""
    if not sera_idleri:
        return {}
    simdi = hesaplama.simdi_yerel().replace(minute=0, second=0, microsecond=0).isoformat(timespec="minutes")
    sonuc = {}
    q = (select(db.RiskKaydi.sera_id, db.RiskKaydi.saatlik, db.RiskKaydi.senaryo)
         .where(db.RiskKaydi.sera_id.in_(sera_idleri), db.RiskKaydi.olay == "don")
         .distinct(db.RiskKaydi.sera_id)
         .order_by(db.RiskKaydi.sera_id, db.RiskKaydi.hesaplama_zamani.desc(), db.RiskKaydi.id.desc()))
    for sid, saatlik, senaryo in s.execute(q):
        h = next((x for x in (saatlik or []) if str(x.get("saat", ""))[:16] == simdi), None)
        if h and h.get("dis_c") is not None:
            sonuc[sid] = {"dis_c": h["dis_c"], "saat": simdi, "demo": bool(senaryo)}
    return sonuc


SON_OKUMA_SQL = text("""
    SELECT DISTINCT ON (sera_id) * FROM sensor_okumalari ORDER BY sera_id, zaman DESC
""")


def _son_okumalar(s, kapsam: set[int] | None = None) -> dict[int, dict]:
    sonuc = {}
    for r in s.execute(SON_OKUMA_SQL).mappings():
        if kapsam is not None and r["sera_id"] not in kapsam:
            continue
        o = db.SensorOkuma(**{k: r[k] for k in ("id", "sera_id", "cihaz_id", "zaman", "ic_sicaklik_c", "ic_nem_yuzde",
                                                  "toprak_nemi_yuzde", "dis_sicaklik_c", "isitici_acik", "pompa_acik", "kaynak")})
        sonuc[r["sera_id"]] = sensor.okuma_sozlugu(o)
    return sonuc


def _ilce(ilce: str | None, enlem: float | None, boylam: float | None) -> str:
    """Panelde ve botta gösterilen yer adı. Kayıtta ilçe verilmezse "Kumluca" yazılıyordu; pilot bölge dışındaki
    seralarda (ör. Erzurum) yer adı konumdan bulunur (hesaplama.bolge_ilcesi, önbellekli). Bulunamazsa koordinat."""
    ad = hesaplama.bolge_ilcesi(ilce, enlem, boylam)
    if ad:
        return ad
    return f"{enlem:.2f}, {boylam:.2f}" if enlem is not None and boylam is not None else (ilce or "–")


def _baslik_ilcesi(konumlar) -> str | None:
    """Panel başlığındaki bölge adı: bütün seralar pilot bölgedeyse pilot ilçe (Kumluca), değilse None (panel
    "Tüm seralar" yazar). Telegram'dan Erzurum'da açılan sera varken başlık "Kumluca" demesin.
    konumlar: (ilçe, enlem, boylam) üçlüleri."""
    if all(hesaplama.pilot_bolgede(i, e, b) for i, e, b in konumlar):
        return AYAR["konum"]["ilce"]
    return None


def _sera_satirlari(s, ciftci_id: int | None = None, kapsam: set[int] | None = None):
    q = (select(db.Sera.id, db.Sera.ad, db.Sera.urun, db.Sera.ilce, db.Sera.temsili,
                db.Ciftci.id, db.Ciftci.ad, db.Ciftci.telegram_chat_id.is_not(None),
                func.ST_AsGeoJSON(func.coalesce(
                    db.Sera.alan, func.geometry(func.ST_Buffer(func.geography(db.Sera.konum), 25)))),
                func.ST_Y(db.Sera.konum), func.ST_X(db.Sera.konum))
         .join(db.Ciftci, db.Sera.ciftci_id == db.Ciftci.id).order_by(db.Sera.id))
    if ciftci_id is not None:
        q = q.where(db.Sera.ciftci_id == ciftci_id)
    if kapsam is not None:
        q = q.where(db.Sera.id.in_(kapsam))
    return s.execute(q).all()


# ------------------------------------------------------------------ genel
@router.get("/saglik")
def saglik():
    with db.oturum() as s:
        s.execute(text("SELECT 1"))
    from . import ag
    return {"durum": "tamam", "veritabani": "bagli", "internet": ag.cevrimici(),
            "asistan": asistan.etkin(),
            "sonraki_calisma": zamanlayici.sonraki_calisma()}


@router.get("/urunler")
def urunler():
    """Ürün kritik sıcaklık eşikleri ve kaynak durumu."""
    return urun_tablosu()


def _internet() -> bool:
    from . import ag
    return ag.cevrimici()


def _tahmin_onbellek_zamani() -> str | None:
    """Disk önbelleğindeki en eski tahmin dosyasının zamanı (çevrim dışı modda verinin yaşı)."""
    from .veri import VERI_DIZINI
    dosyalar = list(VERI_DIZINI.glob("onbellek_tahmin_*.json"))
    if not dosyalar:
        return None
    return datetime.fromtimestamp(min(f.stat().st_mtime for f in dosyalar), TZ).isoformat(timespec="minutes")


@router.get("/model")
def model_durumu():
    """Etkin modeller (don / sıcak) ve tahmin düzeltme tablosunun test sonuçları. Yoksa null.
    duzeltme_acik: tablo canlı risk hesabında kullanılıyor mu (hesaplama.duzeltme_acik; tablo olması yetmez).
    skora_giriyor: model skora giriyor mu (skor.model_agirligi > 0); eğitilmiş model olması yetmez."""
    d = cikarim.durum()
    d["duzeltme"] = None
    if duzeltme.yukle() is not None:
        d["duzeltme"] = duzeltme._onbellek["veri"].get("test")
    d["duzeltme_acik"] = d["duzeltme"] is not None and hesaplama.duzeltme_acik()
    d["skora_giriyor"] = float(AYAR.get("skor", {}).get("model_agirligi", 0)) > 0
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
def ozet(istek: Request):
    """Panel üst bilgisi: seviye sayıları, son hesaplama, bildirim modu, son bildirimler (kullanıcının kapsamında)."""
    o = hesap.istek_oturumu(istek)
    with db.oturum() as s:
        kapsam = hesap.sera_kapsami(s, o)
        ciftciler = hesap.ciftci_kapsami(s, o)
        riskler = _son_riskler(s, kapsam)
        sensorler = _son_okumalar(s, kapsam)
        sq, cq = select(func.count(db.Sera.id)), select(func.count(db.Ciftci.id))
        bq = (select(db.Bildirim.gonderim_zamani, db.Bildirim.olay, db.Bildirim.durum, db.Bildirim.mesaj, db.Sera.ad,
                     db.Sera.id, db.Bildirim.kademe)
              .join(db.Sera, db.Bildirim.sera_id == db.Sera.id).order_by(db.Bildirim.id.desc()).limit(8))
        if kapsam is not None:
            sq, bq = sq.where(db.Sera.id.in_(kapsam)), bq.where(db.Sera.id.in_(kapsam))
            cq = cq.where(db.Ciftci.id.in_(ciftciler))
        kq = select(db.Sera.ilce, func.ST_Y(db.Sera.konum), func.ST_X(db.Sera.konum))
        if kapsam is not None:
            kq = kq.where(db.Sera.id.in_(kapsam))
        ilce = _baslik_ilcesi(s.execute(kq).all())
        sera_sayisi, ciftci_sayisi = s.scalar(sq), s.scalar(cq)
        son_bildirimler = s.execute(bq).all()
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
        "ilce": ilce, "pilot_ilce": AYAR["konum"]["ilce"], "sera_sayisi": sera_sayisi, "ciftci_sayisi": ciftci_sayisi,
        "tahmin_gun": AYAR.get("veri", {}).get("tahmin_gun", 3),
        "takip_en_fazla_gun": AYAR.get("bildirim", {}).get("takip_en_fazla_gun", 3),
        "seviyeler": sayim, "son_hesaplama": max(zamanlar, default=None),
        "sonraki_calisma": zamanlayici.sonraki_calisma(),
        "senaryo": next((x for x in senaryolar if x), None),
        "veri_kaynaklari": sorted(k for k in kaynaklar if k),
        "temsili_esik": temsili, "dinamik_esik": dinamik, "model": model,
        "model_etkin": model and float(AYAR.get("skor", {}).get("model_agirligi", 0)) > 0,
        "cevrimdisi": not _internet(),
        "llm": os.getenv("OLLAMA_MODEL", "gemma3:4b") if os.getenv("LLM_SAGLAYICI", "").lower() == "ollama" else None,
        "tahmin_onbellek_zamani": _tahmin_onbellek_zamani(),
        "tahmin_eski": hesaplama.tahmin_eski_mi(),
        "demo_gercek_seralar": hesaplama.demo_gercek_seralar(),
        "sensorlu_sera": len(sensorler), "cevrimici_sensor": sum(1 for o in sensorler.values() if o["cevrimici"]),
        "simulasyon": any(o["kaynak"] == "simulasyon" for o in sensorler.values()),
        "bildirim_modu": "gercek" if bildirim.token() else "kuru_calisma",
        "son_bildirimler": [
            {"zaman": _yerel(z), "olay": ol, "durum": d, "mesaj": m, "sera": a, "sera_id": sid, "kademe": kd}
            for z, ol, d, m, a, sid, kd in son_bildirimler
        ],
    }


# ------------------------------------------------------------------ harita
@router.get("/risk-map")
def risk_haritasi(istek: Request, olay: Literal["hepsi", "don", "sicak"] = "hepsi"):
    """GeoJSON FeatureCollection: her sera poligonu + son risk skoru ve seviyesi (kullanıcının kapsamında)."""
    o = hesap.istek_oturumu(istek)
    with db.oturum() as s:
        kapsam = hesap.sera_kapsami(s, o)
        riskler = _son_riskler(s, kapsam)
        satirlar = _sera_satirlari(s, kapsam=kapsam)
        sensorler = _son_okumalar(s, kapsam)
    ozellikler = []
    sira = {"onlem": 2, "takip": 1, "yok": 0}
    for sid, ad, urun, ilce, temsili, cid, cad, tg_bagli, geojson, enlem, boylam in satirlar:
        r = riskler.get(sid, {})
        secili = [r[o] for o in (("don", "sicak") if olay == "hepsi" else (olay,)) if o in r]
        en = max(secili, key=lambda x: x["skor"], default=None)
        durum = max((x["durum"] for x in secili), key=sira.get, default="veri_yok")
        ozellikler.append({
            "type": "Feature",
            "geometry": json.loads(geojson),
            "properties": {
                "id": sid, "ad": ad, "urun": urun, "urun_adi": URUN_ADLARI.get(urun, urun), "ilce": _ilce(ilce, enlem, boylam),
                "ciftci": cad, "ciftci_id": cid, "temsili_konum": temsili, "telegram_bagli": tg_bagli,
                "durum": durum,
                "merkez": [enlem, boylam],
                "skor": en["skor"] if en else None,
                "seviye": en["seviye"] if en else "veri_yok",
                "riskli": bool(en and en["seviye"] == "yüksek"),
                "don": r.get("don"), "sicak": r.get("sicak"),
                "sensor": sensorler.get(sid),
            },
        })
    return {"type": "FeatureCollection", "features": ozellikler}


ZAMAN_SQL = text("""
    SELECT DISTINCT ON (sera_id, olay) sera_id, olay, saatlik
    FROM risk_kayitlari
    ORDER BY sera_id, olay, hesaplama_zamani DESC, id DESC
""")


@router.get("/zaman-cizelgesi")
def zaman_cizelgesi(istek: Request, esik: float = Query(0.6, ge=0, le=1)):
    """Bölge zaman çizelgesi: her saat için skoru `esik` üstündeki sera sayısı ve en yüksek skor (don / sıcak)."""
    saatler: dict[str, dict] = {}
    o = hesap.istek_oturumu(istek)
    with db.oturum() as s:
        kapsam = hesap.sera_kapsami(s, o)
        for r in s.execute(ZAMAN_SQL).mappings():
            if kapsam is not None and r["sera_id"] not in kapsam:
                continue
            for h in r["saatlik"] or []:
                k = saatler.setdefault(h["saat"], {"saat": h["saat"], "don": 0, "sicak": 0,
                                                   "don_en_yuksek": 0.0, "sicak_en_yuksek": 0.0})
                k[f"{r['olay']}_en_yuksek"] = max(k[f"{r['olay']}_en_yuksek"], h["skor"])
                if h["skor"] >= esik:
                    k[r["olay"]] += 1
    simdi = hesaplama.simdi_yerel().replace(minute=0).isoformat(timespec="minutes")
    return [v for k, v in sorted(saatler.items()) if k >= simdi]


@router.get("/seralar/yakin")
def yakin_seralar(istek: Request, enlem: float, boylam: float, km: float = Query(2.0, gt=0, le=50)):
    """PostGIS ST_DWithin: verilen noktaya km yarıçapındaki seralar (ör. sensör kalibrasyonu için; kapsamda)."""
    nokta = func.ST_SetSRID(func.ST_MakePoint(boylam, enlem), 4326)
    o = hesap.istek_oturumu(istek)
    with db.oturum() as s:
        kapsam = hesap.sera_kapsami(s, o)
        q = (select(db.Sera.id, db.Sera.ad, db.Sera.urun,
                    func.ST_Distance(func.geography(db.Sera.konum), func.geography(nokta)))
             .where(func.ST_DWithin(func.geography(db.Sera.konum), func.geography(nokta), km * 1000))
             .order_by(text("4")))
        if kapsam is not None:
            q = q.where(db.Sera.id.in_(kapsam))
        satirlar = s.execute(q).all()
    return [{"id": i, "ad": a, "urun": u, "mesafe_m": round(m)} for i, a, u, m in satirlar]


@router.get("/seralar/{sera_id}/risk")
def sera_riski(sera_id: int, istek: Request):
    """Seranın son don ve sıcak değerlendirmesi, saatlik sıcaklık ve skor serisi (grafik için)."""
    o = hesap.istek_oturumu(istek)
    with db.oturum() as s:
        sera = hesap.sera_erisimi(s, o, sera_id)
        enlem, boylam = s.execute(select(func.ST_Y(db.Sera.konum), func.ST_X(db.Sera.konum))
                                  .where(db.Sera.id == sera_id)).one()
        cevap = {"id": sera.id, "ad": sera.ad, "urun": sera.urun,
                 "urun_adi": URUN_ADLARI.get(sera.urun, sera.urun), "ilce": _ilce(sera.ilce, enlem, boylam),
                 "olaylar": {}}
        for olay in ("don", "sicak"):
            k = s.scalars(select(db.RiskKaydi).where(db.RiskKaydi.sera_id == sera_id, db.RiskKaydi.olay == olay)
                          .order_by(db.RiskKaydi.hesaplama_zamani.desc(), db.RiskKaydi.id.desc()).limit(1)).first()
            if k:
                cevap["olaylar"][olay] = {
                    "skor": k.en_yuksek_skor, "seviye": k.seviye, "esik_c": k.esik_c,
                    "temsili_esik": k.temsili_esik, "senaryo": k.senaryo,
                    "hesaplama_zamani": _yerel(k.hesaplama_zamani),
                    "pencereler": k.pencereler, "saatlik": k.saatlik, "kalibrasyon": k.kalibrasyon,
                }
    return cevap


# ------------------------------------------------------------------ sensör ve canlı hava
@router.get("/seralar/{sera_id}/canli")
def sera_canli(sera_id: int, istek: Request, saat: int = Query(48, ge=1, le=24 * 14)):
    """Şu an: canlı dış hava (Open-Meteo current) + son sensör okuması + son `saat` saatin okumaları + kalibrasyon."""
    o = hesap.istek_oturumu(istek)
    with db.oturum() as s:
        hesap.sera_erisimi(s, o, sera_id)
        konum = sensor.sera_konumu(s, sera_id)
        seri = [sensor.okuma_sozlugu(o) for o in sensor.okumalar(s, sera_id, saat)]
        son = sensor.okuma_sozlugu(sensor.son_okuma(s, sera_id))
        kal = sensor.sera_kalibrasyonu(s, sera_id)
        cihazlar = [c for c, in s.execute(select(db.Cihaz.cihaz_id).where(db.Cihaz.sera_id == sera_id))]
    hava = canli.simdiki(*konum, onbellek_sn=sensor.ayar()["canli_hava_onbellek_dk"] * 60)
    return {"sera_id": sera_id, "dis": hava, "sensor": son, "seri": [
        {k: o[k] for k in ("zaman", "ic_sicaklik_c", "ic_nem_yuzde", "toprak_nemi_yuzde", "dis_sicaklik_c", "isitici_acik")}
        for o in seri], "kalibrasyon": kal, "cihazlar": cihazlar,
        "toprak_nemi_esik_yuzde": sensor.ayar()["toprak_nemi_esik_yuzde"]}


def _cihaz_yetkisi(anahtar: str | None):
    if not yetki.anahtar_gecerli(anahtar, "CIHAZ_API_ANAHTARI"):
        raise HTTPException(401, "Geçersiz cihaz anahtarı")


class CihazBagla(BaseModel):
    cihaz_id: str = Field(min_length=1, max_length=60, pattern=r"^[A-Za-z0-9_.-]+$")
    sera_id: int


@router.post("/cihazlar", status_code=201)
def cihaz_bagla(c: CihazBagla):
    """Sera cihazını (firmware'deki CIHAZ_ID) bir seraya bağlar; varsa yeni seraya taşır."""
    with db.oturum() as s:
        if not s.get(db.Sera, c.sera_id):
            raise HTTPException(404, "Sera bulunamadı")
        k = s.scalars(select(db.Cihaz).where(db.Cihaz.cihaz_id == c.cihaz_id)).first()
        if k:
            k.sera_id, k.tur = c.sera_id, "cihaz"
        else:
            s.add(db.Cihaz(cihaz_id=c.cihaz_id, sera_id=c.sera_id))
        # Seraya gerçek cihaz bağlanınca simülasyon cihazı ve simüle okumaları silinir: gerçek ölçümle
        # karışırsa panelde ve kalibrasyonda yanlış değer çıkar. (Simülatör gerçek cihazlı serayı zaten atlar.)
        s.execute(delete(db.SensorOkuma).where(db.SensorOkuma.sera_id == c.sera_id, db.SensorOkuma.kaynak == "simulasyon"))
        s.execute(delete(db.Cihaz).where(db.Cihaz.sera_id == c.sera_id, db.Cihaz.tur == "simulasyon"))
    return {"cihaz_id": c.cihaz_id, "sera_id": c.sera_id}


@router.delete("/cihazlar/{cihaz_id}")
def cihaz_ayir(cihaz_id: str):
    """Cihazı seradan ayırır (okumaları kalır). Simülasyon açıksa sera bir sonraki adımda yeniden simüle edilir."""
    with db.oturum() as s:
        k = s.scalars(select(db.Cihaz).where(db.Cihaz.cihaz_id == cihaz_id)).first()
        if not k:
            raise HTTPException(404, "Cihaz bulunamadı")
        s.delete(k)
    return {"silindi": True}


@router.get("/cihazlar")
def cihazlar(istek: Request):
    """Bağlı cihazlar: hangi seraya bağlı, en son ne zaman okuma gönderdi (yalnızca yönetici)."""
    hesap.tum_okuma_gerekli(hesap.istek_oturumu(istek))
    with db.oturum() as s:
        satirlar = s.execute(select(db.Cihaz.cihaz_id, db.Cihaz.tur, db.Cihaz.son_gorulme, db.Sera.id, db.Sera.ad)
                             .join(db.Sera, db.Cihaz.sera_id == db.Sera.id).order_by(db.Cihaz.cihaz_id)).all()
    return [{"cihaz_id": c, "tur": t, "son_gorulme": _yerel(g) if g else None, "sera_id": sid, "sera": ad} for c, t, g, sid, ad in satirlar]


class SensorOkumaGirdi(BaseModel):
    cihaz_id: str
    zaman: datetime | None = None
    ic_sicaklik_c: float | None = Field(None, ge=-30, le=70)
    ic_nem_yuzde: float | None = Field(None, ge=0, le=100)
    toprak_nemi_yuzde: float | None = Field(None, ge=0, le=100)
    isitici_acik: bool | None = None
    pompa_acik: bool | None = None


@router.post("/sensor/okuma", status_code=201)
def sensor_okuma(o: SensorOkumaGirdi, x_cihaz_anahtari: str | None = Header(None)):
    """Cihazdan okuma: o anki dış hava eklenir, anlık uyarılar (iç don / iç sıcak / toprak kuru) kontrol edilir."""
    _cihaz_yetkisi(x_cihaz_anahtari)
    # Bağlantı kesikken cihazın biriktirip sonradan gönderdiği eski okumalar kaydedilir ama uyarı üretmez
    zaman = o.zaman
    if zaman is not None and zaman.tzinfo is None:
        zaman = zaman.replace(tzinfo=timezone.utc)
    simdi = datetime.now(timezone.utc)
    if zaman is not None and zaman > simdi + timedelta(minutes=5):
        raise HTTPException(422, "Okuma zamanı gelecekte; cihazın saatini kontrol edin")
    eski = zaman is not None and simdi - zaman > timedelta(minutes=10)
    with db.oturum() as s:
        try:
            return sensor.kaydet_okuma(s, o.cihaz_id, o.model_dump(), zaman=zaman, uyar=not eski)
        except LookupError as e:
            raise HTTPException(404, str(e))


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


def _sera_adi(var: set[str], urun: str) -> str:
    """Çiftçinin seraları arasında benzersiz ad: "Biber serası", sonra "Biber serası 2", "Biber serası 3"."""
    temel = f"{URUN_ADLARI.get(urun, urun).capitalize()} serası"
    if temel not in var:
        return temel
    n = 2
    while f"{temel} {n}" in var:
        n += 1
    return f"{temel} {n}"


def _otomatik_ad_mi(ad: str, urun: str) -> bool:
    """Ad, _sera_adi'nin bu ürün için vereceği biçimde mi ("Biber serası", "Biber serası 3")?
    Kurumun panelden verdiği özel adlar (ör. "Sera 1 · Beykonak yolu") otomatik sayılmaz."""
    temel = f"{URUN_ADLARI.get(urun, urun).capitalize()} serası"
    return ad == temel or (ad.startswith(temel + " ") and ad[len(temel) + 1:].isdigit())


SERA_SINIRI = 50      # çiftçi başına; her sera saatte bir hava tahmini isteği demek (Open-Meteo kotası)


def _sera_ekle(s, ciftci: db.Ciftci, g: SeraGirdi) -> db.Sera:
    if len(ciftci.seralar) >= SERA_SINIRI:
        raise HTTPException(409, f"Bir çiftçi en çok {SERA_SINIRI} sera kaydedebilir")
    if g.poligon is None and (g.enlem is None or g.boylam is None):
        raise HTTPException(422, f"'{g.ad}': enlem/boylam ya da poligon gerekli")
    alan = func.ST_SetSRID(func.ST_GeomFromGeoJSON(json.dumps(g.poligon)), 4326) if g.poligon else None
    konum = (func.ST_SetSRID(func.ST_MakePoint(g.boylam, g.enlem), 4326)
             if g.enlem is not None and g.boylam is not None else func.ST_Centroid(alan))
    ad = g.ad
    var = {x.ad for x in ciftci.seralar}         # kayıtlı + aynı istekte eklenenler
    if ad.endswith(" serası") and ad in var:
        ad = _sera_adi(var, g.urun)               # bottan gelen otomatik ad ikinci kez kullanılmasın
    sera = db.Sera(ad=ad, urun=g.urun, ilce=g.ilce, ciftci=ciftci, alan=alan, konum=konum)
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
def ciftci_kaydet(k: CiftciKayit, arka: BackgroundTasks, istek: Request):
    """Çiftçi ve seralarını kaydeder. Dönen kayit_kodu ile çiftçi Telegram'da /start KOD yazar.
    Kooperatif hesabı yalnızca kendi kooperatifine kaydeder; çiftçi hesabı bu ucu kullanamaz (sera ekleme ucunu kullanır)."""
    o = hesap.istek_oturumu(istek)
    if o.rol == "ciftci":
        raise HTTPException(403, "Çiftçi hesabı yeni çiftçi kaydedemez; seranızı \"sera ekle\" ile ekleyin")
    if o.rol == "kooperatif":
        k.kurum_id = o.kurum_id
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
def sera_kaydet(ciftci_id: int, g: SeraGirdi, arka: BackgroundTasks, istek: Request):
    o = hesap.istek_oturumu(istek)
    with db.oturum() as s:
        c = hesap.ciftci_erisimi(s, o, ciftci_id)
        sera = _sera_ekle(s, c, g)
        s.flush()
        sera_id = sera.id
    arka.add_task(_ilk_hesap, [sera_id])
    return {"sera_id": sera_id}


class SeraDuzenle(BaseModel):
    ad: str | None = Field(None, min_length=1, max_length=200)
    urun: str | None = None

    @field_validator("urun")
    @classmethod
    def urun_gecerli(cls, v: str | None) -> str | None:
        return None if v is None else SeraGirdi.urun_gecerli(v)


@router.patch("/seralar/{sera_id}")
def sera_duzenle(sera_id: int, g: SeraDuzenle, arka: BackgroundTasks, istek: Request):
    """Site: seranın adını ya da ürününü değiştirir (kapsam içinde). Ürün değişirse risk hemen yeniden hesaplanır;
    ad verilmemişse ve otomatik addıysa ("Biber serası") yeni ürüne göre yenilenir."""
    o = hesap.istek_oturumu(istek)
    with db.oturum() as s:
        sera = hesap.sera_erisimi(s, o, sera_id)
        urun_degisti = g.urun is not None and g.urun != sera.urun
        if g.ad:
            sera.ad = g.ad.strip()
        elif urun_degisti and _otomatik_ad_mi(sera.ad, sera.urun):
            sera.ad = _sera_adi({x.ad for x in sera.ciftci.seralar if x.id != sera.id}, g.urun)
        if g.urun is not None:
            sera.urun = g.urun
        sonuc = {"id": sera.id, "ad": sera.ad, "urun": sera.urun}
    if urun_degisti:
        arka.add_task(_ilk_hesap, [sera_id])
    return sonuc


@router.delete("/seralar/{sera_id}")
def sera_kaldir(sera_id: int, istek: Request):
    """Site: sera ve bağlı veriler (riskler, uyarılar, cihaz eşlemesi, okumalar) ile günlükteki uyarı metinleri."""
    o = hesap.istek_oturumu(istek)
    with db.oturum() as s:
        sera = hesap.sera_erisimi(s, o, sera_id)
        ad = sera.ad
        s.delete(sera)
    gunluk.seralari_unut({sera_id})
    return {"silindi": True, "ad": ad}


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
    if not yetki.anahtar_gecerli(anahtar, "BOT_API_ANAHTARI"):
        raise HTTPException(401, "Geçersiz bot anahtarı")


class Baglama(BaseModel):
    kayit_kodu: str
    chat_id: str


@router.post("/telegram/bagla")
def telegram_bagla(b: Baglama, x_bot_anahtari: str | None = Header(None)):
    """Bot, /start KOD mesajında çiftçinin sohbet kimliğini kayda bağlar."""
    _bot_yetkisi(x_bot_anahtari)
    # Kod tahminine karşı: bir sohbet 15 dakikada en çok 10 yanlış kod, tüm sohbetler toplamda 300 deneyebilir.
    # İstek bottan geldiği için IP ayırt etmez; sınır sohbet kimliğine (chat_id) bağlanır.
    sohbet, genel = f"bagla:{b.chat_id}", "bagla:genel"
    hesap.sinir(sohbet, 10)
    hesap.sinir(genel, 300)
    with db.oturum() as s:
        c = s.scalars(select(db.Ciftci).where(db.Ciftci.kayit_kodu == b.kayit_kodu.strip().upper())).first()
        if not c:
            hesap.hata_say(sohbet)
            hesap.hata_say(genel)
            raise HTTPException(404, "Kayıt kodu bulunamadı")
        # Kod, kayıt bir Telegram'a bağlanınca kullanılmış sayılır: kodu sonradan öğrenen biri /start KOD ile
        # çiftçinin uyarılarını kendi sohbetine alamaz. Telefon değişirse çiftçi sitede Hesabım'dan bağlantıyı
        # kaldırır (yeni kod üretilir). Bir sohbet de tek kayda bağlanır.
        if c.telegram_chat_id and c.telegram_chat_id != b.chat_id:
            raise HTTPException(409, "Bu kod başka bir Telegram hesabına bağlı")
        baska = s.scalars(select(db.Ciftci).where(db.Ciftci.telegram_chat_id == b.chat_id, db.Ciftci.id != c.id)).first()
        if baska:
            raise HTTPException(409, "Bu Telegram hesabı başka bir kayda bağlı")
        c.telegram_chat_id = b.chat_id
        return {"ciftci_id": c.id, "ad": c.ad, "sera_sayisi": len(c.seralar)}


class WebKodu(BaseModel):
    chat_id: str


@router.post("/telegram/web-kodu")
def telegram_web_kodu(g: WebKodu, x_bot_anahtari: str | None = Header(None)):
    """Bot /web: çiftçiye web sitesi için tek kullanımlık kod üretir ve kodu doğrudan o sohbete gönderir.
    Kod yanıtta dönmez; böylece sohbet kimliğini bilen biri kodu ele geçiremez."""
    _bot_yetkisi(x_bot_anahtari)
    hesap.sinir(f"webkodu:{g.chat_id}", adet=3)
    with db.oturum() as s:
        c = _sohbet_ciftcisi(s, g.chat_id)
        hesap.hata_say(f"webkodu:{g.chat_id}")       # 15 dakikada en çok 3 kod
        durum = hesap.kod_gonder(s, c)
        web_hesabi = s.scalars(select(db.Kullanici).where(db.Kullanici.ciftci_id == c.id)).first() is not None
    return {"durum": durum, "web_hesabi_var": web_hesabi}


@router.get("/telegram/durum")
def telegram_durum(chat_id: str, x_bot_anahtari: str | None = Header(None)):
    """Bot /durum komutu: çiftçinin seralarının güncel risk özeti."""
    _bot_yetkisi(x_bot_anahtari)
    with db.oturum() as s:
        c = s.scalars(select(db.Ciftci).where(db.Ciftci.telegram_chat_id == chat_id)).first()
        if not c:
            raise HTTPException(404, "Bu sohbet bir çiftçi kaydına bağlı değil")
        riskler = _son_riskler(s)
        satirlar = list(_sera_satirlari(s, c.id))
        idler = [x[0] for x in satirlar]
        dis = _anlik_dis_sicaklik(s, idler)
        okumalar = _son_okumalar(s, set(idler))
        seralar = []
        for x in satirlar:
            o = okumalar.get(x[0])
            # sera içi: yalnızca taze (çevrimiçi) okuma; eski ölçüm "şu an" diye gösterilmez
            ic = o if o and o.get("cevrimici") and o.get("ic_sicaklik_c") is not None else None
            seralar.append({"id": x[0], "ad": x[1], "urun": URUN_ADLARI.get(x[2], x[2]), "ilce": _ilce(x[3], x[9], x[10]),
                            "don": riskler.get(x[0], {}).get("don"), "sicak": riskler.get(x[0], {}).get("sicak"),
                            "anlik": {"dis_c": dis.get(x[0], {}).get("dis_c"), "demo": dis.get(x[0], {}).get("demo", False),
                                      "ic_c": ic["ic_sicaklik_c"] if ic else None,
                                      "ic_kaynak": ic["kaynak"] if ic else None}})
    return {"ciftci": c.ad, "ciftci_id": c.id, "bildirim_acik": c.bildirim_acik is not False, "seralar": seralar}


def _sohbet_ciftcisi(s, chat_id: str) -> db.Ciftci:
    c = s.scalars(select(db.Ciftci).where(db.Ciftci.telegram_chat_id == chat_id)).first()
    if not c:
        raise HTTPException(404, "Bu sohbet bir çiftçi kaydına bağlı değil")
    return c


class BildirimAyari(BaseModel):
    chat_id: str
    acik: bool


@router.post("/telegram/bildirim")
def telegram_bildirim(b: BildirimAyari, x_bot_anahtari: str | None = Header(None)):
    """Bot /durdur ve /devam: Telegram mesajlarını kapatır/açar. Risk hesabı ve panel etkilenmez."""
    _bot_yetkisi(x_bot_anahtari)
    with db.oturum() as s:
        c = _sohbet_ciftcisi(s, b.chat_id)
        c.bildirim_acik = b.acik
        return {"ciftci_id": c.id, "bildirim_acik": b.acik}


@router.delete("/telegram/kayit")
def telegram_kayit_sil(chat_id: str, x_bot_anahtari: str | None = Header(None)):
    """Bot /sil: çiftçi kaydını ve ona bağlı her şeyi (seralar, risk kayıtları, bildirimler, cihazlar,
    sensör okumaları) kalıcı olarak siler (KVKK: kişisel veri ad, sohbet kimliği ve sera konumu).
    Çalışma günlüğündeki bu seralara ait uyarı metinleri de temizlenir."""
    _bot_yetkisi(x_bot_anahtari)
    with db.oturum() as s:
        c = _sohbet_ciftcisi(s, chat_id)
        sera_idleri = {x.id for x in c.seralar}
        s.delete(c)          # seralar ORM'de, alt tablolar veritabanında ON DELETE CASCADE
    gunluk.seralari_unut(sera_idleri)
    return {"silindi": True, "sera_sayisi": len(sera_idleri)}


class SeraGuncelle(BaseModel):
    chat_id: str
    urun: str

    @field_validator("urun")
    @classmethod
    def urun_gecerli(cls, v: str) -> str:
        return SeraGirdi.urun_gecerli(v)


def _sohbet_serasi(s, chat_id: str, sera_id: int) -> db.Sera:
    c = _sohbet_ciftcisi(s, chat_id)
    sera = s.get(db.Sera, sera_id)
    if not sera or sera.ciftci_id != c.id:
        raise HTTPException(404, "Sera bulunamadı")     # başkasının serasına dokunulamaz
    return sera


@router.patch("/telegram/seralar/{sera_id}")
def telegram_sera_guncelle(sera_id: int, g: SeraGuncelle, x_bot_anahtari: str | None = Header(None)):
    """Bot: seranın ürününü değiştirir, risk hemen yeniden hesaplanır. Ad otomatik verilmişse
    ("Biber serası") yeni ürüne göre yenilenir; kurumun verdiği özel ad korunur."""
    _bot_yetkisi(x_bot_anahtari)
    with db.oturum() as s:
        sera = _sohbet_serasi(s, g.chat_id, sera_id)
        if _otomatik_ad_mi(sera.ad, sera.urun):
            sera.ad = _sera_adi({x.ad for x in sera.ciftci.seralar if x.id != sera.id}, g.urun)
        sera.urun = g.urun
        sonuc = {"id": sera.id, "ad": sera.ad, "urun": sera.urun}
    _ilk_hesap([sera_id])
    return sonuc


@router.delete("/telegram/seralar/{sera_id}")
def telegram_sera_sil(sera_id: int, chat_id: str, x_bot_anahtari: str | None = Header(None)):
    """Bot: seranın kaydını, ona bağlı verileri ve günlükteki uyarı metinlerini siler."""
    _bot_yetkisi(x_bot_anahtari)
    with db.oturum() as s:
        sera = _sohbet_serasi(s, chat_id, sera_id)
        ad = sera.ad
        s.delete(sera)
    gunluk.seralari_unut({sera_id})
    return {"silindi": True, "ad": ad}
