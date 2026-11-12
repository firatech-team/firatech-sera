from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from app import skor
from app.model import cikarim, egitim
from app.model import ozellikler as oz


def kucuk_tablo():
    zaman = pd.date_range("2026-01-01", periods=48, freq="h")
    t = np.r_[np.full(20, 10.0), np.full(4, -1.0), np.full(24, 10.0)]
    return pd.DataFrame({"zaman": zaman, "gozlem": t, "ecmwf": t + 0.5, "gfs": t - 0.5, "icon": t})


DINAMIK = {1: {"soguk_c": 0.0, "sicak_c": 30.0}}


def test_etiket_ileriye_bakar_ve_ufuk_dolmayan_saatler_bos():
    y = oz.etiket_uret(kucuk_tablo(), DINAMIK, "don", ufuk=24)
    assert y.iloc[0] == 1.0           # 20. saatteki soğuk, 0. saatin 24 saatlik ufkunda
    assert y.iloc[23] == 1.0 and y.iloc[24] == 0.0   # 23. saat hâlâ soğuk
    assert y.iloc[-1] != y.iloc[-1]   # NaN


def test_ozellikler_ileri_pencere_ve_belirsizlik():
    X = oz.ozellik_cikar(kucuk_tablo(), DINAMIK)
    assert X.loc[0, "ileri_min_24"] == -1.0
    assert X.loc[0, "ileri_min_3"] == 10.0
    assert X.loc[0, "t_std"] > 0
    assert X.loc[0, "dinamik_soguk_fark"] == -1.0
    assert list(X.columns) == oz.ozellik_adlari()


def test_eksik_model_ortalamayla_doldurulur():
    df = kucuk_tablo()
    df.loc[3, "gfs"] = np.nan
    X = oz.ozellik_cikar(df, DINAMIK)
    assert not X[["t_ecmwf", "t_gfs", "t_icon"]].isna().any().any()


@pytest.mark.parametrize("algoritma", ["lojistik", "lightgbm"])
def test_egitim_sentetik_veride_rastgeleden_iyi(algoritma):
    paket = egitim.egit(oz.sentetik_veri(gun=730), "don", algoritma, kaynak="sentetik")
    m = paket["metrikler"]
    assert 0 < m["pozitif_oran"] < 0.2
    assert m["kazanc"] > 3          # rastgele modelden belirgin iyi
    assert paket["ozellikler"] == oz.ozellik_adlari()


def test_cikarim_model_yoksa_none(tmp_path, monkeypatch):
    monkeypatch.setattr(cikarim, "MODEL_DIZINI", tmp_path)
    assert cikarim.olasilik([datetime(2026, 1, 1)], {"ecmwf": [1.0]}, "don", DINAMIK) is None


def test_cikarim_kayitli_modeli_kullanir(tmp_path, monkeypatch):
    paket = egitim.egit(oz.sentetik_veri(gun=400), "don", "lojistik", kaynak="sentetik")
    egitim.kaydet(paket, tmp_path, etkin=True)
    monkeypatch.setattr(cikarim, "MODEL_DIZINI", tmp_path)
    cikarim._onbellek.clear()
    saatler = [datetime(2026, 1, 14, 18) + timedelta(hours=i) for i in range(48)]
    soguk = {m: [1.0 - 0.1 * i % 5 for i in range(48)] for m in ("ecmwf", "gfs", "icon")}
    ilik = {m: [16.0] * 48 for m in ("ecmwf", "gfs", "icon")}
    p_soguk = cikarim.olasilik(saatler, soguk, "don", paket["dinamik"])
    p_ilik = cikarim.olasilik(saatler, ilik, "don", paket["dinamik"])
    assert len(p_soguk) == 48 and all(0 <= v <= 1 for v in p_soguk)
    assert np.mean(p_soguk) > np.mean(p_ilik)
    assert cikarim.durum()["don"]["algoritma"] == "lojistik"


def test_model_olasiligi_skora_katilir():
    saatler = [datetime(2026, 1, 14, 18) + timedelta(hours=i) for i in range(6)]
    modeller = {m: [4.0] * 6 for m in ("ecmwf", "gfs", "icon")}
    a = skor.SkorAyari()
    yok = skor.olay_degerlendir(saatler, modeller, 2.0, "don", a)
    yuksek = skor.olay_degerlendir(saatler, modeller, 2.0, "don", a, olasiliklar=[0.95] * 6)
    dusuk = skor.olay_degerlendir(saatler, modeller, 2.0, "don", a, olasiliklar=[0.0] * 6)
    assert dusuk["en_yuksek_skor"] < yok["en_yuksek_skor"] < yuksek["en_yuksek_skor"]
    assert yuksek["model_var"] and not yok["model_var"]


def test_cnn_egitimi():
    pytest.importorskip("torch")
    paket = egitim.egit(oz.sentetik_veri(gun=365), "don", "cnn", kaynak="sentetik")
    assert paket["metrikler"]["pr_auc"] == paket["metrikler"]["pr_auc"]  # NaN değil


def test_lightgbm_tekduzelik_egitimde_gorulmemis_soguk_geceyi_yakalar():
    """Ani ve sert soğuma eğitim dağılımı dışında kalsa bile don olasılığı yüksek çıkmalı."""
    paket = egitim.egit(oz.sentetik_veri(gun=1095), "don", "lightgbm", kaynak="sentetik")
    saatler = [datetime(2026, 11, 10) + timedelta(hours=i) for i in range(48)]
    t = [16.0] * 24 + [16.0, 12.0, 6.0, 1.0, -1.0, -1.0, 0.0, 4.0] + [12.0] * 16
    modeller = {m: list(t) for m in ("ecmwf", "gfs", "icon")}
    X = oz.ozellik_cikar(oz.tablo_olustur(saatler, modeller), paket["dinamik"])
    p = paket["model"].predict_proba(X.to_numpy(dtype=float))[:, 1]
    assert p[20:27].max() > 0.5


def test_tekduzelik_kisitlari():
    adlar = oz.ozellik_adlari()
    don, sicak = egitim.tekduzelik("don", adlar), egitim.tekduzelik("sicak", adlar)
    assert don[adlar.index("ileri_min_24")] == -1 and sicak[adlar.index("ileri_max_24")] == 1
    assert don[adlar.index("dinamik_soguk_fark")] == -1 and don[adlar.index("dinamik_sicak_fark")] == 0
    assert don[adlar.index("saat_sin")] == 0
