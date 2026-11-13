"""İki kademeli uyarı (#4): önlem / takip ayrımı, mesaj metni ve geriye dönük testle tutarlılık."""
import sys
from datetime import datetime, timedelta
from pathlib import Path

from app import bildirim, geriye_donuk as gd, risk, skor

SAATLER = [datetime(2026, 1, 14, 18) + timedelta(hours=i) for i in range(16)]


def _seri(gece_degeri, ilik=10.0):
    """22:00–03:00 arası gece_degeri, diğer saatler ılık."""
    return [gece_degeri if 4 <= i < 10 else ilik for i in range(len(SAATLER))]


def test_onlem_icin_iki_model_dar_payla_esigi_asmali():
    esik = 2.0
    tek = {"ecmwf": _seri(10), "gfs": _seri(2.3), "icon": _seri(10)}            # yalnız temkin 1 °C ile riskli
    assert risk.risk_pencereleri(SAATLER, tek, esik, temkin=1.0)
    assert risk.onlem_pencereleri(SAATLER, tek, esik) == []
    iki_genis = {"ecmwf": _seri(2.8), "gfs": _seri(2.8), "icon": _seri(10)}     # 2 model, ama 2,5 °C'nin üstünde
    assert risk.onlem_pencereleri(SAATLER, iki_genis, esik) == []
    iki_dar = {"ecmwf": _seri(2.4), "gfs": _seri(2.2), "icon": _seri(10)}       # 2 model 2,5 °C'nin altında
    assert len(risk.onlem_pencereleri(SAATLER, iki_dar, esik)) == 1
    tek_veri = {"ecmwf": [None] * 16, "gfs": _seri(2.2), "icon": [None] * 16}   # verisi olan tek model yeter
    assert len(risk.onlem_pencereleri(SAATLER, tek_veri, esik)) == 1
    assert risk.TEMKIN_PAYI == 1.0                                                # modül ayarı değişmez


def test_olay_degerlendir_pencereye_kademe_yazar_ve_sicakta_da_calisir():
    a = skor.SkorAyari()
    takip = skor.olay_degerlendir(SAATLER, {"ecmwf": _seri(10), "gfs": _seri(2.3), "icon": _seri(10)}, 2.0, "don", a)
    onlem = skor.olay_degerlendir(SAATLER, {"ecmwf": _seri(1.0), "gfs": _seri(1.5), "icon": _seri(10)}, 2.0, "don", a)
    assert [p["kademe"] for p in takip["pencereler"]] == ["takip"]
    assert [p["kademe"] for p in onlem["pencereler"]] == ["onlem"]
    sicak = skor.olay_degerlendir(SAATLER, {m: _seri(37.0, 20.0) for m in ("ecmwf", "gfs", "icon")}, 35.0, "sicak", a)
    assert [p["kademe"] for p in sicak["pencereler"]] == ["onlem"]


def test_yaml_ayari_okunur():
    a = skor.SkorAyari.yamldan({"ayarlar": {"temkin_payi_c": 1.0},
                                "bildirim": {"onlem": {"temkin_payi_c": 0.3, "en_az_model": 3}}})
    assert (a.onlem_temkin_payi_c, a.onlem_en_az_model) == (0.3, 3)
    assert (skor.SkorAyari.yamldan({"ayarlar": {"temkin_payi_c": 1.0}}).onlem_en_az_model) == 2


PENCERE = {"baslangic": "2026-01-15T02:00", "bitis": "2026-01-15T06:00", "uc_deger_c": 1.2,
           "uc_saat": "2026-01-15T04:00", "model_sayisi": 1, "guven": "düşük", "skor": 0.31, "seviye": "orta",
           "hazirlik_saati": "2026-01-15T00:00", "kademe": "takip"}
SERA = {"ad": "Sera 3", "urun": "domates", "ilce": "Kumluca"}


def test_takip_mesaji_onlem_istemez_onlem_mesaji_ister():
    t = bildirim.mesaj_olustur(SERA, "don", PENCERE)
    assert t.startswith("👀 Takip edin:") and "önlem gerekmiyor" in t and "Önlem alın:" not in t
    assert "02:00–06:00" in t and "1.2°C" in t and "güven düşük" in t
    o = bildirim.mesaj_olustur(SERA, "don", {**PENCERE, "kademe": "onlem", "model_sayisi": 3, "guven": "yüksek"})
    assert o.startswith("⚠️ ") and "Önlem alın: ısıtmayı" in o and "Takip" not in o
    eski = {k: v for k, v in PENCERE.items() if k != "kademe"}                   # kademesiz eski pencere → önlem
    assert "Önlem alın:" in bildirim.mesaj_olustur(SERA, "don", eski)


def test_takip_notu_icin_dil_modeli_cagrilmaz(monkeypatch):
    from app import uyari
    monkeypatch.setenv("LLM_SAGLAYICI", "ollama")
    cagri = []
    monkeypatch.setattr(uyari, "llm_cagir", lambda istem: cagri.append(istem) or "")
    u = bildirim.uyari_metni(SERA, "don", PENCERE, bekleme=0)
    assert u["kaynak"] == "sablon" and u["metin"].startswith("👀 Takip edin") and cagri == []


def test_geriye_donuk_onlem_kademesi_tarama_kuraliyla_ayni():
    """donem_testi(kademe="onlem") ile istasyon taramasındaki 'düşük · 0,5 °C · 2 model · 1 sa' aynı sayıyı verir."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backtest"))
    import istasyon_ayar_taramasi as tar
    from tests.test_istasyon_ayar_taramasi import _kis
    t = _kis(gun=12, don_geceleri=("2024-12-04", "2024-12-09"), yalanci_geceler=("2024-12-06", "2024-12-07"))
    for gun in (1, 3):
        d = gd.donem_testi(t, 2.0, "don", gun_once=gun, kademe="onlem")
        k = tar.say(tar.gece_kayitlari(t, gun, None, 2.0), ("düşük", 0.5, 2, 1), 2.0)
        assert (d["isabet"], d["kacirma"], d["yanlis_alarm"]) == (k["isabet"], k["kacirma"], k["yanlis"])
        tum = gd.donem_testi(t, 2.0, "don", gun_once=gun)                          # takip + önlem
        assert (tum["isabet"], tum["yanlis_alarm"]) == (2, 2) and (d["isabet"], d["yanlis_alarm"]) == (2, 0)


def _durum_okumali(ic=8.0):
    from app import aksiyon
    simdi = datetime(2026, 1, 15, 3, 0)
    d = aksiyon.Durum(otomatik_mod=True, son_okuma={"ic_sicaklik_c": ic}, son_okuma_zamani=simdi)
    return d, simdi


def test_isitici_olcume_gore_acilir_pencere_tek_basina_acmaz():
    """Isıtıcıyı ölçüm açar. Önlem penceresi içeri ılıkken tek başına açmaz (eskiden açıp hemen kapatıp 15 dk'da
    bir yineliyordu); pencere yalnızca "hazır" gerekçesi düşer. Açılış payı: eşiğin üstünde."""
    from app import aksiyon
    pencere = {"baslangic": "2026-01-15T02:00", "bitis": "2026-01-15T06:00", "guven": "yüksek", "kademe": "onlem"}
    d, simdi = _durum_okumali(ic=8.0)                                             # önlem penceresi, içerisi ılık
    assert aksiyon.isitici_karari(d, {"pencereler": [pencere]}, 2.0, simdi, 3.0) == "kapali"
    assert any("hazır" in g for g in d.gerekceler)
    d, simdi = _durum_okumali(ic=4.0)                                             # eşik 2 + pay 3 = 5 °C altı → açılır
    assert aksiyon.isitici_karari(d, {"pencereler": [pencere]}, 2.0, simdi, 3.0) == "acik"
    d, simdi = _durum_okumali(ic=6.0)                                             # 5 °C üstü → açılmaz
    assert aksiyon.isitici_karari(d, {"pencereler": [pencere]}, 2.0, simdi, 3.0) == "kapali"


def test_isitici_acilis_payi_hasar_esiginin_ustunde():
    """Domateste eşik −2 °C (hasar). Otomatik modda pay 3 → +1 °C'de açılır, +3 °C'de kapanır; hasardan önce.
    Otomatik mod kapalıyken son çare: ancak hasar eşiğinde açılır."""
    from app import aksiyon
    assert aksiyon.isitici_esikleri(-2.0, 3.0, True) == (1.0, 3.0)
    assert aksiyon.isitici_esikleri(-2.0, 3.0, False) == (-2.0, 0.0)
    d, simdi = _durum_okumali(ic=0.5)                                             # +1 °C altında
    assert aksiyon.isitici_karari(d, {"pencereler": []}, -2.0, simdi, 3.0) == "acik"
    d, simdi = _durum_okumali(ic=0.5); d.otomatik_mod = False                     # otomatik kapalı: −2 beklenir
    assert aksiyon.isitici_karari(d, {"pencereler": []}, -2.0, simdi, 3.0) == "kapali"


def test_tek_konumlu_hesap_da_kademe_yazar(monkeypatch, tmp_path):
    from app import main, veri
    monkeypatch.setenv("VERI_DIZINI", str(tmp_path))
    monkeypatch.delenv("LLM_SAGLAYICI", raising=False)
    saatler = [datetime(2026, 1, 14, 18) + timedelta(hours=i) for i in range(16)]
    monkeypatch.setattr(veri, "tahmin_cek", lambda *a, **k: {
        "saatler": saatler, "kaynak": "canli", "uyarilar": [],
        "modeller": {"ecmwf": _seri(10), "gfs": _seri(-1.2), "icon": _seri(10)}})   # domates −2: takip
    r = main.calistir("domates")["risk"]
    assert [p["kademe"] for p in r["pencereler"]] == ["takip"]


def test_onlem_en_kisa_sure_ayarlanabilir():
    """Tek saatlik dar-pay aşımı: süre 1 saatse önlem, 2 saatse takip. Yaml'dan okunur."""
    tek_saat = {m: [2.2 if i == 6 else 10.0 for i in range(16)] for m in ("ecmwf", "gfs")} | {"icon": _seri(10)}
    assert len(risk.onlem_pencereleri(SAATLER, tek_saat, 2.0)) == 1
    assert risk.onlem_pencereleri(SAATLER, tek_saat, 2.0, en_kisa_sure=2) == []
    a = skor.SkorAyari.yamldan({"ayarlar": {"temkin_payi_c": 1.0}, "bildirim": {"onlem": {"en_kisa_sure_saat": 2}}})
    assert a.onlem_en_kisa_sure_saat == 2
    assert [p["kademe"] for p in skor.olay_degerlendir(SAATLER, tek_saat, 2.0, "don", a)["pencereler"]] == ["takip"]
    assert risk.EN_KISA_SURE == 1


def test_sicak_takip_notunda_yukselmiyor_yazar():
    from datetime import datetime, timedelta
    from app import bildirim
    t = datetime(2026, 7, 15, 13)
    p = {"baslangic": t.isoformat(), "bitis": (t + timedelta(hours=3)).isoformat(), "seviye": "düşük", "skor": 0.3,
         "uc_deger_c": 34.2, "uc_saat": (t + timedelta(hours=1)).isoformat(), "model_sayisi": 1, "guven": "düşük",
         "hazirlik_saati": (t - timedelta(hours=2)).isoformat(), "kademe": "takip"}
    m = bildirim.mesaj_olustur({"ad": "Sera 1", "urun": "domates", "ilce": "Kumluca"}, "sicak", p)
    assert "yükselmiyor" in m and "düşmüyor" not in m


def test_takip_notu_en_fazla_3_gun_sonrasi_onlem_sinirsiz():
    """#4: 6 gün sonrası için tek modelin gördüğü düşüş not olarak gitmez; önlem penceresi her zaman kalır.
    simdi verilmeyen geriye dönük değerlendirme etkilenmez."""
    a = skor.SkorAyari()
    simdi = SAATLER[0] - timedelta(days=6)                  # pencere ~6 gün sonra
    tek = {"ecmwf": _seri(10), "gfs": _seri(2.3), "icon": _seri(10)}
    iki = {"ecmwf": _seri(1.0), "gfs": _seri(1.5), "icon": _seri(10)}
    assert skor.olay_degerlendir(SAATLER, tek, 2.0, "don", a, simdi=simdi)["pencereler"] == []
    assert [p["kademe"] for p in skor.olay_degerlendir(SAATLER, iki, 2.0, "don", a, simdi=simdi)["pencereler"]] == ["onlem"]
    yakin = SAATLER[0] - timedelta(days=2)                  # 2 gün sonra: takip notu gider
    assert [p["kademe"] for p in skor.olay_degerlendir(SAATLER, tek, 2.0, "don", a, simdi=yakin)["pencereler"]] == ["takip"]
    assert [p["kademe"] for p in skor.olay_degerlendir(SAATLER, tek, 2.0, "don", a)["pencereler"]] == ["takip"]
    assert skor.SkorAyari.yamldan({"ayarlar": {"temkin_payi_c": 1.0}, "bildirim": {"takip_en_fazla_gun": 5}}).takip_en_fazla_gun == 5
