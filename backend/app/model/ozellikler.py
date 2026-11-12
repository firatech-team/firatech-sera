"""Özellik çıkarımı ve etiketleme (makaledeki kurulum: 24 saat ufukta ekstrem olay sınıflandırması).

Girdi: saatlik, çok modelli tahmin tablosu (sütunlar: zaman, ecmwf, gfs, icon, ...; isteğe bağlı gozlem).
Çıktı: her saat için özellik satırı. Aynı fonksiyon hem eğitimde hem canlı çıkarımda kullanılır,
böylece eğitim–servis farkı (training/serving skew) oluşmaz.

Etiket (eğitim için): t anından sonraki `ufuk` saat içinde gözlenen sıcaklık
    don  : ayın 1. yüzdeliğinin altına iner mi?
    sicak: ayın 99. yüzdeliğinin üstüne çıkar mı?
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MODEL_SUTUNLARI = ("ecmwf", "gfs", "icon")
UFUK_SAAT = 24
PENCERELER = (3, 6, 12, 24)


def tablo_olustur(saatler, modeller: dict[str, list]) -> pd.DataFrame:
    """veri.tahmin_cek çıktısını DataFrame'e çevirir."""
    df = pd.DataFrame({"zaman": pd.to_datetime(saatler)})
    for ad in MODEL_SUTUNLARI:
        df[ad] = pd.to_numeric(pd.Series(modeller.get(ad, [np.nan] * len(df))), errors="coerce").to_numpy()
    return df


def ozellik_cikar(df: pd.DataFrame, dinamik: dict[int, dict] | None = None) -> pd.DataFrame:
    """Saat başına özellikler. Eksik model değerleri model ortalamasıyla doldurulur.

    Ürün eşiği bilerek özellik değildir: model iklimsel ekstremi öğrenir, ürün eşiği skor adımında birleşir.
    """
    d = df.sort_values("zaman").reset_index(drop=True).copy()
    modeller = [m for m in MODEL_SUTUNLARI if m in d]
    m = d[modeller].astype(float)
    ort = m.mean(axis=1)
    m = m.apply(lambda s: s.fillna(ort))
    X = pd.DataFrame(index=d.index)
    for ad in modeller:
        X[f"t_{ad}"] = m[ad]
    X["t_ort"] = ort
    X["t_std"] = m.std(axis=1).fillna(0.0)          # modeller arası belirsizlik
    X["t_min"] = m.min(axis=1)
    X["t_max"] = m.max(axis=1)
    ileri = ort[::-1]
    for w in PENCERELER:
        # t'den itibaren önümüzdeki w saatin uç değerleri (ileriye bakan pencere)
        X[f"ileri_min_{w}"] = ileri.rolling(w, min_periods=1).min()[::-1].to_numpy()
        X[f"ileri_max_{w}"] = ileri.rolling(w, min_periods=1).max()[::-1].to_numpy()
    X["egilim_3"] = ort.diff(3).fillna(0.0)
    X["egilim_6"] = ort.diff(6).fillna(0.0)
    X["gunluk_genlik"] = X["ileri_max_24"] - X["ileri_min_24"]
    saat = d["zaman"].dt.hour
    ay = d["zaman"].dt.month
    X["saat_sin"], X["saat_cos"] = np.sin(2 * np.pi * saat / 24), np.cos(2 * np.pi * saat / 24)
    X["ay_sin"], X["ay_cos"] = np.sin(2 * np.pi * ay / 12), np.cos(2 * np.pi * ay / 12)
    if dinamik:
        p_soguk = ay.map(lambda a: dinamik.get(a, {}).get("soguk_c", np.nan)).astype(float)
        p_sicak = ay.map(lambda a: dinamik.get(a, {}).get("sicak_c", np.nan)).astype(float)
        X["dinamik_soguk_fark"] = X["ileri_min_24"] - p_soguk
        X["dinamik_sicak_fark"] = p_sicak - X["ileri_max_24"]
    else:
        X["dinamik_soguk_fark"] = np.nan
        X["dinamik_sicak_fark"] = np.nan
    return X


def ozellik_adlari() -> list[str]:
    ornek = pd.DataFrame({"zaman": pd.date_range("2026-01-01", periods=2, freq="h"),
                          **{m: [1.0, 2.0] for m in MODEL_SUTUNLARI}})
    return list(ozellik_cikar(ornek, {1: {"soguk_c": 0, "sicak_c": 30}}).columns)


def etiket_uret(df: pd.DataFrame, dinamik: dict[int, dict], olay: str, ufuk: int = UFUK_SAAT) -> pd.Series:
    """Gözlem sütunundan (gozlem) 0/1 etiket. Ufuk dolmayan son saatler NaN kalır."""
    d = df.sort_values("zaman").reset_index(drop=True)
    g = d["gozlem"].astype(float)
    ileri = g[::-1].rolling(ufuk, min_periods=ufuk)
    uc = (ileri.min() if olay == "don" else ileri.max())[::-1].reset_index(drop=True)
    ay = d["zaman"].dt.month
    if olay == "don":
        esik = ay.map(lambda a: dinamik[a]["soguk_c"]).astype(float)
        y = (uc <= esik).astype(float)
    else:
        esik = ay.map(lambda a: dinamik[a]["sicak_c"]).astype(float)
        y = (uc >= esik).astype(float)
    y[uc.isna()] = np.nan
    return y


def sentetik_veri(gun: int = 1460, baslangic: str = "2021-01-01", tohum: int = 7) -> pd.DataFrame:
    """SENTETİK, Kumluca benzeri iklimle saatlik gözlem + 3 model tahmini.

    Yalnızca eğitim boru hattını ve testleri çalıştırmak içindir; buradan çıkan metrikler
    gerçek başarı değildir. Gerçek eğitim için `veri_hazirla.py` ile Open-Meteo verisi kullanılır.
    """
    r = np.random.default_rng(tohum)
    zaman = pd.date_range(baslangic, periods=gun * 24, freq="h")
    gun_no = zaman.dayofyear.to_numpy()
    saat = zaman.hour.to_numpy()
    mevsim = 19 - 8.5 * np.cos(2 * np.pi * (gun_no - 20) / 365)          # ocak ~10.5, temmuz ~27.5
    gunici = 5.5 * np.sin(2 * np.pi * (saat - 9) / 24)
    # sinoptik anomali: birkaç günlük kalıcı sapmalar (soğuk/sıcak hava dalgaları)
    anomali = np.convolve(r.normal(0, 1.2, len(zaman)), np.ones(72) / 9, mode="same")
    gozlem = mevsim + gunici + anomali + r.normal(0, 0.6, len(zaman))
    df = pd.DataFrame({"zaman": zaman, "gozlem": gozlem.round(1)})
    for i, ad in enumerate(MODEL_SUTUNLARI):
        sapma = (0.4, -0.3, 0.2)[i]
        hata = np.convolve(r.normal(0, 0.9, len(zaman)), np.ones(12) / 3.5, mode="same")
        df[ad] = (gozlem + sapma + hata).round(1)
    return df
