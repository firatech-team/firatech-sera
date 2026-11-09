"""Sensör simülatörü (yalnızca demo): donanım bağlanana kadar temsili seralara gerçekçi okumalar üretir.

Model (ısıtmasız PE sera, kaba yaklaşım): iç = dış + fark; gece fark ≈ +1,5…+2,5 °C,
gündüz güneşle +4…+10 °C (bulutlulukla azalır). Toprak nemi gündüz daha hızlı düşer; %32 altına inince
"sulanır". Tüm okumalar kaynak="simulasyon" ile işaretlenir; panel ve mesajlarda "SİMÜLASYON" yazar.
Gerçek bir cihaz bağlanmış seraya simülasyon yazılmaz.
"""
from __future__ import annotations

import logging
import math
import random
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from . import canli, db, sensor

log = logging.getLogger("firatech.sensor_sim")
TZ = ZoneInfo("Europe/Istanbul")
_toprak: dict[int, float] = {}


def ic_sicaklik(dis_c: float, yerel_saat: float, bulut: float, r: random.Random, kayma: float) -> float:
    gunes = max(0.0, math.sin(math.pi * (yerel_saat - 6.5) / 12.5))     # 06:30–19:00 arası
    fark = 1.8 + kayma + gunes * 8.5 * (1 - 0.7 * bulut / 100)
    return round(dis_c + fark + r.gauss(0, 0.35), 1)


def toprak_adimi(sera_id: int, dk: float, gunduz: bool, r: random.Random) -> tuple[float, bool]:
    t = _toprak.get(sera_id, 45 + r.random() * 15)
    t -= (0.45 if gunduz else 0.12) * dk / 60 + r.gauss(0, 0.05)
    pompa = t < 32
    if pompa:
        t += 22 + r.random() * 6
    _toprak[sera_id] = round(min(max(t, 5), 80), 1)
    return _toprak[sera_id], pompa


def _sim_seralari(s) -> list[tuple[db.Sera, str]]:
    """Temsili seralar için simülasyon cihazlarını hazırlar; gerçek cihazı olan seraları atlar."""
    sonuc = []
    for sera in s.scalars(select(db.Sera).where(db.Sera.temsili.is_(True))):
        cihazlar = list(s.scalars(select(db.Cihaz).where(db.Cihaz.sera_id == sera.id)))
        if any(c.tur != "simulasyon" for c in cihazlar):
            continue
        cid = f"sim-{sera.id}"
        if not cihazlar:
            s.add(db.Cihaz(cihaz_id=cid, sera_id=sera.id, tur="simulasyon"))
            s.flush()
        sonuc.append((sera, cid))
    return sonuc


def gecmisi_doldur(gun: int = 7) -> int:
    """Simülasyon cihazlarına son `gun` günün saatlik okumalarını yazar (kalibrasyon öğrenebilsin). Bir kez çalışır."""
    eklenen = 0
    with db.oturum() as s:
        for sera, cid in _sim_seralari(s):
            if s.scalar(select(func.count(db.SensorOkuma.id)).where(db.SensorOkuma.cihaz_id == cid)):
                continue
            konum = sensor.sera_konumu(s, sera.id)
            saatler = canli.gecmis_saatlik(*konum, gun=gun)
            r = random.Random(sera.id)
            kayma = r.uniform(-0.4, 0.6)
            for h in saatler:
                yerel = h["saat"]
                ic = ic_sicaklik(h["sicaklik_c"], yerel.hour, h["bulut_yuzde"] or 0, r, kayma)
                toprak, pompa = toprak_adimi(sera.id, 60, 7 <= yerel.hour < 19, r)
                s.add(db.SensorOkuma(sera_id=sera.id, cihaz_id=cid, zaman=yerel.replace(tzinfo=TZ).astimezone(timezone.utc),
                                     ic_sicaklik_c=ic, ic_nem_yuzde=round(min(95, max(40, 92 - (ic - 10) * 1.6)), 0),
                                     toprak_nemi_yuzde=toprak, dis_sicaklik_c=h["sicaklik_c"], isitici_acik=False,
                                     pompa_acik=pompa, kaynak="simulasyon"))
                eklenen += 1
    if eklenen:
        log.info("Simülasyon geçmişi yazıldı: %s okuma", eklenen)
    return eklenen


def adim(dk: float = 5) -> int:
    """Her simülasyon cihazı için şimdiki okumayı üretip normal okuma yolundan (uyarılarla) kaydeder."""
    n = 0
    with db.oturum() as s:
        for sera, cid in _sim_seralari(s):
            konum = sensor.sera_konumu(s, sera.id)
            hava = canli.simdiki(*konum, onbellek_sn=sensor.ayar()["canli_hava_onbellek_dk"] * 60)
            if not hava or hava.get("sicaklik_c") is None:
                continue
            r = random.Random()
            yerel = datetime.now(TZ)
            kayma = random.Random(sera.id).uniform(-0.4, 0.6)
            ic = ic_sicaklik(hava["sicaklik_c"], yerel.hour + yerel.minute / 60, hava.get("bulut_yuzde") or 0, r, kayma)
            toprak, pompa = toprak_adimi(sera.id, dk, bool(hava.get("gunduz")), r)
            sensor.kaydet_okuma(s, cid, {"ic_sicaklik_c": ic, "ic_nem_yuzde": round(min(95, max(40, 92 - (ic - 10) * 1.6))),
                                         "toprak_nemi_yuzde": toprak, "isitici_acik": False, "pompa_acik": pompa},
                                kaynak="simulasyon", dis_c=hava["sicaklik_c"])
            n += 1
    return n
