from datetime import datetime, timedelta

from app import sensor


def okumalar(gun=3, gece_fark=2.0, gunduz_fark=8.0, isitici_gece=False):
    t0 = datetime(2026, 11, 1)
    sonuc = []
    for i in range(gun * 24):
        z = t0 + timedelta(hours=i)
        gece = z.hour < 7 or z.hour >= 19
        dis = 8.0 if gece else 18.0
        ic = dis + (gece_fark if gece else gunduz_fark)
        isitici = isitici_gece and gece
        if isitici:
            ic += 6
        sonuc.append((z, ic, dis, isitici))
    return sonuc


def test_kalibrasyon_saat_dilimine_gore_ogrenilir():
    k = sensor.kalibrasyon_ogren(okumalar(), dilim_saat=3, en_az=36)
    assert abs(sensor.kalibrasyon_farki(k, datetime(2026, 11, 5, 3)) - 2.0) < 1.0   # gece (az örnekte ortalamaya hafif çekilir)
    assert abs(sensor.kalibrasyon_farki(k, datetime(2026, 11, 5, 13)) - 8.0) < 1.0  # gündüz
    assert k["okuma"] == 72


def test_az_okumayla_kalibrasyon_yok():
    assert sensor.kalibrasyon_ogren(okumalar(gun=1), en_az=36) is None


def test_isitici_acik_okumalar_ogrenmeye_katilmaz():
    k = sensor.kalibrasyon_ogren(okumalar(gun=4, isitici_gece=True), en_az=20)
    assert "0" not in k["dilimler"] and "1" not in k["dilimler"]      # gece dilimleri hiç öğrenilmedi
    assert abs(sensor.kalibrasyon_farki(k, datetime(2026, 11, 5, 3)) - k["ortalama"]) < 1e-9


def test_kalibrasyon_tahmine_uygulanir():
    k = {"dilimler": {"1": 2.0}, "ortalama": 5.0, "dilim_saat": 3, "okuma": 50}
    s = [datetime(2026, 11, 5, 4), datetime(2026, 11, 5, 13)]
    m = sensor.kalibrasyon_uygula(s, {"ecmwf": [-1.0, None]}, k)
    assert m == {"ecmwf": [1.0, None]}
    assert sensor.kalibrasyon_uygula(s, {"ecmwf": [1.0, 2.0]}, None) == {"ecmwf": [1.0, 2.0]}


def test_anlik_kontrol():
    olaylar = [o for o, _ in sensor.anlik_kontrol("biber", ic_c=0.5, toprak=20)]
    assert olaylar == ["ic_don", "kuru"]
    assert [o for o, _ in sensor.anlik_kontrol("biber", ic_c=36.0, toprak=50)] == ["ic_sicak"]
    assert sensor.anlik_kontrol("domates", ic_c=12.0, toprak=50) == []


def test_simulasyon_modeli_makul():
    import random

    from app import sensor_sim
    r = random.Random(1)
    gece = sensor_sim.ic_sicaklik(5.0, 3, 0, r, 0)
    oglen = sensor_sim.ic_sicaklik(15.0, 13, 0, r, 0)
    assert 5.5 < gece < 8.5 and oglen - 15 > 6


def test_sensor_don_uyarisi_isitici_acilis_sicakliginda():
    """Domates: hasar eşiği −2 °C, açılış payı 3 → uyarı +1 °C'de gider (ısıtıcının açıldığı sıcaklık)."""
    assert [o for o, _ in sensor.anlik_kontrol("domates", ic_c=0.8, toprak=None)] == ["ic_don"]
    assert sensor.anlik_kontrol("domates", ic_c=1.5, toprak=None) == []


def test_don_uyarisi_otomatik_isiticiya_gore():
    """Otomatik ısıtıcılı serada "Isıtıcı otomatik açılıyor", elle ısıtılan serada "başlatın"."""
    _, oto = sensor.anlik_kontrol("domates", ic_c=0.8, toprak=None, otomatik_isitici=True)[0]
    assert "otomatik açılıyor" in oto and "başlatın" not in oto
    _, elle = sensor.anlik_kontrol("domates", ic_c=0.8, toprak=None, otomatik_isitici=False)[0]
    assert "Isıtmayı şimdi başlatın" in elle


def test_demo_gercek_seralar_anahtari(monkeypatch):
    """Demo senaryosu varsayılan olarak yalnızca örnek seralara; DEMO_GERCEK_SERALAR=1 ile bütün seralara."""
    from app import hesaplama
    monkeypatch.delenv("DEMO_GERCEK_SERALAR", raising=False)
    assert hesaplama.demo_gercek_seralar() is False
    monkeypatch.setenv("DEMO_GERCEK_SERALAR", "1")
    assert hesaplama.demo_gercek_seralar() is True



def test_panel_yer_adi_pilot_disinda_konumdan(monkeypatch):
    """Telegram'dan Erzurum'da açılan sera panelde "Kumluca" değil konumdan bulunan yer adıyla görünür."""
    from app import api, yer_adi
    monkeypatch.setattr(yer_adi, "bul", lambda e, b: "Erzurum")
    assert api._ilce("Kumluca", 39.90, 41.27) == "Erzurum"
    assert api._ilce("Kumluca", 36.36, 30.28) == "Kumluca"          # pilot bölge içinde değişmez
    monkeypatch.setattr(yer_adi, "bul", lambda e, b: None)
    assert api._ilce("Kumluca", 39.90, 41.27) == "39.90, 41.27"     # yer adı bulunamazsa koordinat


def test_panel_basligi_pilot_disi_sera_varsa_kumluca_demez():
    """Başlık (/api/ozet ilce) yalnızca bütün seralar pilot bölgedeyse "Kumluca"; Erzurum'da sera varsa None."""
    from app import api
    assert api._baslik_ilcesi([]) == "Kumluca"
    assert api._baslik_ilcesi([("Kumluca", 36.36, 30.28), ("Kumluca", None, None)]) == "Kumluca"
    assert api._baslik_ilcesi([("Kumluca", 36.36, 30.28), ("Kumluca", 39.90, 41.27)]) is None   # Erzurum
    assert api._baslik_ilcesi([("Serik", 36.92, 31.10)]) is None                                 # başka ilçe


def test_model_durumu_tablo_var_diye_duzeltme_acik_demez(monkeypatch):
    """Düzeltme tablosu dosyada olsa da canlıda kapalıysa (varsayılan) panel "açık" göstermesin;
    model eğitilmiş olsa da model_agirligi 0 iken skora_giriyor False."""
    from app import api
    from app.ayar import AYAR
    from app.model import cikarim, duzeltme
    monkeypatch.setattr(cikarim, "durum", lambda: {"don": None, "sicak": None})
    monkeypatch.setattr(duzeltme, "yukle", lambda: {"tablo": 1})
    monkeypatch.setitem(duzeltme._onbellek, "veri", {"test": {"ecmwf": {}}})
    monkeypatch.delenv("TAHMIN_DUZELTME", raising=False)
    d = api.model_durumu()
    assert d["duzeltme"] == {"ecmwf": {}} and d["duzeltme_acik"] is False
    monkeypatch.setenv("TAHMIN_DUZELTME", "1")
    assert api.model_durumu()["duzeltme_acik"] is True
    monkeypatch.setitem(AYAR["skor"], "model_agirligi", 0)
    assert api.model_durumu()["skora_giriyor"] is False
    monkeypatch.setitem(AYAR["skor"], "model_agirligi", 0.25)
    assert api.model_durumu()["skora_giriyor"] is True
