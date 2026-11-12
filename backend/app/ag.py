"""İnternet durumu: dış servislere (Open-Meteo, Telegram) ulaşılabiliyor mu?

Çevrim dışıyken her istek 10–15 sn zaman aşımı beklemesin diye sonuç 60 sn önbelleğe alınır ve
çağıranlar doğrudan disk önbelleğine düşer. CEVRIMDISI=1 ile çevrim dışı mod zorlanır (final provası).
"""
from __future__ import annotations

import os
import socket
import time

_son: dict[str, tuple[float, bool]] = {}
SURE_SN = 60


def cevrimici(host: str = "api.open-meteo.com", port: int = 443, zaman_asimi: float = 2.0) -> bool:
    if os.getenv("CEVRIMDISI") == "1":
        return False
    simdi = time.time()
    if host in _son and simdi - _son[host][0] < SURE_SN:
        return _son[host][1]
    try:
        with socket.create_connection((host, port), timeout=zaman_asimi):
            durum = True
    except OSError:
        durum = False
    _son[host] = (simdi, durum)
    return durum


def sifirla() -> None:
    _son.clear()
