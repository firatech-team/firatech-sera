"""Zamanlayıcı: hattı saat başı (ve servis açılışında bir kez) çalıştırır — APScheduler."""
from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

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


def _temizlik():
    try:
        from . import db
        from .ayar import AYAR
        k = AYAR.get("saklama", {})
        sonuc = db.eski_kayitlari_sil(k.get("risk_gun", 14), k.get("okuma_gun", 30))
        log.info("Eski kayıtlar silindi: %s", sonuc)
    except Exception:
        log.exception("Eski kayıt temizliği başarısız")


def _simulasyon():
    try:
        from . import sensor_sim
        sensor_sim.adim(5)
    except Exception:
        log.exception("Sensör simülasyonu başarısız")


def _simulasyon_baslangic():
    try:
        from . import sensor_sim
        sensor_sim.gecmisi_doldur()
        sensor_sim.adim(5)
    except Exception:
        log.exception("Sensör simülasyonu başlatılamadı")


def _cihaz_cevrimdisi():
    try:
        from . import bildirim
        bildirim.cihaz_cevrimdisi_tara()
    except Exception:
        log.exception("Cihaz çevrimdışı taraması başarısız")


def baslat() -> BackgroundScheduler:
    """ZAMANLAYICI_DAKIKA (varsayılan 0 → her saatin 0. dakikası) ile cron işi kurar."""
    global _zamanlayici
    if _zamanlayici:
        return _zamanlayici
    dakika = int(os.getenv("ZAMANLAYICI_DAKIKA", "0"))
    z = BackgroundScheduler(timezone="Europe/Istanbul")
    z.add_job(_is, "cron", minute=dakika, id="saatlik_risk", max_instances=1, coalesce=True)
    if os.getenv("SENSOR_SIMULASYON", "0") == "1":
        # önce simülasyon geçmişi (kalibrasyon için), sonra ilk risk hesabı
        z.add_job(_simulasyon_baslangic, id="simulasyon_acilis")
        z.add_job(_simulasyon, "interval", minutes=5, id="simulasyon", max_instances=1, coalesce=True)
        z.add_job(_is, "date", run_date=datetime.now(ZoneInfo("Europe/Istanbul")) + timedelta(seconds=40), id="acilis_risk")
    else:
        z.add_job(_is, id="acilis_risk")  # açılışta hemen bir kez
    z.add_job(_temizlik, "cron", hour=3, minute=41, id="gunluk_temizlik", max_instances=1, coalesce=True)
    z.add_job(_cihaz_cevrimdisi, "interval", minutes=2, id="cihaz_cevrimdisi", max_instances=1, coalesce=True)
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
