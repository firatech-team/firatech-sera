import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backtest"))

from app import geriye_donuk as gd  # noqa: E402
from calistir import sentetik_tablo  # noqa: E402


def test_don_gecesi_onceden_uyarilir():
    r = gd.gece_testi(sentetik_tablo("2026-01-15"), "2026-01-15", 2.0)
    assert r["gercek"] is not None and r["gercek"]["uc_deger_c"] < 0
    assert r["ilk_uyari_gun_once"] is not None and r["ilk_uyari_gun_once"] >= 1
    assert all(s["zaman_isabeti"] for s in r["satirlar"] if s["uyarir"])


def test_olay_olmayan_gecede_uyari_yok():
    r = gd.gece_testi(sentetik_tablo("2026-01-15"), "2026-01-13", 2.0)
    assert r["gercek"] is None and r["ilk_uyari_gun_once"] is None
    assert "doğru sessizlik" in r["ozet"]


def test_donem_sayaclari():
    d = gd.donem_testi(sentetik_tablo("2026-01-15"), 2.0, gun_once=1)
    assert d["isabet"] == 1 and d["kacirma"] == 0 and d["yanlis_alarm"] == 0
    assert d["pod"] == 1.0
