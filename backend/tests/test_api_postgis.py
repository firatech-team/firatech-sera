"""PostGIS ile uçtan uca API testleri. TEST_DATABASE_URL yoksa atlanır (CI'da postgis servisiyle çalışır).

    TEST_DATABASE_URL=postgresql+psycopg://firatech:firatech@localhost:5432/firatech_test pytest
Ağ kullanılmaz: tahmin ve dinamik eşik sahte fonksiyonlarla verilir.
"""
import os
from datetime import timedelta

import pytest

ADRES = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not ADRES, reason="TEST_DATABASE_URL tanımlı değil")


def sahte_tahmin(simdi):
    """Yarın gece 02:00–06:00 arası don, sonraki gün 14:00 civarı aşırı sıcak."""
    bas = simdi.replace(hour=0, minute=0, second=0, microsecond=0)
    saatler = [bas + timedelta(hours=i) for i in range(72)]
    don_gecesi = bas + timedelta(days=1)

    def t(s, kayma):
        if don_gecesi + timedelta(hours=2) <= s < don_gecesi + timedelta(hours=6):
            return -0.5 + kayma
        if s.date() == (bas + timedelta(days=2)).date() and 12 <= s.hour <= 15:
            return 38.0 + kayma
        return 15.0 + kayma

    return {"saatler": saatler, "modeller": {m: [t(s, k) for s in saatler] for m, k in
                                             (("ecmwf", 0.2), ("gfs", -0.2), ("icon", 0.0))},
            "uyarilar": [], "kaynak": "canli"}


@pytest.fixture()
def istemci(monkeypatch, tmp_path):
    from sqlalchemy import create_engine, text
    with create_engine(ADRES).begin() as b:
        b.execute(text("DROP TABLE IF EXISTS bildirimler, risk_kayitlari, seralar, ciftciler, kurumlar CASCADE"))
    monkeypatch.setenv("DATABASE_URL", ADRES)
    monkeypatch.setenv("ZAMANLAYICI_AKTIF", "0")
    monkeypatch.setenv("ORNEK_VERI", "1")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "DUMMY")
    monkeypatch.setenv("BOT_API_ANAHTARI", "gizli")
    from app import db, hesaplama, iklim, veri
    from app.model import cikarim
    db.motor.cache_clear()
    db._oturum_fabrikasi.cache_clear()
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: sahte_tahmin(hesaplama.simdi_yerel()))
    monkeypatch.setattr(iklim, "dinamik_esikler", lambda *a, **k: None)
    monkeypatch.setattr(cikarim, "MODEL_DIZINI", tmp_path)
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        yield c
    db.motor.cache_clear()
    db._oturum_fabrikasi.cache_clear()


def test_ornek_veri_ve_saglik(istemci):
    assert istemci.get("/api/saglik").json()["veritabani"] == "bagli"
    harita = istemci.get("/api/risk-map").json()
    assert len(harita["features"]) == 8
    assert all(f["geometry"]["type"] == "Polygon" for f in harita["features"])
    assert all(f["properties"]["seviye"] == "veri_yok" for f in harita["features"])


def test_hat_risk_yazar_ve_bildirim_bir_kez_gider(istemci):
    k = istemci.post("/api/register-farmer", json={
        "ad": "Test", "telegram_chat_id": "42",
        "seralar": [{"ad": "T1", "urun": "domates", "enlem": 36.355, "boylam": 30.281}]}).json()
    # kayıt anında arka planda ilk hesap yapıldı ve yeni seraya uyarı gitti
    ilk = [b for b in istemci.get("/api/ozet").json()["son_bildirimler"] if b["sera"] == "T1"]
    assert {b["olay"] for b in ilk} == {"don", "sicak"}
    assert all(b["durum"] == "kuru_calisma" for b in ilk)
    assert "02:00–06:00" in next(b["mesaj"] for b in ilk if b["olay"] == "don")

    o1 = istemci.post("/api/hesapla").json()
    assert o1["kayit_sayisi"] == 9 * 2 and o1["yuksek"] >= 9
    assert {b["sera_id"] for b in o1["bildirimler"]} == set(range(1, 9))   # T1'e ikinci kez gitmez
    o2 = istemci.post("/api/hesapla").json()
    assert o2["bildirimler"] == []                       # aynı pencere için ikinci mesaj yok

    harita = istemci.get("/api/risk-map?olay=don").json()
    assert all(f["properties"]["riskli"] for f in harita["features"])
    detay = istemci.get(f"/api/seralar/{k['sera_idleri'][0]}/risk").json()
    assert detay["olaylar"]["don"]["pencereler"][0]["uc_deger_c"] == -0.5
    assert len(detay["olaylar"]["don"]["saatlik"]) == 72
    cizelge = istemci.get("/api/zaman-cizelgesi").json()
    assert max(h["don"] for h in cizelge) == 9 and max(h["sicak"] for h in cizelge) == 9
    ozet = istemci.get("/api/ozet").json()
    assert ozet["seviyeler"]["don"]["yüksek"] == 9 and ozet["bildirim_modu"] == "kuru_calisma"


def test_poligonla_kayit_ve_mekansal_sorgu(istemci):
    poligon = {"type": "Polygon", "coordinates": [[[30.30, 36.35], [30.3007, 36.35], [30.3007, 36.3502],
                                                    [30.30, 36.3502], [30.30, 36.35]]]}
    r = istemci.post("/api/register-farmer", json={"ad": "P", "seralar": [{"ad": "P1", "urun": "Salatalık", "poligon": poligon}]})
    assert r.status_code == 201
    yakin = istemci.get("/api/seralar/yakin", params={"enlem": 36.3501, "boylam": 30.30035, "km": 0.1}).json()
    assert [s["ad"] for s in yakin] == ["P1"] and yakin[0]["mesafe_m"] < 5


def test_gecersiz_kayitlar(istemci):
    assert istemci.post("/api/register-farmer", json={"ad": "X", "seralar": [
        {"ad": "a", "urun": "muz", "enlem": 36.3, "boylam": 30.3}]}).status_code == 422
    assert istemci.post("/api/register-farmer", json={"ad": "X", "seralar": [
        {"ad": "a", "urun": "biber", "enlem": 51.5, "boylam": 0.1}]}).status_code == 422
    assert istemci.post("/api/register-farmer", json={"ad": "X", "seralar": [
        {"ad": "a", "urun": "biber"}]}).status_code == 422


def test_bot_ucları_anahtar_ister_ve_baglar(istemci):
    k = istemci.post("/api/register-farmer", json={"ad": "Bot", "seralar": []}).json()
    govde = {"kayit_kodu": k["kayit_kodu"].lower(), "chat_id": "77"}
    assert istemci.post("/api/telegram/bagla", json=govde).status_code == 401
    r = istemci.post("/api/telegram/bagla", json=govde, headers={"X-Bot-Anahtari": "gizli"})
    assert r.status_code == 200 and r.json()["ciftci_id"] == k["ciftci_id"]
    d = istemci.get("/api/telegram/durum", params={"chat_id": "77"}, headers={"X-Bot-Anahtari": "gizli"}).json()
    assert d["ciftci_id"] == k["ciftci_id"]


def test_demo_senaryosu_isaretlenir(istemci):
    o = istemci.post("/api/hesapla?senaryo=don&bildir=false").json()
    assert o["senaryo"] == "don" and o["bildirimler"] == []
    assert istemci.get("/api/ozet").json()["senaryo"] == "don"
