"""PR #1 incelemesi: bildirim tekrar kuralı, güven güncellemesi, elle kapatma ve şema geçişi (PostGIS)."""
from datetime import timedelta

import pytest

from tests.test_api_postgis import ADRES, istemci  # noqa: F401  (fixture)

pytestmark = pytest.mark.skipif(not ADRES, reason="TEST_DATABASE_URL tanımlı değil")


def _tahmin(simdi, kayma_saat=0, soguyan=("ecmwf", "gfs", "icon")):
    """Yarın gece 02:00 (+kayma) başlayan 4 saatlik don; yalnızca `soguyan` modeller don gösterir."""
    bas = simdi.replace(hour=0, minute=0, second=0, microsecond=0)
    saatler = [bas + timedelta(hours=i) for i in range(72)]
    don = bas + timedelta(days=1, hours=2 + kayma_saat)

    def t(s, model):
        if model in soguyan and don <= s < don + timedelta(hours=4):
            return -4.0
        return 15.0

    return {"saatler": saatler, "modeller": {m: [t(s, m) for s in saatler] for m in ("ecmwf", "gfs", "icon")},
            "uyarilar": [], "kaynak": "canli"}


def _don_bildirimleri(o):
    return [b for b in o["bildirimler"] if b["olay"] == "don"]


def test_pencere_kaysa_da_ayni_gece_icin_ikinci_mesaj_gitmez(istemci, monkeypatch):
    from app import hesaplama, veri
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: _tahmin(hesaplama.simdi_yerel()))
    ilk = _don_bildirimleri(istemci.post("/api/hesapla").json())
    assert len(ilk) == 8                                       # 8 örnek seranın hepsi
    for kayma in (1, 2, -1):                                   # tahmin güncellendi, pencere kaydı
        monkeypatch.setattr(veri, "tahmin_cek", lambda *a, k_=kayma, **k: _tahmin(hesaplama.simdi_yerel(), k_))
        assert _don_bildirimleri(istemci.post("/api/hesapla").json()) == []


def test_tek_modelin_gordugu_don_mesaj_olmaz_iki_model_olunca_gider(istemci, monkeypatch):
    """#4: bildirim.en_az_model = 2. Tek modelin sinyali mesaj olmaz (risk kaydı yine yazılır)."""
    from app import hesaplama, veri
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: _tahmin(hesaplama.simdi_yerel(), soguyan=("icon",)))
    o = istemci.post("/api/hesapla").json()
    assert _don_bildirimleri(o) == [] and o["kayit_sayisi"] > 0
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: _tahmin(hesaplama.simdi_yerel(), soguyan=("gfs", "icon")))
    o = _don_bildirimleri(istemci.post("/api/hesapla").json())
    assert len(o) == 8 and all("2 hava modeli" in b["mesaj"] for b in o)


def test_guven_artinca_bir_kez_guncelleme_gider(istemci, monkeypatch):
    from app import hesaplama, veri
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: _tahmin(hesaplama.simdi_yerel(), soguyan=("gfs", "icon")))
    ilk = _don_bildirimleri(istemci.post("/api/hesapla").json())
    assert len(ilk) == 8
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: _tahmin(hesaplama.simdi_yerel()))
    g = _don_bildirimleri(istemci.post("/api/hesapla").json())
    assert len(g) == 8 and all(b["guncelleme"] and b["guven"] == "yüksek" for b in g)
    assert all(b["mesaj"].startswith("🔁 Güncelleme") for b in g)
    assert _don_bildirimleri(istemci.post("/api/hesapla").json()) == []
    # güven yeniden düşerse yeni mesaj gitmez
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: _tahmin(hesaplama.simdi_yerel(), soguyan=("gfs", "icon")))
    assert _don_bildirimleri(istemci.post("/api/hesapla").json()) == []


def test_demo_senaryosu_gercek_uyariyi_engellemez(istemci, monkeypatch):
    from app import hesaplama, veri
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: _tahmin(hesaplama.simdi_yerel()))
    demo = _don_bildirimleri(istemci.post("/api/hesapla?senaryo=don").json())
    assert demo and all(b["mesaj"].startswith("🧪 DEMO") for b in demo)
    gercek = _don_bildirimleri(istemci.post("/api/hesapla").json())
    assert len(gercek) == 8 and not any(b["mesaj"].startswith("🧪") for b in gercek)


def test_demo_senaryosu_her_calistirmada_yeniden_gonderilir(istemci, monkeypatch):
    """Sunumda prova + canlı gösterim: senaryo ikinci kez çalışınca da mesaj gitmeli."""
    from app import hesaplama, veri
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: _tahmin(hesaplama.simdi_yerel(), soguyan=()))
    ilk = _don_bildirimleri(istemci.post("/api/hesapla?senaryo=don").json())
    ikinci = _don_bildirimleri(istemci.post("/api/hesapla?senaryo=don").json())
    assert ilk and len(ikinci) == len(ilk) and not any(b["guncelleme"] for b in ikinci)
    assert _don_bildirimleri(istemci.post("/api/hesapla").json()) == []      # gerçek tahminde don yok


def test_don_senaryosu_domates_serasinda_uyari_uretir(istemci, monkeypatch):
    from app import hesaplama, veri
    duz = lambda *a, **k: _tahmin(hesaplama.simdi_yerel(), soguyan=())        # gerçek tahminde don yok
    monkeypatch.setattr(veri, "tahmin_cek", duz)
    o = istemci.post("/api/hesapla?senaryo=don").json()
    sera_urun = {f["properties"]["id"]: f["properties"]["urun"] for f in istemci.get("/api/risk-map").json()["features"]}
    domates = {b["sera_id"] for b in _don_bildirimleri(o) if sera_urun[b["sera_id"]] == "domates"}
    assert domates == {i for i, u in sera_urun.items() if u == "domates"}


def test_elle_kapatma_cihaz_idli_firmware_icin_de_gecerli(istemci, monkeypatch):
    from app import aksiyon, hesaplama, main, veri
    monkeypatch.setattr(main, "CIHAZ_DURUMLARI", {})          # önceki testlerin cihaz durumları taşınmasın
    monkeypatch.setattr(main, "DURUM", aksiyon.Durum())
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: _tahmin(hesaplama.simdi_yerel()))
    assert istemci.post("/api/cihazlar", json={"cihaz_id": "sera-01", "sera_id": 1}).status_code == 201
    istemci.post("/okumalar", json={"cihaz_id": "sera-01", "ic_sicaklik_c": -5.0, "toprak_nemi_yuzde": -1})
    assert istemci.get("/cihaz/durum?cihaz_id=sera-01").json()["isitici"] == "acik"   # iç sıcaklık eşiğin altında
    r = istemci.post("/mod", json={"elle_kapatma": True}).json()
    assert r["elle_kapatma"] is True and r["cihaz_sayisi"] == 1
    d = istemci.get("/cihaz/durum?cihaz_id=sera-01").json()
    assert d["isitici"] == "kapali" and "elle kapatma açık" in d["gerekceler"] and d["pompa_sn"] == 0
    m = istemci.get("/mod").json()
    assert m["elle_kapatma"] is True and m["cihazlar"]["sera-01"]["elle_kapatma"] is True
    # sonradan bağlanan cihaz da elle kapatmayı devralır
    istemci.post("/okumalar", json={"cihaz_id": "sera-02", "ic_sicaklik_c": -5.0})
    assert istemci.get("/cihaz/durum?cihaz_id=sera-02").json()["isitici"] == "kapali"


def test_cihaz_anahtari_durum_ucunda_da_istenir(istemci, monkeypatch):
    monkeypatch.setenv("CIHAZ_API_ANAHTARI", "k1")
    assert istemci.get("/cihaz/durum?cihaz_id=x").status_code == 401
    assert istemci.get("/cihaz/durum?cihaz_id=x", headers={"X-Cihaz-Anahtari": "k1"}).status_code == 200


def test_eski_bildirim_tablosu_gocu(istemci):
    """Eski sürümün tablosu (tek_bildirim kısıtı, yeni sütunlar yok) kur() ile yeni şemaya geçer."""
    from sqlalchemy import text

    from app import db
    with db.motor().begin() as b:
        b.execute(text("ALTER TABLE bildirimler DROP CONSTRAINT IF EXISTS tek_bildirim_v2"))
        b.execute(text("ALTER TABLE bildirimler DROP COLUMN pencere_bitis, DROP COLUMN guven, DROP COLUMN senaryo"))
        b.execute(text("ALTER TABLE bildirimler ADD CONSTRAINT tek_bildirim UNIQUE (sera_id, olay, pencere_baslangic)"))
    db.kur()
    db.kur()   # iki kez çalışması sorun çıkarmaz
    with db.motor().begin() as b:
        kisitlar = {r[0] for r in b.execute(text(
            "SELECT conname FROM pg_constraint WHERE conrelid = 'bildirimler'::regclass AND contype = 'u'"))}
        sutunlar = {r[0] for r in b.execute(text(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'bildirimler'"))}
    assert kisitlar == {"tek_bildirim_v2"} and {"pencere_bitis", "guven", "senaryo"} <= sutunlar


def test_panel_girisi_acikken_bot_kayit_yapabilir(istemci, monkeypatch):
    monkeypatch.setenv("PANEL_KULLANICILAR", "yon:s:yonetici")
    govde = {"ad": "A", "telegram_chat_id": "5", "seralar": [{"ad": "S", "urun": "domates", "enlem": 36.36, "boylam": 30.29}]}
    assert istemci.post("/api/register-farmer", json=govde).status_code == 401                 # anahtarsız: giriş gerekli
    assert istemci.post("/api/register-farmer", json=govde, headers={"X-Bot-Anahtari": "yanlis"}).status_code == 401
    r = istemci.post("/api/register-farmer", json=govde, headers={"X-Bot-Anahtari": "gizli"})
    assert r.status_code == 201
    cid = r.json()["ciftci_id"]
    sera = {"ad": "S2", "urun": "biber", "enlem": 36.36, "boylam": 30.29}
    assert istemci.post(f"/api/ciftciler/{cid}/seralar", json=sera, headers={"X-Bot-Anahtari": "gizli"}).status_code == 201
    assert istemci.post("/api/hesapla", headers={"X-Bot-Anahtari": "gizli"}).status_code == 401     # yalnız kayıt uçları


def test_eski_surumun_guvensiz_kaydi_gereksiz_guncelleme_uretmez(istemci, monkeypatch):
    """Önceki sürümden kalan (guven/bitiş boş) bildirim kaydı varken aynı gece için mesaj gitmez."""
    from sqlalchemy import update

    from app import db, hesaplama, veri
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: _tahmin(hesaplama.simdi_yerel()))
    assert len(_don_bildirimleri(istemci.post("/api/hesapla").json())) == 8
    with db.oturum() as s:
        s.execute(update(db.Bildirim).values(guven=None, pencere_bitis=None))
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: _tahmin(hesaplama.simdi_yerel(), 1))
    assert _don_bildirimleri(istemci.post("/api/hesapla").json()) == []
