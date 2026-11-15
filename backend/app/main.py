"""Fıratech servisi: hattı çalıştırır, cihazla konuşur, günlüğü sunar, kurum panelini yayınlar.

Çalıştırma:  uvicorn app.main:app --reload   (backend/ klasöründen)

DATABASE_URL tanımlıysa açılışta PostGIS şeması kurulur, örnek seralar yüklenir (ORNEK_VERI=0 ile kapatılır)
ve saatlik zamanlayıcı başlar (ZAMANLAYICI_AKTIF=0 ile kapatılır). Panel: /panel/
"""
from __future__ import annotations

import logging
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi import Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import aksiyon, dogrulama, gunluk, risk, uyari, veri, yetki
from .ayar import AYAR, isitici_acilis_payi
from .ayar import esik as ayar_esik

logging.basicConfig(level=os.getenv("LOG_SEVIYESI", "INFO"), format="%(asctime)s %(name)s %(levelname)s %(message)s")
# httpx her isteğin adresini INFO düzeyinde yazar; Telegram adresinde bot token'ı geçer. Log'a sızmasın.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
log = logging.getLogger("firatech")
KOK = Path(__file__).resolve().parent.parent.parent
FRONTEND = Path(os.getenv("FRONTEND_DIZINI", KOK / "frontend"))
ASSETS = Path(os.getenv("ASSETS_DIZINI", KOK / "assets"))
risk.TEMKIN_PAYI = AYAR["ayarlar"]["temkin_payi_c"]
risk.BOSLUK_TOLERANSI = AYAR["ayarlar"]["bosluk_toleransi_saat"]
risk.EN_KISA_SURE = AYAR["ayarlar"]["en_kisa_sure_saat"]
risk.HAZIRLIK_SURESI = AYAR["ayarlar"]["hazirlik_suresi_saat"]
aksiyon.TOPRAK_NEMI_ESIK = AYAR.get("sensor", {}).get("toprak_nemi_esik_yuzde", aksiyon.TOPRAK_NEMI_ESIK)


@asynccontextmanager
async def omur(_: FastAPI):
    """Veritabanı varsa: şema → örnek veri → zamanlayıcı. Yoksa yalnızca cihaz/hat uç noktaları çalışır."""
    import threading

    from . import db, uyari
    threading.Thread(target=uyari.isit, name="llm-isit", daemon=True).start()   # ilk uyarı soğuk açılışı beklemesin
    zamanlayici = None
    if db.veritabani_adresi():
        from . import ornek_veri
        from . import zamanlayici as z
        from . import hesap
        db.kur()
        if os.getenv("ORNEK_VERI", "1") != "0":
            eklenen = ornek_veri.yukle_bossa()
            if eklenen:
                log.info("Örnek veri yüklendi: %s sera", eklenen)
        hesap.ilk_kurulum()      # giriş zorunluysa: ilk yönetici ve demo hesapları
        for u in yetki.ayar_uyarilari():
            log.warning("GÜVENLİK: %s (.env'e yazın; CALISTIR.bat boşsa kendisi üretir)", u)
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
    """(don eşiği, teyitsiz_mi). Kural ayar.esik ile aynıdır: uzman teyidi yoksa eşik her çıktıda işaretlenir."""
    return ayar_esik(urun, "don")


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
    o = AYAR.get("bildirim", {}).get("onlem", {})
    onlem = risk.onlem_pencereleri(tahmin["saatler"], modeller, esik, "don",
                                   o.get("temkin_payi_c", 0.5), o.get("en_az_model", 2), o.get("en_kisa_sure_saat", 1))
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
                "kademe": "onlem" if any(b < p.bitis and p.baslangic < e for b, e in onlem) else "takip",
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
    """Firmware okuması. Sıcaklık aralığı /api/sensor/okuma ile aynı: kopuk sensörün döndürdüğü −127 °C gibi
    değerler 422 ile reddedilir; aksi halde "çok soğuk" sanılıp ısıtıcı açılırdı."""
    cihaz_id: str
    zaman: str | None = None
    ic_sicaklik_c: float = Field(ge=-30, le=70)
    ic_nem_yuzde: float | None = Field(None, ge=0, le=100)
    toprak_nemi_yuzde: float | None = None      # geçersiz değer (ör. −1) aksiyon.gecerli_toprak_nemi ile atılır
    isitici_acik: bool | None = None
    pompa_acik: bool | None = None


class Mod(BaseModel):
    otomatik_mod: bool | None = None
    elle_kapatma: bool | None = None
    maket: bool | None = None                                   # True: maket modu açık, False: kapalı
    maket_esik_c: float | None = Field(None, ge=-10, le=50)     # maket modunda ısıtıcı bu sıcaklığın altında açılır
    cihaz_id: str | None = None   # boşsa bütün cihazlara (ve sonradan bağlanacaklara) uygulanır


@app.post("/calistir")
def calistir_uc(urun: str = "domates"):
    return calistir(urun)


@app.post("/okumalar")
def okuma_al(o: Okuma, x_cihaz_anahtari: str | None = Header(None)):
    """Firmware uç noktası (geriye uyumlu). Cihaz bir seraya bağlıysa okuma veritabanına da yazılır."""
    _cihaz_anahtari_kontrol(x_cihaz_anahtari)
    veri = o.model_dump()
    veri["toprak_nemi_yuzde"] = aksiyon.gecerli_toprak_nemi(veri["toprak_nemi_yuzde"])  # -1 = okunamadı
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


def _cihaz_anahtari_kontrol(anahtar: str | None) -> None:
    if not yetki.anahtar_gecerli(anahtar, "CIHAZ_API_ANAHTARI"):
        raise HTTPException(401, "Geçersiz cihaz anahtarı")


def _durum(cihaz_id: str | None) -> aksiyon.Durum:
    """Cihaz başına ayrı aksiyon durumu (ısıtıcı süresi, bekleme vb.).

    Yeni cihaz, genel moddaki otomatik mod / elle kapatma ayarını devralır (POST /mod cihaz_id'siz).
    """
    if not cihaz_id:
        return DURUM
    if cihaz_id not in CIHAZ_DURUMLARI:
        CIHAZ_DURUMLARI[cihaz_id] = aksiyon.Durum(otomatik_mod=DURUM.otomatik_mod, elle_kapatma=DURUM.elle_kapatma)
    return CIHAZ_DURUMLARI[cihaz_id]


def _sera_riski(cihaz_id: str) -> tuple[dict, float, float] | None:
    """Cihazın bağlı olduğu seranın son don değerlendirmesi, ürün don eşiği ve ısıtıcı açılış payı."""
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
        pencereler = [{"baslangic": p["baslangic"], "bitis": p["bitis"], "guven": p["guven"],
                       "kademe": p.get("kademe", "onlem")} for p in (k.pencereler if k else [])]
        return ({"ilce": sera.ilce, "urun": sera.urun, "pencereler": pencereler}, ayar_esik(sera.urun, "don")[0],
                isitici_acilis_payi(sera.urun))


@app.get("/cihaz/durum")
def cihaz_durumu(cihaz_id: str | None = None, x_cihaz_anahtari: str | None = Header(None)):
    """Firmware: OLED metni, ısıtıcı ve pompa komutu. cihaz_id verilirse bağlı seranın riski kullanılır."""
    _cihaz_anahtari_kontrol(x_cihaz_anahtari)
    simdi = datetime.now()
    d = _durum(cihaz_id)
    bagli = _sera_riski(cihaz_id) if cihaz_id else None
    risk_ = bagli[0] if bagli else SON_RISK
    urun_ = SON_RISK.get("urun", "domates")
    esik = bagli[1] if bagli else ayar_esik(urun_, "don")[0]
    pay = bagli[2] if bagli else isitici_acilis_payi(urun_)
    isitici = aksiyon.isitici_karari(d, risk_, esik, simdi, pay)
    # kartın yerel termostatı için: bağlantı koparsa kart son aldığı bu iki değerle kendi karar verir.
    # Elle kapatmada null gider: kart yerelde de açmaz.
    ac_c, kapat_c = aksiyon.isitici_esikleri(esik, pay, d.otomatik_mod)
    pompa_sn = aksiyon.pompa_karari(d, risk_, simdi)
    DURUM_ = d
    simdi_iso = simdi.isoformat(timespec="minutes")
    p = next((x for x in risk_["pencereler"] if x["bitis"] > simdi_iso), None)
    ic = DURUM_.son_okuma["ic_sicaklik_c"] if DURUM_.son_okuma else None
    oled = [
        aksiyon.ascii(f"DON {'TAKIP' if p.get('kademe') == 'takip' else 'RISKI'}: {p['guven'].upper()}" if p else "Don riski yok"),
        f"{p['baslangic'][11:16]}-{p['bitis'][11:16]}" if p else "",
        aksiyon.ascii(f"Ic: {ic}C  Isitici: {isitici}" if ic is not None else "Sensor bekleniyor"),
    ]
    # ekran: 16 sütunluk OLED için kısa satırlar; saat: cihazın saat modülünü ayarlaması için (UTC, epoch)
    karar = {"oled": oled, "ekran": aksiyon.ekran_satirlari(p), "isitici": isitici, "pompa_sn": pompa_sn,
             "otomatik_mod": DURUM_.otomatik_mod, "elle_kapatma": DURUM_.elle_kapatma,
             "maket_esik_c": aksiyon.maket_esigi(), "saat": int(time.time()), "gerekceler": DURUM_.gerekceler,
             "isitici_ac_c": None if d.elle_kapatma else ac_c, "isitici_kapat_c": None if d.elle_kapatma else kapat_c}
    if isitici == "acik" or pompa_sn:
        gunluk.yaz("aksiyon", karar)
    return karar


@app.get("/mod")
def mod_oku(istek: Request):
    """Genel otomatik mod / elle kapatma durumu ve cihazların anlık ısıtıcı kararı (panel için; yalnızca yönetici)."""
    from . import hesap
    hesap.tum_okuma_gerekli(hesap.istek_oturumu(istek))
    return {"otomatik_mod": DURUM.otomatik_mod, "elle_kapatma": DURUM.elle_kapatma,
            "maket_esik_c": aksiyon.maket_esigi(),
            "cihazlar": {c: {"otomatik_mod": d.otomatik_mod, "elle_kapatma": d.elle_kapatma,
                             "isitici_acik": d.isitici_acik,
                             "ic_sicaklik_c": d.son_okuma.get("ic_sicaklik_c") if d.son_okuma else None,
                             "son_okuma": d.son_okuma_zamani.isoformat(timespec="minutes") if d.son_okuma_zamani else None}
                         for c, d in CIHAZ_DURUMLARI.items()}}


@app.post("/mod")
def mod_degistir(m: Mod):
    """Otomatik modu ve elle kapatmayı değiştirir.

    cihaz_id verilmezse genel durum ile bağlı bütün cihazların durumu birlikte değişir; böylece
    elle kapatma, cihaz_id ile durum çeken firmware'i de her zaman kapatır.
    """
    hedefler = [_durum(m.cihaz_id)] if m.cihaz_id else [DURUM, *CIHAZ_DURUMLARI.values()]
    for d in hedefler:
        if m.otomatik_mod is not None:
            d.otomatik_mod = m.otomatik_mod
        if m.elle_kapatma is not None:
            d.elle_kapatma = m.elle_kapatma
    if m.maket is False:
        aksiyon.MAKET["esik_c"] = None
        os.environ.pop("MAKET_ESIK_C", None)          # panelden kapatılınca ortam değişkeni de devre dışı
    elif m.maket or m.maket_esik_c is not None:
        aksiyon.MAKET["esik_c"] = m.maket_esik_c if m.maket_esik_c is not None else (aksiyon.maket_esigi() or 24.0)
    gunluk.yaz("mod", m.model_dump())
    d = hedefler[0]
    return {"otomatik_mod": d.otomatik_mod, "elle_kapatma": d.elle_kapatma, "cihaz_id": m.cihaz_id,
            "maket_esik_c": aksiyon.maket_esigi(),
            "cihaz_sayisi": len(CIHAZ_DURUMLARI)}


@app.get("/gunluk")
def gunluk_oku(istek: Request, adet: int = 20):
    """Çalıştırma günlüğü (uyarı metinleri içerir): yalnızca yönetici."""
    from . import hesap
    hesap.tum_okuma_gerekli(hesap.istek_oturumu(istek))
    return gunluk.son(adet)


# --------------------------------------------------------------- giriş ve roller
GOVDE_SINIRI = 256 * 1024           # en büyük istek gövdesi (bayt); en büyüğü çok seralı kayıt, birkaç KB
GUVENSIZ_YONTEMLER = ("POST", "PUT", "PATCH", "DELETE")
CSP = ("default-src 'self'; "
       # sayfalardaki küçük tema/başlatma betikleri satır içi; dış kaynaktan betik yüklenmez
       "script-src 'self' 'unsafe-inline'; "
       "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src 'self' https://fonts.gstatic.com data:; "
       "img-src 'self' data: blob: https://tile.openstreetmap.org https://*.tile.openstreetmap.org "
       "https://server.arcgisonline.com; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'")
BELGE_YOLLARI = ("/docs", "/redoc", "/openapi.json")


def _guvenlik_basliklari(yanit: Response, onbelleksiz: bool = False) -> Response:
    h = yanit.headers
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("X-Frame-Options", "DENY")
    h.setdefault("Referrer-Policy", "same-origin")
    h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(self), payment=()")
    h.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    h.setdefault("Content-Security-Policy", CSP)
    if os.getenv("OTURUM_GUVENLI") == "1":       # HTTPS arkasında
        h.setdefault("Strict-Transport-Security", "max-age=31536000")
    if onbelleksiz:                               # hesap ve sera bilgisi tarayıcı/ara sunucu önbelleğinde kalmasın
        h.setdefault("Cache-Control", "no-store")
    return yanit


def _baska_kaynak_mi(istek: Request) -> bool:
    """Tarayıcıdan gelen yazma isteği başka bir siteden mi (CSRF)? Origin (yoksa Referer) bu sunucuyla
    aynı değilse evet. Cihaz ve bot bu başlıkları göndermez; onlar kendi anahtarlarıyla korunur."""
    from urllib.parse import urlsplit
    kaynak = istek.headers.get("origin") or istek.headers.get("referer")
    if not kaynak:
        return False
    if kaynak == "null":
        return True
    k = urlsplit(kaynak)
    return (k.netloc or "").lower() != (istek.headers.get("host") or "").lower()


@app.middleware("http")
async def yetki_kontrolu(istek: Request, sonraki):
    from . import hesap
    bot = yetki.bot_istegi_mi(istek.url.path, istek.method, istek.headers.get("x-bot-anahtari"))
    oturum = hesap.BOT_OTURUMU if bot else hesap.oturum_coz(istek.cookies.get(yetki.CEREZ))
    k = yetki.karar(istek.url.path, istek.method, oturum.sozluk() if oturum else None,
                    istek.headers.get("x-bot-anahtari"))
    if k:
        kod, neden = k
        sayfa = istek.method == "GET" and not istek.url.path.startswith("/api/")
        if kod == 401 and sayfa:
            return RedirectResponse(f"/giris?sonra={istek.url.path}")
        return JSONResponse({"detail": neden}, status_code=kod)
    if yetki.acik_mi() and istek.url.path.startswith(BELGE_YOLLARI) and (oturum is None or oturum.rol != "yonetici"):
        # API belgeleri bütün uçları ve alanları listeler: giriş zorunluyken yalnızca yönetici görür
        return JSONResponse({"detail": "bulunamadı"}, status_code=404)
    istek.state.oturum = oturum
    return await sonraki(istek)


@app.middleware("http")
async def guvenlik(istek: Request, sonraki):
    """En dıştaki katman (en son eklenen önce çalışır). Her yanıta güvenlik başlıkları; büyük gövde ve başka siteden gelen yazma istekleri reddedilir."""
    if istek.method in GUVENSIZ_YONTEMLER:
        try:
            boy = int(istek.headers.get("content-length") or 0)
        except ValueError:
            boy = GOVDE_SINIRI + 1
        if boy > GOVDE_SINIRI:
            return _guvenlik_basliklari(JSONResponse({"detail": "istek çok büyük"}, status_code=413), True)
        if istek.cookies.get(yetki.CEREZ) and _baska_kaynak_mi(istek):
            return _guvenlik_basliklari(JSONResponse({"detail": "başka siteden gelen istek reddedildi"},
                                                     status_code=403), True)
    yol = istek.url.path
    api = yol.startswith("/api/") or yol in ("/giris", "/kayit", "/sifre", "/gunluk", "/mod", "/cihaz/durum")
    return _guvenlik_basliklari(await sonraki(istek), api)


@app.get("/giris", include_in_schema=False)
def giris_sayfasi():
    if not yetki.acik_mi():
        return RedirectResponse("/panel/")
    return FileResponse(FRONTEND / "giris.html")


@app.get("/kayit", include_in_schema=False)
def kayit_sayfasi():
    return FileResponse(FRONTEND / "kayit.html")


@app.get("/sifre", include_in_schema=False)
def sifre_sayfasi():
    return FileResponse(FRONTEND / "sifre.html")


@app.get("/panel-eski", include_in_schema=False)
def eski_panel():
    """Yeni arayüzden önceki panel (yedek): her özelliği tek sayfada."""
    return RedirectResponse("/panel/eski.html")


from .hesap import router as hesap_router  # noqa: E402

app.include_router(hesap_router)


# --------------------------------------------------------------- kurum paneli ve REST API
from .api import genel_router as api_genel_router  # noqa: E402
from .api import router as api_router  # noqa: E402

app.include_router(api_router)
app.include_router(api_genel_router)


@app.get("/", include_in_schema=False)
def kok():
    """Karşılama sayfası: ne yaptığımız (slaytlar), sağ üstte Giriş yap / Kayıt ol. Herkese açık."""
    return FileResponse(FRONTEND / "anasayfa.html")


if FRONTEND.exists():
    app.mount("/panel", StaticFiles(directory=FRONTEND, html=True), name="panel")
if ASSETS.exists():
    app.mount("/assets", StaticFiles(directory=ASSETS), name="assets")
