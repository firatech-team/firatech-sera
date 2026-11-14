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


def test_tek_modelin_gordugu_don_takip_notu_iki_model_olunca_onlem(istemci, monkeypatch):
    """#3/#4: uyarı silinmez. Tek modelin sinyali "takip edin" notu (güven düşük) olarak gider; ikinci model de
    gösterince aynı gece için bir kez "önlem alın" güncellemesi gider."""
    from app import hesaplama, veri
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: _tahmin(hesaplama.simdi_yerel(), soguyan=("icon",)))
    o = _don_bildirimleri(istemci.post("/api/hesapla").json())
    assert len(o) == 8 and {b["guven"] for b in o} == {"düşük"} and {b["kademe"] for b in o} == {"takip"}
    assert all(b["mesaj"].startswith("👀 Takip edin") and "güven düşük" in b["mesaj"] for b in o)
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: _tahmin(hesaplama.simdi_yerel(), soguyan=("gfs", "icon")))
    g = _don_bildirimleri(istemci.post("/api/hesapla").json())
    assert len(g) == 8 and all(b["kademe"] == "onlem" and "2 hava modeli" in b["mesaj"] for b in g)
    assert all(b["mesaj"].startswith("🔁 Güncelleme: tahminler netleşti, artık önlem alın.") for b in g)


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


def _kisitlar_sutunlar():
    from sqlalchemy import text

    from app import db
    with db.motor().begin() as b:
        kisitlar = {r[0] for r in b.execute(text(
            "SELECT conname FROM pg_constraint WHERE conrelid = 'bildirimler'::regclass AND contype = 'u'"))}
        sutunlar = {r[0] for r in b.execute(text(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'bildirimler'"))}
    return kisitlar, sutunlar


def test_eski_bildirim_tablosu_gocu(istemci):
    """En eski sürümün tablosu (tek_bildirim kısıtı, yeni sütunlar yok) kur() ile yeni şemaya geçer."""
    from sqlalchemy import text

    from app import db
    with db.motor().begin() as b:
        b.execute(text("ALTER TABLE bildirimler DROP CONSTRAINT IF EXISTS tek_bildirim_v3"))
        b.execute(text("ALTER TABLE bildirimler DROP COLUMN pencere_bitis, DROP COLUMN guven, DROP COLUMN senaryo, "
                       "DROP COLUMN kademe"))
        b.execute(text("ALTER TABLE bildirimler ADD CONSTRAINT tek_bildirim UNIQUE (sera_id, olay, pencere_baslangic)"))
    db.kur()
    db.kur()   # iki kez çalışması sorun çıkarmaz
    kisitlar, sutunlar = _kisitlar_sutunlar()
    assert kisitlar == {"tek_bildirim_v3"} and {"pencere_bitis", "guven", "senaryo", "kademe"} <= sutunlar


def test_kademesiz_v2_tablosu_gocu(istemci):
    """Kademe sütunu öncesi (v2 kısıtı) tablo v3'e geçer; aynı pencere ve güvenle takip ve önlem kaydı birlikte durabilir."""
    from datetime import datetime, timezone

    from sqlalchemy import text

    from app import db
    with db.motor().begin() as b:
        b.execute(text("ALTER TABLE bildirimler DROP CONSTRAINT IF EXISTS tek_bildirim_v3"))
        b.execute(text("ALTER TABLE bildirimler DROP COLUMN kademe"))
        b.execute(text("ALTER TABLE bildirimler ADD CONSTRAINT tek_bildirim_v2 "
                       "UNIQUE NULLS NOT DISTINCT (sera_id, olay, pencere_baslangic, guven, senaryo)"))
    db.kur()
    kisitlar, sutunlar = _kisitlar_sutunlar()
    assert kisitlar == {"tek_bildirim_v3"} and "kademe" in sutunlar
    bas = datetime(2026, 1, 15, 2, tzinfo=timezone.utc)
    with db.oturum() as s:
        for kademe in ("takip", "onlem"):
            s.add(db.Bildirim(sera_id=1, olay="don", pencere_baslangic=bas, guven="orta", kademe=kademe,
                              durum="kuru_calisma", mesaj=kademe))


def test_panel_girisi_acikken_bot_kayit_yapabilir(istemci, monkeypatch):
    monkeypatch.setenv("GIRIS_ZORUNLU", "1")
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


def _iki_model(simdi, sicaklik, soguyan=("ecmwf", "gfs")):
    """Yarın gece 02:00–06:00 `soguyan` modeller `sicaklik`ta, diğerleri ılık (varsayılan iki model: güven orta)."""
    t = _tahmin(simdi, soguyan=soguyan)
    t["modeller"] = {m: [sicaklik if v == -4.0 else v for v in d] for m, d in t["modeller"].items()}
    return t


def _domates_seralari():
    from sqlalchemy import select

    from app import db
    with db.oturum() as s:
        return {i for i, in s.execute(select(db.Sera.id).where(db.Sera.urun == "domates"))}


def test_takipten_onleme_gecince_bir_kez_guncelleme_gider(istemci, monkeypatch):
    """Domates eşiği −2 °C: −1,2 °C temkin 1 °C ile riskli (takip), 0,5 °C ile değil; −1,8 °C iki modelde → önlem.
    Güven iki adımda da 'orta'; yalnızca kademe yükselir. Eşiği 0 °C olan biber/hıyar iki adımda da önlemdedir."""
    from app import hesaplama, veri
    domates = _domates_seralari()
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: _iki_model(hesaplama.simdi_yerel(), -1.2))
    ilk = _don_bildirimleri(istemci.post("/api/hesapla").json())
    assert len(ilk) == 8 and {b["guven"] for b in ilk} == {"orta"}
    assert {b["sera_id"] for b in ilk if b["kademe"] == "takip"} == domates
    assert all(b["mesaj"].startswith("👀 Takip edin") for b in ilk if b["kademe"] == "takip")
    assert all("Önlem alın" in b["mesaj"] for b in ilk if b["kademe"] == "onlem")
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: _iki_model(hesaplama.simdi_yerel(), -1.8))
    g = _don_bildirimleri(istemci.post("/api/hesapla").json())
    assert {b["sera_id"] for b in g} == domates
    assert all(b["guncelleme"] and b["kademe"] == "onlem" and b["guven"] == "orta" for b in g)
    assert all(b["mesaj"].startswith("🔁 Güncelleme: tahminler netleşti, artık önlem alın.") for b in g)
    assert _don_bildirimleri(istemci.post("/api/hesapla").json()) == []


def test_onlemden_takibe_inince_ve_eski_kayitta_mesaj_gitmez(istemci, monkeypatch):
    from sqlalchemy import update

    from app import db, hesaplama, veri
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: _tahmin(hesaplama.simdi_yerel()))
    ilk = _don_bildirimleri(istemci.post("/api/hesapla").json())
    assert len(ilk) == 8 and {b["kademe"] for b in ilk} == {"onlem"}
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: _tahmin(hesaplama.simdi_yerel(), soguyan=("icon",)))
    assert _don_bildirimleri(istemci.post("/api/hesapla").json()) == []        # önlem → takip: mesaj yok
    with db.oturum() as s:                                                    # önceki sürümün kaydı: kademe boş
        s.execute(update(db.Bildirim).values(kademe=None))
    assert _don_bildirimleri(istemci.post("/api/hesapla").json()) == []        # boş kademe önlem sayılır


def test_takipte_kalinirken_guven_artarsa_ikinci_not_gitmez(istemci, monkeypatch):
    """Domates seraları: önce tek model −1,2 °C (takip, güven düşük), sonra iki model −1,2 °C (takip, güven orta)."""
    from app import hesaplama, veri
    domates = _domates_seralari()
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: _iki_model(hesaplama.simdi_yerel(), -1.2, ("ecmwf",)))
    ilk = {b["sera_id"]: b for b in _don_bildirimleri(istemci.post("/api/hesapla").json())}
    assert all(ilk[i]["kademe"] == "takip" and ilk[i]["guven"] == "düşük" for i in domates)
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: _iki_model(hesaplama.simdi_yerel(), -1.2))
    ikinci = _don_bildirimleri(istemci.post("/api/hesapla").json())
    assert not {b["sera_id"] for b in ikinci} & domates                          # takip → takip: mesaj yok


def test_cihaz_ucu_olcume_gore_isitir_pencere_ekranda_gorunur(istemci, monkeypatch):
    """Isıtıcıyı ölçüm açar; pencere (önlem/takip) yalnızca ekranda görünür. Açılış payı ürün eşiğinin üstünde."""
    from datetime import datetime

    from app import aksiyon, db, main
    monkeypatch.setattr(main, "CIHAZ_DURUMLARI", {})
    monkeypatch.setattr(main, "DURUM", aksiyon.Durum())
    simdi = datetime.now()
    pencere = {"baslangic": (simdi - timedelta(hours=1)).isoformat(timespec="minutes"),
               "bitis": (simdi + timedelta(hours=2)).isoformat(timespec="minutes"), "guven": "yüksek", "kademe": "takip"}
    with db.oturum() as s:
        s.add(db.RiskKaydi(sera_id=1, olay="don", en_yuksek_skor=0.5, seviye="orta", esik_c=-2.0, temsili_esik=False,
                           dinamik_esik_var=False, model_var=False, veri_kaynagi="canli", pencereler=[pencere], saatlik=[]))
    assert istemci.post("/api/cihazlar", json={"cihaz_id": "sera-t", "sera_id": 1}).status_code == 201
    istemci.post("/okumalar", json={"cihaz_id": "sera-t", "ic_sicaklik_c": 8.0})
    d = istemci.get("/cihaz/durum?cihaz_id=sera-t").json()
    assert d["isitici"] == "kapali" and d["oled"][0] == "DON TAKIP: YUKSEK"      # 8 °C ılık: açılmaz
    # önlem penceresine geçilse de içerisi ılıkken ısıtıcı açılmaz; yalnızca ekran "DON RISKI" olur
    with db.oturum() as s:
        s.add(db.RiskKaydi(sera_id=1, olay="don", en_yuksek_skor=0.8, seviye="yüksek", esik_c=-2.0, temsili_esik=False,
                           dinamik_esik_var=False, model_var=False, veri_kaynagi="canli",
                           pencereler=[{**pencere, "kademe": "onlem"}], saatlik=[]))
    d = istemci.get("/cihaz/durum?cihaz_id=sera-t").json()
    assert d["isitici"] == "kapali" and d["oled"][0] == "DON RISKI: YUKSEK"
    # sera içi domatesin açılış sıcaklığının (−2 + 3 = +1 °C) altına inince ölçümle açılır, eşikler karta gider
    istemci.post("/okumalar", json={"cihaz_id": "sera-t", "ic_sicaklik_c": 0.5})
    d = istemci.get("/cihaz/durum?cihaz_id=sera-t").json()
    assert d["isitici"] == "acik" and d["isitici_ac_c"] == 1.0 and d["isitici_kapat_c"] == 3.0


def test_bir_seranin_hatasi_digerlerini_durdurmaz(istemci, monkeypatch):
    """Bir seranın skor adımı beklenmedik bir hata verirse yalnızca o sera atlanır; kalanların risk kaydı
    yazılır ve hat çökmez (begin_nested ile yarım kayıt geri alınır)."""
    from app import hesaplama, skor, veri
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: _tahmin(hesaplama.simdi_yerel(), soguyan=()))
    gercek = skor.olay_degerlendir
    durum = {"ilk": True}

    def patlak(*a, **k):
        if durum["ilk"]:
            durum["ilk"] = False
            raise RuntimeError("test: bozuk veri")
        return gercek(*a, **k)

    monkeypatch.setattr(skor, "olay_degerlendir", patlak)
    o = hesaplama.calistir(bildir=False)
    atlanan = [h for h in o["hatalar"] if "atlandı" in h]
    assert len(atlanan) == 1                      # yalnızca bir sera atlandı
    assert o["sera_sayisi"] >= 2
    # atlanan seranın iki kaydı da yazılmadı; kalan her sera için don+sıcak iki kayıt
    assert o["kayit_sayisi"] == (o["sera_sayisi"] - 1) * 2
