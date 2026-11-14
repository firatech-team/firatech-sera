"""PR #1 incelemesinde bulunan hataların testleri (her biri düzeltmeden önce başarısızdı)."""
from datetime import datetime, timedelta

from app import aksiyon, dogrulama, hesaplama, sensor, skor
from app.ayar import AYAR, esik

SIMDI = datetime(2026, 11, 17, 14)


# ------------------------------------------------------------------ aksiyon: pompa
def _durum(okuma: dict, yas_dk: int = 1) -> aksiyon.Durum:
    d = aksiyon.Durum()
    d.son_okuma, d.son_okuma_zamani = okuma, SIMDI - timedelta(minutes=yas_dk)
    return d


def test_pompa_toprak_nemi_yoksa_coker_degil_calismaz():
    d = _durum({"ic_sicaklik_c": 12.0, "toprak_nemi_yuzde": None})
    assert aksiyon.pompa_karari(d, {"pencereler": []}, SIMDI) == 0


def test_pompa_okunamayan_sensor_eksi_bir_ile_calismaz():
    # firmware toprak nemini okuyamazsa -1 gönderir; bu "kuru" sayılmamalı
    d = _durum({"ic_sicaklik_c": 12.0, "toprak_nemi_yuzde": -1})
    assert aksiyon.pompa_karari(d, {"pencereler": []}, SIMDI) == 0


def test_pompa_eski_okumayla_calismaz():
    d = _durum({"ic_sicaklik_c": 12.0, "toprak_nemi_yuzde": 10}, yas_dk=30)
    assert aksiyon.pompa_karari(d, {"pencereler": []}, SIMDI) == 0


def test_pompa_gecerli_kuru_toprakta_calisir():
    d = _durum({"ic_sicaklik_c": 12.0, "toprak_nemi_yuzde": 10})
    assert aksiyon.pompa_karari(d, {"pencereler": []}, SIMDI) == aksiyon.POMPA_SURE_SN


# ------------------------------------------------------------------ sensör: anlık uyarı
def test_anlik_uyari_gecersiz_toprak_nemiyle_kuru_demez():
    assert not [o for o, _ in sensor.anlik_kontrol("domates", 15.0, -1) if o == "kuru"]
    assert not [o for o, _ in sensor.anlik_kontrol("domates", 15.0, 140) if o == "kuru"]
    assert [o for o, _ in sensor.anlik_kontrol("domates", 15.0, 10) if o == "kuru"]


# ------------------------------------------------------------------ doğrulama
def _risk():
    return {"ilce": "Kumluca", "urun": "domates", "esik_c": -2.0, "pencereler": [{
        "baslangic": "2026-01-15T02:00", "bitis": "2026-01-15T07:00", "sure_saat": 5, "model_sayisi": 3,
        "en_dusuk_c": -1.5, "en_dusuk_saat": "2026-01-15T04:00", "hazirlik_saati": "2026-01-15T00:00",
        "guven": "yüksek"}]}


def test_ss_dd_disinda_yazilan_saat_reddedilir():
    m = "Kumluca domates seralarında 02:00–07:00 arası don riski var; en soğuk an saat 3'te, -1.5°C."
    gecerli, sorunlar = dogrulama.dogrula(m, _risk())
    assert not gecerli and any("3" in s for s in sorunlar)


def test_unicode_eksi_isareti_dogru_okunur():
    m = "Kumluca domates seralarında 02:00–07:00 arası don riski var, en düşük −1.5°C (04:00). Isıtmayı 00:00'a kadar hazırlayın."
    assert dogrulama.dogrula(m, _risk())[0]


def test_eksi_kelimesiyle_yazilan_sicaklik_dogru_okunur():
    m = "Kumluca domates seralarında 02:00–07:00 arası sıcaklık eksi 1.5 dereceye inebilir."
    assert dogrulama.dogrula(m, _risk())[0]
    yanlis = "Kumluca domates seralarında 02:00–07:00 arası sıcaklık 1.5 dereceye inebilir."
    assert not dogrulama.dogrula(yanlis, _risk())[0]


def test_risk_ciktisindaki_esik_ve_sure_kullanilabilir():
    m = ("Kumluca domates seralarında 02:00–07:00 arası 5 saat boyunca sıcaklık -2.0°C eşiğine yaklaşıyor, "
         "en düşük -1.5°C. 3 modelin hepsi aynı riski gösteriyor.")
    assert dogrulama.dogrula(m, _risk())[0], dogrulama.dogrula(m, _risk())[1]


def test_baska_baglamda_yazilan_izinli_sayi_reddedilir():
    # model sayısı 3'tür ama "3 gün" model sayısı değildir
    m = "Kumluca domates seralarında 02:00–07:00 arası don riski var, en düşük -1.5°C. Risk 3 gün sürebilir."
    assert not dogrulama.dogrula(m, _risk())[0]
    assert dogrulama.dogrula(m.replace("Risk 3 gün sürebilir.", "2/3 model aynı riski gösteriyor."), _risk())[0] is False
    assert dogrulama.dogrula(m.replace("Risk 3 gün sürebilir.", "3/3 model aynı riski gösteriyor."), _risk())[0]


def test_uydurma_sayi_reddedilir():
    m = "Kumluca domates seralarında 02:00–07:00 arası don riski var, en düşük -1.5°C. Ürünün %40'ı risk altında."
    assert not dogrulama.dogrula(m, _risk())[0]


# ------------------------------------------------------------------ demo senaryosu
def test_don_senaryosu_her_urun_icin_uyari_uretir():
    saatler = [datetime(2026, 11, 17, 0) + timedelta(hours=i) for i in range(72)]
    duz = {k: [12.0 + o] * 72 for k, o in (("ecmwf", 0.3), ("gfs", -0.3), ("icon", 0.0))}
    yeni = hesaplama.senaryo_uygula(saatler, duz, "don", SIMDI)
    a = skor.SkorAyari.yamldan(AYAR)
    for urun in AYAR["urunler"]:
        e, _ = esik(urun, "don")
        r = skor.olay_degerlendir(saatler, yeni, e, "don", a, None, SIMDI)
        assert r["pencereler"] and r["seviye"] == "yüksek", (urun, e)


def test_sicak_senaryosu_her_urun_icin_uyari_uretir():
    saatler = [datetime(2026, 11, 17, 0) + timedelta(hours=i) for i in range(72)]
    duz = {k: [22.0 + o] * 72 for k, o in (("ecmwf", 0.3), ("gfs", -0.3), ("icon", 0.0))}
    yeni = hesaplama.senaryo_uygula(saatler, duz, "sicak", SIMDI)
    a = skor.SkorAyari.yamldan(AYAR)
    for urun in AYAR["urunler"]:
        e, _ = esik(urun, "sicak")
        r = skor.olay_degerlendir(saatler, yeni, e, "sicak", a, None, SIMDI)
        assert r["pencereler"] and r["seviye"] == "yüksek", (urun, e)


# ------------------------------------------------------------------ sensör kalibrasyonu + tahmin düzeltme
def test_kalibrasyon_ham_tahmine_uygulanir_cift_duzeltme_yok():
    """Sensör farkı (iç − canlı dış) ham dış tahmine göre öğrenilir; düzeltilmiş tahmine eklenirse
    sistematik sapma iki kez çıkarılmış olur."""
    saatler = [datetime(2026, 11, 18, h) for h in range(6)]
    ham = {"ecmwf": [6.0] * 6}
    duzeltilmis = {"ecmwf": [1.0] * 6}          # gece sapması 5 °C çıkarılmış
    kal = {"dilimler": {}, "ortalama": -2.0, "okuma": 100, "dilim_saat": 3}   # iç = ham dış − 2
    ic = hesaplama.sera_ici_tahmin(saatler, ham, duzeltilmis, kal)
    assert ic["ecmwf"] == [4.0] * 6
    assert hesaplama.sera_ici_tahmin(saatler, ham, duzeltilmis, None) is duzeltilmis


# ------------------------------------------------------------------ dinamik eşik ve oturum
def test_cevrimdisi_yil_donumunde_gecen_yilin_iklim_esikleri_kullanilir(monkeypatch, tmp_path):
    import json

    from app import ag, iklim
    monkeypatch.setattr(iklim, "VERI_DIZINI", tmp_path)
    monkeypatch.setenv("CEVRIMDISI", "1")
    ag.sifirla()
    assert iklim.dinamik_esikler(36.37, 30.29) is None                 # hiç önbellek yok
    (tmp_path / "iklim_36.37_30.29_q1-99_2020.json").write_text(json.dumps({"1": {"soguk_c": 0.1, "sicak_c": 20.0}}))
    assert iklim.dinamik_esikler(36.37, 30.29) == {1: {"soguk_c": 0.1, "sicak_c": 20.0}}


def test_cerez_rol_tasisa_da_yetki_veritabanindan(monkeypatch):
    """Çerezdeki rol bilgisi gösterim içindir: oturum hesap.oturum_coz ile veritabanından kurulur.
    Hesap kimliği taşımayan (eski PANEL_KULLANICILAR biçimi) çerez geçersizdir."""
    from app import hesap, yetki
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert hesap.oturum_coz(yetki.cerez_uret("ali", "yonetici", 1, "d")) is None    # DB yok: oturum yok


# ------------------------------------------------------------------ model eğitimi: sızıntı
def test_dinamik_esikler_test_doneminin_gozleminden_etkilenmez():
    import pandas as pd

    from app.model import egitim, ozellikler as oz
    df = oz.sentetik_veri(gun=3 * 365)
    kes = df.sort_values("zaman")["zaman"].iloc[int(len(df) * 0.8)]
    bozuk = df.copy()
    bozuk.loc[bozuk["zaman"] >= kes, "gozlem"] -= 30          # test dönemi çok soğuk olsaydı
    a = egitim.egit(df, "don", "lojistik", kaynak="sentetik")
    b = egitim.egit(bozuk, "don", "lojistik", kaynak="sentetik")
    assert a["dinamik"] == b["dinamik"]                        # eşikler yalnız eğitim döneminden
    assert pd.Timestamp(a["egitim"]["test_baslangic"]) >= kes


# ------------------------------------------------------------------ maket modu ve cihaz ekranı
def test_maket_modunda_isitici_maket_esigine_gore(monkeypatch):
    """Oda sıcaklığındaki makette ürün eşiği (0 °C) ile ısıtıcı hiç açılmaz; maket eşiğiyle açılır, ısınınca kapanır."""
    monkeypatch.delenv("MAKET_ESIK_C", raising=False)
    monkeypatch.setitem(aksiyon.MAKET, "esik_c", None)
    simdi = datetime(2026, 11, 14, 14, 0)
    d = _durum({"ic_sicaklik_c": 22.0})
    d.son_okuma_zamani = simdi - timedelta(seconds=10)
    risk = {"pencereler": []}
    assert aksiyon.isitici_karari(d, risk, 0.0, simdi) == "kapali"            # gerçek kural: 22 °C > 0 °C
    monkeypatch.setitem(aksiyon.MAKET, "esik_c", 24.0)
    assert aksiyon.isitici_karari(d, risk, 0.0, simdi) == "acik" and d.isitici_acik
    d.son_okuma = {"ic_sicaklik_c": 24.6}                                     # eşik + 1 °C'ye kadar açık kalır
    assert aksiyon.isitici_karari(d, risk, 0.0, simdi + timedelta(seconds=20)) == "acik"
    d.son_okuma, d.son_okuma_zamani = {"ic_sicaklik_c": 25.1}, simdi + timedelta(seconds=40)
    assert aksiyon.isitici_karari(d, risk, 0.0, simdi + timedelta(seconds=40)) == "kapali"
    d.son_okuma, d.son_okuma_zamani = {"ic_sicaklik_c": 23.0}, simdi + timedelta(seconds=50)
    assert aksiyon.isitici_karari(d, risk, 0.0, simdi + timedelta(seconds=50)) == "kapali"     # 30 sn bekleme
    d.son_okuma_zamani = simdi + timedelta(seconds=75)
    assert aksiyon.isitici_karari(d, risk, 0.0, simdi + timedelta(seconds=75)) == "acik"
    d.elle_kapatma = True                                                     # elle kapatma maket modunda da üstün
    assert aksiyon.isitici_karari(d, risk, 0.0, simdi + timedelta(seconds=80)) == "kapali"
    monkeypatch.setitem(aksiyon.MAKET, "esik_c", None)
    monkeypatch.setenv("MAKET_ESIK_C", "23.5")
    assert aksiyon.maket_esigi() == 23.5
    monkeypatch.setenv("MAKET_ESIK_C", "bozuk")
    assert aksiyon.maket_esigi() is None


def test_ekran_satirlari_16_sutuna_sigar(monkeypatch):
    monkeypatch.delenv("MAKET_ESIK_C", raising=False)
    monkeypatch.setitem(aksiyon.MAKET, "esik_c", None)
    p = {"baslangic": "2026-11-14T03:00", "bitis": "2026-11-14T07:00", "guven": "yüksek", "kademe": "onlem"}
    assert aksiyon.ekran_satirlari(p) == ["DON RISKI YUKSEK", "Cmt 03:00-07:00", ""]
    assert aksiyon.ekran_satirlari({**p, "kademe": "takip", "guven": "düşük"})[0] == "DON TAKIP DUSUK"
    assert aksiyon.ekran_satirlari(None) == ["Don riski yok", "", ""]
    monkeypatch.setitem(aksiyon.MAKET, "esik_c", 24.5)
    satirlar = aksiyon.ekran_satirlari({**p, "kademe": "takip"})
    assert satirlar[2] == "MAKET ESIK 24.5C"
    assert all(len(s) <= 16 and s.isascii() for s in satirlar)


def test_maket_modunda_sensor_uyarisi_isaretli(monkeypatch):
    monkeypatch.delenv("MAKET_ESIK_C", raising=False)
    monkeypatch.setitem(aksiyon.MAKET, "esik_c", None)
    assert sensor.anlik_kontrol("biber", 22.0, None) == []
    monkeypatch.setitem(aksiyon.MAKET, "esik_c", 24.0)
    (olay, metin), = sensor.anlik_kontrol("biber", 22.0, None)
    assert olay == "ic_don" and "MAKET DEMOSU" in metin and "22.0°C" in metin
    assert sensor.anlik_kontrol("biber", 25.0, None) == []
    # maket modu yalnızca gerçek cihaza (makete) uygulanır; simülasyon serası gerçek eşikle değerlendirilir
    assert sensor.anlik_kontrol("biber", 22.0, None, maket_cihazi=False) == []


def test_tahmin_eski_mi(monkeypatch):
    """Önbellekteki tahmin onbellek_azami_saat'ten eskiyse panel 'risk bilgisi eski' uyarısı gösterir."""
    from app import hesaplama
    monkeypatch.setitem(hesaplama._SON_TAHMIN_YASI, "saat", None)
    assert hesaplama.tahmin_eski_mi() is None
    monkeypatch.setitem(hesaplama._SON_TAHMIN_YASI, "saat", 2.0)
    assert hesaplama.tahmin_eski_mi() is None                 # taze (varsayılan sınır 12 saat)
    monkeypatch.setitem(hesaplama._SON_TAHMIN_YASI, "saat", 30.0)
    assert hesaplama.tahmin_eski_mi() == {"saat": 30}


def test_hesaplama_kilidi_ayni_anda_tek():
    """İki hesap aynı anda çalışmaz (çift mesaj riskine karşı); ikincisi bekler."""
    import threading, time
    from app import hesaplama
    sira = []
    def yavas(*a, **k):
        sira.append("giris"); time.sleep(0.3); sira.append("cikis"); return {}
    orij = hesaplama._calistir
    hesaplama._calistir = yavas
    try:
        t = [threading.Thread(target=hesaplama.calistir) for _ in range(2)]
        for x in t: x.start()
        for x in t: x.join()
    finally:
        hesaplama._calistir = orij
    assert sira == ["giris", "cikis", "giris", "cikis"]       # iç içe değil, sırayla
