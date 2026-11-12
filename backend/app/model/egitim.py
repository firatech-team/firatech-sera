"""Model eğitimi: 24 saat ufukta don / aşırı sıcak olasılığı.

Kullanım (backend/ klasöründen):
    python -m app.model.egitim --veri veri/kumluca.csv --olay don --algoritma lightgbm --etkin
    python -m app.model.egitim --sentetik --olay don --algoritma hepsi        # boru hattı denemesi

--veri CSV sütunları: zaman, gozlem, ecmwf, gfs, icon  (bkz. app.model.veri_hazirla)
Bölme zamana göre yapılır (son %20 test); veri sızıntısını önlemek için karıştırma yok.
Metrikler makaledeki gibi PR-AUC ve rastgele modele göre kazanç (PR-AUC / pozitif oran) olarak raporlanır.
"""
from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .. import iklim
from . import ozellikler as oz
from .cikarim import MODEL_DIZINI

ALGORITMALAR = ("lojistik", "lightgbm", "cnn")


def tekduzelik(olay: str, ozellikler: list[str]) -> list[int]:
    """LightGBM tekdüzelik kısıtları: fiziksel olarak daha uç tahmin olasılığı düşüremez.

    don  : sıcaklık ve dinamik eşiğe uzaklık azaldıkça olasılık artar (-1)
    sicak: sıcaklık arttıkça (+1), dinamik eşiğe uzaklık azaldıkça (-1) olasılık artar
    Bu kısıtlar, eğitimde görülmemiş uç gecelerde ağaçların "olay yok" yaprağına düşmesini engeller.
    """
    kisit = []
    for ad in ozellikler:
        sicaklik = ad.startswith(("t_ecmwf", "t_gfs", "t_icon", "t_ort", "t_min", "t_max", "ileri_min", "ileri_max"))
        if ad == f"dinamik_{'soguk' if olay == 'don' else 'sicak'}_fark":
            kisit.append(-1)
        elif sicaklik:
            kisit.append(-1 if olay == "don" else 1)
        else:
            kisit.append(0)
    return kisit


def model_kur(algoritma: str, olay: str = "don", ozellikler: list[str] | None = None):
    if algoritma == "lojistik":
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                             LogisticRegression(class_weight="balanced", max_iter=2000))
    if algoritma == "lightgbm":
        from lightgbm import LGBMClassifier
        return LGBMClassifier(n_estimators=300, learning_rate=0.05, num_leaves=31, min_child_samples=40,
                              subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
                              monotone_constraints=tekduzelik(olay, ozellikler or oz.ozellik_adlari()),
                              monotone_constraints_method="advanced",
                              is_unbalance=True, random_state=7, verbose=-1)
    if algoritma == "cnn":
        from .cnn import CNNSiniflandirici
        return CNNSiniflandirici()
    raise ValueError(f"bilinmeyen algoritma: {algoritma}")


def veri_seti(df: pd.DataFrame, olay: str, dinamik: dict[int, dict]) -> tuple[pd.DataFrame, pd.Series, pd.Series]:
    X = oz.ozellik_cikar(df, dinamik)
    y = oz.etiket_uret(df, dinamik, olay)
    zaman = df.sort_values("zaman").reset_index(drop=True)["zaman"]
    gecerli = y.notna()
    return X[gecerli].reset_index(drop=True), y[gecerli].astype(int).reset_index(drop=True), zaman[gecerli].reset_index(drop=True)


def metrikler(y: np.ndarray, p: np.ndarray) -> dict:
    poz = float(np.mean(y))
    pr = float(average_precision_score(y, p)) if 0 < poz < 1 else float("nan")
    return {
        "pr_auc": round(pr, 3),
        "pozitif_oran": round(poz, 4),
        "kazanc": round(pr / poz, 2) if poz else None,   # rastgele modele göre kaç kat
        "roc_auc": round(float(roc_auc_score(y, p)), 3) if 0 < poz < 1 else None,
        "brier": round(float(brier_score_loss(y, p)), 4),
        "ornek": int(len(y)),
    }


def egit(df: pd.DataFrame, olay: str, algoritma: str, dinamik: dict[int, dict] | None = None,
         test_orani: float = 0.2, kaynak: str = "bilinmiyor") -> dict:
    """Eğitir, test metriklerini hesaplar ve kaydedilecek paketi döndürür.

    Sızıntıya karşı: test dönemi (son `test_orani`) zamana göre ayrılır; dinamik eşikler yalnızca eğitim
    döneminin gözleminden hesaplanır; etiketi test dönemine taşan son UFUK_SAAT saatlik eğitim satırları atılır.
    """
    sirali = df.sort_values("zaman")["zaman"].reset_index(drop=True)
    kes_zaman = sirali.iloc[int(len(sirali) * (1 - test_orani))]
    if dinamik is None:  # eğitim döneminin gözleminden aylık yüzdelikler (makale: ay bazında dinamik eşik)
        def aylik(d: pd.DataFrame) -> dict[int, dict]:
            g = d.set_index("zaman")["gozlem"].resample("D").agg(["min", "max"]).dropna()
            return iklim.aylik_esikler([x.strftime("%Y-%m-%d") for x in g.index], g["min"].tolist(), g["max"].tolist())
        # eğitim döneminde hiç görülmeyen aylar (kısa veri) için tüm veriden tamamlanır
        dinamik = {**aylik(df), **aylik(df[df["zaman"] < kes_zaman])}
    X, y, zaman = veri_seti(df, olay, dinamik)
    egitim_maske = (zaman < kes_zaman - pd.Timedelta(hours=oz.UFUK_SAAT)).to_numpy()
    test_maske = (zaman >= kes_zaman).to_numpy()
    model = model_kur(algoritma, olay, list(X.columns))
    model.fit(X[egitim_maske].to_numpy(dtype=float), y[egitim_maske].to_numpy())
    p = model.predict_proba(X[test_maske].to_numpy(dtype=float))[:, 1]
    return {
        "olay": olay, "algoritma": algoritma, "ozellikler": list(X.columns), "model": model,
        "dinamik": dinamik, "ufuk_saat": oz.UFUK_SAAT,
        "metrikler": metrikler(y[test_maske].to_numpy(), p),
        "egitim": {"kaynak": kaynak, "baslangic": str(zaman.iloc[0]), "test_baslangic": str(zaman[test_maske].iloc[0]),
                   "bitis": str(zaman.iloc[-1]), "tarih": datetime.now().isoformat(timespec="seconds")},
    }


def kaydet(paket: dict, dizin: Path = MODEL_DIZINI, etkin: bool = False) -> Path:
    dizin.mkdir(parents=True, exist_ok=True)
    yol = dizin / f"{paket['olay']}_{paket['algoritma']}.joblib"
    joblib.dump(paket, yol)
    (dizin / f"{paket['olay']}_{paket['algoritma']}.json").write_text(json.dumps(
        {k: paket[k] for k in ("olay", "algoritma", "metrikler", "egitim", "ufuk_saat")}, ensure_ascii=False, indent=2))
    if etkin:  # servis {olay}.joblib dosyasını kullanır
        shutil.copy(yol, dizin / f"{paket['olay']}.joblib")
    return yol


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    kaynak = a.add_mutually_exclusive_group(required=True)
    kaynak.add_argument("--veri", type=Path, help="CSV: zaman, gozlem, ecmwf, gfs, icon")
    kaynak.add_argument("--sentetik", action="store_true", help="sentetik veriyle boru hattı denemesi")
    a.add_argument("--olay", choices=("don", "sicak"), default="don")
    a.add_argument("--algoritma", choices=(*ALGORITMALAR, "hepsi"), default="lightgbm")
    a.add_argument("--etkin", action="store_true", help="en iyi PR-AUC'lu modeli servisin kullanacağı model yap")
    a.add_argument("--dizin", type=Path, default=MODEL_DIZINI)
    g = a.parse_args(argv)

    if g.sentetik:
        df, adi = oz.sentetik_veri(), "sentetik"
    else:
        df, adi = pd.read_csv(g.veri, parse_dates=["zaman"]), str(g.veri)
    algoritmalar = ALGORITMALAR if g.algoritma == "hepsi" else (g.algoritma,)
    sonuclar = []
    for alg in algoritmalar:
        try:
            paket = egit(df, g.olay, alg, kaynak=adi)
        except ImportError as e:
            print(f"{alg:9s} atlandı: {e}")
            continue
        sonuclar.append(paket)
        m = paket["metrikler"]
        print(f"{alg:9s} PR-AUC {m['pr_auc']:.3f}  pozitif oran {m['pozitif_oran']:.3f}  "
              f"kazanç {m['kazanc']}x  ROC-AUC {m['roc_auc']}  Brier {m['brier']}")
    if not sonuclar:
        raise SystemExit("hiçbir model eğitilemedi")
    en_iyi = max(sonuclar, key=lambda p: p["metrikler"]["pr_auc"])
    for p in sonuclar:
        yol = kaydet(p, g.dizin, etkin=g.etkin and p is en_iyi)
        print(f"kaydedildi: {yol}{'  (etkin)' if g.etkin and p is en_iyi else ''}")
    if g.sentetik:
        print("UYARI: sentetik veri — metrikler gerçek başarıyı göstermez.")


if __name__ == "__main__":
    main()
