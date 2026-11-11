"""Geçmiş veri güncelleme: eğitim verisini bugüne kadar uzatır, tahmin düzeltmeyi ve modelleri yeniden eğitir.

Servis bunu haftada bir kendisi çalıştırır (zamanlayici.py); elle:
    python -m app.model.guncelle                 # eksik günleri indir, düzeltme + etkin modelleri yenile
    python -m app.model.guncelle --sadece-veri   # yalnızca veriyi uzat

Veri: VERI_DIZINI/egitim/kumluca.csv (Docker'da kalıcı birimde). Yoksa imajdaki backend/veri/kumluca.csv
tohum olarak kopyalanır; o da yoksa 2022-01-01'den itibaren indirilir.
Arşiv verisi birkaç gün geriden geldiği için son 6 gün indirilmez.
Not: düzeltme tablosu burada bütün veriyle öğrenilir ('haric' yok); geriye dönük testte bu dosya değil,
`python -m app.model.duzeltme --haric BAS:BIT` ile üretilen dosya kullanılmalı (backtest/calistir.py uyarır).
"""
from __future__ import annotations

import argparse
import json
import logging
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

from ..ayar import AYAR
from ..veri import VERI_DIZINI
from . import duzeltme, egitim
from .cikarim import MODEL_DIZINI
from .veri_hazirla import indir

log = logging.getLogger("firatech.guncelle")
CSV = VERI_DIZINI / "egitim" / "kumluca.csv"
TOHUM = Path(__file__).resolve().parents[2] / "veri" / "kumluca.csv"
ERA5_GECIKME_GUN = 6
VARSAYILAN_BASLANGIC = "2022-01-01"


def veriyi_uzat(csv: Path = CSV, bugun: date | None = None, indirici=indir) -> dict:
    """Eksik günleri indirip ekler. {"onceki_son", "yeni_son", "eklenen_saat", "satir"} döndürür."""
    bugun = bugun or date.today()
    csv.parent.mkdir(parents=True, exist_ok=True)
    if not csv.exists() and TOHUM.exists():
        shutil.copy(TOHUM, csv)
    df = pd.read_csv(csv, parse_dates=["zaman"]) if csv.exists() else pd.DataFrame(columns=["zaman"])
    onceki_son = df["zaman"].max() if len(df) else None
    bas = (onceki_son + timedelta(hours=1)).date() if onceki_son is not None else date.fromisoformat(VARSAYILAN_BASLANGIC)
    bit = bugun - timedelta(days=ERA5_GECIKME_GUN)
    eklenen = 0
    if bas <= bit:
        k = AYAR["konum"]
        yeni = indirici(k["enlem"], k["boylam"], bas.isoformat(), bit.isoformat())
        eklenen = len(yeni)
        df = pd.concat([df, yeni], ignore_index=True) if len(df) else yeni
        df = df.drop_duplicates("zaman", keep="last").sort_values("zaman")
        df.to_csv(csv, index=False)
    return {"onceki_son": None if onceki_son is None else str(onceki_son), "yeni_son": str(df["zaman"].max()) if len(df) else None,
            "eklenen_saat": int(eklenen), "satir": int(len(df))}


def modelleri_yenile(csv: Path = CSV, dizin: Path = MODEL_DIZINI) -> dict:
    df = pd.read_csv(csv, parse_dates=["zaman"])
    kes = df["zaman"].quantile(0.8)
    tablo = duzeltme.ogren(df[df["zaman"] < kes])
    test = duzeltme.degerlendir(df[df["zaman"] >= kes], tablo)
    dizin.mkdir(parents=True, exist_ok=True)
    (dizin / "duzeltme.json").write_text(json.dumps({
        "tablo": duzeltme.ogren(df), "test": test, "veri": str(csv),
        "veri_son": str(df["zaman"].max()), "tarih": datetime.now().isoformat(timespec="seconds")},
        ensure_ascii=False), encoding="utf-8")
    sonuc = {"duzeltme": test}
    kaynak = f"{csv.name} ({df['zaman'].min():%Y-%m-%d} – {df['zaman'].max():%Y-%m-%d})"
    for olay in ("don", "sicak"):
        # etkin modelin algoritması korunur (elle seçilen LightGBM/CNN her hafta lojistikle ezilmesin)
        alg = etkin_algoritma(dizin, olay)
        try:
            paket = egitim.egit(df, olay, alg, kaynak=kaynak)
        except ImportError:          # ör. CNN için PyTorch yok
            alg, paket = "lojistik", egitim.egit(df, olay, "lojistik", kaynak=kaynak)
        egitim.kaydet(paket, dizin, etkin=True)
        sonuc[olay] = {**paket["metrikler"], "algoritma": alg}
    return sonuc


def etkin_algoritma(dizin: Path, olay: str) -> str:
    """Servisin kullandığı {olay}.joblib'in algoritması; yoksa ya da okunamazsa lojistik."""
    yol = dizin / f"{olay}.joblib"
    if not yol.exists():
        return "lojistik"
    try:
        import joblib
        alg = joblib.load(yol).get("algoritma", "lojistik")
    except Exception:
        return "lojistik"
    return alg if alg in egitim.ALGORITMALAR else "lojistik"


def calistir(sadece_veri: bool = False) -> dict:
    from .. import ag
    if not ag.cevrimici("archive-api.open-meteo.com"):
        log.warning("Çevrim dışı: geçmiş veri güncellemesi atlandı")
        return {"zaman": datetime.now().isoformat(timespec="seconds"), "atlandi": "çevrim dışı"}
    ozet = {"zaman": datetime.now().isoformat(timespec="seconds"), "veri": veriyi_uzat()}
    if not sadece_veri:
        ozet["modeller"] = modelleri_yenile()
    (VERI_DIZINI / "egitim" / "son_guncelleme.json").write_text(json.dumps(ozet, ensure_ascii=False, default=str), encoding="utf-8")
    log.info("Geçmiş veri güncellendi: %s", ozet["veri"])
    return ozet


def son_durum() -> dict | None:
    yol = VERI_DIZINI / "egitim" / "son_guncelleme.json"
    return json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else None


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--sadece-veri", action="store_true")
    g = a.parse_args(argv)
    print(json.dumps(calistir(g.sadece_veri), ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
