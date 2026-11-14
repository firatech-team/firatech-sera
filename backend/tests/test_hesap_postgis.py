"""Web hesapları uçtan uca (PostGIS): üç rol (yönetici, kooperatif, çiftçi), kayıt, giriş, kooperatif onayı, Telegram koduyla şifre, rol bazlı veri ayrımı.
TEST_DATABASE_URL yoksa atlanır."""
import os
import re

import pytest

from tests.test_api_postgis import sahte_tahmin

ADRES = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not ADRES, reason="TEST_DATABASE_URL tanımlı değil")
H = {"X-Bot-Anahtari": "gizli"}


@pytest.fixture()
def istemci(monkeypatch, tmp_path):
    from sqlalchemy import create_engine, text
    with create_engine(ADRES).begin() as b:
        b.execute(text("DROP TABLE IF EXISTS dogrulama_kodlari, kullanicilar, sensor_okumalari, cihazlar, bildirimler, "
                       "risk_kayitlari, seralar, ciftciler, kurumlar CASCADE"))
    for k, v in {"DATABASE_URL": ADRES, "ZAMANLAYICI_AKTIF": "0", "ORNEK_VERI": "1", "TELEGRAM_BOT_TOKEN": "DUMMY",
                 "BOT_API_ANAHTARI": "gizli", "SENSOR_SIMULASYON": "0", "GIRIS_ZORUNLU": "1",
                 "YONETICI_SIFRESI": "yonetici-sifre", "CIHAZ_API_ANAHTARI": "cihaz-gizli",
                 "DEMO_SIFRESI": "demo-sifre-1", "VERI_DIZINI": str(tmp_path)}.items():
        monkeypatch.setenv(k, v)
    for k in ("KOOPERATIF_SIFRESI", "CIFTCI_SIFRESI"):
        monkeypatch.delenv(k, raising=False)
    from app import canli, db, gunluk, hesap, hesaplama, iklim, veri
    from app.model import cikarim
    db.motor.cache_clear()
    db._oturum_fabrikasi.cache_clear()
    hesap._DENEMELER.clear()
    hesap.onbellek_temizle()
    monkeypatch.setattr(veri, "VERI_DIZINI", tmp_path)
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: sahte_tahmin(hesaplama.simdi_yerel()))
    monkeypatch.setattr(iklim, "dinamik_esikler", lambda *a, **k: None)
    monkeypatch.setattr(canli, "simdiki", lambda *a, **k: {"sicaklik_c": 10.0, "durum": "açık", "kaynak": "canli",
                                                         "zaman": "2026-11-10T02:00", "son_24_saat": []})
    monkeypatch.setattr(cikarim, "MODEL_DIZINI", tmp_path)
    monkeypatch.setattr(gunluk, "DB", tmp_path / "gunluk.db")
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app, follow_redirects=False) as c:
        yield c
    db.motor.cache_clear()
    db._oturum_fabrikasi.cache_clear()


def gir(c, kimlik, sifre):
    c.post("/api/cikis")
    return c.post("/api/giris", json={"kullanici": kimlik, "sifre": sifre})


def ciftci_kaydol(c, telefon, ad="Ali Veli", sifre="ali-sifre-1", **ek):
    c.post("/api/cikis")
    return c.post("/api/hesap/kayit", json={"tur": "ciftci", "ad": ad, "telefon": telefon, "sifre": sifre,
                                            "kvkk": True, **ek})


def test_ilk_kurulum_yonetici_ve_demo_hesaplari(istemci, tmp_path):
    r = gir(istemci, "yonetici@firatech.local", "yonetici-sifre")
    assert r.status_code == 200 and r.json()["rol"] == "yonetici" and r.json()["yonlendir"] == "/panel/"
    hesaplar = istemci.get("/api/hesaplar").json()
    assert sorted(h["rol"] for h in hesaplar) == ["ciftci", "kooperatif", "yonetici"]       # her rolden bir hesap
    dosya = (tmp_path / "hesaplar.txt").read_text(encoding="utf-8")
    assert "kooperatif@ornek.test" in dosya and "0500 000 00 01" in dosya and "demo-sifre-1" not in dosya
    assert "yonetici-sifre" not in dosya
    # örnek kooperatif 8 seranın hepsini, demo çiftçi A yalnızca kendi 3 serasını görür
    assert gir(istemci, "kooperatif@ornek.test", "demo-sifre-1").json()["rol"] == "kooperatif"
    assert len(istemci.get("/api/risk-map").json()["features"]) == 8
    r = gir(istemci, "0500 000 00 01", "demo-sifre-1")
    assert r.json()["rol"] == "ciftci" and r.json()["yonlendir"] == "/panel/ciftci.html"
    adlar = {f["properties"]["ad"] for f in istemci.get("/api/risk-map").json()["features"]}
    assert adlar == {"Sera 1 · Beykonak yolu", "Sera 2 · Beykonak yolu", "Sera 7 · Batı"}
    f = istemci.get("/api/risk-map").json()["features"][0]["properties"]
    assert f["durum"] in ("onlem", "takip", "yok", "veri_yok") and f["telegram_bagli"] is False
    if f["don"]:
        assert f["don"]["durum"] in ("onlem", "takip", "yok") and isinstance(f["don"]["pencereler"], list)
    assert istemci.get("/api/hesap").json()["kurum"] == "Örnek Üretici Kooperatifi (demo)"
    o = istemci.get("/api/ozet").json()
    assert o["sera_sayisi"] == 3 and o["ciftci_sayisi"] == 1
    assert all(b["sera"] in adlar for b in o["son_bildirimler"])


def test_giris_zorunlu_ve_hatali_giris_siniri(istemci):
    assert istemci.get("/api/ozet").status_code == 401
    assert istemci.get("/panel/").status_code == 307
    for _ in range(10):
        assert gir(istemci, "0532 000 00 00", "yanlis-sifre").status_code == 401
    assert gir(istemci, "532 000 00 00", "yanlis-sifre").status_code == 429        # aynı numara: 15 dk kilit
    # Docker'da herkes aynı IP'den görünür: başka bir hesabın girişi kilitlenmez
    assert gir(istemci, "yonetici@firatech.local", "yonetici-sifre").status_code == 200


def test_ciftci_kaydi_kendi_verisi_ve_yetki_sinirlari(istemci):
    assert ciftci_kaydol(istemci, "0532 111 22 33", kvkk=False).status_code == 422
    assert ciftci_kaydol(istemci, "0532 111 22 33", sifre="kisa").status_code == 422
    assert ciftci_kaydol(istemci, "12345").status_code == 422
    r = ciftci_kaydol(istemci, "+90 532 111 22 33")
    assert r.status_code == 201 and r.json()["yonlendir"] == "/panel/ciftci.html"
    assert ciftci_kaydol(istemci, "05321112233").status_code == 409            # aynı numara, farklı yazım
    assert gir(istemci, "532 111 22 33", "ali-sifre-1").status_code == 200
    b = istemci.get("/api/ben").json()
    assert b["rol"] == "ciftci" and b["kullanici"] == "0532 111 22 33"
    h = istemci.get("/api/hesap").json()
    assert h["ciftci"]["telegram_bagli"] is False and h["ciftci"]["sera_sayisi"] == 0 and h["ciftci"]["kayit_kodu"]
    assert istemci.get("/api/risk-map").json()["features"] == []
    # kendi serasını ekler, düzenler, siler
    sera = {"ad": "Ev serası", "urun": "biber", "enlem": 36.36, "boylam": 30.28}
    sid = istemci.post(f"/api/ciftciler/{b['ciftci_id']}/seralar", json=sera).json()["sera_id"]
    assert [f["properties"]["id"] for f in istemci.get("/api/risk-map").json()["features"]] == [sid]
    assert istemci.get(f"/api/seralar/{sid}/risk").status_code == 200
    r = istemci.patch(f"/api/seralar/{sid}", json={"urun": "domates"})
    assert r.json() == {"id": sid, "ad": "Ev serası", "urun": "domates"}
    # başkasının serası ve çiftçisi görünmez, yönetici işleri yasak
    assert istemci.get("/api/seralar/1/risk").status_code == 404
    assert istemci.get("/api/seralar/1/canli").status_code == 404
    assert istemci.patch("/api/seralar/1", json={"urun": "biber"}).status_code == 404
    assert istemci.delete("/api/seralar/1").status_code == 404
    assert istemci.post("/api/ciftciler/1/seralar", json=sera).status_code == 404
    assert istemci.post("/api/register-farmer", json={"ad": "X"}).status_code == 403
    for yontem, yol in [("POST", "/api/hesapla"), ("POST", "/api/kurumlar"), ("POST", "/api/cihazlar"),
                        ("POST", "/mod"), ("GET", "/mod"), ("GET", "/gunluk"), ("GET", "/api/hesaplar"),
                        ("POST", "/api/veri-guncelle"), ("POST", "/api/hesaplar/1/onayla")]:
        assert istemci.request(yontem, yol, json={}).status_code == 403, yol
    assert all(z["don"] <= 1 for z in istemci.get("/api/zaman-cizelgesi?esik=0").json())
    assert istemci.delete(f"/api/seralar/{sid}").json()["silindi"] is True
    # bildirim ayarı ve ad
    assert istemci.patch("/api/hesap", json={"bildirim_acik": False, "ad": "Ali Yılmaz"}).status_code == 200
    h = istemci.get("/api/hesap").json()
    assert h["ad"] == "Ali Yılmaz" and h["ciftci"]["bildirim_acik"] is False


def test_kayit_kodu_ile_mevcut_ciftciye_baglanir(istemci):
    gir(istemci, "kooperatif@ornek.test", "demo-sifre-1")
    k = istemci.post("/api/register-farmer", json={"ad": "Ayşe", "seralar": [
        {"ad": "A1", "urun": "domates", "enlem": 36.35, "boylam": 30.29}]}).json()
    assert ciftci_kaydol(istemci, "0533 000 00 01", kayit_kodu="YANLIS").status_code == 404
    r = ciftci_kaydol(istemci, "0533 000 00 01", ad="Ayşe", kayit_kodu=k["kayit_kodu"].lower())
    assert r.status_code == 201
    assert [f["properties"]["ad"] for f in istemci.get("/api/risk-map").json()["features"]] == ["A1"]
    # aynı kodla ikinci hesap açılamaz
    assert ciftci_kaydol(istemci, "0533 000 00 02", kayit_kodu=k["kayit_kodu"]).status_code == 404


def test_kooperatif_onay_bekler_kendi_ciftcilerini_gorur(istemci):
    istemci.post("/api/cikis")
    govde = {"tur": "kooperatif", "ad": "Zeynep Kaya", "eposta": "Zeynep@Kooperatif.org", "sifre": "kurum-sifre-1",
             "kvkk": True, "kurum_adi": "Kumluca Deneme Kooperatifi"}
    r = istemci.post("/api/hesap/kayit", json=govde)
    assert r.status_code == 201 and r.json()["onay_bekliyor"] is True
    assert istemci.post("/api/hesap/kayit", json=govde).status_code == 409
    r = gir(istemci, "zeynep@kooperatif.org", "kurum-sifre-1")
    assert r.status_code == 403 and "onay" in r.json()["detail"]
    gir(istemci, "yonetici@firatech.local", "yonetici-sifre")
    bekleyen = next(h for h in istemci.get("/api/hesaplar").json() if not h["onayli"])
    assert bekleyen["kurum"] == "Kumluca Deneme Kooperatifi"
    assert istemci.post(f"/api/hesaplar/{bekleyen['id']}/onayla").status_code == 200
    assert gir(istemci, "zeynep@kooperatif.org", "kurum-sifre-1").json()["rol"] == "kooperatif"
    assert istemci.get("/api/risk-map").json()["features"] == []            # örnek kooperatifin seraları görünmez
    # kooperatif, kurum_id başka verse de çiftçiyi kendi kooperatifine kaydeder
    k = istemci.post("/api/register-farmer", json={"ad": "Hasan", "kurum_id": 1, "seralar": [
        {"ad": "H1", "urun": "biber", "enlem": 36.35, "boylam": 30.29}]}).json()
    assert [f["properties"]["ciftci"] for f in istemci.get("/api/risk-map").json()["features"]] == ["Hasan"]
    assert istemci.post(f"/api/ciftciler/{k['ciftci_id']}/seralar",
                        json={"ad": "H2", "urun": "domates", "enlem": 36.35, "boylam": 30.29}).status_code == 201
    assert istemci.get("/api/ozet").json()["sera_sayisi"] == 2
    assert istemci.post("/api/ciftciler/1/seralar", json={"ad": "Z", "urun": "biber", "enlem": 36.3,
                                                         "boylam": 30.2}).status_code == 404
    assert istemci.post("/api/hesapla").status_code == 403


def test_telegram_kodu_ile_web_hesabi(istemci, monkeypatch):
    from app import bildirim
    giden = []
    monkeypatch.setattr(bildirim, "telegram_gonder", lambda chat, metin: giden.append((chat, metin)) or "gonderildi")
    istemci.post("/api/register-farmer", headers=H, json={"ad": "Mehmet", "telegram_chat_id": "777", "seralar": [
        {"ad": "Biber serası", "urun": "biber", "enlem": 36.36, "boylam": 30.28}]})
    assert istemci.post("/api/telegram/web-kodu", json={"chat_id": "777"}).status_code == 401      # bot anahtarı yok
    assert istemci.post("/api/telegram/web-kodu", headers=H, json={"chat_id": "999"}).status_code == 404
    r = istemci.post("/api/telegram/web-kodu", headers=H, json={"chat_id": "777"})
    assert r.status_code == 200 and r.json() == {"durum": "gonderildi", "web_hesabi_var": False}
    assert giden[-1][0] == "777"
    kod = re.search(r"\b(\d{8})\b", giden[-1][1]).group(1)
    assert kod not in r.text                                                   # kod yanıtta dönmez
    istemci.post("/api/cikis")
    yanlis = "00000000" if kod != "00000000" else "11111111"
    assert istemci.post("/api/hesap/telegram-sifre", json={"kod": yanlis, "telefon": "0534 000 00 00",
                                                           "sifre": "yeni-sifre-1"}).status_code == 400
    r = istemci.post("/api/hesap/telegram-sifre", json={"kod": kod, "telefon": "0534 000 00 00", "sifre": "yeni-sifre-1"})
    assert r.status_code == 200 and istemci.get("/api/ben").json()["rol"] == "ciftci"
    assert [f["properties"]["ad"] for f in istemci.get("/api/risk-map").json()["features"]] == ["Biber serası"]
    assert istemci.get("/api/hesap").json()["ciftci"]["telegram_bagli"] is True
    # kod bir kez kullanılır
    assert istemci.post("/api/hesap/telegram-sifre", json={"kod": kod, "telefon": "0534 000 00 00",
                                                           "sifre": "baska-sifre-1"}).status_code == 400
    # şifremi unuttum: sitede telefonla kod istenir, yeni kodla şifre yenilenir
    istemci.post("/api/cikis")
    r = istemci.post("/api/hesap/kod-iste", json={"telefon": "0534 000 00 00"})
    assert r.status_code == 200 and giden[-1][0] == "777"
    kod2 = re.search(r"\b(\d{8})\b", giden[-1][1]).group(1)
    n = len(giden)
    assert istemci.post("/api/hesap/kod-iste", json={"telefon": "0599 999 99 99"}).json() == r.json()   # aynı yanıt
    assert len(giden) == n
    assert istemci.post("/api/hesap/telegram-sifre", json={"kod": kod2, "telefon": "0534 000 00 00",
                                                           "sifre": "en-yeni-sifre"}).status_code == 200
    assert gir(istemci, "0534 000 00 00", "yeni-sifre-1").status_code == 401
    assert gir(istemci, "0534 000 00 00", "en-yeni-sifre").status_code == 200
    assert istemci.post("/api/telegram/web-kodu", headers=H, json={"chat_id": "777"}).json()["web_hesabi_var"] is True


def test_sifre_degisince_eski_oturum_duser_ve_hesap_silme(istemci):
    from fastapi.testclient import TestClient
    from app import hesap
    ciftci_kaydol(istemci, "0535 000 00 00")
    eski_cerez = istemci.cookies.get("firatech_oturum")
    sid = istemci.post(f"/api/ciftciler/{istemci.get('/api/ben').json()['ciftci_id']}/seralar",
                       json={"ad": "S", "urun": "biber", "enlem": 36.36, "boylam": 30.28}).json()["sera_id"]
    assert istemci.post("/api/hesap/sifre", json={"eski": "yanlis-sifre", "yeni": "yeni-sifre-9"}).status_code == 400
    assert istemci.post("/api/hesap/sifre", json={"eski": "ali-sifre-1", "yeni": "yeni-sifre-9"}).status_code == 200
    assert istemci.get("/api/hesap").status_code == 200                        # bu tarayıcıda oturum sürer
    hesap.onbellek_temizle()
    baska = TestClient(istemci.app)
    baska.cookies.set("firatech_oturum", eski_cerez)
    assert baska.get("/api/ozet").status_code == 401                           # eski çerez düştü
    # KVKK: hesap silinince çiftçi kaydı, seraları ve web hesabı gider
    assert istemci.request("DELETE", "/api/hesap", json={"sifre": "yanlis"}).status_code == 400
    assert istemci.request("DELETE", "/api/hesap", json={"sifre": "yeni-sifre-9"}).json()["silindi"] is True
    assert gir(istemci, "0535 000 00 00", "yeni-sifre-9").status_code == 401
    gir(istemci, "yonetici@firatech.local", "yonetici-sifre")
    assert istemci.get(f"/api/seralar/{sid}/risk").status_code == 404
    assert not any(h["telefon"] == "0535 000 00 00" for h in istemci.get("/api/hesaplar").json())


def test_yonetici_gecici_sifre_ve_kooperatif_basvurusu_reddi(istemci):
    istemci.post("/api/cikis")
    # eski istemcilerin "kurum" türü kooperatif sayılır
    istemci.post("/api/hesap/kayit", json={"tur": "kurum", "ad": "Can", "eposta": "can@belediye.gov.tr",
                                           "sifre": "can-sifre-12", "kvkk": True, "kurum_adi": "Deneme Belediyesi"})
    gir(istemci, "yonetici@firatech.local", "yonetici-sifre")
    hs = istemci.get("/api/hesaplar").json()
    can = next(h for h in hs if h["eposta"] == "can@belediye.gov.tr")
    ben = istemci.get("/api/ben").json()["kullanici_id"]
    assert istemci.delete(f"/api/hesaplar/{ben}").status_code == 400            # kendini silemez
    assert istemci.delete(f"/api/hesaplar/{can['id']}").json()["silindi"] is True
    from app import db
    from sqlalchemy import select
    with db.oturum() as s:
        assert not s.scalars(select(db.Kurum).where(db.Kurum.ad == "Deneme Belediyesi")).first()
    assert can["rol"] == "kooperatif"
    # .env'den yönetilen hesaplara geçici şifre verilmez, silinemez
    ornek = next(h for h in hs if h["telefon"] == "0500 000 00 01")
    assert ornek["sunucu_sifreli"] is True
    assert istemci.post(f"/api/hesaplar/{ornek['id']}/gecici-sifre").status_code == 409
    assert istemci.post(f"/api/hesaplar/{ben}/gecici-sifre").status_code == 409
    ciftci_kaydol(istemci, "0537 000 00 00")
    gir(istemci, "yonetici@firatech.local", "yonetici-sifre")
    ciftci = next(h for h in istemci.get("/api/hesaplar").json() if h["telefon"] == "0537 000 00 00")
    sifre = istemci.post(f"/api/hesaplar/{ciftci['id']}/gecici-sifre").json()["sifre"]
    assert len(sifre) == 12 and gir(istemci, "05370000000", sifre).status_code == 200
    assert gir(istemci, "05370000000", "ali-sifre-1").status_code == 401


def test_tek_yonetici_ve_sunucu_sifreleri(istemci, monkeypatch):
    """Yönetici kayıtla açılamaz, silinemez; .env şifreli hesapların şifresi sitede değişmez, .env değişince eşitlenir."""
    from app import db, hesap
    from sqlalchemy import func, select
    istemci.post("/api/cikis")
    assert istemci.post("/api/hesap/kayit", json={"tur": "yonetici", "ad": "Kötü", "eposta": "k@x.org",
                                                  "sifre": "kotu-sifre-1", "kvkk": True}).status_code == 422
    gir(istemci, "yonetici@firatech.local", "yonetici-sifre")
    assert istemci.post("/api/hesap/sifre", json={"eski": "yonetici-sifre", "yeni": "baska-sifre-9"}).status_code == 409
    assert istemci.request("DELETE", "/api/hesap", json={"sifre": "yonetici-sifre"}).status_code == 400
    assert istemci.get("/api/hesap").json()["sunucu_sifreli"] is True
    # ikinci bir yönetici veritabanına elle eklense de açılışta kaldırılır; .env'deki yeni şifre geçerli olur
    with db.oturum() as s:
        s.add(db.Kullanici(ad="Fazla", eposta="fazla@x.org", rol="yonetici", sifre_ozet="pbkdf2!1!a!b"))
        s.add(db.Kullanici(ad="Eski izleyici", eposta="izle@x.org", rol="izleyici", sifre_ozet="pbkdf2!1!a!b"))
    monkeypatch.setenv("YONETICI_SIFRESI", "yepyeni-sifre-7")
    hesap.ilk_kurulum()
    with db.oturum() as s:
        assert s.scalar(select(func.count(db.Kullanici.id)).where(db.Kullanici.rol == "yonetici")) == 1
        assert s.scalar(select(func.count(db.Kullanici.id)).where(db.Kullanici.rol.not_in(hesap.ROLLER))) == 0
    assert gir(istemci, "yonetici@firatech.local", "yonetici-sifre").status_code == 401
    assert gir(istemci, "yonetici@firatech.local", "yepyeni-sifre-7").status_code == 200
    # zayıf şifre reddedilir
    assert ciftci_kaydol(istemci, "0538 000 00 00", sifre="12345678").status_code == 422
    assert ciftci_kaydol(istemci, "0538 000 00 00", sifre="aaaaaaaa").status_code == 422


def test_eski_surumden_gecis(istemci):
    """Önceki sürüm: rol "kurum", örnek hesaplar kurum@ornek.test ve 0500 000 00 01-03."""
    from app import db, hesap
    from sqlalchemy import select
    with db.oturum() as s:
        k = s.scalars(select(db.Kullanici).where(db.Kullanici.eposta == "kooperatif@ornek.test")).one()
        k.eposta, k.rol = "kurum@ornek.test", "kurum"
        c = s.scalars(select(db.Ciftci).where(db.Ciftci.ad == "Örnek Çiftçi B")).one()
        s.add(db.Kullanici(ad=c.ad, telefon="5000000002", rol="ciftci", ciftci_id=c.id, sifre_ozet="pbkdf2!1!a!b"))
    hesap.ilk_kurulum()
    with db.oturum() as s:
        assert s.scalars(select(db.Kullanici).where(db.Kullanici.eposta == "kooperatif@ornek.test")).one().rol == "kooperatif"
        assert not s.scalars(select(db.Kullanici).where(db.Kullanici.telefon == "5000000002")).first()
        assert s.scalars(select(db.Ciftci).where(db.Ciftci.ad == "Örnek Çiftçi B")).first()     # çiftçi kaydı durur
    assert gir(istemci, "kooperatif@ornek.test", "demo-sifre-1").json()["rol"] == "kooperatif"


def test_kayit_denemesi_sinirli(istemci):
    """Sahte hesap yağmuru: aynı numarayla 15 dakikada en çok 5 kayıt denemesi; başka numara etkilenmez."""
    for _ in range(5):
        ciftci_kaydol(istemci, "0536 000 00 00", kvkk=False)                  # 422 de sayılır
    assert ciftci_kaydol(istemci, "0536 000 00 00").status_code == 429
    assert ciftci_kaydol(istemci, "0536 000 00 01").status_code == 201


def test_eski_kayitlar_silinir_en_sonuncusu_kalir(istemci):
    from sqlalchemy import text
    from app import db
    gir(istemci, "yonetici@firatech.local", "yonetici-sifre")
    assert istemci.post("/api/hesapla").status_code == 200           # 8 sera × 2 olay = 16 güncel kayıt
    with db.oturum() as s:
        s.execute(text("""INSERT INTO risk_kayitlari (sera_id, olay, en_yuksek_skor, seviye, esik_c, temsili_esik,
                dinamik_esik_var, model_var, veri_kaynagi, senaryo, pencereler, saatlik, hesaplama_zamani)
            SELECT sera_id, olay, en_yuksek_skor, seviye, esik_c, temsili_esik, dinamik_esik_var, model_var,
                   veri_kaynagi, senaryo, pencereler, saatlik, hesaplama_zamani - interval '20 days'
            FROM risk_kayitlari"""))
        s.execute(text("""INSERT INTO sensor_okumalari (sera_id, cihaz_id, zaman, ic_sicaklik_c, kaynak)
            SELECT id, 'eski', now() - interval '40 days', 10, 'cihaz' FROM seralar"""))
        once = s.execute(text("SELECT count(*) FROM risk_kayitlari")).scalar()
        # yalnızca 20 gün önceki kaydı olan (en sonuncusu eski olan) bir sera: o kayıt silinmemeli
        s.execute(text("DELETE FROM risk_kayitlari WHERE sera_id = 1 AND hesaplama_zamani > now() - interval '1 day'"))
    sonuc = db.eski_kayitlari_sil(14, 30)
    with db.oturum() as s:
        kalan = s.execute(text("SELECT count(*) FROM risk_kayitlari")).scalar()
        sera1 = s.execute(text("SELECT count(*) FROM risk_kayitlari WHERE sera_id = 1")).scalar()
        eski_okuma = s.execute(text("SELECT count(*) FROM sensor_okumalari WHERE cihaz_id = 'eski'")).scalar()
    assert sonuc["risk_kayitlari"] > 0 and kalan < once
    assert sera1 == 2                                  # don + sıcak: eski de olsa her olayın en son kaydı kalır
    assert eski_okuma == 0 and sonuc["sensor_okumalari"] == 8
    assert sonuc["risk_kayitlari"] == 14 and kalan == 16 + 2 - 2   # 7 seranın eski 14 kaydı gitti; sera 1'in eskileri kaldı
    f = {x["properties"]["id"]: x["properties"] for x in istemci.get("/api/risk-map").json()["features"]}
    assert f[1]["don"] is not None and f[1]["sicak"] is not None   # panel boş açılmaz


def test_bolge_disindaki_serada_sensor_uyarisi_dogru_yer_adi(istemci, monkeypatch):
    """Kayıttaki varsayılan ilçe "Kumluca"; Elazığ'daki serada sensör uyarısı "(Kumluca)" yazmamalı."""
    from app import bildirim, yer_adi
    giden = []
    monkeypatch.setattr(bildirim, "telegram_gonder", lambda chat, metin: giden.append(metin) or "gonderildi")
    monkeypatch.setattr(yer_adi, "bul", lambda enlem, boylam: "Elazığ")
    k = istemci.post("/api/register-farmer", headers=H, json={"ad": "Elif", "telegram_chat_id": "555", "seralar": [
        {"ad": "Uzak sera", "urun": "biber", "enlem": 38.67, "boylam": 39.22}]}).json()
    gir(istemci, "yonetici@firatech.local", "yonetici-sifre")
    assert istemci.post("/api/cihazlar", json={"cihaz_id": "elazig-1", "sera_id": k["sera_idleri"][0]}).status_code == 201
    r = istemci.post("/api/sensor/okuma", headers={"X-Cihaz-Anahtari": "cihaz-gizli"},
                     json={"cihaz_id": "elazig-1", "ic_sicaklik_c": -1.0})
    assert r.status_code == 201 and r.json()["uyarilar"]
    assert "Uzak sera (Elazığ) sensör uyarısı" in giden[-1] and "Kumluca" not in giden[-1]


def test_maket_cihazi_uctan_uca(istemci, monkeypatch):
    """Kartın yaptığı isteklerin aynısı: okuma gönder → komut al. Maket modunda ampul eşiğin altında yanar,
    ısınınca söner; bağlanan seranın simülasyon verisi silinir; maket okumaları kalibrasyonu bozmaz."""
    import time as _t
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import text
    from app import aksiyon, bildirim, db, sensor
    from app import main as ana
    monkeypatch.setenv("CIHAZ_API_ANAHTARI", "cihaz-gizli")
    monkeypatch.delenv("MAKET_ESIK_C", raising=False)
    monkeypatch.setitem(aksiyon.MAKET, "esik_c", None)
    ana.CIHAZ_DURUMLARI.clear()
    giden = []
    monkeypatch.setattr(bildirim, "telegram_gonder", lambda chat, metin: giden.append(metin) or "gonderildi")
    K = {"X-Cihaz-Anahtari": "cihaz-gizli"}
    oku = lambda c: istemci.post("/okumalar", headers=K, json={"cihaz_id": "sera-01", "ic_sicaklik_c": c,
                                                              "ic_nem_yuzde": 48, "isitici_acik": False})
    komut = lambda: istemci.get("/cihaz/durum", params={"cihaz_id": "sera-01"}, headers=K).json()
    # bağlanmadan önce: okuma kabul edilir ama kart "seraya bağla" uyarısını gösterebilsin
    r = oku(22.0)
    assert r.status_code == 200 and "bir seraya ba" in r.text
    # sera 1'de simülasyon cihazı ve okumaları varken gerçek cihaz bağlanır
    with db.oturum() as s:
        s.execute(text("INSERT INTO cihazlar (cihaz_id, sera_id, tur, olusturma) VALUES ('sim-1', 1, 'simulasyon', now())"))
        s.execute(text("""INSERT INTO sensor_okumalari (sera_id, cihaz_id, zaman, ic_sicaklik_c, dis_sicaklik_c, kaynak)
                          SELECT 1, 'sim-1', now() - (g || ' hours')::interval, 14, 10, 'simulasyon' FROM generate_series(1, 60) g"""))
    gir(istemci, "kooperatif@ornek.test", "demo-sifre-1")
    assert istemci.post("/api/cihazlar", json={"cihaz_id": "sera-01", "sera_id": 1}).status_code == 403   # yalnız yönetici
    gir(istemci, "yonetici@firatech.local", "yonetici-sifre")
    assert istemci.post("/api/cihazlar", json={"cihaz_id": "sera-01", "sera_id": 1}).status_code == 201
    with db.oturum() as s:
        assert s.execute(text("SELECT count(*) FROM sensor_okumalari WHERE kaynak = 'simulasyon' AND sera_id = 1")).scalar() == 0
        assert s.execute(text("SELECT count(*) FROM cihazlar WHERE sera_id = 1")).scalar() == 1
    c = istemci.get("/api/cihazlar").json()
    assert [(x["cihaz_id"], x["sera_id"], x["tur"]) for x in c] == [("sera-01", 1, "cihaz")]
    # gerçek kurallar: 22 °C'de ısıtıcı kapalı, uyarı yok
    assert oku(22.0).json()["kayit"]["uyarilar"] == []
    k = komut()
    assert k["isitici"] == "kapali" and k["maket_esik_c"] is None and abs(k["saat"] - _t.time()) < 5
    assert len(k["ekran"]) == 3 and all(len(x) <= 16 and x.isascii() for x in k["ekran"])
    # maket modu: eşik 24 °C → 22 °C'de ampul yanar, işaretli uyarı gider
    assert istemci.post("/mod", json={"maket": True, "maket_esik_c": 24}).json()["maket_esik_c"] == 24
    u = oku(22.0).json()["kayit"]["uyarilar"]
    assert [x["olay"] for x in u] == ["ic_don"] and "MAKET DEMOSU" in giden[-1]
    k = komut()
    assert k["isitici"] == "acik" and k["ekran"][2] == "MAKET ESIK 24C"
    oku(25.2)                                             # ampul ısıttı: eşik + 1 °C aşıldı
    assert komut()["isitici"] == "kapali"
    # anahtarsız kart reddedilir
    assert istemci.get("/cihaz/durum", params={"cihaz_id": "sera-01"}).status_code == 401
    # bağlantı kesikken biriktirilen eski okuma: kaydedilir, uyarı üretmez; gelecekteki zaman reddedilir
    eski = (datetime.now(timezone.utc) - timedelta(minutes=40)).strftime("%Y-%m-%dT%H:%M:%SZ")
    n = len(giden)
    r = istemci.post("/api/sensor/okuma", headers=K, json={"cihaz_id": "sera-01", "zaman": eski, "ic_sicaklik_c": 20.0})
    assert r.status_code == 201 and r.json()["uyarilar"] == [] and len(giden) == n
    ileri = (datetime.now(timezone.utc) + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert istemci.post("/api/sensor/okuma", headers=K, json={"cihaz_id": "sera-01", "zaman": ileri,
                                                              "ic_sicaklik_c": 20.0}).status_code == 422
    # maket okumaları kalibrasyona girmez (oda sıcaklığı − Kumluca dış havası gerçek bir sera farkı değil)
    with db.oturum() as s:
        s.execute(text("""INSERT INTO sensor_okumalari (sera_id, cihaz_id, zaman, ic_sicaklik_c, dis_sicaklik_c, isitici_acik, kaynak)
                          SELECT 1, 'sera-01', now() - (g || ' minutes')::interval, 22, 10, false, 'cihaz' FROM generate_series(1, 80) g"""))
        assert sensor.sera_kalibrasyonu(s, 1) is None
        monkeypatch.setitem(aksiyon.MAKET, "esik_c", None)
        assert sensor.sera_kalibrasyonu(s, 1)["ortalama"] > 10        # maket kapalıyken gerçek cihaz gibi öğrenilir
    # maket kapatılınca gerçek kurallara dönülür; cihaz ayrılabilir
    assert istemci.post("/mod", json={"maket": False}).json()["maket_esik_c"] is None
    oku(22.0)
    assert komut()["isitici"] == "kapali"
    assert istemci.delete("/api/cihazlar/sera-01").json() == {"silindi": True}
    assert istemci.get("/api/cihazlar").json() == []


def test_demo_senaryosu_yalniz_ornek_seralara(istemci, monkeypatch):
    """Demo senaryosu gerçek çiftçinin serasına sahte risk yazmamalı ve ona mesaj gitmemeli."""
    from app import bildirim
    giden = []
    monkeypatch.setattr(bildirim, "telegram_gonder", lambda c, m: giden.append((c, m)) or "gonderildi")
    r = istemci.post("/api/register-farmer", headers=H, json={"ad": "Gerçek", "telegram_chat_id": "700", "seralar": [
        {"ad": "Gerçek sera", "urun": "biber", "enlem": 36.36, "boylam": 30.28}]})
    gercek = r.json()["sera_idleri"][0]
    giden.clear()
    gir(istemci, "yonetici@firatech.local", "yonetici-sifre")
    ozet = istemci.post("/api/hesapla?senaryo=don").json()
    assert ozet["senaryo"] == "don"
    from sqlalchemy import select
    from app import db
    with db.oturum() as s:
        # örnek seralara senaryo kaydı yazılır, gerçek seraya hiç senaryo kaydı yazılmaz
        ornek = s.scalars(select(db.RiskKaydi).where(db.RiskKaydi.senaryo == "don")).all()
        assert ornek and all(r.sera_id != gercek for r in ornek)
        assert not s.scalars(select(db.RiskKaydi).where(db.RiskKaydi.sera_id == gercek, db.RiskKaydi.senaryo == "don")).all()
    assert all(c != "700" for c, _ in giden)                                          # gerçek çiftçiye demo mesajı yok



def test_demo_senaryosu_gercek_seralara_anahtarla(istemci, monkeypatch):
    """DEMO_GERCEK_SERALAR=1: sunumda ekibin gerçek seraya bağlı Telegram'ına DEMO mesajı gider."""
    from app import bildirim
    monkeypatch.setenv("DEMO_GERCEK_SERALAR", "1")
    giden = []
    monkeypatch.setattr(bildirim, "telegram_gonder", lambda c, m: giden.append((c, m)) or "gonderildi")
    r = istemci.post("/api/register-farmer", headers=H, json={"ad": "Ekip", "telegram_chat_id": "701", "seralar": [
        {"ad": "Ekip sera", "urun": "biber", "enlem": 36.36, "boylam": 30.28}]})
    sera = r.json()["sera_idleri"][0]
    giden.clear()
    gir(istemci, "yonetici@firatech.local", "yonetici-sifre")
    istemci.post("/api/hesapla?senaryo=don")
    from sqlalchemy import select
    from app import db
    with db.oturum() as s:
        assert s.scalars(select(db.RiskKaydi).where(db.RiskKaydi.sera_id == sera, db.RiskKaydi.senaryo == "don")).all()
    assert any(c == "701" for c, _ in giden)

def test_start_kod_tek_kullanimlik(istemci):
    k = istemci.post("/api/register-farmer", headers=H, json={"ad": "Veli", "seralar": [
        {"ad": "V1", "urun": "biber", "enlem": 36.35, "boylam": 30.29}]}).json()["kayit_kodu"]
    assert istemci.post("/api/telegram/bagla", headers=H, json={"kayit_kodu": k, "chat_id": "aaa"}).status_code == 200
    assert istemci.post("/api/telegram/bagla", headers=H, json={"kayit_kodu": k, "chat_id": "aaa"}).status_code == 200   # aynı sohbet: olur
    r = istemci.post("/api/telegram/bagla", headers=H, json={"kayit_kodu": k, "chat_id": "kotu"})
    assert r.status_code == 409                                                       # kodu çalan başka sohbet: ret
    # ikinci çiftçi, aynı sohbete bağlanamaz
    k2 = istemci.post("/api/register-farmer", headers=H, json={"ad": "Ece", "seralar": [
        {"ad": "E1", "urun": "biber", "enlem": 36.35, "boylam": 30.29}]}).json()["kayit_kodu"]
    assert istemci.post("/api/telegram/bagla", headers=H, json={"kayit_kodu": k2, "chat_id": "aaa"}).status_code == 409


def test_hesabim_telegram_ayir_yeni_kod(istemci):
    ciftci_kaydol(istemci, "0540 000 00 00")
    cid = istemci.get("/api/ben").json()["ciftci_id"]
    istemci.post("/api/telegram/bagla", headers=H, json={"kayit_kodu":
        istemci.post("/api/telegram/web-kodu", headers=H, json={"chat_id": "zzz"}).status_code and _kayit_kodu(istemci, cid), "chat_id": "zzz"})
    gir(istemci, "0540 000 00 00", "ali-sifre-1")
    assert istemci.get("/api/hesap").json()["ciftci"]["telegram_bagli"] is True
    eski = istemci.get("/api/hesap").json()["ciftci"]["kayit_kodu"]
    assert istemci.patch("/api/hesap", json={"telegram_ayir": True}).status_code == 200
    h = istemci.get("/api/hesap").json()["ciftci"]
    assert h["telegram_bagli"] is False and h["kayit_kodu"] != eski
    assert istemci.post("/api/telegram/bagla", headers=H, json={"kayit_kodu": eski, "chat_id": "zzz"}).status_code == 404


def test_sera_siniri(istemci, monkeypatch):
    from app import api
    monkeypatch.setattr(api, "SERA_SINIRI", 2)
    ciftci_kaydol(istemci, "0541 000 00 00")
    cid = istemci.get("/api/ben").json()["ciftci_id"]
    sera = lambda n: istemci.post(f"/api/ciftciler/{cid}/seralar", json={"ad": n, "urun": "biber", "enlem": 36.36, "boylam": 30.28})
    assert sera("a").status_code == 201 and sera("b").status_code == 201
    assert sera("c").status_code == 409


def _kayit_kodu(istemci, ciftci_id):
    from app import db
    with db.oturum() as s:
        return s.get(db.Ciftci, ciftci_id).kayit_kodu


def test_cihaz_durumu_yerel_termostat_esikleri_gonderir(istemci, monkeypatch):
    """Kart bağlantı koparsa kullanmak üzere açılış/kapanış eşiklerini alır; elle kapatmada null gelir."""
    from app import aksiyon
    from app import main as ana
    monkeypatch.setenv("CIHAZ_API_ANAHTARI", "cihaz-gizli")
    monkeypatch.delenv("MAKET_ESIK_C", raising=False)
    monkeypatch.setitem(aksiyon.MAKET, "esik_c", None)
    ana.CIHAZ_DURUMLARI.clear()
    monkeypatch.setattr(ana, "DURUM", aksiyon.Durum())
    K = {"X-Cihaz-Anahtari": "cihaz-gizli"}
    gir(istemci, "yonetici@firatech.local", "yonetici-sifre")
    # domatesli bir örnek serayı bul ve cihazı bağla
    f = [x["properties"] for x in istemci.get("/api/risk-map").json()["features"] if x["properties"]["urun"] == "domates"][0]
    assert istemci.post("/api/cihazlar", json={"cihaz_id": "sera-y", "sera_id": f["id"]}).status_code == 201
    istemci.post("/okumalar", headers=K, json={"cihaz_id": "sera-y", "ic_sicaklik_c": 10.0})
    d = istemci.get("/cihaz/durum", params={"cihaz_id": "sera-y"}, headers=K).json()
    # domates eşiği −2, açılış payı 3 → açılış +1, kapanış +3
    assert d["isitici_ac_c"] == 1.0 and d["isitici_kapat_c"] == 3.0
    # elle kapatma: eşikler null (kart bağlantı koparsa da açmaz)
    istemci.post("/mod", json={"elle_kapatma": True})
    d = istemci.get("/cihaz/durum", params={"cihaz_id": "sera-y"}, headers=K).json()
    assert d["isitici_ac_c"] is None and d["isitici_kapat_c"] is None and d["isitici"] == "kapali"


def test_otomatik_isiticili_serada_ilk_uyari_otomatik_der(istemci, monkeypatch):
    """Reviewer bulgusu: kart önce okumayı (ısıtıcı kapalı) gönderir, açma kararı sonraki adımda verilir, uyarı
    6 saat yinelenmez. Uyarı anlık duruma değil seranın otomatik moduna bağlı olmalı: ilk uyarı 'otomatik açılıyor'."""
    from app import bildirim
    from app import main as ana
    monkeypatch.setenv("CIHAZ_API_ANAHTARI", "cihaz-gizli")
    ana.CIHAZ_DURUMLARI.clear()
    monkeypatch.setattr(ana, "DURUM", __import__("app.aksiyon", fromlist=["Durum"]).Durum())
    giden = []
    monkeypatch.setattr(bildirim, "telegram_gonder", lambda c, m: giden.append(m) or "gonderildi")
    K = {"X-Cihaz-Anahtari": "cihaz-gizli"}
    r = istemci.post("/api/register-farmer", headers=H, json={"ad": "Oto", "telegram_chat_id": "811", "seralar": [
        {"ad": "Oto sera", "urun": "domates", "enlem": 36.36, "boylam": 30.28}]})
    sid = r.json()["sera_idleri"][0]
    gir(istemci, "yonetici@firatech.local", "yonetici-sifre")
    istemci.post("/api/cihazlar", json={"cihaz_id": "oto-1", "sera_id": sid})
    giden.clear()
    # kartın gönderdiği ilk okuma: ısıtıcı HENÜZ KAPALI, ama sıcaklık açılış sıcaklığının (−2+3=+1) altında
    r = istemci.post("/okumalar", headers=K, json={"cihaz_id": "oto-1", "ic_sicaklik_c": 0.5, "isitici_acik": False})
    assert [u["olay"] for u in r.json()["kayit"]["uyarilar"]] == ["ic_don"]
    assert "otomatik açılıyor" in giden[-1] and "başlatın" not in giden[-1]


def test_hesaplar_telegram_ciftcileri(istemci):
    """Bottan kaydolup web hesabı açmamış çiftçi, yöneticinin Hesaplar tablosunda ayrı listede görünür."""
    r = istemci.post("/api/register-farmer", headers=H, json={"ad": "Bot Çiftçisi", "telegram_chat_id": "905",
                                                               "seralar": [{"ad": "B1", "urun": "biber", "enlem": 36.35, "boylam": 30.29}]})
    cid = r.json()["ciftci_id"]
    gir(istemci, "yonetici@firatech.local", "yonetici-sifre")
    tg = istemci.get("/api/hesaplar/telegram").json()
    satir = next(x for x in tg if x["ciftci_id"] == cid)
    assert satir["telegram_bagli"] and satir["sera_sayisi"] == 1
    # web hesabı olan örnek çiftçi (A) bu listede yok; hesabı olmayan B ve C var
    adlar = {x["ad"] for x in tg}
    assert "Örnek Çiftçi A" not in adlar and {"Örnek Çiftçi B", "Örnek Çiftçi C"} <= adlar


def test_env_tanimli_coklu_yonetici(istemci, monkeypatch):
    """YONETICILER tanımlıysa ekipteki her yönetici ayrı hesapla kurulur; listede olmayan yöneticiler
    (eski genel hesap ve elle eklenenler) açılışta silinir; .env şifreli oldukları için sitede değişmez."""
    from app import db, hesap
    from sqlalchemy import select
    with db.oturum() as s:    # önceki sürümden kalmış gibi fazladan bir yönetici
        s.add(db.Kullanici(ad="Eski Mehmet", eposta="mehmet@eski.local", rol="yonetici", sifre_ozet="pbkdf2!1!a!b"))
    monkeypatch.setenv("YONETICILER", "alieren@firatech.local|Alieren KAYA|Pass-Ali-1,"
                                      "abdullah@firatech.local|Muhammed Abdullah DEMİR|Pass-Abd-2")
    hesap.ilk_kurulum()
    with db.oturum() as s:
        epostalar = sorted(k.eposta for k in s.scalars(select(db.Kullanici).where(db.Kullanici.rol == "yonetici")))
        adlar = {k.eposta: k.ad for k in s.scalars(select(db.Kullanici).where(db.Kullanici.rol == "yonetici"))}
    assert epostalar == ["abdullah@firatech.local", "alieren@firatech.local"]   # iki yeni; eski ikisi silindi
    assert adlar["abdullah@firatech.local"] == "Muhammed Abdullah DEMİR"        # ad .env'den
    assert gir(istemci, "alieren@firatech.local", "Pass-Ali-1").json()["rol"] == "yonetici"
    assert istemci.get("/api/hesap").json()["sunucu_sifreli"] is True
    assert gir(istemci, "abdullah@firatech.local", "Pass-Abd-2").status_code == 200
    assert gir(istemci, "yonetici@firatech.local", "yonetici-sifre").status_code == 401   # eski genel yönetici gitti
    assert gir(istemci, "mehmet@eski.local", "x").status_code == 401
    with db.oturum() as s:    # örnek kooperatif ve çiftçi dokunulmadan kaldı
        assert s.scalars(select(db.Kullanici).where(db.Kullanici.eposta == "kooperatif@ornek.test")).first()
        assert s.scalars(select(db.Kullanici).where(db.Kullanici.telefon == "5000000001")).first()


def test_yoneticiler_sifre_yoksa_ortak_sifreyi_kullanir(monkeypatch):
    """Girdide şifre yoksa YONETICI_SIFRESI; o da yoksa rastgele (env_yonetimli False → sitede değişebilir)."""
    from app import hesap
    monkeypatch.setenv("YONETICI_SIFRESI", "Ortak-9")
    monkeypatch.setenv("YONETICILER", "a@x.local|A,b@x.local|B|Kendi-Sifresi-2,c@x.local")
    t = {y["eposta"]: y for y in hesap.yoneticiler_tanimli()}
    assert t["a@x.local"]["sifre"] == "Ortak-9" and t["b@x.local"]["sifre"] == "Kendi-Sifresi-2"
    assert t["c@x.local"]["ad"] == "c@x.local"          # ad verilmezse e-posta
    monkeypatch.delenv("YONETICI_SIFRESI", raising=False)
    assert hesap.yoneticiler_tanimli()[0]["sifre"] is None   # şifre yok → rastgele (kurulumda üretilir)
