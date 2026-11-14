"""Web hesapları: kayıt, giriş, oturum, rol bazlı erişim (kapsam) ve Telegram koduyla şifre.

Roller
    yonetici    tek hesap (yonetici@firatech.local), her şey. Sitede kayıtla açılamaz, silinemez.
    kooperatif  kendi kooperatifine bağlı çiftçileri ve seraları görür; çiftçi/sera ekler. Yönetici onayıyla açılır.
    ciftci      yalnızca kendi seraları; sera ekler, ürün değiştirir, siler; hesabını siler (KVKK)

Örnek hesaplar (ORNEK_VERI açıkken): kooperatif@ornek.test ve 0500 000 00 01 (Örnek Çiftçi A).
Şifreler .env'den: YONETICI_SIFRESI, KOOPERATIF_SIFRESI, CIFTCI_SIFRESI (son ikisi boşsa DEMO_SIFRESI).
Tanımlıysa her açılışta hesaba yazılır ve sitede değiştirilemez; boşsa ilk açılışta rastgele üretilip
veri klasöründeki hesaplar.txt'ye yazılır.

Telegram'dan kaydolmuş çiftçinin web hesabı: bota /web yazar (ya da sitede telefonunu girip kod ister),
Telegram'a tek kullanımlık 8 haneli kod gelir, sitede kod + telefon + yeni şifre ile hesabını açar.
Kod 15 dakika geçerlidir, bir kez kullanılır, veritabanında özeti tutulur.

Komut satırı:  python -m app.hesap sifre KIMLIK [YENI_SIFRE]   (KIMLIK: telefon ya da e-posta)
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
import secrets
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from . import db, yetki

log = logging.getLogger("firatech.hesap")
KOD_SURE_DK = 15
KOD_HANE = 8        # 15 dakikada en çok 100 yanlış deneme (genel sınır) ile tahmin olasılığı milyonda bir
SIFRE_EN_AZ = 8
YONETICI_EPOSTA = "yonetici@firatech.local"
DEMO_KOOPERATIF_EPOSTA = "kooperatif@ornek.test"
DEMO_CIFTCI_TELEFON = "5000000001"                                 # Örnek Çiftçi A
ESKI_DEMO = ("kurum@ornek.test", "5000000002", "5000000003")      # önceki sürümün örnek hesapları
ROLLER = ("yonetici", "kooperatif", "ciftci")
# en sık kullanılan şifreler ve projeye özgü tahmin edilebilir sözcükler (küçük harfle karşılaştırılır)
ZAYIF_SIFRELER = frozenset("""12345678 123456789 1234567890 87654321 11111111 00000000 12341234 qwertyui qwerty123
password password1 parola123 sifre123 şifre123 abcd1234 asdf1234 1q2w3e4r q1w2e3r4 iloveyou admin123 yonetici
yonetici123 firatech firatech1 firatech123 sera1234 sera12345 kooperatif ciftci123 cop31cop31 antalya07
deneme123 test1234 qwertyuiop""".split())


# ------------------------------------------------------------------ biçimler
def telefon_normal(t: str | None) -> str | None:
    """Türkiye cep telefonu → 5xxxxxxxxx; geçersizse None. "0532 123 45 67", "+90 532...", "532..." kabul."""
    r = re.sub(r"\D", "", t or "")
    if len(r) == 12 and r.startswith("90"):
        r = r[2:]
    if len(r) == 11 and r.startswith("0"):
        r = r[1:]
    return r if re.fullmatch(r"5\d{9}", r) else None


def eposta_normal(e: str | None) -> str | None:
    e = (e or "").strip().lower()
    return e if len(e) <= 200 and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", e) else None


def telefon_goster(t: str | None) -> str | None:
    return f"0{t[:3]} {t[3:6]} {t[6:8]} {t[8:]}" if t else None


def _sifre_kontrol(s: str) -> str:
    if not s or len(s) < SIFRE_EN_AZ:
        raise HTTPException(422, f"Şifre en az {SIFRE_EN_AZ} karakter olmalı")
    if len(s) > 128:
        raise HTTPException(422, "Şifre en fazla 128 karakter olabilir")
    if s.lower() in ZAYIF_SIFRELER or len(set(s)) < 4:
        raise HTTPException(422, "Bu şifre çok kolay tahmin edilir. Daha az bilinen bir şifre seçin.")
    return s


def _damga(k: db.Kullanici) -> str:
    """Çerezdeki şifre damgası: şifre değişince eski oturumlar geçersizleşir."""
    return hashlib.sha256(k.sifre_ozet.encode()).hexdigest()[:16]


def _rastgele_sifre(n: int = 12) -> str:
    harfler = "abcdefghjkmnpqrstuvwxyzACDEFGHJKLMNPQRSTUVWXYZ23456789"   # karışan harfler yok (l, 1, O, 0)
    return "".join(secrets.choice(harfler) for _ in range(n))


# ------------------------------------------------------------------ oturum ve kapsam
@dataclass
class Oturum:
    rol: str                      # yonetici | kooperatif | ciftci
    kimlik: str = ""              # gösterim: telefon ya da e-posta
    ad: str = ""
    kullanici_id: int | None = None
    kurum_id: int | None = None
    ciftci_id: int | None = None

    @property
    def tum(self) -> bool:
        """Bütün seraları görür mü?"""
        return self.rol == "yonetici"

    def sozluk(self) -> dict:
        return {"r": self.rol, "k": self.kimlik}


ACIK_OTURUM = Oturum(rol="yonetici")     # giriş kapalıyken (geliştirme, testler) her istek
BOT_OTURUMU = Oturum(rol="yonetici", kimlik="bot")

_ONBELLEK: dict[str, tuple[float, Oturum | None]] = {}
ONBELLEK_SN = 10


def onbellek_temizle() -> None:
    _ONBELLEK.clear()


def oturum_coz(cerez: str | None) -> Oturum | None:
    """Çerezden oturum. Veritabanı hesabında kullanıcı silinmiş, onayı kaldırılmış ya da şifresi değişmişse None."""
    v = yetki.cerez_coz(cerez)
    if not v:
        return None
    simdi = time.monotonic()
    o = _ONBELLEK.get(cerez)
    if o and simdi - o[0] < ONBELLEK_SN:
        return o[1]
    sonuc = None
    if db.veritabani_adresi():
        try:
            with db.oturum() as s:
                k = s.get(db.Kullanici, v["u"])
                if k and k.onayli and k.rol in ROLLER and hmac.compare_digest(_damga(k), str(v.get("p"))):
                    sonuc = Oturum(rol=k.rol, kimlik=telefon_goster(k.telefon) or k.eposta or "", ad=k.ad,
                                   kullanici_id=k.id, kurum_id=k.kurum_id, ciftci_id=k.ciftci_id)
        except Exception:
            log.exception("oturum doğrulanamadı")
            return None
    if len(_ONBELLEK) > 5000:
        _ONBELLEK.clear()
    _ONBELLEK[cerez] = (simdi, sonuc)
    return sonuc


def istek_oturumu(istek: Request) -> Oturum:
    """FastAPI bağımlılığı: ara katmanın koyduğu oturum. Giriş kapalıysa ve oturum yoksa yönetici sayılır."""
    o = getattr(istek.state, "oturum", None)
    if o is not None:
        return o
    if yetki.acik_mi():
        raise HTTPException(401, "giriş gerekli")
    return ACIK_OTURUM


def yonetici_gerekli(o: Oturum) -> None:
    if o.rol != "yonetici":
        raise HTTPException(403, "bu işlem için yönetici yetkisi gerekli")


def tum_okuma_gerekli(o: Oturum) -> None:
    if not o.tum:
        raise HTTPException(403, "bu bilgiyi yalnızca yönetici görebilir")


def ciftci_kapsami(s, o: Oturum) -> set[int] | None:
    """Görebileceği çiftçi kimlikleri; None = hepsi."""
    if o.tum:
        return None
    if o.rol == "kooperatif" and o.kurum_id is not None:
        return set(s.scalars(select(db.Ciftci.id).where(db.Ciftci.kurum_id == o.kurum_id)))
    if o.rol == "ciftci" and o.ciftci_id is not None:
        return {o.ciftci_id}
    return set()


def sera_kapsami(s, o: Oturum) -> set[int] | None:
    """Görebileceği sera kimlikleri; None = hepsi."""
    c = ciftci_kapsami(s, o)
    if c is None:
        return None
    return set(s.scalars(select(db.Sera.id).where(db.Sera.ciftci_id.in_(c)))) if c else set()


def sera_erisimi(s, o: Oturum, sera_id: int) -> db.Sera:
    sera = s.get(db.Sera, sera_id)
    c = ciftci_kapsami(s, o)
    if not sera or (c is not None and sera.ciftci_id not in c):
        raise HTTPException(404, "Sera bulunamadı")       # başkasının serasının varlığı da söylenmez
    return sera


def ciftci_erisimi(s, o: Oturum, ciftci_id: int) -> db.Ciftci:
    c = s.get(db.Ciftci, ciftci_id)
    k = ciftci_kapsami(s, o)
    if not c or (k is not None and c.id not in k):
        raise HTTPException(404, "Çiftçi bulunamadı")
    return c


# ------------------------------------------------------------------ deneme sınırı
_DENEMELER: dict[str, list[float]] = {}


def sinir(anahtar: str, adet: int = 10, sure_sn: int = 900) -> None:
    """Son sure_sn içinde adet başarısız deneme varsa 429."""
    simdi = time.time()
    liste = [t for t in _DENEMELER.get(anahtar, []) if simdi - t < sure_sn]
    _DENEMELER[anahtar] = liste
    if len(liste) >= adet:
        raise HTTPException(429, "Çok fazla deneme yapıldı. Lütfen 15 dakika sonra yeniden deneyin.")


def hata_say(anahtar: str) -> None:
    simdi = time.time()
    if len(_DENEMELER) > 20000:         # rastgele kimliklerle belleği şişirmeye karşı: süresi geçenleri at
        for k in [k for k, v in _DENEMELER.items() if not v or simdi - v[-1] > 900]:
            _DENEMELER.pop(k, None)
        if len(_DENEMELER) > 20000:
            _DENEMELER.clear()
    _DENEMELER.setdefault(anahtar, []).append(simdi)


def _ip(istek: Request) -> str:
    return istek.client.host if istek.client else "?"


def _kimlik_anahtari(kimlik: str) -> str:
    return telefon_normal(kimlik) or eposta_normal(kimlik) or (kimlik or "").strip().lower()[:200]


def sinirlar(tur: str, istek: Request, kimlik: str, adet: int = 10, genel: int | None = None) -> list[str]:
    """Deneme sınırı anahtarları (15 dakikada): IP + kimlik başına `adet`; `genel` verilirse tür başına toplam.
    Docker'da bütün istemciler aynı IP'den görünebilir; yalnızca IP'ye bağlı sınır herkesi birden kilitlerdi.
    Genel sınır herkesi etkilediği için (biri doldurursa kimse giremez/kaydolamaz) yalnızca kimliği
    değiştirerek aşılabilen KOD TAHMİNİ uçlarında kullanılır: Telegram kodu ve kooperatif kayıt kodu."""
    a = [f"{tur}:{_ip(istek)}:{_kimlik_anahtari(kimlik)}"]
    sinir(a[0], adet)
    if genel is not None:
        a.append(f"{tur}:genel")
        sinir(a[1], genel)
    return a


def hatalari_say(anahtarlar: list[str]) -> None:
    for a in anahtarlar:
        hata_say(a)


# ------------------------------------------------------------------ Telegram kodu
def _kod_ozet(kod: str) -> str:
    return hmac.new(yetki._anahtar(), f"web-kodu:{kod}".encode(), hashlib.sha256).hexdigest()


def kod_uret(s, ciftci: db.Ciftci) -> str:
    """Çiftçiye yeni tek kullanımlık kod; öncekiler geçersizleşir."""
    for eski in s.scalars(select(db.DogrulamaKodu).where(db.DogrulamaKodu.ciftci_id == ciftci.id,
                                                          db.DogrulamaKodu.kullanildi.is_(False))):
        eski.kullanildi = True
    simdi = datetime.now(timezone.utc)
    while True:
        kod = f"{secrets.randbelow(10 ** KOD_HANE):0{KOD_HANE}d}"
        ayni = s.scalars(select(db.DogrulamaKodu).where(db.DogrulamaKodu.kod_ozet == _kod_ozet(kod),
                                                        db.DogrulamaKodu.kullanildi.is_(False),
                                                        db.DogrulamaKodu.son_gecerlilik > simdi)).first()
        if not ayni:
            break
    s.add(db.DogrulamaKodu(ciftci_id=ciftci.id, kod_ozet=_kod_ozet(kod),
                           son_gecerlilik=simdi + timedelta(minutes=KOD_SURE_DK)))
    return kod


def kod_kullan(s, kod: str) -> db.Ciftci | None:
    kod = re.sub(r"\D", "", kod or "")
    if len(kod) != KOD_HANE:
        return None
    k = s.scalars(select(db.DogrulamaKodu).where(db.DogrulamaKodu.kod_ozet == _kod_ozet(kod),
                                                 db.DogrulamaKodu.kullanildi.is_(False),
                                                 db.DogrulamaKodu.son_gecerlilik > datetime.now(timezone.utc))).first()
    if not k:
        return None
    k.kullanildi = True
    return s.get(db.Ciftci, k.ciftci_id)


def kod_mesaji(kod: str) -> str:
    adres = os.getenv("SITE_ADRESI", "").rstrip("/")
    yer = f"{adres}/sifre" if adres else "sitedeki \"Şifre oluştur\" sayfası"
    return (f"🔑 Web sitesi kodunuz: {kod}\n{KOD_SURE_DK} dakika geçerli, bir kez kullanılır.\n"
            f"{yer} üzerinden bu kodu, telefon numaranızı ve yeni şifrenizi yazın.\n"
            "Bu kodu siz istemediyseniz dikkate almayın; kimseyle paylaşmayın.")


def kod_gonder(s, ciftci: db.Ciftci) -> str:
    """Kodu çiftçinin Telegram sohbetine gönderir; kod hiçbir yanıtta dönmez. Gönderim durumunu döndürür."""
    from . import bildirim
    kod = kod_uret(s, ciftci)
    return bildirim.telegram_gonder(ciftci.telegram_chat_id, kod_mesaji(kod))


# ------------------------------------------------------------------ hesap işlemleri
def kimlikle_bul(s, kimlik: str) -> db.Kullanici | None:
    t = telefon_normal(kimlik)
    if t:
        return s.scalars(select(db.Kullanici).where(db.Kullanici.telefon == t)).first()
    e = eposta_normal(kimlik)
    if e:
        return s.scalars(select(db.Kullanici).where(db.Kullanici.eposta == e)).first()
    return None


def _cerez_yaz(yanit: Response, k: db.Kullanici) -> None:
    yanit.set_cookie(yetki.CEREZ, yetki.cerez_uret(k.eposta or k.telefon or "", k.rol, k.id, _damga(k)),
                     max_age=yetki.SURE_SN, httponly=True, samesite="lax",
                     secure=os.getenv("OTURUM_GUVENLI") == "1")


def _yonlendir(rol: str) -> str:
    return "/panel/ciftci.html" if rol == "ciftci" else "/panel/"


def hesap_bilgisi(k: db.Kullanici) -> dict:
    return {"id": k.id, "ad": k.ad, "rol": k.rol, "telefon": telefon_goster(k.telefon), "eposta": k.eposta,
            "onayli": k.onayli, "sunucu_sifreli": env_yonetimli(k),
            "kurum": k.kurum.ad if k.kurum else (k.ciftci.kurum.ad if k.ciftci and k.ciftci.kurum else None),
            "kurum_id": k.kurum_id,
            "ciftci_id": k.ciftci_id, "olusturma": k.olusturma.isoformat(timespec="minutes") if k.olusturma else None,
            "son_giris": k.son_giris.isoformat(timespec="minutes") if k.son_giris else None}


def _hesap_bilgileri_yaz(satirlar: list[str]) -> None:
    """Otomatik üretilen şifreleri veri klasöründeki hesaplar.txt'ye ekler (yalnızca sahibi okur)."""
    from .veri import VERI_DIZINI
    yol = Path(VERI_DIZINI) / "hesaplar.txt"
    yol.parent.mkdir(parents=True, exist_ok=True)
    with open(yol, "a", encoding="utf-8") as f:
        f.write(f"# {datetime.now().isoformat(timespec='minutes')}\n" + "\n".join(satirlar) + "\n")
    try:
        os.chmod(yol, 0o600)
    except OSError:
        pass
    # şifreler log'a yazılmaz (log dosyaları ve "docker logs" çıktısı paylaşılabiliyor); yalnızca bu dosyada
    log.warning("%s yeni hesap oluşturuldu; giriş bilgileri: %s", len(satirlar), yol)


def _env_sifresi(rol: str) -> str | None:
    """Rolün .env'deki ortak şifresi (boşsa None). Örnek hesaplarda DEMO_SIFRESI yedek."""
    ad = {"yonetici": "YONETICI_SIFRESI", "kooperatif": "KOOPERATIF_SIFRESI", "ciftci": "CIFTCI_SIFRESI"}[rol]
    v = (os.getenv(ad) or "").strip()
    if not v and rol != "yonetici":
        v = (os.getenv("DEMO_SIFRESI") or "").strip()
    return v or None


def yoneticiler_tanimli() -> list[dict]:
    """.env YONETICILER: ekipteki yöneticiler. Virgülle ayrık girdiler, her girdi 'eposta|Ad Soyad|sifre'
    (ad ve şifre isteğe bağlı; şifre yoksa YONETICI_SIFRESI, o da yoksa rastgele). Boşsa [] döner ve eski
    tek-yönetici davranışı (yonetici@firatech.local) geçerli olur.

    Örn: YONETICILER=ali@firatech.local|Ali Veli|Abc-123,ayse@firatech.local|Ayşe Yılmaz|Def-456
    """
    sonuc, gorulen = [], set()
    for parca in (os.getenv("YONETICILER") or "").split(","):
        alanlar = [x.strip() for x in parca.split("|")]
        eposta = alanlar[0].strip().lower()
        if not eposta or eposta in gorulen:
            continue
        gorulen.add(eposta)
        sifre = alanlar[2].strip() if len(alanlar) > 2 and alanlar[2].strip() else (
            os.getenv("YONETICI_SIFRESI") or "").strip() or None
        sonuc.append({"eposta": eposta,
                      "ad": (alanlar[1].strip() if len(alanlar) > 1 and alanlar[1].strip() else eposta),
                      "sifre": sifre})
    return sonuc


def env_yonetimli(k: db.Kullanici) -> bool:
    """Şifresi .env'den gelen hesap mı (yönetici ya da örnek hesaplar)? Bunların şifresi sitede değiştirilemez."""
    if k.rol == "yonetici":
        tanimli = {y["eposta"]: y for y in yoneticiler_tanimli()}
        if tanimli:
            y = tanimli.get((k.eposta or "").lower())
            return bool(y and y["sifre"])
        return _env_sifresi("yonetici") is not None
    if k.eposta == DEMO_KOOPERATIF_EPOSTA:
        return _env_sifresi("kooperatif") is not None
    if k.telefon == DEMO_CIFTCI_TELEFON and k.rol == "ciftci":
        return _env_sifresi("ciftci") is not None
    return False


def _hesap_ayarla(s, k: db.Kullanici | None, rol: str, kimlik: str, yeni: dict, notlar: list[str]) -> db.Kullanici:
    """Hesap yoksa açar; .env'de şifre varsa her açılışta onu yazar (değiştirildiyse eşitler)."""
    env = _env_sifresi(rol)
    if k is None:
        sifre = env or _rastgele_sifre()
        k = db.Kullanici(rol=rol, sifre_ozet=yetki.sifre_ozeti(sifre), **yeni)
        s.add(k)
        s.flush()
        notlar.append(f"{rol:<10}  {kimlik}  {'(.env)' if env else sifre}")
    elif env and not yetki.sifre_dogru(env, k.sifre_ozet):
        k.sifre_ozet = yetki.sifre_ozeti(env)
        log.info("%s hesabının şifresi .env'deki değerle eşitlendi", rol)
    return k


def _yonetici_ayarla(s, y: dict, notlar: list[str]) -> None:
    """Tanımlı bir yöneticiyi açar ya da .env'deki ad/şifreyle eşitler. E-posta başka rolde kayıtlıysa dokunmaz."""
    k = s.scalars(select(db.Kullanici).where(func.lower(db.Kullanici.eposta) == y["eposta"])).first()
    sifre = y["sifre"] or _rastgele_sifre()
    if k is None:
        k = db.Kullanici(rol="yonetici", ad=y["ad"], eposta=y["eposta"], onayli=True,
                         sifre_ozet=yetki.sifre_ozeti(sifre))
        s.add(k)
        s.flush()
        notlar.append(f"{'yonetici':<10}  {y['eposta']}  {'(.env)' if y['sifre'] else sifre}")
        return
    if k.rol != "yonetici":
        log.warning("yönetici e-postası başka bir hesapta kayıtlı, atlandı: %s", y["eposta"])
        return
    k.onayli = True
    if y["ad"] and k.ad != y["ad"]:
        k.ad = y["ad"]
    if y["sifre"] and not yetki.sifre_dogru(y["sifre"], k.sifre_ozet):
        k.sifre_ozet = yetki.sifre_ozeti(y["sifre"])
        log.info("yönetici %s şifresi .env'deki değerle eşitlendi", y["eposta"])


def rolleri_tasi(s) -> None:
    """Eski sürümden geçiş: kurum → kooperatif, izleyici hesapları kaldırılır, yönetici kümesi .env'e göre
    sadeleştirilir (YONETICILER tanımlıysa yalnızca listedekiler kalır; değilse tek yönetici), önceki sürümün
    fazladan örnek hesapları (kurum@ornek.test, 0500 000 00 02/03) silinir."""
    from sqlalchemy import delete, update
    s.execute(update(db.Kullanici).where(db.Kullanici.rol == "kurum").values(rol="kooperatif"))
    s.execute(delete(db.Kullanici).where(db.Kullanici.rol.not_in(ROLLER)))
    tanimli = yoneticiler_tanimli()
    if tanimli:
        epostalar = {y["eposta"] for y in tanimli}
        for k in s.scalars(select(db.Kullanici).where(db.Kullanici.rol == "yonetici")):
            if (k.eposta or "").lower() not in epostalar:
                log.warning("tanımlı olmayan yönetici hesabı kaldırıldı: id=%s eposta=%s", k.id, k.eposta)
                s.delete(k)
    else:
        yoneticiler = list(s.scalars(select(db.Kullanici).where(db.Kullanici.rol == "yonetici")
                                     .order_by((db.Kullanici.eposta == YONETICI_EPOSTA).desc(), db.Kullanici.id)))
        for fazla in yoneticiler[1:]:
            log.warning("fazladan yönetici hesabı kaldırıldı (tek yönetici kuralı): id=%s", fazla.id)
            s.delete(fazla)
        if yoneticiler and yoneticiler[0].eposta != YONETICI_EPOSTA:
            yoneticiler[0].eposta, yoneticiler[0].telefon = YONETICI_EPOSTA, None
    s.flush()
    eski_kurum = s.scalars(select(db.Kullanici).where(db.Kullanici.eposta == ESKI_DEMO[0])).first()
    if eski_kurum:
        if s.scalars(select(db.Kullanici).where(db.Kullanici.eposta == DEMO_KOOPERATIF_EPOSTA)).first():
            s.delete(eski_kurum)
        else:
            eski_kurum.eposta = DEMO_KOOPERATIF_EPOSTA
    s.execute(delete(db.Kullanici).where(db.Kullanici.telefon.in_(ESKI_DEMO[1:]), db.Kullanici.rol == "ciftci"))
    s.flush()


def ilk_kurulum() -> None:
    """Giriş zorunluysa: rolleri taşır, yönetici hesaplarını (.env YONETICILER; tanımlı değilse tek yönetici)
    ve (ORNEK_VERI açıksa) birer örnek kooperatif ve çiftçi hesabını hazırlar. Şifreler .env'den; yoksa
    rastgele üretilip hesaplar.txt'ye yazılır."""
    if not yetki.acik_mi():
        return
    from . import ornek_veri
    notlar: list[str] = []
    with db.oturum() as s:
        rolleri_tasi(s)
        tanimli = yoneticiler_tanimli()
        if tanimli:
            for y in tanimli:
                _yonetici_ayarla(s, y, notlar)
        else:
            y = s.scalars(select(db.Kullanici).where(db.Kullanici.rol == "yonetici")).first()
            _hesap_ayarla(s, y, "yonetici", YONETICI_EPOSTA, {"ad": "Yönetici", "eposta": YONETICI_EPOSTA}, notlar)
        if os.getenv("ORNEK_VERI", "1") != "0":
            kurum = s.scalars(select(db.Kurum).where(db.Kurum.ad == ornek_veri.KURUM_ADI)).first()
            if kurum:
                k = s.scalars(select(db.Kullanici).where(db.Kullanici.eposta == DEMO_KOOPERATIF_EPOSTA)).first()
                _hesap_ayarla(s, k, "kooperatif", DEMO_KOOPERATIF_EPOSTA,
                              {"ad": "Örnek Kooperatif", "eposta": DEMO_KOOPERATIF_EPOSTA, "kurum_id": kurum.id}, notlar)
                ad = ornek_veri.CIFTCILER[0]
                c = s.scalars(select(db.Ciftci).where(db.Ciftci.ad == ad, db.Ciftci.kurum_id == kurum.id)).first()
                k = s.scalars(select(db.Kullanici).where(db.Kullanici.telefon == DEMO_CIFTCI_TELEFON)).first()
                if c and (k is not None or not s.scalars(
                        select(db.Kullanici).where(db.Kullanici.ciftci_id == c.id)).first()):
                    _hesap_ayarla(s, k, "ciftci", telefon_goster(DEMO_CIFTCI_TELEFON),
                                  {"ad": ad, "telefon": DEMO_CIFTCI_TELEFON, "ciftci_id": c.id}, notlar)
    onbellek_temizle()
    if notlar:
        _hesap_bilgileri_yaz(notlar)


def ciftciyi_sil(s, c: db.Ciftci) -> set[int]:
    """Çiftçi kaydı ve bağlı her şey (seralar, riskler, bildirimler, cihazlar, okumalar, web hesabı, kodlar)."""
    idler = {x.id for x in c.seralar}
    s.delete(c)
    return idler


# ------------------------------------------------------------------ uç noktalar
router = APIRouter(prefix="/api", tags=["hesap"])


def _db_gerekli() -> None:
    if not db.veritabani_adresi():
        raise HTTPException(503, "Veritabanı bağlı değil")


class GirisGirdi(BaseModel):
    kullanici: str = Field(max_length=200)
    sifre: str = Field(max_length=200)


@router.post("/giris")
async def giris(g: GirisGirdi, istek: Request, yanit: Response):
    """kullanici: telefon ya da e-posta."""
    import asyncio
    from . import gunluk
    anahtarlar = sinirlar("giris", istek, g.kullanici)
    _db_gerekli()
    with db.oturum() as s:
        k = kimlikle_bul(s, g.kullanici)
        # kayıt yoksa da şifre özeti hesaplanır: yanıt süresi hesabın varlığını ele vermesin
        dogru = yetki.sifre_dogru(g.sifre, k.sifre_ozet if k else None)
        if k and dogru and k.rol in ROLLER:
            if not k.onayli:
                raise HTTPException(403, "Hesabınız yönetici onayı bekliyor. Onaylanınca giriş yapabilirsiniz.")
            k.son_giris = datetime.now(timezone.utc)
            _cerez_yaz(yanit, k)
            gunluk.yaz("giris", {"kullanici_id": k.id, "rol": k.rol})
            return {"kullanici": telefon_goster(k.telefon) or k.eposta, "ad": k.ad, "rol": k.rol,
                    "yonlendir": _yonlendir(k.rol)}
    hatalari_say(anahtarlar)
    await asyncio.sleep(0.6)                 # kaba kuvvet denemelerini yavaşlat
    raise HTTPException(401, "Telefon/e-posta ya da şifre hatalı")


@router.post("/cikis")
def cikis(istek: Request, yanit: Response):
    _ONBELLEK.pop(istek.cookies.get(yetki.CEREZ, ""), None)
    yanit.delete_cookie(yetki.CEREZ)
    return {"tamam": True}


@router.get("/ben")
def ben(istek: Request):
    """Oturumdaki kullanıcı. Giriş kapalıysa ve oturum yoksa yönetici gibi davranılır."""
    o = oturum_coz(istek.cookies.get(yetki.CEREZ))
    zorunlu = yetki.acik_mi()
    if o is None:
        o = None if zorunlu else ACIK_OTURUM
    return {"giris_gerekli": zorunlu, "kullanici": (o.kimlik or None) if o else None, "rol": o.rol if o else None,
            "ad": o.ad if o else None, "kullanici_id": o.kullanici_id if o else None,
            "kurum_id": o.kurum_id if o else None, "ciftci_id": o.ciftci_id if o else None,
            "yonlendir": _yonlendir(o.rol) if o else "/giris"}


class KayitGirdi(BaseModel):
    tur: str = Field(pattern="^(ciftci|kooperatif|kurum)$")    # "kurum": eski istemciler için, kooperatif sayılır
    ad: str = Field(min_length=2, max_length=200)
    sifre: str = Field(max_length=200)
    kvkk: bool = False
    telefon: str | None = Field(None, max_length=30)
    eposta: str | None = Field(None, max_length=200)
    kayit_kodu: str | None = Field(None, max_length=12)         # kooperatifin verdiği kod: mevcut çiftçi kaydına bağlanır
    kurum_adi: str | None = Field(None, max_length=200)          # kooperatifin adı


@router.post("/hesap/kayit", status_code=201)
def kayit(g: KayitGirdi, istek: Request, yanit: Response):
    """Çiftçi: hesap hemen açılır ve oturum başlar. Kooperatif: yönetici onayından sonra giriş yapılabilir.
    Yönetici hesabı kayıtla açılamaz."""
    _db_gerekli()
    # sahte hesap yağmuruna karşı: aynı telefon/e-posta için 15 dakikada 5, toplamda 30 kayıt denemesi
    hatalari_say(sinirlar("kayit", istek, g.telefon or g.eposta or "", adet=5))
    if not g.kvkk:
        raise HTTPException(422, "Devam etmek için aydınlatma metnini onaylayın")
    _sifre_kontrol(g.sifre)
    ad = g.ad.strip()
    with db.oturum() as s:
        if g.tur == "ciftci":
            tel = telefon_normal(g.telefon)
            if not tel:
                raise HTTPException(422, "Geçerli bir cep telefonu yazın (ör. 0532 123 45 67)")
            if s.scalars(select(db.Kullanici).where(db.Kullanici.telefon == tel)).first():
                raise HTTPException(409, "Bu telefonla zaten bir hesap var. Giriş yapın ya da şifrenizi yenileyin.")
            if g.kayit_kodu:
                anahtarlar = sinirlar("kayitkodu", istek, tel, genel=100)
                c = s.scalars(select(db.Ciftci).where(db.Ciftci.kayit_kodu == g.kayit_kodu.strip().upper())).first()
                if not c or s.scalars(select(db.Kullanici).where(db.Kullanici.ciftci_id == c.id)).first():
                    hatalari_say(anahtarlar)
                    raise HTTPException(404, "Kayıt kodu geçersiz ya da bu kodla zaten hesap açılmış")
                c.telefon = c.telefon or tel
            else:
                c = db.Ciftci(ad=ad, telefon=tel)
                s.add(c)
                s.flush()
            k = db.Kullanici(ad=ad, telefon=tel, rol="ciftci", ciftci_id=c.id, sifre_ozet=yetki.sifre_ozeti(g.sifre))
            s.add(k)
            s.flush()
            _cerez_yaz(yanit, k)
            return {"rol": "ciftci", "onay_bekliyor": False, "yonlendir": _yonlendir("ciftci")}
        e = eposta_normal(g.eposta)
        if not e:
            raise HTTPException(422, "Geçerli bir e-posta adresi yazın")
        kurum_adi = (g.kurum_adi or "").strip()
        if len(kurum_adi) < 2:
            raise HTTPException(422, "Kooperatif adını yazın")
        if s.scalars(select(db.Kullanici).where(db.Kullanici.eposta == e)).first():
            raise HTTPException(409, "Bu e-postayla zaten bir hesap var")
        kurum = db.Kurum(ad=kurum_adi, tur="kooperatif")
        s.add(kurum)
        s.flush()
        s.add(db.Kullanici(ad=ad, eposta=e, rol="kooperatif", kurum_id=kurum.id, onayli=False,
                           sifre_ozet=yetki.sifre_ozeti(g.sifre)))
    return {"rol": "kooperatif", "onay_bekliyor": True, "yonlendir": "/giris"}


class KodIste(BaseModel):
    telefon: str = Field(max_length=30)


@router.post("/hesap/kod-iste")
def kod_iste(g: KodIste, istek: Request):
    """Şifremi unuttum: telefonu kayıtlı ve Telegram'ı bağlı çiftçiye kod gönderir. Yanıt her durumda aynıdır
    (hangi numaranın kayıtlı olduğu anlaşılmasın)."""
    _db_gerekli()
    hatalari_say(sinirlar("kodiste", istek, g.telefon, adet=3))   # her istek sayılır
    tel = telefon_normal(g.telefon)
    if tel:
        with db.oturum() as s:
            k = s.scalars(select(db.Kullanici).where(db.Kullanici.telefon == tel)).first()
            c = k.ciftci if k and k.ciftci_id else s.scalars(
                select(db.Ciftci).where(db.Ciftci.telefon == tel, db.Ciftci.telegram_chat_id.is_not(None))).first()
            if c and c.telegram_chat_id:
                kod_gonder(s, c)
    return {"mesaj": "Numara kayıtlıysa ve Telegram bağlıysa kod Telegram'a gönderildi. "
                     "Gelmediyse bota /web yazarak da kod alabilirsiniz."}


class TelegramSifre(BaseModel):
    kod: str = Field(max_length=12)
    telefon: str = Field(max_length=30)
    sifre: str = Field(max_length=200)


@router.post("/hesap/telegram-sifre")
def telegram_sifre(g: TelegramSifre, istek: Request, yanit: Response):
    """Telegram'a gelen kodla web hesabı açar (yoksa) ya da şifreyi yeniler; oturum başlar."""
    _db_gerekli()
    anahtarlar = sinirlar("kod", istek, g.telefon, genel=100)
    _sifre_kontrol(g.sifre)
    tel = telefon_normal(g.telefon)
    if not tel:
        raise HTTPException(422, "Geçerli bir cep telefonu yazın (ör. 0532 123 45 67)")
    with db.oturum() as s:
        c = kod_kullan(s, g.kod)
        if not c:
            hatalari_say(anahtarlar)
            raise HTTPException(400, "Kod hatalı ya da süresi dolmuş. Bota /web yazarak yeni kod alın.")
        k = s.scalars(select(db.Kullanici).where(db.Kullanici.ciftci_id == c.id)).first()
        baska = s.scalars(select(db.Kullanici).where(db.Kullanici.telefon == tel)).first()
        if baska and (not k or baska.id != k.id):
            raise HTTPException(409, "Bu telefon başka bir hesapta kayıtlı")
        if k and (k.rol != "ciftci" or env_yonetimli(k)):
            raise HTTPException(409, "Bu hesabın şifresi sunucu ayarlarından yönetiliyor")
        if k:
            k.telefon, k.sifre_ozet = tel, yetki.sifre_ozeti(g.sifre)
        else:
            k = db.Kullanici(ad=c.ad, telefon=tel, rol="ciftci", ciftci_id=c.id, sifre_ozet=yetki.sifre_ozeti(g.sifre))
            s.add(k)
        c.telefon = c.telefon or tel
        k.son_giris = datetime.now(timezone.utc)
        s.flush()
        _cerez_yaz(yanit, k)
    onbellek_temizle()
    return {"rol": "ciftci", "yonlendir": _yonlendir("ciftci")}


def _kendi_hesabi(s, o: Oturum) -> db.Kullanici:
    if o.kullanici_id is None:
        raise HTTPException(401, "giriş gerekli")
    k = s.get(db.Kullanici, o.kullanici_id)
    if not k:
        raise HTTPException(401, "giriş gerekli")
    return k


@router.get("/hesap")
def hesabim(istek: Request):
    _db_gerekli()
    o = istek_oturumu(istek)
    with db.oturum() as s:
        k = _kendi_hesabi(s, o)
        b = hesap_bilgisi(k)
        if k.ciftci:
            c = k.ciftci
            b["ciftci"] = {"telegram_bagli": bool(c.telegram_chat_id), "kayit_kodu": c.kayit_kodu,
                           "bildirim_acik": c.bildirim_acik, "sera_sayisi": len(c.seralar),
                           "kurum": c.kurum.ad if c.kurum else None}
        return b


class HesapGuncelle(BaseModel):
    ad: str | None = Field(None, min_length=2, max_length=200)
    bildirim_acik: bool | None = None
    telegram_ayir: bool = False        # Telegram bağlantısını kaldırır ve yeni bağlama kodu üretir


@router.patch("/hesap")
def hesap_guncelle(g: HesapGuncelle, istek: Request):
    _db_gerekli()
    o = istek_oturumu(istek)
    with db.oturum() as s:
        k = _kendi_hesabi(s, o)
        if g.ad:
            k.ad = g.ad.strip()
            if k.ciftci:
                k.ciftci.ad = k.ad
        if g.bildirim_acik is not None:
            if not k.ciftci:
                raise HTTPException(400, "Bildirim ayarı yalnızca çiftçi hesaplarında var")
            k.ciftci.bildirim_acik = g.bildirim_acik
        if g.telegram_ayir:
            if not k.ciftci:
                raise HTTPException(400, "Telegram bağlantısı yalnızca çiftçi hesaplarında var")
            # telefon değişti ya da uyarılar yanlış sohbete gidiyor: bağlantı kalkar, eski kod geçersizleşir
            k.ciftci.telegram_chat_id, k.ciftci.kayit_kodu = None, db.kayit_kodu_uret()
    onbellek_temizle()
    return {"tamam": True}


class SifreDegistir(BaseModel):
    eski: str = Field(max_length=200)
    yeni: str = Field(max_length=200)


@router.post("/hesap/sifre")
def sifre_degistir(g: SifreDegistir, istek: Request, yanit: Response):
    _db_gerekli()
    o = istek_oturumu(istek)
    anahtar = f"sifre:{o.kullanici_id}"
    sinir(anahtar, adet=5)
    _sifre_kontrol(g.yeni)
    with db.oturum() as s:
        k = _kendi_hesabi(s, o)
        if env_yonetimli(k):
            raise HTTPException(409, "Bu hesabın şifresi sunucunun .env dosyasından yönetiliyor; oradan değiştirin")
        if not yetki.sifre_dogru(g.eski, k.sifre_ozet):
            hata_say(anahtar)
            raise HTTPException(400, "Mevcut şifre hatalı")
        k.sifre_ozet = yetki.sifre_ozeti(g.yeni)
        s.flush()
        _cerez_yaz(yanit, k)            # bu tarayıcıda oturum sürer, diğer cihazlardaki oturumlar düşer
    onbellek_temizle()
    return {"tamam": True}


class HesapSil(BaseModel):
    sifre: str = Field(max_length=200)


@router.delete("/hesap")
def hesap_sil(g: HesapSil, istek: Request, yanit: Response):
    """KVKK: çiftçide kayıt ve bütün verileri; kooperatifte yalnızca bu web hesabı (son kullanıcıysa ve çiftçisi
    yoksa kooperatif kaydı da) silinir. Yönetici ve .env'den yönetilen örnek hesaplar silinemez."""
    from . import gunluk
    _db_gerekli()
    o = istek_oturumu(istek)
    sera_idleri: set[int] = set()
    with db.oturum() as s:
        k = _kendi_hesabi(s, o)
        if not yetki.sifre_dogru(g.sifre, k.sifre_ozet):
            raise HTTPException(400, "Şifre hatalı")
        if k.rol == "yonetici":
            raise HTTPException(400, "Yönetici hesabı silinemez")
        if env_yonetimli(k):
            raise HTTPException(400, "Örnek hesap silinemez (sunucu her açılışta yeniden kurar)")
        if k.ciftci:
            sera_idleri = ciftciyi_sil(s, k.ciftci)        # web hesabı zincirleme silinir
        else:
            kurum = k.kurum
            s.delete(k)
            s.flush()
            if kurum and not kurum.ciftciler and not s.scalars(
                    select(db.Kullanici).where(db.Kullanici.kurum_id == kurum.id)).first():
                s.delete(kurum)
    gunluk.seralari_unut(sera_idleri)
    onbellek_temizle()
    yanit.delete_cookie(yetki.CEREZ)
    return {"silindi": True}


# --- yönetici: hesaplar
@router.get("/hesaplar")
def hesaplar(istek: Request):
    _db_gerekli()
    yonetici_gerekli(istek_oturumu(istek))
    with db.oturum() as s:
        return [hesap_bilgisi(k) for k in s.scalars(
            select(db.Kullanici).order_by(db.Kullanici.onayli, db.Kullanici.id.desc()))]


@router.get("/hesaplar/telegram")
def telegram_ciftcileri(istek: Request):
    """Web hesabı olmayan çiftçi kayıtları (çoğu bottan /kayit ile gelir). Hesaplar tablosunda ayrı satır olarak
    gösterilir; giriş yapamadıkları için şifre/silme işlemi yoktur. Web hesabı için çiftçi bota /web yazar."""
    _db_gerekli()
    yonetici_gerekli(istek_oturumu(istek))
    with db.oturum() as s:
        hesapli = select(db.Kullanici.ciftci_id).where(db.Kullanici.ciftci_id.is_not(None))
        satirlar = []
        for c in s.scalars(select(db.Ciftci).where(db.Ciftci.id.not_in(hesapli)).order_by(db.Ciftci.id.desc())):
            tel = telefon_normal(c.telefon or "")
            satirlar.append({"ciftci_id": c.id, "ad": c.ad, "telefon": telefon_goster(tel) if tel else c.telefon,
                             "kurum": c.kurum.ad if c.kurum else None, "telegram_bagli": bool(c.telegram_chat_id),
                             "bildirim_acik": c.bildirim_acik is not False, "sera_sayisi": len(c.seralar),
                             "olusturma": c.olusturma.isoformat(timespec="minutes") if c.olusturma else None})
        return satirlar


def _hesap(s, hid: int) -> db.Kullanici:
    k = s.get(db.Kullanici, hid)
    if not k:
        raise HTTPException(404, "Hesap bulunamadı")
    return k


@router.post("/hesaplar/{hid}/onayla")
def hesap_onayla(hid: int, istek: Request):
    _db_gerekli()
    yonetici_gerekli(istek_oturumu(istek))
    with db.oturum() as s:
        _hesap(s, hid).onayli = True
    return {"tamam": True}


@router.post("/hesaplar/{hid}/gecici-sifre")
def gecici_sifre(hid: int, istek: Request):
    """Şifresini unutan kooperatif ya da Telegram'ı bağlı olmayan çiftçi için. Şifre yalnızca bu yanıtta görünür."""
    _db_gerekli()
    yonetici_gerekli(istek_oturumu(istek))
    sifre = _rastgele_sifre(12)
    with db.oturum() as s:
        k = _hesap(s, hid)
        if k.rol == "yonetici" or env_yonetimli(k):
            raise HTTPException(409, "Bu hesabın şifresi sunucunun .env dosyasından yönetiliyor")
        k.sifre_ozet = yetki.sifre_ozeti(sifre)
    onbellek_temizle()
    return {"sifre": sifre}


@router.delete("/hesaplar/{hid}")
def hesap_kaldir(hid: int, istek: Request):
    """Web hesabını kaldırır (onay bekleyen kooperatif başvurusunu reddetmek dahil). Çiftçinin sera ve uyarı
    kayıtlarına dokunmaz; onlar için çiftçi kendi hesabından ya da bottan /sil kullanır."""
    _db_gerekli()
    o = istek_oturumu(istek)
    yonetici_gerekli(o)
    if o.kullanici_id == hid:
        raise HTTPException(400, "Kendi hesabınızı buradan silemezsiniz")
    with db.oturum() as s:
        k = _hesap(s, hid)
        if k.rol == "yonetici":
            raise HTTPException(400, "Yönetici hesabı silinemez")
        kurum = k.kurum if k.rol == "kooperatif" else None
        s.delete(k)
        s.flush()
        if kurum and not kurum.ciftciler and not s.scalars(
                select(db.Kullanici).where(db.Kullanici.kurum_id == kurum.id)).first():
            s.delete(kurum)
    onbellek_temizle()
    return {"silindi": True}


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "sifre":
        import getpass
        yeni = sys.argv[3] if len(sys.argv) > 3 else getpass.getpass("Yeni şifre: ")
        with db.oturum() as s:
            k = kimlikle_bul(s, sys.argv[2])
            if not k:
                sys.exit("Hesap bulunamadı")
            k.sifre_ozet = yetki.sifre_ozeti(yeni)
            k.onayli = True
            env = env_yonetimli(k)
        print("Şifre değişti:", sys.argv[2])
        if env:
            print("Not: bu hesabın şifresi .env'de tanımlı; sunucu yeniden başlayınca .env'deki değere döner.")
    else:
        print("kullanım: python -m app.hesap sifre KIMLIK [YENI_SIFRE]")
