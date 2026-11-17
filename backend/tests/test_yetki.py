"""Giriş, roller ve güvenlik katmanı (veritabanısız). Veritabanı hesapları: test_hesap_postgis.py."""
import base64
import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from app import yetki


def test_sifre_ozeti_ve_dogrulama():
    o = yetki.sifre_ozeti("gizli123")
    assert o.startswith("pbkdf2!") and "$" not in o
    assert yetki.sifre_dogru("gizli123", o) and not yetki.sifre_dogru("yanlis", o)
    # düz metin şifre artık kabul edilmez; boş/bozuk kayıt hata vermez
    assert not yetki.sifre_dogru("duz", "duz")
    assert not yetki.sifre_dogru("x", None) and not yetki.sifre_dogru("x", "pbkdf2!bozuk")


def test_cerez_imzali_ve_suresi_var():
    c = yetki.cerez_uret("ali@x.org", "kooperatif", 5, "damga")
    v = yetki.cerez_coz(c)
    assert v["r"] == "kooperatif" and v["u"] == 5
    govde, imza = c.rsplit(".", 1)
    assert yetki.cerez_coz(govde + "." + "0" * len(imza)) is None          # imza bozuk
    sahte = base64.urlsafe_b64encode(json.dumps({"k": "x", "r": "yonetici", "s": 9999999999}).encode()).decode()
    assert yetki.cerez_coz(sahte + "." + hmac.new(yetki._anahtar(), sahte.encode(), hashlib.sha256).hexdigest()) is None  # hesap kimliği yok


def test_cerez_suresi_dolar(monkeypatch):
    monkeypatch.setattr(yetki, "SURE_SN", -1)
    assert yetki.cerez_coz(yetki.cerez_uret("ali", "ciftci", 1, "d")) is None


def test_giris_kapaliyken_karar_yok(monkeypatch):
    monkeypatch.delenv("GIRIS_ZORUNLU", raising=False)
    assert not yetki.acik_mi() and yetki.karar("/api/hesapla", "POST", None) is None


def test_roller_ve_yazma_kurallari(monkeypatch):
    monkeypatch.setenv("GIRIS_ZORUNLU", "1")
    assert yetki.ROLLER == ("yonetici", "kooperatif", "ciftci")
    assert yetki.karar("/api/hesapla", "POST", {"r": "yonetici"}) is None
    for rol in ("kooperatif", "ciftci"):
        assert yetki.karar("/api/hesapla", "POST", {"r": rol})[0] == 403
        assert yetki.karar("/api/seralar/3", "PATCH", {"r": rol}) is None      # kapsamı uç denetler
        assert yetki.karar("/api/ozet", "GET", {"r": rol}) is None
        assert yetki.karar("/api/asistan", "POST", {"r": rol}) is None         # tarım asistanı girişliye açık
    assert yetki.karar("/api/seralar/3", "PATCH", {"r": "izleyici"})[0] == 403  # bilinmeyen rol yazamaz
    assert yetki.karar("/api/ozet", "GET", None)[0] == 401


def test_anahtarlar_giris_zorunluyken_bossa_kapali(monkeypatch):
    for k in ("CIHAZ_API_ANAHTARI", "BOT_API_ANAHTARI"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.delenv("GIRIS_ZORUNLU", raising=False)
    assert yetki.anahtar_gecerli(None, "CIHAZ_API_ANAHTARI")                 # geliştirme: denetim yok
    monkeypatch.setenv("GIRIS_ZORUNLU", "1")
    assert not yetki.anahtar_gecerli(None, "CIHAZ_API_ANAHTARI")
    assert not yetki.anahtar_gecerli("ne-olursa", "CIHAZ_API_ANAHTARI")
    monkeypatch.setenv("BOT_API_ANAHTARI", "degistir-beni")                  # herkesçe bilinen varsayılan
    assert not yetki.anahtar_gecerli("degistir-beni", "BOT_API_ANAHTARI")
    assert not yetki.bot_istegi_mi("/api/register-farmer", "POST", "degistir-beni")
    monkeypatch.setenv("BOT_API_ANAHTARI", "uzun-rastgele")
    assert yetki.anahtar_gecerli("uzun-rastgele", "BOT_API_ANAHTARI")
    assert not yetki.anahtar_gecerli("uzun-rastgel", "BOT_API_ANAHTARI")


@pytest.fixture()
def istemci(monkeypatch):
    monkeypatch.setenv("GIRIS_ZORUNLU", "1")
    monkeypatch.setenv("CIHAZ_API_ANAHTARI", "cihaz-gizli")
    monkeypatch.setenv("BOT_API_ANAHTARI", "bot-gizli")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    from app.main import app
    with TestClient(app, follow_redirects=False) as c:
        yield c


def test_panel_girise_yonlendirir_ve_api_401(istemci):
    r = istemci.get("/panel/")
    assert r.status_code == 307 and r.headers["location"].startswith("/giris")
    assert istemci.get("/api/ozet").status_code == 401
    assert istemci.get("/giris").status_code == 200
    assert istemci.get("/panel/style.css").status_code == 200        # giriş sayfası stili açık
    b = istemci.get("/api/ben").json()
    assert (b["giris_gerekli"], b["kullanici"], b["rol"], b["yonlendir"]) == (True, None, None, "/giris")


def test_karsilama_sayfasi_herkese_acik(istemci):
    """/ artık panele yönlendirmez: giriş yapmamış ziyaretçiye karşılama sayfası, sağ üstte Giriş yap / Kayıt ol."""
    r = istemci.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert 'href="/giris"' in r.text and 'href="/kayit"' in r.text and "slayt-3" in r.text


def test_cihaz_ve_bot_uclari_oturum_degil_anahtar_ister(istemci):
    K = {"X-Cihaz-Anahtari": "cihaz-gizli"}
    assert istemci.post("/okumalar", json={"cihaz_id": "x", "ic_sicaklik_c": 10}).status_code == 401
    assert istemci.post("/okumalar", headers=K, json={"cihaz_id": "x", "ic_sicaklik_c": 10}).status_code == 200
    assert istemci.get("/cihaz/durum", headers=K).status_code == 200
    # bot uçları oturum istemez (ara katmandan geçer); anahtar denetimi uçta, DB yoksa önce 503 döner
    assert istemci.get("/api/telegram/durum", params={"chat_id": "1"},
                       headers={"X-Bot-Anahtari": "bot-gizli"}).status_code == 503


def test_eski_ortam_kullanicisi_artik_giremez(istemci, monkeypatch):
    monkeypatch.setenv("PANEL_KULLANICILAR", "admin:a1:yonetici")
    assert istemci.post("/api/giris", json={"kullanici": "admin", "sifre": "a1"}).status_code == 503   # DB yok
    assert istemci.post("/api/hesapla").status_code == 401


def test_kopuk_sensor_degeri_reddedilir_isitici_acilmaz(istemci):
    """DS18B20 koptuğunda −127 °C döner; kabul edilseydi "çok soğuk" sanılıp ısıtıcı açılırdı."""
    K = {"X-Cihaz-Anahtari": "cihaz-gizli"}
    for kotu in (-127, 85.5, 200):
        assert istemci.post("/okumalar", headers=K, json={"cihaz_id": "kopuk", "ic_sicaklik_c": kotu}).status_code == 422
    assert istemci.post("/okumalar", headers=K, json={"cihaz_id": "kopuk", "ic_sicaklik_c": 12,
                                                     "ic_nem_yuzde": 140}).status_code == 422
    assert istemci.post("/okumalar", headers=K, json={"cihaz_id": "kopuk", "ic_sicaklik_c": -2.5}).status_code == 200


def test_cihaz_anahtari_yanlissa_reddedilir(istemci):
    govde = {"cihaz_id": "x", "ic_sicaklik_c": 10}
    assert istemci.post("/okumalar", json=govde, headers={"X-Cihaz-Anahtari": "yanlis"}).status_code == 401
    assert istemci.get("/cihaz/durum", params={"cihaz_id": "x"}).status_code == 401


def test_guvenlik_basliklari(istemci):
    r = istemci.get("/")
    h = r.headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in h["content-security-policy"] and "object-src 'none'" in h["content-security-policy"]
    assert h["referrer-policy"] == "same-origin"
    a = istemci.get("/api/ben")
    assert a.headers["cache-control"] == "no-store" and "x-frame-options" in a.headers
    assert istemci.get("/panel/").headers["x-frame-options"] == "DENY"       # yönlendirmede de


def test_baska_siteden_yazma_istegi_reddedilir(istemci):
    istemci.cookies.set(yetki.CEREZ, "herhangi")
    r = istemci.post("/api/cikis", headers={"Origin": "https://kotu.example"})
    assert r.status_code == 403
    assert istemci.post("/api/cikis", headers={"Origin": "http://testserver"}).status_code == 200
    assert istemci.post("/api/cikis").status_code == 200                       # Origin yok (eski tarayıcı, curl)


def test_buyuk_govde_reddedilir(istemci):
    r = istemci.post("/api/giris", content=b"x" * (300 * 1024), headers={"content-type": "application/json"})
    assert r.status_code == 413


def test_api_belgeleri_giris_zorunluyken_kapali(istemci):
    for yol in ("/docs", "/redoc", "/openapi.json"):
        assert istemci.get(yol).status_code in (307, 404), yol


def test_guvensiz_ayar_uyarilari(monkeypatch):
    for k in ("GIRIS_ZORUNLU", "OTURUM_ANAHTARI", "BOT_API_ANAHTARI", "CIHAZ_API_ANAHTARI"):
        monkeypatch.delenv(k, raising=False)
    assert yetki.ayar_uyarilari() == []                                   # giriş kapalı: geliştirme
    monkeypatch.setenv("GIRIS_ZORUNLU", "1")
    assert len(yetki.ayar_uyarilari()) == 3
    monkeypatch.setenv("BOT_API_ANAHTARI", "degistir-beni")
    assert any("BOT_API_ANAHTARI" in u for u in yetki.ayar_uyarilari())
    for k in ("OTURUM_ANAHTARI", "BOT_API_ANAHTARI", "CIHAZ_API_ANAHTARI"):
        monkeypatch.setenv(k, "uzun-rastgele-deger-uzun-rastgele-deger-1234")
    assert yetki.ayar_uyarilari() == []
    monkeypatch.setenv("OTURUM_ANAHTARI", "kisa")
    assert any("kısa" in u for u in yetki.ayar_uyarilari())
