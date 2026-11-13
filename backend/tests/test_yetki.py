import pytest
from fastapi.testclient import TestClient

from app import yetki


def test_sifre_ozeti_ve_dogrulama():
    o = yetki.sifre_ozeti("gizli123")
    assert o.startswith("pbkdf2!") and "$" not in o
    assert yetki.sifre_dogru("gizli123", o) and not yetki.sifre_dogru("yanlis", o)
    assert yetki.sifre_dogru("duz", "duz")


def test_cerez_imzali_ve_suresi_var(monkeypatch):
    monkeypatch.setenv("PANEL_KULLANICILAR", "ali:x:yonetici")
    c = yetki.cerez_uret("ali", "yonetici")
    assert yetki.cerez_coz(c)["r"] == "yonetici"
    govde, imza = c.rsplit(".", 1)
    assert yetki.cerez_coz(govde + "." + "0" * len(imza)) is None          # imza bozuk
    monkeypatch.setattr(yetki, "SURE_SN", -1)
    assert yetki.cerez_coz(yetki.cerez_uret("ali", "yonetici")) is None    # süresi dolmuş


def test_kullanici_yoksa_giris_kapali(monkeypatch):
    monkeypatch.delenv("PANEL_KULLANICILAR", raising=False)
    assert yetki.karar("/api/hesapla", "POST", None) is None


@pytest.fixture()
def istemci(monkeypatch):
    monkeypatch.setenv("PANEL_KULLANICILAR", f"admin:{yetki.sifre_ozeti('a1')}:yonetici,belediye:b2:izleyici")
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

def test_cihaz_ve_bot_uclari_oturum_istemez(istemci):
    assert istemci.post("/okumalar", json={"cihaz_id": "x", "ic_sicaklik_c": 10}).status_code == 200
    assert istemci.get("/cihaz/durum").status_code == 200
    assert istemci.get("/api/telegram/durum", params={"chat_id": "1"}).status_code == 503   # yetkiden geçti, DB yok


def test_yanlis_sifre_ve_roller(istemci):
    assert istemci.post("/api/giris", json={"kullanici": "admin", "sifre": "yanlis"}).status_code == 401
    assert istemci.post("/api/giris", json={"kullanici": "belediye", "sifre": "b2"}).json()["rol"] == "izleyici"
    assert istemci.get("/api/ben").json()["kullanici"] == "belediye"
    assert istemci.get("/api/ozet").status_code == 503                       # okuma serbest (DB yok)
    assert istemci.post("/api/hesapla").status_code == 403                    # yazma yasak
    istemci.post("/api/cikis")
    assert istemci.post("/api/giris", json={"kullanici": "admin", "sifre": "a1"}).json()["rol"] == "yonetici"
    assert istemci.post("/api/hesapla").status_code == 503                    # yetkiden geçti
    assert istemci.get("/panel/").status_code == 200


def test_kopuk_sensor_degeri_reddedilir_isitici_acilmaz(istemci):
    """DS18B20 koptuğunda −127 °C döner; kabul edilseydi "çok soğuk" sanılıp ısıtıcı açılırdı."""
    for kotu in (-127, 85.5, 200):
        assert istemci.post("/okumalar", json={"cihaz_id": "kopuk", "ic_sicaklik_c": kotu}).status_code == 422
    assert istemci.post("/okumalar", json={"cihaz_id": "kopuk", "ic_sicaklik_c": 12, "ic_nem_yuzde": 140}).status_code == 422
    assert istemci.post("/okumalar", json={"cihaz_id": "kopuk", "ic_sicaklik_c": -2.5}).status_code == 200


def test_cihaz_anahtari_doluysa_zorunlu(istemci, monkeypatch):
    monkeypatch.setenv("CIHAZ_API_ANAHTARI", "cihaz-gizli")
    govde = {"cihaz_id": "x", "ic_sicaklik_c": 10}
    assert istemci.post("/okumalar", json=govde).status_code == 401
    assert istemci.post("/okumalar", json=govde, headers={"X-Cihaz-Anahtari": "yanlis"}).status_code == 401
    assert istemci.post("/okumalar", json=govde, headers={"X-Cihaz-Anahtari": "cihaz-gizli"}).status_code == 200
    assert istemci.get("/cihaz/durum", params={"cihaz_id": "x"}).status_code == 401


def test_guvensiz_ayar_uyarilari(monkeypatch):
    for k in ("GIRIS_ZORUNLU", "OTURUM_ANAHTARI", "BOT_API_ANAHTARI", "CIHAZ_API_ANAHTARI", "PANEL_KULLANICILAR"):
        monkeypatch.delenv(k, raising=False)
    assert yetki.ayar_uyarilari() == []                                   # giriş kapalı: geliştirme
    monkeypatch.setenv("GIRIS_ZORUNLU", "1")
    assert len(yetki.ayar_uyarilari()) == 3
    monkeypatch.setenv("BOT_API_ANAHTARI", "degistir-beni")
    assert any("BOT_API_ANAHTARI" in u for u in yetki.ayar_uyarilari())
    for k in ("OTURUM_ANAHTARI", "BOT_API_ANAHTARI", "CIHAZ_API_ANAHTARI"):
        monkeypatch.setenv(k, "uzun-rastgele-deger")
    assert yetki.ayar_uyarilari() == []
