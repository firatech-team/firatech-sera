"""Panel girişi ve roller (rapor: rol tabanlı erişim).

Kullanıcılar iki yerden gelir:
  1. Ortam değişkeni: PANEL_KULLANICILAR="ad:sifre:rol,ad2:sifre2:rol"
     rol: yonetici (her şey) | izleyici (yalnızca görüntüleme; ör. belediye, kooperatif)
     sifre düz metin ya da `python -m app.yetki sifre` ile üretilen pbkdf2!... özeti olabilir.
  2. Veritabanı (kullanicilar tablosu, bkz. hesap.py): sitede kaydolan çiftçi ve kurum hesapları, yönetici.
Giriş zorunlu mu: GIRIS_ZORUNLU=1 ise evet, 0 ise hayır; boşsa PANEL_KULLANICILAR doluysa evet
(geliştirme ve testlerde ikisi de boş: giriş kapalı, her istek yönetici sayılır).

Oturum: imzalı çerez (HMAC-SHA256, OTURUM_ANAHTARI), HttpOnly, SameSite=Lax, 12 saat. Veritabanı hesabında
çerez kullanıcı kimliğini ve şifre özetinden türetilen bir damgayı taşır; şifre değişince eski oturumlar düşer.
Cihaz (/okumalar, /cihaz/durum, /api/sensor/okuma) ve bot (/api/telegram/*) uçları oturum istemez;
kendi anahtarlarıyla (CIHAZ_API_ANAHTARI, BOT_API_ANAHTARI) korunur. Botun kayıt uçları
(POST /api/register-farmer, /api/ciftciler/{id}/seralar) geçerli X-Bot-Anahtari ile oturumsuz geçer.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import time

CEREZ = "firatech_oturum"
SURE_SN = 12 * 3600
ROLLER = ("yonetici", "izleyici")
_rastgele_anahtar = secrets.token_bytes(32)

# oturum istemeyen yollar (önek)
ACIK = ("/giris", "/kayit", "/sifre", "/api/giris", "/api/cikis", "/api/ben", "/api/saglik",
        "/api/hesap/kayit", "/api/hesap/telegram-sifre", "/api/hesap/kod-iste", "/assets/", "/panel/vendor/",
        "/panel/style.css", "/panel/giris.js", "/panel/tasarim.css", "/panel/hesap-sayfasi.js",
        "/panel/aydinlatma.html",
        "/okumalar", "/cihaz/durum", "/api/sensor/okuma", "/api/telegram/", "/favicon")
OKUMA_YONTEMLERI = ("GET", "HEAD", "OPTIONS")
# Yönetici dışındaki rollerin (kurum, çiftçi) yazabildiği uçlar. Hepsi kendi içinde kapsam denetler
# (hesap.sera_erisimi / ciftci_erisimi): kurum yalnızca kendi çiftçilerine, çiftçi yalnızca kendine dokunur.
KAPSAMLI_YAZMA = (re.compile(r"/api/hesap"), re.compile(r"/api/hesap/sifre"),
                  re.compile(r"/api/register-farmer"), re.compile(r"/api/ciftciler/\d+/seralar"),
                  re.compile(r"/api/seralar/\d+"))


def kullanicilar() -> dict[str, tuple[str, str]]:
    sonuc = {}
    for parca in filter(None, (x.strip() for x in os.getenv("PANEL_KULLANICILAR", "").split(","))):
        ad, sifre, *rol = parca.split(":", 2)
        rol = rol[0] if rol else "izleyici"
        if rol not in ROLLER:
            rol = "izleyici"
        sonuc[ad] = (sifre, rol)
    return sonuc


def acik_mi() -> bool:
    """Giriş zorunlu mu? GIRIS_ZORUNLU=1/0 belirleyicidir; boşsa PANEL_KULLANICILAR tanımlıysa zorunlu."""
    v = os.getenv("GIRIS_ZORUNLU", "").strip()
    if v in ("0", "1"):
        return v == "1"
    return bool(kullanicilar())


def _anahtar() -> bytes:
    a = os.getenv("OTURUM_ANAHTARI")
    return a.encode() if a else _rastgele_anahtar


def sifre_ozeti(sifre: str, tuz: str | None = None, tur: int = 200_000) -> str:
    tuz = tuz or secrets.token_hex(8)
    o = hashlib.pbkdf2_hmac("sha256", sifre.encode(), tuz.encode(), tur).hex()
    return f"pbkdf2!{tur}!{tuz}!{o}"   # "$" yerine "!": docker compose .env içinde $ değişken sayılır


def sifre_dogru(girilen: str, kayitli: str) -> bool:
    if kayitli.startswith("pbkdf2!"):
        _, tur, tuz, _o = kayitli.split("!", 3)
        return hmac.compare_digest(sifre_ozeti(girilen, tuz, int(tur)), kayitli)
    return hmac.compare_digest(girilen.encode(), kayitli.encode())


def dogrula(ad: str, sifre: str) -> str | None:
    """Doğruysa rolü döndürür."""
    k = kullanicilar().get(ad)
    if not k or not sifre_dogru(sifre, k[0]):
        return None
    return k[1]


def cerez_uret(ad: str, rol: str, kullanici_id: int | None = None, damga: str | None = None) -> str:
    """kullanici_id: veritabanı hesabı (yoksa PANEL_KULLANICILAR'dan); damga: şifre özetinden türetilir."""
    v = {"k": ad, "r": rol, "s": int(time.time()) + SURE_SN}
    if kullanici_id is not None:
        v.update(u=kullanici_id, p=damga)
    govde = base64.urlsafe_b64encode(json.dumps(v).encode()).decode()
    imza = hmac.new(_anahtar(), govde.encode(), hashlib.sha256).hexdigest()
    return f"{govde}.{imza}"


def cerez_coz(deger: str | None) -> dict | None:
    if not deger or "." not in deger:
        return None
    govde, imza = deger.rsplit(".", 1)
    if not hmac.compare_digest(hmac.new(_anahtar(), govde.encode(), hashlib.sha256).hexdigest(), imza):
        return None
    try:
        v = json.loads(base64.urlsafe_b64decode(govde.encode()))
    except Exception:
        return None
    if v.get("s", 0) < time.time():
        return None
    if v.get("u") is not None:
        return v        # veritabanı hesabı: geçerliliğini ve güncel rolünü hesap.oturum_coz denetler
    k = kullanicilar()
    if v.get("k") not in k:
        return None
    v["r"] = k[v["k"]][1]   # rol çerezden değil, güncel kullanıcı listesinden (rol değişince hemen geçerli)
    return v


def anahtar_gecerli(gelen: str | None, ortam_degiskeni: str) -> bool:
    """Cihaz / bot anahtarı: ortam değişkeni boşsa denetim yok (geliştirme, testler); doluysa sabit sürede
    karşılaştırılır (zamanlamadan anahtar tahmin edilemesin)."""
    beklenen = os.getenv(ortam_degiskeni)
    if not beklenen:
        return True
    return bool(gelen) and hmac.compare_digest(gelen.encode(), beklenen.encode())


VARSAYILAN_BOT_ANAHTARI = "degistir-beni"


def ayar_uyarilari() -> list[str]:
    """Giriş zorunluyken güvensiz kalan ayarlar (açılışta log'a yazılır; CALISTIR.bat bunları kendisi üretir)."""
    if not acik_mi():
        return []
    u = []
    if not os.getenv("OTURUM_ANAHTARI"):
        u.append("OTURUM_ANAHTARI boş: her yeniden başlatmada oturumlar ve Telegram kodları düşer")
    if os.getenv("BOT_API_ANAHTARI", VARSAYILAN_BOT_ANAHTARI) == VARSAYILAN_BOT_ANAHTARI:
        u.append("BOT_API_ANAHTARI varsayılan değerde: bot uçlarına anahtarı bilen herkes erişebilir")
    if not os.getenv("CIHAZ_API_ANAHTARI"):
        u.append("CIHAZ_API_ANAHTARI boş: ağdaki herkes sensör okuması gönderip ısıtıcı kararını etkileyebilir")
    return u


def bot_istegi_mi(yol: str, yontem: str, anahtar: str | None) -> bool:
    """Botun kayıt uçları (/kayit, /seraekle) panel oturumu olmadan, BOT_API_ANAHTARI ile geçer."""
    beklenen = os.getenv("BOT_API_ANAHTARI")
    if not beklenen or not anahtar or not hmac.compare_digest(anahtar.encode(), beklenen.encode()) or yontem != "POST":
        return False
    parcalar = yol.strip("/").split("/")
    return yol == "/api/register-farmer" or (
        len(parcalar) == 4 and parcalar[:2] == ["api", "ciftciler"] and parcalar[2].isdigit() and parcalar[3] == "seralar")


def karar(yol: str, yontem: str, oturum: dict | None, bot_anahtari: str | None = None) -> tuple[int, str] | None:
    """None: geçer. Aksi halde (durum kodu, neden). oturum["r"]: yonetici | izleyici | kurum | ciftci.
    Okuma her oturuma açıktır; ne görüleceğini uçlar kapsama göre süzer. Yazma yöneticiye açıktır;
    kurum ve çiftçi yalnızca KAPSAMLI_YAZMA uçlarına yazabilir, izleyici hiçbir yere."""
    if not acik_mi() or yol == "/" or yol.startswith(ACIK):
        return None
    if bot_istegi_mi(yol, yontem, bot_anahtari):
        return None
    if oturum is None:
        return 401, "giriş gerekli"
    if yontem in OKUMA_YONTEMLERI or oturum["r"] == "yonetici":
        return None
    if oturum["r"] in ("kurum", "ciftci") and any(d.fullmatch(yol) for d in KAPSAMLI_YAZMA):
        return None
    return 403, "bu işlem için yönetici yetkisi gerekli"


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "sifre":
        import getpass
        print(sifre_ozeti(sys.argv[2] if len(sys.argv) > 2 else getpass.getpass("Şifre: ")))
    else:
        print("kullanım: python -m app.yetki sifre [ŞİFRE]")
