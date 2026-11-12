"""Canlı çıkarım: eğitilmiş model varsa her saat için 24 saat ufukta olay olasılığı üretir.

Model dosyası yoksa (ör. ilk kurulum) `olasilik()` None döner ve risk skoru model bileşeni olmadan
hesaplanır — sistem modelsiz de çalışır (MVP'de "placeholder" davranışı budur).
Dosyalar: MODEL_DIZINI/{olay}.joblib  (egitim.py --etkin ile oluşur)
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

import numpy as np

log = logging.getLogger("firatech.model")
MODEL_DIZINI = Path(os.getenv("MODEL_DIZINI", Path(__file__).resolve().parents[2] / "modeller"))
_onbellek: dict[str, tuple[float, dict]] = {}


def yukle(olay: str) -> dict | None:
    """Model paketini yükler; dosya değişmişse yeniden okur (yeni eğitim servis yeniden başlamadan devreye girer)."""
    yol = MODEL_DIZINI / f"{olay}.joblib"
    if not yol.exists():
        return None
    zaman = yol.stat().st_mtime
    if olay in _onbellek and _onbellek[olay][0] == zaman:
        return _onbellek[olay][1]
    try:
        import joblib
        paket = joblib.load(yol)
    except Exception as e:  # bozuk ya da eksik bağımlılık (ör. torch yok) → modelsiz devam
        log.warning("%s modeli yüklenemedi: %s", olay, e)
        return None
    _onbellek[olay] = (zaman, paket)
    log.info("%s modeli yüklendi: %s, PR-AUC %s", olay, paket["algoritma"], paket["metrikler"].get("pr_auc"))
    return paket


def olasilik(saatler, modeller: dict[str, list], olay: str, dinamik: dict[int, dict] | None) -> list[float] | None:
    """Her saat için P(olay, sonraki 24 saat). Model yoksa None."""
    paket = yukle(olay)
    if paket is None:
        return None
    from . import ozellikler as oz
    X = oz.ozellik_cikar(oz.tablo_olustur(saatler, modeller), dinamik or paket.get("dinamik"))
    X = X.reindex(columns=paket["ozellikler"])
    p = paket["model"].predict_proba(X.to_numpy(dtype=float))[:, 1]
    return [round(float(v), 3) for v in np.clip(p, 0, 1)]


def durum() -> dict:
    """Panel ve /api/model için: hangi olay için hangi model etkin."""
    sonuc = {}
    for olay in ("don", "sicak"):
        p = yukle(olay)
        sonuc[olay] = None if p is None else {
            "algoritma": p["algoritma"], "metrikler": p["metrikler"], "egitim": p["egitim"]}
    return sonuc
