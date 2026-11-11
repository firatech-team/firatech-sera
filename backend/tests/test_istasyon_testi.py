"""backtest/istasyon_testi.py: önbellek (internetsiz tekrar) ve önlem kademesi raporu; ağ taklit edilir."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backtest"))
import istasyon_testi as it  # noqa: E402

from tests.test_istasyon_ayar_taramasi import _kis  # noqa: E402


def test_ikinci_calistirma_onbellekten_ve_ayni_rapor(tmp_path, monkeypatch):
    t = _kis(gun=10, don_geceleri=("2024-12-04",), yalanci_geceler=("2024-12-07",))
    egit = t.copy()
    for m in ("ecmwf", "gfs", "icon"):
        egit[m] = egit[f"{m}_d1"]
    egit["analiz"] = egit["gozlem"]
    cagri = []
    monkeypatch.setattr(it, "KISLAR", [("2024-12-01", "2024-12-10")])
    monkeypatch.setattr(it, "istasyon_indir", lambda *a: cagri.append("i") or t.set_index("zaman")["gozlem"])
    monkeypatch.setattr(it, "egitim_indir", lambda *a: cagri.append("e") or egit[["zaman", "ecmwf", "gfs", "icon", "analiz"]].copy())
    monkeypatch.setattr(it, "onceki_indir", lambda *a: cagri.append("o") or t.drop(columns=["gozlem"]).copy())
    ob = tmp_path / "o.pkl"
    assert it.main(["--rapor", str(tmp_path / "r1.md"), "--onbellek", str(ob)]) == 0
    assert len(cagri) == 3 and ob.exists()
    assert it.main(["--rapor", str(tmp_path / "r2.md"), "--onbellek", str(ob)]) == 0
    assert len(cagri) == 3                                                    # internete çıkılmadı
    r1 = (tmp_path / "r1.md").read_text(encoding="utf-8")
    assert r1 == (tmp_path / "r2.md").read_text(encoding="utf-8")
    assert 'yalnız "önlem alın" uyarısı' in r1
    monkeypatch.setattr(it, "KISLAR", [("2023-12-01", "2023-12-10")])          # kışlar değişti → önbellek geçersiz
    it.main(["--rapor", str(tmp_path / "r3.md"), "--onbellek", str(ob)])
    assert len(cagri) == 6


def _yaz(bas="2024-07-01", gun=10, sicak_gunler=(), yalanci_gunler=()):
    """Saatlik tablo: gündüz 14:00'te ~33 °C. Sıcak gün: istasyon 36, tüm modeller 36,5 °C (12–16).
    Yalancı gün: tek model 34,5 °C (temkin 1 °C ile 35 eşiğine yakın → takip), istasyon 34,6 ('yakın')."""
    import numpy as np
    import pandas as pd
    zaman = pd.date_range(bas, periods=24 * gun, freq="h")
    temel = 25 + 8 * np.cos((zaman.hour.to_numpy() - 14) / 24 * 2 * np.pi)
    t = pd.DataFrame({"zaman": zaman, "gozlem": temel})
    for m in ("ecmwf", "gfs", "icon"):
        for n in (1, 2, 3):
            t[f"{m}_d{n}"] = temel - 0.5
    ogle = lambda g: (t["zaman"] >= pd.Timestamp(g) + pd.Timedelta(hours=12)) & (t["zaman"] <= pd.Timestamp(g) + pd.Timedelta(hours=16))
    for g in sicak_gunler:
        t.loc[ogle(g), "gozlem"] = 36.0
        for m in ("ecmwf", "gfs", "icon"):
            for n in (1, 2, 3):
                t.loc[ogle(g), f"{m}_d{n}"] = 36.5
    for g in yalanci_gunler:
        t.loc[ogle(g), "gozlem"] = 34.6
        for n in (1, 2, 3):
            t.loc[ogle(g), f"icon_d{n}"] = 34.5
    return t


def test_sicak_tarama_ve_geriye_donuk_onlem_kurali_ayni():
    import istasyon_ayar_taramasi as tar

    from app import geriye_donuk as gd
    t = _yaz(sicak_gunler=("2024-07-04",), yalanci_gunler=("2024-07-07",))
    k = tar.gece_kayitlari(t, 1, None, 35.0, "sicak")
    bugun = tar.say(k, tar.SIMDIKI, 35.0, "sicak")
    onlem = tar.say(k, ("düşük", 0.5, 2, 1), 35.0, "sicak")
    assert (bugun["olay"], bugun["isabet"], bugun["yanlis"], bugun["yakin"]) == (1, 1, 1, 1)
    assert (onlem["isabet"], onlem["yanlis"]) == (1, 0)
    d = gd.donem_testi(t, 35.0, "sicak", gun_once=1, kademe="onlem")
    assert (d["isabet"], d["kacirma"], d["yanlis_alarm"]) == (onlem["isabet"], onlem["kacirma"], onlem["yanlis"])
    tum = gd.donem_testi(t, 35.0, "sicak", gun_once=1)
    assert (tum["isabet"], tum["yanlis_alarm"]) == (bugun["isabet"], bugun["yanlis"])


def test_sicak_raporu(tmp_path, monkeypatch):
    t = _yaz(sicak_gunler=("2024-07-04",), yalanci_gunler=("2024-07-07",))
    egit = t.copy()
    for m in ("ecmwf", "gfs", "icon"):
        egit[m] = egit[f"{m}_d1"]
    egit["analiz"] = egit["gozlem"]
    monkeypatch.setattr(it, "YAZLAR", [("2024-07-01", "2024-07-10")])
    monkeypatch.setattr(it, "istasyon_indir", lambda *a: t.set_index("zaman")["gozlem"])
    monkeypatch.setattr(it, "egitim_indir", lambda *a: egit[["zaman", "ecmwf", "gfs", "icon", "analiz"]].copy())
    monkeypatch.setattr(it, "onceki_indir", lambda *a: t.drop(columns=["gozlem"]).copy())
    r = tmp_path / "s.md"
    assert it.main(["--olay", "sicak", "--rapor", str(r), "--onbellek", str(tmp_path / "s.pkl")]) == 0
    metin = r.read_text(encoding="utf-8")
    assert "aşırı sıcak" in metin and "gündüz maksimumu" in metin and "Olay günü" in metin
    assert "## Eşik 35 °C — her bildirim" in metin and "## Eşik 30 °C — yalnız" in metin
    assert "| Ham tahmin | 1 | 1 | 1 | 0 | 1 |" in metin                    # her bildirim: 1 yanlış alarm
    assert metin.split("## Eşik 35 °C — yalnız")[1].split("##")[0].count("| Ham tahmin | 1 | 1 | 1 | 0 | 0 |") == 1
