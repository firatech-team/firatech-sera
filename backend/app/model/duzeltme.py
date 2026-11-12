"""Tahmin düzeltme (MOS): her hava modelinin ay × saat bazında sistematik sapmasını öğrenir ve çıkarır.

Neden: Kumluca'da gerçek veriyle yapılan geriye dönük testte gece saatlerinde ECMWF ortalama ~6 °C,
GFS ~4 °C, ICON ~3 °C fazla sıcak tahmin etti (kıyı ızgara hücresinde deniz etkisi). Düzeltme yapılmazsa
gerçek don geceleri kaçırılır. Gündüz sapma ~0 olduğu için düzeltme saat bazında yapılır.

Kullanım (backend/ klasöründen):
    python -m app.model.duzeltme --veri veri/kumluca.csv                         # öğren, değerlendir, kaydet
    python -m app.model.duzeltme --veri veri/kumluca.csv --haric 2025-02-01:2025-03-31   # backtest dönemi hariç

Kayıt: MODEL_DIZINI/duzeltme.json. Dosya varsa servis canlı tahmini risk hesabından önce düzeltir.
Doğruluk referansı Open-Meteo arşivinin varsayılanıdır (Kumluca'da ECMWF IFS 9 km analizi, #4); istasyon ya da sera sensörü verisi geldiğinde aynı araçla yeniden öğrenilmelidir.
"""
from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from .cikarim import MODEL_DIZINI
from .ozellikler import MODEL_SUTUNLARI

log = logging.getLogger("firatech.duzeltme")
EN_AZ_ORNEK = 60          # ay × saat hücresinde daha az örnek varsa yalnız saat bazlı sapma kullanılır
_onbellek: dict = {}


def ogren(df: pd.DataFrame) -> dict:
    """{model: {"saat": {h: sapma}, "ay_saat": {"m-h": sapma}}}; sapma = tahmin − gözlem (°C)."""
    d = df.dropna(subset=["gozlem"]).copy()
    d["ay"], d["saat"] = d["zaman"].dt.month, d["zaman"].dt.hour
    sonuc = {}
    for m in MODEL_SUTUNLARI:
        if m not in d or d[m].notna().sum() == 0:
            continue
        f = (d[m] - d["gozlem"]).rename("fark")
        x = pd.concat([d[["ay", "saat"]], f], axis=1).dropna()
        saatlik = x.groupby("saat")["fark"].mean()
        hucre = x.groupby(["ay", "saat"])["fark"].agg(["mean", "count"])
        sonuc[m] = {
            "saat": {int(h): round(float(v), 3) for h, v in saatlik.items()},
            "ay_saat": {f"{a}-{h}": round(float(r["mean"]), 3)
                        for (a, h), r in hucre.iterrows() if r["count"] >= EN_AZ_ORNEK},
        }
    return sonuc


def sapma(tablo: dict, model: str, zaman: datetime) -> float:
    t = tablo.get(model)
    if not t:
        return 0.0
    return t["ay_saat"].get(f"{zaman.month}-{zaman.hour}", t["saat"].get(str(zaman.hour), t["saat"].get(zaman.hour, 0.0)))


def uygula(saatler, modeller: dict[str, list], tablo: dict | None) -> dict[str, list]:
    """Modellerin saatlik serilerinden sapmayı çıkarır; tablo yoksa olduğu gibi döndürür."""
    if not tablo:
        return modeller
    return {m: [None if t is None else round(t - sapma(tablo, m, s), 1) for s, t in zip(saatler, seri)]
            for m, seri in modeller.items()}


def degerlendir(df: pd.DataFrame, tablo: dict) -> dict:
    """Ortalama mutlak hata ve gece (00–06) sapması: düzeltme öncesi / sonrası."""
    d = df.dropna(subset=["gozlem"])
    saatler = [z.to_pydatetime() for z in d["zaman"]]
    duz = uygula(saatler, {m: d[m].tolist() for m in MODEL_SUTUNLARI if m in d}, tablo)
    gece = d["zaman"].dt.hour.between(0, 6).to_numpy()
    rapor = {}
    for m, seri in duz.items():
        once = d[m].to_numpy(dtype=float) - d["gozlem"].to_numpy()
        sonra = np.array([np.nan if v is None else v for v in seri], dtype=float) - d["gozlem"].to_numpy()
        rapor[m] = {"mae_once": round(float(np.nanmean(np.abs(once))), 2),
                    "mae_sonra": round(float(np.nanmean(np.abs(sonra))), 2),
                    "gece_sapma_once": round(float(np.nanmean(once[gece])), 2),
                    "gece_sapma_sonra": round(float(np.nanmean(sonra[gece])), 2)}
    return rapor


def yukle(dizin: Path | None = None) -> dict | None:
    yol = (dizin or MODEL_DIZINI) / "duzeltme.json"
    if not yol.exists():
        return None
    z = yol.stat().st_mtime
    if _onbellek.get("zaman") != z:
        _onbellek.update(zaman=z, veri=json.loads(yol.read_text(encoding="utf-8")))
        log.info("Tahmin düzeltme tablosu yüklendi: %s", yol)
    return _onbellek["veri"]["tablo"]


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--veri", type=Path, required=True)
    a.add_argument("--haric", help="öğrenmeden çıkarılacak aralık BAS:BIT (ör. backtest dönemi)")
    a.add_argument("--dizin", type=Path, default=MODEL_DIZINI)
    g = a.parse_args(argv)
    df = pd.read_csv(g.veri, parse_dates=["zaman"])
    if g.haric:
        bas, bit = g.haric.split(":")
        df = df[(df["zaman"] < bas) | (df["zaman"] > pd.Timestamp(bit) + pd.Timedelta(days=1))]
    kes = df["zaman"].quantile(0.8)
    tablo = ogren(df[df["zaman"] < kes])
    test = degerlendir(df[df["zaman"] >= kes], tablo)
    print(f"Değerlendirme (son %20, {kes:%Y-%m-%d} sonrası):")
    for m, r in test.items():
        print(f"  {m:6s} MAE {r['mae_once']:.2f} → {r['mae_sonra']:.2f} °C   gece sapması {r['gece_sapma_once']:+.2f} → {r['gece_sapma_sonra']:+.2f} °C")
    tablo = ogren(df)  # kayıt için tüm veriyle
    g.dizin.mkdir(parents=True, exist_ok=True)
    yol = g.dizin / "duzeltme.json"
    yol.write_text(json.dumps({"tablo": tablo, "test": test, "haric": g.haric, "veri": str(g.veri),
                               "tarih": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False), encoding="utf-8")
    print(f"kaydedildi: {yol}")


if __name__ == "__main__":
    main()
