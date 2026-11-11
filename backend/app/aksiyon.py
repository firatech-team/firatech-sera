"""Bildirim ve aksiyon adımı: ısıtıcı ve pompa kararlarını açık kurallarla verir (dil modeli karışmaz)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

ISITICI_AZAMI = timedelta(hours=3)
ISITICI_BEKLEME = timedelta(minutes=15)
HISTEREZIS_C = 2.0
SENSOR_ZAMAN_ASIMI = timedelta(minutes=5)
POMPA_SURE_SN = 10
POMPA_BEKLEME = timedelta(minutes=10)
TOPRAK_NEMI_ESIK = 30  # yüzde; TODO: sensör kalibrasyonuna göre ayarlanacak


@dataclass
class Durum:
    otomatik_mod: bool = True
    elle_kapatma: bool = False
    isitici_acik: bool = False
    isitici_acilis: datetime | None = None
    isitici_son_kapanis: datetime | None = None
    pompa_son_calisma: datetime | None = None
    son_okuma: dict | None = None
    son_okuma_zamani: datetime | None = None
    gerekceler: list[str] = field(default_factory=list)


def pencerede_mi(simdi: datetime, risk: dict) -> dict | None:
    for p in risk.get("pencereler", []):
        if datetime.fromisoformat(p["baslangic"]) <= simdi < datetime.fromisoformat(p["bitis"]):
            return p
    return None


def isitici_karari(d: Durum, risk: dict, esik_c: float, simdi: datetime) -> str:
    d.gerekceler = []
    if d.elle_kapatma:
        d.gerekceler.append("elle kapatma açık")
        return _kapat(d, simdi)
    if d.son_okuma_zamani is None or simdi - d.son_okuma_zamani > SENSOR_ZAMAN_ASIMI:
        d.gerekceler.append("sensör verisi yok ya da eski")
        return _kapat(d, simdi)
    ic = d.son_okuma["ic_sicaklik_c"]
    if d.isitici_acik:
        if ic >= esik_c + HISTEREZIS_C:
            d.gerekceler.append(f"iç sıcaklık {ic}°C, eşik + {HISTEREZIS_C} aşıldı")
            return _kapat(d, simdi)
        if simdi - d.isitici_acilis >= ISITICI_AZAMI:
            d.gerekceler.append("azami çalışma süresi doldu")
            return _kapat(d, simdi)
        return "acik"
    if d.isitici_son_kapanis and simdi - d.isitici_son_kapanis < ISITICI_BEKLEME:
        d.gerekceler.append("bekleme süresinde")
        return "kapali"
    p = pencerede_mi(simdi, risk)
    # Tahmine göre açılış: otomatik mod + "önlem alın" kademesi + güven yüksek. "Takip edin" penceresinde
    # (çiftçiye "şimdilik önlem gerekmiyor" denen gece) ısıtıcı tahmine göre açılmaz; ölçüme göre açılabilir.
    # Kademesi olmayan eski kayıtlar önlem sayılır.
    tahmine_gore = (d.otomatik_mod and p is not None and p["guven"] == "yüksek"
                    and p.get("kademe", "onlem") == "onlem")
    olcume_gore = ic < esik_c
    if tahmine_gore or olcume_gore:
        d.gerekceler.append("risk penceresi, önlem kademesi, güven yüksek" if tahmine_gore
                            else f"iç sıcaklık {ic}°C eşiğin altında")
        d.isitici_acik, d.isitici_acilis = True, simdi
        return "acik"
    return "kapali"


def gecerli_toprak_nemi(deger) -> float | None:
    """Toprak nemi 0–100 arasında değilse (ör. firmware okuyamayınca -1 gönderir) geçersiz sayılır."""
    if deger is None:
        return None
    try:
        v = float(deger)
    except (TypeError, ValueError):
        return None
    return v if 0 <= v <= 100 else None


def pompa_karari(d: Durum, risk: dict, simdi: datetime) -> int:
    """Pompanın kaç saniye çalışacağını döndürür (0 = çalışmaz).

    Geçersiz ya da eski (SENSOR_ZAMAN_ASIMI) toprak nemi okumasıyla pompa çalışmaz.
    """
    if d.elle_kapatma or not d.otomatik_mod or d.son_okuma is None:
        return 0
    if d.son_okuma_zamani is None or simdi - d.son_okuma_zamani > SENSOR_ZAMAN_ASIMI:
        return 0
    if pencerede_mi(simdi, risk) or not 7 <= simdi.hour < 20:
        return 0  # don penceresinde ve gece sulama yok
    if d.pompa_son_calisma and simdi - d.pompa_son_calisma < POMPA_BEKLEME:
        return 0
    toprak = gecerli_toprak_nemi(d.son_okuma.get("toprak_nemi_yuzde"))
    if toprak is not None and toprak < TOPRAK_NEMI_ESIK:
        d.pompa_son_calisma = simdi
        return POMPA_SURE_SN
    return 0


def _kapat(d: Durum, simdi: datetime) -> str:
    if d.isitici_acik:
        d.isitici_son_kapanis = simdi
    d.isitici_acik = False
    return "kapali"


def ascii(metin: str) -> str:
    """OLED Türkçe karakter gösteremeyebilir."""
    return metin.translate(str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU"))
