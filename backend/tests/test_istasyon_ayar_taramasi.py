"""backtest/istasyon_ayar_taramasi.py: sayım mantığı ve önbellekten uçtan uca (ağ yok, yapay veri)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backtest"))
import istasyon_ayar_taramasi as tar  # noqa: E402

from app import risk  # noqa: E402


def _kis(bas="2024-12-01", gun=10, don_geceleri=(), yalanci_geceler=(), eksik_gece=None):
    """Saatlik tablo: gece 05:00'te istasyon ve tahminler iner. Don gecesi: hepsi < 2 °C.
    Yalancı gece: tek model 2,5 °C'ye iner (temkin payıyla uyarır), istasyon 2,6 °C ('yakın' yanlış alarm)."""
    zaman = pd.date_range(bas, periods=24 * gun, freq="h")
    temel = 10 - 6 * np.exp(-((zaman.hour.to_numpy() - 5) % 24) ** 2 / 8)       # gece ~4 °C
    t = pd.DataFrame({"zaman": zaman, "gozlem": temel})
    for m in ("ecmwf", "gfs", "icon"):
        for n in (1, 2, 3):
            t[f"{m}_d{n}"] = temel + 1.0
    sabah = lambda g: (t["zaman"] >= pd.Timestamp(g) + pd.Timedelta(hours=3)) & (t["zaman"] <= pd.Timestamp(g) + pd.Timedelta(hours=7))
    for g in don_geceleri:
        t.loc[sabah(g), "gozlem"] = 0.5
        for m in ("ecmwf", "gfs", "icon"):
            for n in (1, 2, 3):
                t.loc[sabah(g), f"{m}_d{n}"] = 0.8
    for g in yalanci_geceler:
        t.loc[sabah(g), "gozlem"] = 2.6
        for n in (1, 2, 3):
            t.loc[sabah(g), f"gfs_d{n}"] = 2.5
    if eksik_gece:
        t.loc[(t["zaman"] >= pd.Timestamp(eksik_gece) - pd.Timedelta(hours=12)) &
              (t["zaman"] < pd.Timestamp(eksik_gece) + pd.Timedelta(hours=12)), "gozlem"] = np.nan
    return t


def test_tek_model_yalanci_gece_en_az_iki_model_ile_susar():
    t = _kis(don_geceleri=("2024-12-04",), yalanci_geceler=("2024-12-07",))
    k = tar.gece_kayitlari(t, 1, None, 2.0)
    assert risk.EN_KISA_SURE == 1                                  # tarama global ayarı geri bırakır
    bugun = tar.say(k, tar.SIMDIKI, 2.0)
    assert (bugun["olay"], bugun["isabet"], bugun["yanlis"], bugun["yakin"]) == (1, 1, 1, 1)
    iki_model = tar.say(k, ("düşük", 1.0, 2, 1), 2.0)
    assert (iki_model["isabet"], iki_model["yanlis"]) == (1, 0)
    temkinsiz = tar.say(k, ("düşük", 0.0, 1, 1), 2.0)              # 2,5 °C, temkin olmadan 2 °C'nin altında değil
    assert (temkinsiz["isabet"], temkinsiz["yanlis"]) == (1, 0)


def test_istasyon_olcumu_eksik_gece_degerlendirilmez():
    t = _kis(don_geceleri=("2024-12-04",), eksik_gece="2024-12-04")
    k = tar.gece_kayitlari(t, 1, None, 2.0)
    assert pd.Timestamp("2024-12-04").date() not in {x["gece"] for x in k}
    assert tar.say(k, tar.SIMDIKI, 2.0)["olay"] == 0


def test_onbellekten_uctan_uca_rapor(tmp_path, monkeypatch):
    kislar = [(b, e, _kis(bas=b, don_geceleri=(d,), yalanci_geceler=(y,)))
              for b, e, d, y in [("2023-12-01", "2023-12-10", "2023-12-04", "2023-12-07"),
                                 ("2024-12-01", "2024-12-10", "2024-12-05", "2024-12-08")]]
    egit = pd.concat([k[2] for k in kislar]).rename(columns={"gozlem": "istasyon"})
    for m in ("ecmwf", "gfs", "icon"):
        egit[m] = egit[f"{m}_d1"]
    onbellek = tmp_path / "o.pkl"
    pd.to_pickle({"kislar": kislar, "egit": egit}, onbellek)
    monkeypatch.setattr(tar.it, "KISLAR", [(b, e) for b, e, _ in kislar])
    cikti = tmp_path / "rapor.md"
    assert tar.main(["--onbellek", str(onbellek), "--rapor", str(cikti)]) == 0
    metin = cikti.read_text(encoding="utf-8")
    assert "## Eşik 2 °C · Ham tahmin (canlıdaki) · 1 gün önce" in metin
    assert "| **bugünkü** düşük · 1 °C · 1 · 1 sa | 2 | 0 | 2 | 2 |" in metin
    assert "| düşük · 1 °C · 2 · 1 sa | 2 | 0 | 0 | 0 |" in metin
    assert "| **önlem kuralı** düşük · 0,5 °C · 2 · 1 sa | 2 | 0 | 0 | 0 |" in metin
    assert "Bugünkü ayarla yanlış alarm verilen geceler" in metin
