"""Fıratech servisi: hattı çalıştırır, cihazla konuşur, günlüğü sunar, kurum panelini yayınlar.

Çalıştırma:  uvicorn app.main:app --reload   (backend/ klasöründen)

DATABASE_URL tanımlıysa açılışta PostGIS şeması kurulur, örnek seralar yüklenir (ORNEK_VERI=0 ile kapatılır)
ve saatlik zamanlayıcı başlar (ZAMANLAYICI_AKTIF=0 ile kapatılır). Panel: /panel/
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi import Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import aksiyon, dogrulama, gunluk, risk, uyari, veri, yetki
from .ayar import AYAR
from .ayar import esik as ayar_esik

logging.basicConfig(level=os.getenv("LOG_SEVIYESI", "INFO"), format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("firatech")
KOK = Path(__file__).resolve().parent.parent.parent
FRONTEND = Path(os.getenv("FRONTEND_DIZINI", KOK / "frontend"))
ASSETS = Path(os.getenv("ASSETS_DIZINI", KOK / "assets"))
risk.TEMKIN_PAYI = AYAR["ayarlar"]["temkin_payi_c"]
risk.BOSLUK_TOLERANSI = AYAR["ayarlar"]["bosluk_toleransi_saat"]
risk.EN_KISA_SURE = AYAR["ayarlar"]["en_kisa_sure_saat"]
risk.HAZIRLIK_SURESI = AYAR["ayarlar"]["hazirlik_suresi_saat"]



@asynccontextmanager
async def omur(_: FastAPI):
    """Veritabanı varsa: şema → örnek veri → zamanlayıcı. Yoksa yalnızca cihaz/hat uç noktaları çalışır."""
    from . import db
    zamanlayici = None
    if db.veritabani_adresi():
        from . import ornek_veri
        from . import zamanlayici as z
        db.kur()
        if os.getenv("ORNEK_VERI", "1") != "0":
            eklenen = ornek_veri.yukle_bossa()
            if eklenen:
                log.info("Örnek veri yüklendi: %s sera", eklenen)
        if os.getenv("ZAMANLAYICI_AKTIF", "1") != "0":
            zamanlayici = z
            z.baslat()
    else:
        log.warning("DATABASE_URL yok: /api uç noktaları ve zamanlayıcı kapalı")
    yield
    if zamanlayici:
        zamanlayici.durdur()


app = FastAPI(title="Fıratech", description="Sera don ve aşırı sıcak erken uyarı servisi", lifespan=omur)
DURUM = aksiyon.Durum()
CIHAZ_DURUMLARI: dict[str, aksiyon.Durum] = {}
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
def okuma_al(o: Okuma, x_cihaz_anahtari: str | None = Header(None)):
    """Firmware uç noktası (geriye uyumlu). Cihaz bir seraya bağlıysa okuma veritabanına da yazılır."""
    beklenen = os.getenv("CIHAZ_API_ANAHTARI")
    if beklenen and x_cihaz_anahtari != beklenen:
        raise HTTPException(401, "Geçersiz cihaz anahtarı")
    veri = o.model_dump()
    _durum(o.cihaz_id).son_okuma, _durum(o.cihaz_id).son_okuma_zamani = veri, datetime.now()
    gunluk.yaz("okuma", veri)
    sonuc = {"tamam": True, "kayit": None}
    from . import db
    if db.veritabani_adresi():
        from . import sensor
        try:
            with db.oturum() as s:
                sonuc["kayit"] = sensor.kaydet_okuma(s, o.cihaz_id, veri)
        except LookupError:
            sonuc["kayit"] = "cihaz bir seraya bağlı değil: POST /api/cihazlar"
    return sonuc


def _durum(cihaz_id: str | None) -> aksiyon.Durum:
    """Cihaz başına ayrı aksiyon durumu (ısıtıcı süresi, bekleme vb.)."""
    if not cihaz_id:
        return DURUM
    return CIHAZ_DURUMLARI.setdefault(cihaz_id, aksiyon.Durum())


def _sera_riski(cihaz_id: str) -> tuple[dict, float] | None:
    """Cihazın bağlı olduğu seranın son don değerlendirmesi (aksiyon kuralları için) ve ürün don eşiği."""
    from sqlalchemy import select

    from . import db
    if not db.veritabani_adresi():
        return None
    with db.oturum() as s:
        c = s.scalars(select(db.Cihaz).where(db.Cihaz.cihaz_id == cihaz_id)).first()
        if not c:
            return None
        sera = s.get(db.Sera, c.sera_id)
        k = s.scalars(select(db.RiskKaydi).where(db.RiskKaydi.sera_id == c.sera_id, db.RiskKaydi.olay == "don")
                      .order_by(db.RiskKaydi.hesaplama_zamani.desc()).limit(1)).first()
        pencereler = [{"baslangic": p["baslangic"], "bitis": p["bitis"], "guven": p["guven"]} for p in (k.pencereler if k else [])]
        return {"ilce": sera.ilce, "urun": sera.urun, "pencereler": pencereler}, ayar_esik(sera.urun, "don")[0]


@app.get("/cihaz/durum")
def cihaz_durumu(cihaz_id: str | None = None):
    """Firmware: OLED metni, ısıtıcı ve pompa komutu. cihaz_id verilirse bağlı seranın riski kullanılır."""
    simdi = datetime.now()
    d = _durum(cihaz_id)
    bagli = _sera_riski(cihaz_id) if cihaz_id else None
    risk_ = bagli[0] if bagli else SON_RISK
    esik = bagli[1] if bagli else esik_bilgisi(SON_RISK.get("urun", "domates"))[0]
    isitici = aksiyon.isitici_karari(d, risk_, esik, simdi)
    pompa_sn = aksiyon.pompa_karari(d, risk_, simdi)
    DURUM_ = d
    simdi_iso = simdi.isoformat(timespec="minutes")
    p = next((x for x in risk_["pencereler"] if x["bitis"] > simdi_iso), None)
    ic = DURUM_.son_okuma["ic_sicaklik_c"] if DURUM_.son_okuma else None
    oled = [
        aksiyon.ascii(f"DON RISKI: {p['guven'].upper()}" if p else "Don riski yok"),
        f"{p['baslangic'][11:16]}-{p['bitis'][11:16]}" if p else "",
        aksiyon.ascii(f"Ic: {ic}C  Isitici: {isitici}" if ic is not None else "Sensor bekleniyor"),
    ]
    karar = {"oled": oled, "isitici": isitici, "pompa_sn": pompa_sn,
             "otomatik_mod": DURUM_.otomatik_mod, "gerekceler": DURUM_.gerekceler}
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


# --------------------------------------------------------------- giriş ve roller
@app.middleware("http")
async def yetki_kontrolu(istek: Request, sonraki):
    oturum = yetki.cerez_coz(istek.cookies.get(yetki.CEREZ))
    k = yetki.karar(istek.url.path, istek.method, oturum)
    if k:
        kod, neden = k
        sayfa = istek.method == "GET" and not istek.url.path.startswith("/api/")
        if kod == 401 and sayfa:
            return RedirectResponse(f"/giris?sonra={istek.url.path}")
        return JSONResponse({"detail": neden}, status_code=kod)
    istek.state.oturum = oturum
    return await sonraki(istek)


class Giris(BaseModel):
    kullanici: str
    sifre: str


@app.get("/giris", include_in_schema=False)
def giris_sayfasi():
    if not yetki.acik_mi():
        return RedirectResponse("/panel/")
    return FileResponse(FRONTEND / "giris.html")


@app.post("/api/giris", tags=["giriş"])
async def giris(g: Giris, yanit: Response):
    rol = yetki.dogrula(g.kullanici, g.sifre)
    if not rol:
        import asyncio
        await asyncio.sleep(0.6)          # kaba kuvvet denemelerini yavaşlat
        raise HTTPException(401, "Kullanıcı adı ya da şifre hatalı")
    yanit.set_cookie(yetki.CEREZ, yetki.cerez_uret(g.kullanici, rol), max_age=yetki.SURE_SN, httponly=True,
                     samesite="lax", secure=os.getenv("OTURUM_GUVENLI") == "1")
    gunluk.yaz("giris", {"kullanici": g.kullanici, "rol": rol})
    return {"kullanici": g.kullanici, "rol": rol}


@app.post("/api/cikis", tags=["giriş"])
def cikis(yanit: Response):
    yanit.delete_cookie(yetki.CEREZ)
    return {"tamam": True}


@app.get("/api/ben", tags=["giriş"])
def ben(istek: Request):
    o = yetki.cerez_coz(istek.cookies.get(yetki.CEREZ))
    return {"giris_gerekli": yetki.acik_mi(), "kullanici": o["k"] if o else None,
            "rol": (o["r"] if o else None) if yetki.acik_mi() else "yonetici"}


# --------------------------------------------------------------- kurum paneli ve REST API
from .api import router as api_router  # noqa: E402

app.include_router(api_router)


@app.get("/", include_in_schema=False)
def kok():
    return RedirectResponse("/panel/")


if FRONTEND.exists():
    app.mount("/panel", StaticFiles(directory=FRONTEND, html=True), name="panel")
if ASSETS.exists():
    app.mount("/assets", StaticFiles(directory=ASSETS), name="assets")
