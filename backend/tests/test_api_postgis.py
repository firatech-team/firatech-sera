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
            return -3.5 + kayma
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
        b.execute(text("DROP TABLE IF EXISTS dogrulama_kodlari, kullanicilar, sensor_okumalari, cihazlar, bildirimler, risk_kayitlari, seralar, ciftciler, kurumlar CASCADE"))
    monkeypatch.setenv("DATABASE_URL", ADRES)
    monkeypatch.setenv("ZAMANLAYICI_AKTIF", "0")
    monkeypatch.setenv("ORNEK_VERI", "1")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "DUMMY")
    monkeypatch.setenv("BOT_API_ANAHTARI", "gizli")
    from app import canli, db, hesaplama, iklim, veri
    from app.model import cikarim
    db.motor.cache_clear()
    db._oturum_fabrikasi.cache_clear()
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: sahte_tahmin(hesaplama.simdi_yerel()))
    monkeypatch.setattr(iklim, "dinamik_esikler", lambda *a, **k: None)
    monkeypatch.setattr(canli, "simdiki", lambda *a, **k: {"sicaklik_c": 10.0, "durum": "açık", "kaynak": "canli",
                                                         "zaman": "2026-11-10T02:00", "son_24_saat": []})
    monkeypatch.setenv("SENSOR_SIMULASYON", "0")
    monkeypatch.setattr(cikarim, "MODEL_DIZINI", tmp_path)
    from app import gunluk
    monkeypatch.setattr(gunluk, "DB", tmp_path / "gunluk.db")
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
    assert detay["olaylar"]["don"]["pencereler"][0]["uc_deger_c"] == -3.5
    assert len(detay["olaylar"]["don"]["saatlik"]) == 72
    cizelge = istemci.get("/api/zaman-cizelgesi").json()
    assert max(h["don"] for h in cizelge) == 9 and max(h["sicak"] for h in cizelge) == 9
    ozet = istemci.get("/api/ozet").json()
    assert ozet["seviyeler"]["don"]["yüksek"] == 9 and ozet["bildirim_modu"] == "kuru_calisma"


def test_ozet_basligi_pilot_disi_serada_kumluca_demez(istemci, monkeypatch):
    """Örnek seralar Kumluca'da → başlık "Kumluca"; Telegram'dan Erzurum'da sera açılınca ilce null."""
    from app import yer_adi
    monkeypatch.setattr(yer_adi, "bul", lambda enlem, boylam: "Erzurum")
    assert istemci.get("/api/ozet").json()["ilce"] == "Kumluca"
    istemci.post("/api/register-farmer", json={"ad": "Uzak", "seralar": [
        {"ad": "E1", "urun": "biber", "enlem": 39.90, "boylam": 41.27}]})
    o = istemci.get("/api/ozet").json()
    assert o["ilce"] is None and o["pilot_ilce"] == "Kumluca"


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


def test_bagla_kod_tahminine_sinirli(istemci):
    """Telegram bağlama ucu kod tahminine karşı sınırlı: bir sohbet 15 dakikada en çok 10 yanlış kod deneyebilir.
    Ayrıca kayıt kodu artık 40 bit (>= 10 onaltılık karakter), kaba kuvvetle sahiplenme pratikte imkânsız."""
    H = {"X-Bot-Anahtari": "gizli"}
    cid = "9001"
    for _ in range(10):
        assert istemci.post("/api/telegram/bagla", json={"kayit_kodu": "ZZZZZZZZZZ", "chat_id": cid},
                            headers=H).status_code == 404
    assert istemci.post("/api/telegram/bagla", json={"kayit_kodu": "ZZZZZZZZZZ", "chat_id": cid},
                        headers=H).status_code == 429
    k = istemci.post("/api/register-farmer", json={"ad": "Uzun Kod", "seralar": []}).json()
    assert len(k["kayit_kodu"]) >= 10


def test_demo_senaryosu_isaretlenir(istemci, monkeypatch):
    monkeypatch.delenv("DEMO_GERCEK_SERALAR", raising=False)
    o = istemci.post("/api/hesapla?senaryo=don&bildir=false").json()
    assert o["senaryo"] == "don" and o["bildirimler"] == []
    ozet = istemci.get("/api/ozet").json()
    assert ozet["senaryo"] == "don" and ozet["demo_gercek_seralar"] is False
    monkeypatch.setenv("DEMO_GERCEK_SERALAR", "1")                # panel uyarı çipi bu alana bakar
    assert istemci.get("/api/ozet").json()["demo_gercek_seralar"] is True


def _okuma_gonder(istemci, cihaz, ic, toprak=50, zaman=None, isitici=False):
    govde = {"cihaz_id": cihaz, "ic_sicaklik_c": ic, "ic_nem_yuzde": 70, "toprak_nemi_yuzde": toprak, "isitici_acik": isitici}
    if zaman:
        govde["zaman"] = zaman.isoformat()
    return istemci.post("/api/sensor/okuma", json=govde)


def test_sensor_baglama_okuma_ve_anlik_uyari(istemci):
    assert _okuma_gonder(istemci, "sera-01", 12).status_code == 404          # bağlı değil
    assert istemci.post("/api/cihazlar", json={"cihaz_id": "sera-01", "sera_id": 2}).status_code == 201
    r = _okuma_gonder(istemci, "sera-01", 0.6, toprak=20).json()               # biber: don eşiği 0 °C
    assert r["sera_id"] == 2 and r["dis_sicaklik_c"] == 10.0
    assert {u["olay"] for u in r["uyarilar"]} == {"ic_don", "kuru"}
    r2 = _okuma_gonder(istemci, "sera-01", 0.5, toprak=19).json()
    assert r2["uyarilar"] == []                                               # aynı dilimde tekrar yok
    cv = istemci.get("/api/seralar/2/canli").json()
    assert cv["sensor"]["ic_sicaklik_c"] == 0.5 and cv["sensor"]["cevrimici"] and cv["dis"]["sicaklik_c"] == 10.0
    assert len(cv["seri"]) == 2 and cv["kalibrasyon"] is None and cv["cihazlar"] == ["sera-01"]
    f = next(x for x in istemci.get("/api/risk-map").json()["features"] if x["properties"]["id"] == 2)
    assert f["properties"]["sensor"]["toprak_nemi_yuzde"] == 19
    assert istemci.get("/api/ozet").json()["sensorlu_sera"] == 1


def test_kalibrasyon_riski_sera_icine_tasir(istemci):
    from datetime import datetime, timedelta, timezone
    istemci.post("/api/cihazlar", json={"cihaz_id": "sera-07", "sera_id": 7})   # salatalık, 36.364/30.270
    simdi = datetime.now(timezone.utc)
    for i in range(48):                      # 2 gün: sera içi her zaman dışarıdan 4 °C sıcak
        z = simdi - timedelta(hours=48 - i)
        from app import db, sensor
        with db.oturum() as s:
            sensor.kaydet_okuma(s, "sera-07", {"ic_sicaklik_c": 14.0}, zaman=z, dis_c=10.0, uyar=False)
    istemci.post("/api/hesapla?bildir=false")
    detay = istemci.get("/api/seralar/7/risk").json()["olaylar"]["don"]
    assert detay["kalibrasyon"]["ortalama"] == 4.0
    h = next(x for x in detay["saatlik"] if x["dis_c"] is not None)
    assert abs(h["sicaklik_c"] - (h["dis_c"] + 4.0)) < 0.15
    # dışarıda −3,5 °C don gecesi, içeride ~0,5 °C → salatalık (0 °C) için hâlâ riskli ama skor dışarıdan düşük
    diger = istemci.get("/api/seralar/3/risk").json()["olaylar"]["don"]       # aynı ürün, sensörsüz
    assert detay["pencereler"][0]["uc_deger_c"] > diger["pencereler"][0]["uc_deger_c"] + 3


def test_firmware_uclari_seraya_baglanir(istemci):
    istemci.post("/api/cihazlar", json={"cihaz_id": "sera-09", "sera_id": 1})
    r = istemci.post("/okumalar", json={"cihaz_id": "sera-09", "ic_sicaklik_c": 9.5, "toprak_nemi_yuzde": 44}).json()
    assert r["kayit"]["sera_id"] == 1
    istemci.post("/api/hesapla?bildir=false")
    d = istemci.get("/cihaz/durum", params={"cihaz_id": "sera-09"}).json()
    assert d["isitici"] in ("acik", "kapali") and len(d["oled"]) == 3 and "Ic: 9.5C" in d["oled"][2]


def test_cevrimdisi_kuyruk_baglaninca_gonderilir(istemci, monkeypatch):
    from sqlalchemy import select

    from app import ag, bildirim, db
    gonderilen = []
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:gercek")
    monkeypatch.setattr(ag, "cevrimici", lambda *a, **k: False)
    k = istemci.post("/api/register-farmer", json={"ad": "K", "telegram_chat_id": "55",
                     "seralar": [{"ad": "Q1", "urun": "domates", "enlem": 36.355, "boylam": 30.281}]}).json()
    sid = k["sera_idleri"][0]

    def durumlar():
        with db.oturum() as s:
            return [d for d, in s.execute(select(db.Bildirim.durum).where(db.Bildirim.sera_id == sid))]

    assert istemci.get("/api/ozet").json()["cevrimdisi"] is True
    assert durumlar() and set(durumlar()) == {"kuyrukta"}
    monkeypatch.setattr(ag, "cevrimici", lambda *a, **k: True)
    monkeypatch.setattr(bildirim.httpx, "post", lambda *a, **k: gonderilen.append(k["json"]) or type("C", (), {"raise_for_status": lambda self: None})())
    o = istemci.post("/api/hesapla").json()
    assert o["kuyruktan_gonderilen"] >= 1 and set(durumlar()) == {"gonderildi"}
    assert all(g["chat_id"] == "55" for g in gonderilen)


def test_bot_durdur_sera_degistir_sil_ve_kayit_sil(istemci):
    """Bot /durdur, /seralar (ürün değiştir, sil) ve /sil uç noktaları; başkasının serasına dokunulamaz."""
    H = {"X-Bot-Anahtari": "gizli"}
    sera = {"ad": "Biber serası", "urun": "biber", "enlem": 36.36, "boylam": 30.28}
    c = istemci.post("/api/register-farmer", headers=H, json={"ad": "Deneme", "telegram_chat_id": "900",
                                                               "seralar": [sera, sera]}).json()
    d = istemci.get("/api/telegram/durum", params={"chat_id": "900"}, headers=H).json()
    adlar = [s["ad"] for s in d["seralar"]]
    assert adlar == ["Biber serası", "Biber serası 2"] and d["bildirim_acik"] is True
    # /durum için anlık sıcaklık alanı: her serada var; dış hava hesap yapıldıysa sayı, sensör yoksa sera içi boş
    assert all(set(s["anlik"]) == {"dis_c", "demo", "ic_c", "ic_kaynak"} and s["anlik"]["ic_c"] is None for s in d["seralar"])
    assert all(s["anlik"]["dis_c"] is None or isinstance(s["anlik"]["dis_c"], (int, float)) for s in d["seralar"])
    # durdur → hesaplamada bu çiftçiye mesaj gitmez (sohbet yok sayılır)
    assert istemci.post("/api/telegram/bildirim", headers=H, json={"chat_id": "900", "acik": False}).status_code == 200
    o = istemci.post("/api/hesapla").json()
    benim = {s["id"] for s in d["seralar"]}
    assert all(b["durum"] != "kuru_calisma" for b in o["bildirimler"] if b["sera_id"] in benim)
    assert istemci.get("/api/telegram/durum", params={"chat_id": "900"}, headers=H).json()["bildirim_acik"] is False
    # ürün değiştir: ad yeniden verilir
    ilk, ikinci = d["seralar"][0]["id"], d["seralar"][1]["id"]
    r = istemci.patch(f"/api/telegram/seralar/{ikinci}", headers=H, json={"chat_id": "900", "urun": "domates"})
    assert r.status_code == 200 and r.json()["ad"] == "Domates serası"
    # başka sohbet bu seraya dokunamaz
    assert istemci.delete(f"/api/telegram/seralar/{ilk}", headers=H, params={"chat_id": "1"}).status_code == 404
    assert istemci.delete(f"/api/telegram/seralar/{ilk}", headers=H, params={"chat_id": "900"}).status_code == 200
    # kayıt silinince her şey gider
    r = istemci.delete("/api/telegram/kayit", headers=H, params={"chat_id": "900"})
    assert r.status_code == 200 and r.json()["sera_sayisi"] == 1
    assert istemci.get("/api/telegram/durum", params={"chat_id": "900"}, headers=H).status_code == 404
    assert istemci.delete("/api/telegram/kayit", headers=H, params={"chat_id": "900"}).status_code == 404


def test_bot_urun_degisince_ozel_ad_korunur_silinince_gunluk_temizlenir(istemci):
    """Kurumun verdiği özel ad bot üzerinden ürün değişince kaybolmaz; silinen seraların uyarı metinleri
    çalışma günlüğünden de çıkar, başka çiftçilerinkine dokunulmaz."""
    from app import gunluk
    H = {"X-Bot-Anahtari": "gizli"}
    yer = {"enlem": 36.36, "boylam": 30.28}
    istemci.post("/api/register-farmer", headers=H, json={"ad": "Ali", "telegram_chat_id": "901", "seralar": [
        {"ad": "Sera 1 · Beykonak yolu", "urun": "biber", **yer}, {"ad": "Biber serası", "urun": "biber", **yer}]})
    istemci.post("/api/register-farmer", headers=H, json={"ad": "Veli", "telegram_chat_id": "902", "seralar": [
        {"ad": "Veli serası", "urun": "domates", **yer}]})
    d = istemci.get("/api/telegram/durum", params={"chat_id": "901"}, headers=H).json()
    ozel, oto = (next(s["id"] for s in d["seralar"] if s["ad"] == a) for a in ("Sera 1 · Beykonak yolu", "Biber serası"))
    r = istemci.patch(f"/api/telegram/seralar/{ozel}", headers=H, json={"chat_id": "901", "urun": "domates"})
    assert r.status_code == 200 and r.json() == {"id": ozel, "ad": "Sera 1 · Beykonak yolu", "urun": "domates"}
    r = istemci.patch(f"/api/telegram/seralar/{oto}", headers=H, json={"chat_id": "901", "urun": "domates"})
    assert r.json()["ad"] == "Domates serası"

    def gunlukteki(idler):
        return [b for k in gunluk.son(500) if k["tur"] == "hesaplama"
                for b in k["kayit"].get("bildirimler", []) if b["sera_id"] in idler]

    veli = {s["id"] for s in istemci.get("/api/telegram/durum", params={"chat_id": "902"}, headers=H).json()["seralar"]}
    assert gunlukteki({ozel, oto}) and gunlukteki(veli)          # kayıt anındaki ilk hesap uyarı yazdı
    assert istemci.delete(f"/api/telegram/seralar/{oto}", headers=H, params={"chat_id": "901"}).status_code == 200
    assert not gunlukteki({oto}) and gunlukteki({ozel})
    assert istemci.delete("/api/telegram/kayit", headers=H, params={"chat_id": "901"}).status_code == 200
    assert not gunlukteki({ozel, oto}) and gunlukteki(veli)


def test_cihaz_cevrimdisi_telegram_bildirimi(istemci, monkeypatch):
    """Cihaz veri göndermeyi kesince çiftçiye 'sensör kapandı', yeniden gelince 'aktif' bildirimi gider."""
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import select

    from app import bildirim, db

    istemci.post("/api/cihazlar", json={"cihaz_id": "test-cvd", "sera_id": 1})
    istemci.post("/okumalar", json={"cihaz_id": "test-cvd", "ic_sicaklik_c": 8.0, "toprak_nemi_yuzde": 40})
    with db.oturum() as s:                                   # seranın çiftçisine Telegram bağla
        sera = s.get(db.Sera, 1)
        sera.ciftci.telegram_chat_id, sera.ciftci.bildirim_acik = "999", True

    giden: list[tuple] = []
    monkeypatch.setattr(bildirim, "telegram_gonder", lambda cid, metin: giden.append((cid, metin)) or "gonderildi")
    bildirim._CEVRIMDISI_BILDIRILEN.clear()
    bildirim._cevrimdisi_ilk_tarama = True

    def son_gorulme_ayarla(dk_once):
        with db.oturum() as s:
            c = s.scalars(select(db.Cihaz).where(db.Cihaz.cihaz_id == "test-cvd")).first()
            c.son_gorulme = datetime.now(timezone.utc) - timedelta(minutes=dk_once)

    bildirim.cihaz_cevrimdisi_tara()                         # 1) taze cihaz + ilk tarama → sessiz
    assert giden == []

    son_gorulme_ayarla(20)                                   # 2) çevrimdışı → "kapandı"
    bildirim.cihaz_cevrimdisi_tara()
    assert len(giden) == 1 and giden[0][0] == "999" and "veri gelmiyor" in giden[0][1]

    son_gorulme_ayarla(0)                                    # 3) tekrar çevrimiçi → "aktif"
    bildirim.cihaz_cevrimdisi_tara()
    assert len(giden) == 2 and "yeniden" in giden[1][1]

    bildirim._CEVRIMDISI_BILDIRILEN.clear()                  # durumu testler arası sızdırma
    bildirim._cevrimdisi_ilk_tarama = True
