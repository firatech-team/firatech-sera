import json
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from app.model import duzeltme as mos


def tablo_df():
    zaman = pd.date_range("2024-01-01", periods=24 * 120, freq="h")
    gece = zaman.hour < 7
    gozlem = np.where(gece, 1.0, 12.0)
    return pd.DataFrame({"zaman": zaman, "gozlem": gozlem,
                         "ecmwf": gozlem + np.where(gece, 6.0, 0.0),   # gece 6 °C sıcak
                         "gfs": gozlem + 1.0, "icon": gozlem})


def test_gece_sapmasi_ogrenilir_ve_cikarilir():
    df = tablo_df()
    t = mos.ogren(df)
    assert t["ecmwf"]["saat"][3] == 6.0 and t["ecmwf"]["saat"][13] == 0.0
    r = mos.degerlendir(df, t)
    assert r["ecmwf"]["gece_sapma_once"] == 6.0 and abs(r["ecmwf"]["gece_sapma_sonra"]) < 1e-6
    assert r["gfs"]["mae_sonra"] < r["gfs"]["mae_once"]


def test_json_gidis_donus_sonrasi_ayni_sonuc():
    t = json.loads(json.dumps(mos.ogren(tablo_df())))
    s = [datetime(2026, 2, 1, 3), datetime(2026, 2, 1, 13)]
    d = mos.uygula(s, {"ecmwf": [7.0, 12.0], "x": [5.0, None]}, t)
    assert d["ecmwf"] == [1.0, 12.0] and d["x"] == [5.0, None]


def test_tablo_yoksa_degismez():
    m = {"ecmwf": [1.0]}
    assert mos.uygula([datetime(2026, 1, 1)], m, None) is m


def test_backtest_duzeltmeyle_kacirilan_geceyi_yakalar():
    from app import geriye_donuk as gd
    g = pd.Timestamp("2025-02-13")
    zaman = pd.date_range(g - pd.Timedelta(days=2), g + pd.Timedelta(days=2), freq="h", inclusive="left")
    gozlem = np.where((zaman.hour < 7), -1.5, 10.0)
    df = pd.DataFrame({"zaman": zaman, "gozlem": gozlem})
    for m in ("ecmwf", "gfs", "icon"):
        for n in range(4):
            df[f"{m}_d{n}"] = gozlem + np.where(zaman.hour < 7, 6.0, 0.0)
    t = {m: {"saat": {h: (6.0 if h < 7 else 0.0) for h in range(24)}, "ay_saat": {}} for m in ("ecmwf", "gfs", "icon")}
    ham = gd.gece_testi(df, "2025-02-13", 2.0)
    duz = gd.gece_testi(df, "2025-02-13", 2.0, duzeltme=t)
    assert ham["ilk_uyari_gun_once"] is None and duz["ilk_uyari_gun_once"] == 3
