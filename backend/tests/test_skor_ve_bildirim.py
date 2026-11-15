from datetime import datetime, timedelta

from app import bildirim, iklim, risk, skor
from app.hesaplama import senaryo_uygula

T0 = datetime(2026, 1, 14, 18)
SAATLER = [T0 + timedelta(hours=i) for i in range(16)]
MODELLER = {
    "ecmwf": [9.0, 8.1, 7.2, 6.4, 5.6, 4.9, 4.2, 3.6, 3.0, 1.9, 1.2, 1.6, 3.0, 4.4, 6.0, 7.6],
    "gfs":   [9.4, 8.5, 7.5, 6.6, 5.9, 5.1, 4.5, 3.8, 3.2, 2.2, 1.5, 1.9, 3.3, 4.7, 6.3, 7.9],
    "icon":  [8.7, 7.9, 7.0, 6.1, 5.3, 4.6, 3.9, 3.3, 2.7, 1.7, 1.0, 1.4, 2.8, 4.2, 5.8, 7.4],
}
A = skor.SkorAyari()


def test_yakinlik_sinirlari():
    assert skor.yakinlik(2.0, 2.0, "don", 1.0, 3.0) == 1.0
    assert skor.yakinlik(6.0, 2.0, "don", 1.0, 3.0) == 0.0
    assert skor.yakinlik(4.0, 2.0, "don", 1.0, 3.0) == 0.5
    assert skor.yakinlik(35.0, 35.0, "sicak", 1.0, 3.0) == 1.0
    assert skor.yakinlik(31.0, 35.0, "sicak", 1.0, 3.0) == 0.0


def test_skor_0_ile_1_arasinda():
    sonuc = skor.olay_degerlendir(SAATLER, MODELLER, 2.0, "don", A)
    assert all(0.0 <= h["skor"] <= 1.0 for h in sonuc["saatlik"])


def test_don_gecesi_yuksek_risk():
    sonuc = skor.olay_degerlendir(SAATLER, MODELLER, 2.0, "don", A)
    assert sonuc["seviye"] == "yüksek"
    p = sonuc["pencereler"][0]
    assert (p["baslangic"].hour, p["bitis"].hour) == (2, 7)
    assert p["seviye"] == "yüksek" and p["uc_deger_c"] == 1.2


def test_sicak_olayinda_bu_gece_risk_yok():
    sonuc = skor.olay_degerlendir(SAATLER, MODELLER, 35.0, "sicak", A)
    assert sonuc["pencereler"] == [] and sonuc["seviye"] == "düşük"


def test_sicak_penceresi_en_yuksek_degeri_tutar():
    sicak = {ad: [t + 30 for t in d] for ad, d in MODELLER.items()}
    sonuc = skor.olay_degerlendir(SAATLER, sicak, 35.0, "sicak", A)
    p = sonuc["pencereler"][0]
    assert p["uc_deger_c"] == max(round(sum(v) / 3, 1) for v in zip(*sicak.values()))


def test_model_uyumu_skoru_artirir():
    tek = dict(MODELLER, gfs=[t + 5 for t in MODELLER["gfs"]], icon=[t + 5 for t in MODELLER["icon"]])
    hepsi = skor.olay_degerlendir(SAATLER, MODELLER, 2.0, "don", A)["en_yuksek_skor"]
    azi = skor.olay_degerlendir(SAATLER, tek, 2.0, "don", A)["en_yuksek_skor"]
    assert hepsi > azi


def test_dinamik_esik_ekstrem_gecede_skoru_artirir():
    ekstrem = {1: {"soguk_c": 1.5, "sicak_c": 20.0}}
    olagan = {1: {"soguk_c": -10.0, "sicak_c": 20.0}}
    a = skor.olay_degerlendir(SAATLER, MODELLER, 2.0, "don", A, ekstrem)["en_yuksek_skor"]
    b = skor.olay_degerlendir(SAATLER, MODELLER, 2.0, "don", A, olagan)["en_yuksek_skor"]
    assert a > b


def test_bitmis_pencere_ozete_katilmaz():
    sonuc = skor.olay_degerlendir(SAATLER, MODELLER, 2.0, "don", A, simdi=SAATLER[-1])
    assert sonuc["pencereler"] == [] and sonuc["seviye"] == "düşük"


def test_aylik_yuzdelik_esikler():
    gunler = [f"2020-01-{g:02d}" for g in range(1, 32)]
    esikler = iklim.aylik_esikler(gunler, list(range(31)), list(range(31)), 1, 99)
    assert esikler[1]["soguk_c"] == 0.3 and esikler[1]["sicak_c"] == 29.7


def test_don_senaryosu_gece_sogutur():
    saatler = [datetime(2026, 11, 10, 0) + timedelta(hours=i) for i in range(72)]
    modeller = {"a": [12.0] * 72, "b": [13.0] * 72}
    yeni = senaryo_uygula(saatler, modeller, "don", datetime(2026, 11, 10, 9))
    i = saatler.index(datetime(2026, 11, 11, 4))
    from app.ayar import AYAR, esik
    hedef = min(esik(u, "don")[0] for u in AYAR["urunler"]) - 0.5   # en düşük ürün eşiğinin 0.5 °C altı
    assert abs((yeni["a"][i] + yeni["b"][i]) / 2 - hedef) < 0.01
    assert max(yeni["a"][i - 2], yeni["b"][i + 2]) < hedef + 2.5  # birkaç saatlik pencere oluşur
    assert abs(yeni["a"][i - 3] - yeni["a"][i - 4]) < 2.5  # ani değil, kademeli soğuma
    assert yeni["a"][i] < yeni["b"][i]  # modeller arası fark korunur
    assert yeni["a"][0] == 12.0


def test_mesaj_degerleri_risk_ciktisindan_gelir():
    sonuc = skor.olay_degerlendir(SAATLER, MODELLER, 2.0, "don", A)
    p = {k: (v.isoformat(timespec="minutes") if isinstance(v, datetime) else v) for k, v in sonuc["pencereler"][0].items()}
    sera = {"ad": "Sera 1", "urun": "domates", "ilce": "Kumluca"}
    m = bildirim.mesaj_olustur(sera, "don", p, temsili_esik=True)
    assert "Perşembe 15.01 02:00–07:00" in m and "Kumluca" in m and "domates" in m
    assert "1.2°C" in m and "uzman teyidi" in m
    assert "23:59" not in m and "Perşembe 15.01 00:00 itibarıyla" in m
    gec = bildirim.mesaj_olustur(sera, "don", p, simdi=datetime(2026, 1, 15, 1))
    assert "hemen hazır" in gec


def test_dummy_token_ile_gonderilmez(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "DUMMY")
    assert bildirim.telegram_gonder("123", "deneme") == "kuru_calisma"
    assert bildirim.telegram_gonder(None, "deneme") == "sohbet_yok"


def test_risk_modulu_geriye_uyumlu():
    risk.TEMKIN_PAYI = 1.0
    assert risk.risk_pencereleri(SAATLER, MODELLER, 2.0)[0].yon == "don"


def test_bulunma_eki():
    assert bildirim.bulunma_eki("Kumluca") == "Kumluca'daki"
    assert bildirim.bulunma_eki("Serik") == "Serik'teki"
    assert bildirim.bulunma_eki("Aksu") == "Aksu'daki"


def test_esik_durumlari(monkeypatch):
    from app import ayar
    u = {"esik_c": 0.0, "sicak_esik_c": 35.0, "kaynak": None, "uzman_teyidi": None}
    monkeypatch.setitem(ayar.AYAR["urunler"], "biber", u)
    assert ayar.esik_bilgisi("biber")["durum"] == "temsili"
    assert ayar.esik("biber", "don") == (float(ayar.AYAR["temsili_esik_c"]), True)
    u["kaynak"] = "Alata"
    assert ayar.esik_bilgisi("biber")["durum"] == "kaynakli"
    assert ayar.esik("biber", "don") == (0.0, True)            # değer kullanılır, teyitsiz işaretlenir
    u["uzman_teyidi"] = "Dr. X, 2026-11-12"
    assert ayar.esik("biber", "don") == (0.0, False) and ayar.esik("biber", "sicak") == (35.0, False)


def test_resmi_esikler_yuklu():
    from app import ayar
    assert ayar.esik_bilgisi("domates", "don")["deger"] == -2.0
    assert ayar.esik_bilgisi("salatalik", "sicak")["deger"] == 30.0
    # 11.11.2026: ziraat mühendisi üç ürünün eşiklerini onayladı → resmi kaynak + uzman teyidi
    assert all(ayar.esik_bilgisi(u, o)["durum"] == "teyitli" for u in ("domates", "biber", "salatalik")
               for o in ("don", "sicak"))
    assert ayar.esik("biber", "don") == (0.0, False)          # teyitli: mesajda "teyit bekliyor" notu yok


def test_gece_yarisini_gecen_pencerede_bitis_gunu_yazilir():
    assert bildirim.aralik("2026-11-17T02:00", "2026-11-17T10:00") == "Salı 17.11 02:00–10:00"
    assert bildirim.aralik("2026-11-11T21:00", "2026-11-12T10:00") == "Çarşamba 11.11 21:00 – Perşembe 12.11 10:00"


def test_demo_etiketi_ayarla_kapatilabilir(monkeypatch):
    sonuc = skor.olay_degerlendir(SAATLER, MODELLER, 2.0, "don", A)
    p = {k: (v.isoformat(timespec="minutes") if isinstance(v, datetime) else v) for k, v in sonuc["pencereler"][0].items()}
    sera = {"ad": "Sera 1", "urun": "domates", "ilce": "Kumluca"}
    monkeypatch.delenv("DEMO_ETIKETI", raising=False)
    assert "DEMO SENARYOSU" in bildirim.mesaj_olustur(sera, "don", p, senaryo="don")
    monkeypatch.setenv("DEMO_ETIKETI", "0")
    m = bildirim.mesaj_olustur(sera, "don", p, senaryo="don")
    assert "DEMO" not in m and m.startswith("⚠️")


def test_pilot_bolge_disindaki_serada_yer_adi_konumdan(monkeypatch):
    from app import hesaplama, yer_adi
    monkeypatch.setattr(yer_adi, "bul", lambda e, b: "Elazığ")
    assert hesaplama.bolge_ilcesi("Kumluca", 36.36, 30.28) == "Kumluca"
    assert hesaplama.bolge_ilcesi("Kumluca", 38.69, 39.17) == "Elazığ"
    assert bildirim.bulunma_eki("Elazığ") == "Elazığ'daki"
    monkeypatch.setattr(yer_adi, "bul", lambda e, b: None)            # internet yok
    assert hesaplama.bolge_ilcesi("Kumluca", 38.69, 39.17) is None
    assert hesaplama.bolge_ilcesi("Serik", 38.69, 39.17) == "Serik"       # elle verilen ilçeye dokunulmaz
    sonuc = skor.olay_degerlendir(SAATLER, MODELLER, 2.0, "don", A)
    p = {k: (v.isoformat(timespec="minutes") if isinstance(v, datetime) else v) for k, v in sonuc["pencereler"][0].items()}
    m = bildirim.mesaj_olustur({"ad": "Biber serası", "urun": "biber", "ilce": None}, "don", p)
    assert "arası biber seranızda (Biber serası)" in m and "Kumluca" not in m


def test_nominatim_adresinden_kisa_yer_adi():
    from app import yer_adi
    # Nominatim'in gerçek yanıtları (38.69, 39.17 ve 36.36, 30.29)
    assert yer_adi.adres_adi({"city": "Elâzığ Merkez", "city_district": "Çaydaçıra Mahallesi",
                              "province": "Elazığ"}) == "Elazığ"
    assert yer_adi.adres_adi({"town": "Kumluca", "province": "Antalya"}) == "Kumluca"
    assert yer_adi.adres_adi({"county": "Merkez", "province": "Elazığ"}) == "Elazığ"
    assert yer_adi.adres_adi({"town": "Kovancılar", "province": "Elazığ İli"}) == "Kovancılar"
    assert yer_adi.adres_adi({"state": "Elazığ"}) == "Elazığ"
    assert yer_adi.adres_adi({}) is None


def test_nominatim_hatasi_kisa_sure_yeniden_denenmez(monkeypatch):
    """Nominatim hata dönünce (429 vb.) her panel isteği sera başına yeniden beklemesin; süre dolunca tekrar dener."""
    from app import ag, yer_adi
    cagri = []

    def hatali_get(*a, **kw):
        cagri.append(1)
        raise yer_adi.httpx.HTTPError("429 Too Many Requests")

    monkeypatch.setattr(yer_adi, "_bellek", {})
    monkeypatch.setattr(yer_adi, "_hatali", {})
    monkeypatch.setattr(ag, "cevrimici", lambda *a, **kw: True)
    monkeypatch.setattr(yer_adi.httpx, "get", hatali_get)
    assert yer_adi.bul(38.69, 39.17) is None
    assert yer_adi.bul(38.69, 39.17) is None
    assert len(cagri) == 1                                   # ikinci istek ağa çıkmadı
    assert "38.69,39.17" not in yer_adi._bellek              # hata kalıcı önbelleğe yazılmadı
    yer_adi._hatali["38.69,39.17"] -= yer_adi.HATA_BEKLEME_SN + 1
    assert yer_adi.bul(38.69, 39.17) is None
    assert len(cagri) == 2                                   # bekleme bitince yeniden denendi
