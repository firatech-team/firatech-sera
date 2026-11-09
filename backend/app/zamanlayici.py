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


def _haftalik():
    try:
        from .model import guncelle
        guncelle.calistir()
    except Exception:
        log.exception("Haftalık geçmiş veri güncellemesi başarısız")


def baslat() -> BackgroundScheduler:
    """ZAMANLAYICI_DAKIKA (varsayılan 0 → her saatin 0. dakikası) ile cron işi kurar."""
    global _zamanlayici
    if _zamanlayici:
        return _zamanlayici
    dakika = int(os.getenv("ZAMANLAYICI_DAKIKA", "0"))
    z = BackgroundScheduler(timezone="Europe/Istanbul")
    z.add_job(_is, "cron", minute=dakika, id="saatlik_risk", max_instances=1, coalesce=True)
    z.add_job(_is, id="acilis_risk")  # açılışta hemen bir kez
    from .ayar import AYAR
    if AYAR.get("veri", {}).get("haftalik_guncelleme", False):
        z.add_job(_haftalik, "cron", day_of_week="mon", hour=3, minute=17, id="haftalik_guncelleme",
                  max_instances=1, coalesce=True)
    z.start()
    _zamanlayici = z
    log.info("Zamanlayıcı başladı: her saat :%02d", dakika)
    return z


def durdur() -> None:
    global _zamanlayici
    if _zamanlayici:
        _zamanlayici.shutdown(wait=False)
        _zamanlayici = None


def sonraki_calisma(is_id: str = "saatlik_risk") -> str | None:
    if not _zamanlayici:
        return None
    j = _zamanlayici.get_job(is_id)
    return j.next_run_time.isoformat(timespec="minutes") if j and j.next_run_time else None
