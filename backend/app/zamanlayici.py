"""Zamanlayıcı: hattı saat başı (ve servis açılışında bir kez) çalıştırır — APScheduler."""
from __future__ import annotations

import logging
import os

from apscheduler.schedulers.background import BackgroundScheduler

from . import hesaplama

log = logging.getLogger("firatech.zamanlayici")
_zamanlayici: BackgroundScheduler | None = None


def _is():
    try:
        hesaplama.calistir()
    except Exception:
        log.exception("Saatlik hesaplama başarısız")


def baslat() -> BackgroundScheduler:
    """ZAMANLAYICI_DAKIKA (varsayılan 0 → her saatin 0. dakikası) ile cron işi kurar."""
    global _zamanlayici
    if _zamanlayici:
        return _zamanlayici
    dakika = int(os.getenv("ZAMANLAYICI_DAKIKA", "0"))
    z = BackgroundScheduler(timezone="Europe/Istanbul")
    z.add_job(_is, "cron", minute=dakika, id="saatlik_risk", max_instances=1, coalesce=True)
    z.add_job(_is, id="acilis_risk")  # açılışta hemen bir kez
    z.start()
    _zamanlayici = z
    log.info("Zamanlayıcı başladı: her saat :%02d", dakika)
    return z


def durdur() -> None:
    global _zamanlayici
    if _zamanlayici:
        _zamanlayici.shutdown(wait=False)
        _zamanlayici = None


def sonraki_calisma() -> str | None:
    if not _zamanlayici:
        return None
    j = _zamanlayici.get_job("saatlik_risk")
    return j.next_run_time.isoformat(timespec="minutes") if j and j.next_run_time else None
