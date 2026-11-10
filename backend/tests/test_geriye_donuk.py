import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backtest"))

from app import geriye_donuk as gd  # noqa: E402
from calistir import sentetik_tablo  # noqa: E402


def test_don_gecesi_onceden_uyarilir():
    r = gd.gece_testi(sentetik_tablo("2026-01-15"), "2026-01-15", 2.0, uyari_seviyesi="yüksek")
    assert r["gercek"] is not None and r["gercek"]["uc_deger_c"] < 0
    assert r["ilk_uyari_gun_once"] is not None and r["ilk_uyari_gun_once"] >= 1
    assert all(s["zaman_isabeti"] for s in r["satirlar"] if s["uyarir"])


def test_olay_olmayan_gecede_uyari_yok():
    r = gd.gece_testi(sentetik_tablo("2026-01-15"), "2026-01-13", 2.0, uyari_seviyesi="yüksek")
    assert r["gercek"] is None and r["ilk_uyari_gun_once"] is None
    assert "doğru sessizlik" in r["ozet"]


def test_donem_sayaclari():
    d = gd.donem_testi(sentetik_tablo("2026-01-15"), 2.0, gun_once=1, uyari_seviyesi="yüksek")
    assert d["isabet"] == 1 and d["kacirma"] == 0 and d["yanlis_alarm"] == 0
    assert d["pod"] == 1.0


def test_varsayilan_olcut_canli_bildirim_kuraliyla_ayni():
    """Canlı sistem her risk penceresini bildirir (bildirim.en_dusuk_seviye); test de aynı ölçütle sayar.
    Daha düşük ölçüt hiçbir uyarıyı kaçırmaz ama yanlış alarm artabilir."""
    t = sentetik_tablo("2026-01-15")
    assert gd.donem_testi(t, 2.0, gun_once=1)["uyari_seviyesi"] == gd.canli_uyari_seviyesi()
    dusuk = gd.donem_testi(t, 2.0, gun_once=1, uyari_seviyesi="düşük")
    yuksek = gd.donem_testi(t, 2.0, gun_once=1, uyari_seviyesi="yüksek")
    assert dusuk["isabet"] >= yuksek["isabet"] and dusuk["yanlis_alarm"] >= yuksek["yanlis_alarm"]


def test_en_son_tahmin_saat_olarak_yazilmaz():
    assert "0 saat" not in gd.ne_zaman(0) and "72 saat" in gd.ne_zaman(3)


def test_duzeltme_sizinti_kontrolu():
    import pandas as pd
    from calistir import sizinti_yok
    t = pd.DataFrame({"zaman": pd.date_range("2025-02-10", "2025-03-05 23:00", freq="h")})
    assert sizinti_yok({"haric": "2025-02-01:2025-03-31"}, t)
    assert not sizinti_yok({"haric": None}, t) and not sizinti_yok({}, t)
    assert not sizinti_yok({"haric": "2025-02-15:2025-03-31"}, t)
