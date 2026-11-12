"""1D-CNN sınıflandırıcı (PyTorch). sklearn benzeri arayüz: fit / predict_proba.

Girdi: her t saati için [t, t+pencere) aralığındaki özellik dizisi (kanallar = özellikler).
Tahmin ufku boyunca sıcaklığın şeklini (soğuma hızı, gece minimumunun zamanı) öğrenir.
PyTorch yalnızca bu algoritma seçildiğinde gerekir (requirements-ml.txt).
"""
from __future__ import annotations

import numpy as np


def _torch():
    try:
        import torch
        return torch
    except ImportError as e:  # pragma: no cover
        raise ImportError("1D-CNN için PyTorch gerekli: pip install -r requirements-ml.txt") from e


def diziler(X: np.ndarray, pencere: int) -> np.ndarray:
    """(N, C) → (N, C, pencere): her satır için ileriye doğru pencere; sonda kenar değeriyle doldurulur."""
    N = len(X)
    dolgulu = np.concatenate([X, np.repeat(X[-1:], pencere - 1, axis=0)], axis=0)
    idx = np.arange(N)[:, None] + np.arange(pencere)[None, :]
    return dolgulu[idx].transpose(0, 2, 1).astype(np.float32)


class CNNSiniflandirici:
    def __init__(self, pencere: int = 24, kanal: int = 32, epok: int = 8, oran: float = 2e-3,
                 yigin: int = 256, tohum: int = 7):
        self.pencere, self.kanal, self.epok, self.oran, self.yigin, self.tohum = pencere, kanal, epok, oran, yigin, tohum
        self.ag = None
        self.ort = self.sapma = None

    def _ag_kur(self, C: int):
        nn = _torch().nn
        return nn.Sequential(
            nn.Conv1d(C, self.kanal, 5, padding=2), nn.ReLU(),
            nn.Conv1d(self.kanal, self.kanal, 5, padding=2), nn.ReLU(),
            nn.AdaptiveMaxPool1d(1), nn.Flatten(),
            nn.Linear(self.kanal, 16), nn.ReLU(), nn.Linear(16, 1),
        )

    def _hazirla(self, X) -> np.ndarray:
        X = np.asarray(X, dtype=np.float32)
        X = np.where(np.isnan(X), self.ort, X)
        return diziler((X - self.ort) / self.sapma, self.pencere)

    def fit(self, X, y):
        torch = _torch()
        torch.manual_seed(self.tohum)
        X = np.asarray(X, dtype=np.float32)
        self.ort = np.nan_to_num(np.nanmean(X, axis=0))
        self.sapma = np.nan_to_num(np.nanstd(X, axis=0)) + 1e-6
        D = torch.from_numpy(self._hazirla(X))
        Y = torch.from_numpy(np.asarray(y, dtype=np.float32))
        self.ag = self._ag_kur(D.shape[1])
        poz = max(float(Y.mean()), 1e-4)
        kayip = torch.nn.BCEWithLogitsLoss(pos_weight=torch.tensor((1 - poz) / poz))
        opt = torch.optim.Adam(self.ag.parameters(), lr=self.oran)
        self.ag.train()
        for _ in range(self.epok):
            sira = torch.randperm(len(D))
            for i in range(0, len(D), self.yigin):
                j = sira[i:i + self.yigin]
                opt.zero_grad()
                l = kayip(self.ag(D[j]).squeeze(1), Y[j])
                l.backward()
                opt.step()
        return self

    def predict_proba(self, X) -> np.ndarray:
        torch = _torch()
        self.ag.eval()
        with torch.no_grad():
            p = torch.sigmoid(self.ag(torch.from_numpy(self._hazirla(X))).squeeze(1)).numpy()
        return np.column_stack([1 - p, p])
