from datetime import datetime, timedelta

from app import dogrulama, risk, uyari

T0 = datetime(2026, 1, 14, 18)
SAATLER = [T0 + timedelta(hours=i) for i in range(16)]
MODELLER = {
    "ecmwf": [9.0, 8.1, 7.2, 6.4, 5.6, 4.9, 4.2, 3.6, 3.0, 1.9, 1.2, 1.6, 3.0, 4.4, 6.0, 7.6],
    "gfs":   [9.4, 8.5, 7.5, 6.6, 5.9, 5.1, 4.5, 3.8, 3.2, 2.2, 1.5, 1.9, 3.3, 4.7, 6.3, 7.9],
    "icon":  [8.7, 7.9, 7.0, 6.1, 5.3, 4.6, 3.9, 3.3, 2.7, 1.7, 1.0, 1.4, 2.8, 4.2, 5.8, 7.4],
}


def risk_sozlugu():
    p = risk.risk_pencereleri(SAATLER, MODELLER, 2.0)[0]
    return {
        "ilce": "Kumluca", "urun": "domates",
        "pencereler": [{
            "baslangic": p.baslangic.isoformat(timespec="minutes"),
            "bitis": p.bitis.isoformat(timespec="minutes"),
            "en_dusuk_c": p.en_dusuk,
            "en_dusuk_saat": p.en_dusuk_saat.isoformat(timespec="minutes"),
            "guven": p.guven,
            "hazirlik_saati": p.hazirlik_saati.isoformat(timespec="minutes"),
        }],
    }


def test_tek_pencere_ve_guven():
    pencereler = risk.risk_pencereleri(SAATLER, MODELLER, 2.0)
    assert len(pencereler) == 1
    p = pencereler[0]
    assert (p.baslangic.hour, p.bitis.hour) == (2, 7)
    assert p.guven == "yüksek" and p.model_sayisi == 3
    assert p.en_dusuk == 1.2


def test_risk_yoksa_pencere_yok():
    sicak = {ad: [t + 10 for t in d] for ad, d in MODELLER.items()}
    assert risk.risk_pencereleri(SAATLER, sicak, 2.0) == []


def test_pencere_ortasinda_tum_modeller_eksikken_coKmez():
    """Open-Meteo veri boşluğu: riskli saatler arasında tek saat her modelde None olabilir. Boşluk toleransı
    o saati pencereye katar; ortalama hesabında atlanmalı, yoksa 0'a bölme olur."""
    saatler = [datetime(2026, 1, 14, 2) + timedelta(hours=i) for i in range(3)]
    modeller = {"ecmwf": [-1.0, None, -1.0], "gfs": [-1.0, None, -1.0], "icon": [-1.0, None, -1.0]}
    pencereler = risk.risk_pencereleri(saatler, modeller, 2.0)
    assert len(pencereler) == 1 and pencereler[0].en_dusuk == -1.0


def test_sablon_mesaj_her_zaman_dogrulamayi_gecer():
    r = risk_sozlugu()
    gecerli, sorunlar = dogrulama.dogrula(uyari.sablon_mesaj(r), r)
    assert gecerli, sorunlar


def test_uydurma_saat_reddedilir():
    r = risk_sozlugu()
    mesaj = "Kumluca domates seralarında 03:00–07:00 arası don riski var, en düşük 1.2°C."
    gecerli, sorunlar = dogrulama.dogrula(mesaj, r)
    assert not gecerli
    assert any("03:00" in s for s in sorunlar)


def test_uydurma_sicaklik_reddedilir():
    r = risk_sozlugu()
    mesaj = "Kumluca domates seralarında 02:00–07:00 arası don riski var, en düşük -1.0°C."
    assert not dogrulama.dogrula(mesaj, r)[0]


def test_uc_denemeden_sonra_sablona_duser():
    r = risk_sozlugu()
    sonuc = dogrulama.dogrulanmis_uyari(r, lambda _: "Kumluca domates 05:00 riskli", uyari.sablon_mesaj)
    assert sonuc["kaynak"] == "sablon"
    assert len(sonuc["denemeler"]) == 3


def test_tarih_saat_sanilmaz():
    r = risk_sozlugu()
    mesaj = uyari.sablon_mesaj(r) + " (15.01 gecesi)"
    assert dogrulama.dogrula(mesaj, r)[0]


def test_derece_ile_yazilan_uydurma_sicaklik_yakalanir():
    r = risk_sozlugu()
    mesaj = "Kumluca domates seralarında 02:00–07:00 arası sıcaklık 0 dereceye düşebilir."
    assert not dogrulama.dogrula(mesaj, r)[0]
