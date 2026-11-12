from datetime import datetime

import pytest

from app import bildirim, uyari

SERA = {"ad": "Sera 2", "urun": "biber", "ilce": "Kumluca"}
P = {"baslangic": "2026-11-11T02:00", "bitis": "2026-11-11T06:00", "uc_deger_c": 0.4, "uc_saat": "2026-11-11T03:00",
     "hazirlik_saati": "2026-11-11T00:00", "guven": "yüksek", "seviye": "yüksek", "skor": 0.82, "model_sayisi": 3}
DOGRU = ("Kumluca biber seracılarının dikkatine! Çarşamba 02:00 - 06:00 arası düşük sıcaklık (0.4°C) nedeniyle "
         "don riski yüksek. En geç 00:00'a kadar ısıtmayı hazır bulundurun, örtü ve kapıları kontrol edin.")


@pytest.fixture(autouse=True)
def temiz(monkeypatch):
    bildirim._llm_onbellek.clear()
    bildirim._llm_isler.clear()
    monkeypatch.setenv("LLM_SAGLAYICI", "ollama")


def test_llm_metni_dogrulanir_ve_kod_ekleri_eklenir(monkeypatch):
    cagri = []
    monkeypatch.setattr(uyari, "ollama", lambda istem: cagri.append(istem) or DOGRU)
    u = bildirim.uyari_metni(SERA, "don", P, temsili_esik=True, simdi=datetime(2026, 11, 10, 20), sera_ici=True)
    assert u["kaynak"] == "dil_modeli" and len(cagri) == 1
    assert "Sera 2" in u["metin"] and DOGRU in u["metin"] and "risk skoru 0.82" in u["metin"] and "teyidi bekliyor" in u["metin"]
    assert "sera içi" in cagri[0] and "Hazırlık saati: 00:00" in cagri[0]
    bildirim.uyari_metni(dict(SERA, ad="Sera 5"), "don", P, simdi=datetime(2026, 11, 10, 20), sera_ici=True)
    assert len(cagri) == 1                                     # aynı pencere → önbellek


def test_uydurma_saat_uc_denemede_sablona_duser(monkeypatch):
    cagri = []
    monkeypatch.setattr(uyari, "ollama", lambda istem: cagri.append(1) or DOGRU.replace("02:00", "01:00"))
    u = bildirim.uyari_metni(SERA, "don", P, simdi=datetime(2026, 11, 10, 20))
    assert u["kaynak"] == "sablon" and len(cagri) == 3 and "02:00–06:00" in u["metin"]
    assert any("01:00" in s for d in u["denemeler"] for s in d.get("sorunlar", []))


def test_uydurma_sicaklik_reddedilir(monkeypatch):
    monkeypatch.setattr(uyari, "ollama", lambda istem: DOGRU.replace("0.4°C", "-1°C"))
    assert bildirim.uyari_metni(SERA, "don", P)["kaynak"] == "sablon"


def test_ollama_yoksa_sablon(monkeypatch):
    def hata(istem):
        raise ConnectionError("bağlanamadı")
    monkeypatch.setattr(uyari, "ollama", hata)
    u = bildirim.uyari_metni(SERA, "don", P)
    assert u["kaynak"] == "sablon" and u["metin"].startswith("⚠️")


def test_llm_kapaliysa_hic_cagrilmaz(monkeypatch):
    monkeypatch.delenv("LLM_SAGLAYICI")
    monkeypatch.setattr(uyari, "ollama", lambda istem: pytest.fail("çağrılmamalıydı"))
    assert bildirim.uyari_metni(SERA, "don", P)["kaynak"] == "sablon"


def test_hazirlik_gectiyse_istem_hemen_der():
    istem = uyari.sera_istemi("Kumluca", "biber", "don", P, False, hazirlik_gecti=True)
    assert "Hazırlık: hemen" in istem and "Hazırlık saati" not in istem and "dış sıcaklık" in istem


def test_yavas_model_uyariyi_bekletmez_metin_sonra_kullanilir(monkeypatch):
    """Model LLM_BEKLEME_SN içinde yetişmezse uyarı şablonla hemen gider; metin arka planda üretilir."""
    import threading
    import time
    kapi = threading.Event()
    monkeypatch.setenv("LLM_BEKLEME_SN", "0.2")
    monkeypatch.setattr(uyari, "ollama", lambda istem: kapi.wait(5) and DOGRU)
    bas = time.monotonic()
    u = bildirim.uyari_metni(SERA, "don", P)
    assert time.monotonic() - bas < 2
    assert u["kaynak"] == "sablon"
    kapi.set()
    for _ in range(50):
        if bildirim._llm_onbellek:
            break
        time.sleep(0.05)
    assert bildirim.uyari_metni(SERA, "don", P)["kaynak"] == "dil_modeli"


def test_bekleme_butcesi_sifirsa_hic_beklemez(monkeypatch):
    """Çalıştırma bütçesi bittiyse (bekleme ≤ 0) yavaş model hiç beklenmez."""
    import threading
    import time
    kapi = threading.Event()
    monkeypatch.setattr(uyari, "ollama", lambda istem: kapi.wait(5) and DOGRU)
    bas = time.monotonic()
    for _ in range(5):
        assert bildirim.uyari_metni(SERA, "don", P, bekleme=-1)["kaynak"] == "sablon"
    assert time.monotonic() - bas < 0.5
    kapi.set()
