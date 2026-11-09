"""Hat: veri çek → dinamik eşik → risk skoru → veritabanına yaz → yüksek riskte Telegram.

Zamanlayıcı bu modüldeki `calistir()` fonksiyonunu saat başı çağırır; aynı fonksiyon
POST /api/hesapla ile elle de tetiklenebilir. Yakın seralar (≈1 km) tek tahmin çağrısını paylaşır.
"""
from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from . import bildirim, db, gunluk, iklim, sensor, skor, veri
from .model import cikarim, duzeltme
from .ayar import AYAR, esik

log = logging.getLogger("firatech.hesaplama")
TZ = ZoneInfo("Europe/Istanbul")
SENARYOLAR = ("don", "sicak")


def simdi_yerel() -> datetime:
    """Open-Meteo saatleri Europe/Istanbul yerel saat (tz'siz) gelir; karşılaştırma da öyle yapılır."""
    return datetime.now(TZ).replace(tzinfo=None)


# ---------------------------------------------------------------- demo senaryosu
def senaryo_uygula(saatler: list[datetime], modeller: dict, senaryo: str, simdi: datetime) -> dict:
    """Canlı tahmine yapay bir don gecesi ya da sıcak gün ekler (yalnızca demo; çıktıda işaretlenir).

    don  : en az 5 saat sonraki ilk 04:00 çevresinde (±14 saat) ortalama 0.5°C'ye inen kademeli soğuma
           (soğuk hava girişi gibi: gündüz de serinler, gece eşiğin altına iner)
    sicak: en az 5 saat sonraki ilk 14:00 çevresinde (±10 saat) ortalama 37.5°C'ye çıkan sıcak hava dalgası
    Modeller arasındaki fark korunur, böylece güven hesabı anlamlı kalır.
    """
    tepe_saat, yayilim, hedef = (4, 14, 0.5) if senaryo == "don" else (14, 10, 37.5)
    tepe = next((s for s in saatler if s >= simdi + timedelta(hours=5) and s.hour == tepe_saat), None)
    if tepe is None:
        return modeller
    i = saatler.index(tepe)
    degerler = [m[i] for m in modeller.values() if m[i] is not None]
    if not degerler:
        return modeller
    fark = hedef - sum(degerler) / len(degerler)
    yeni = {}
    for ad, seri in modeller.items():
        yeni[ad] = []
        for s, t in zip(saatler, seri):
            # yumuşak çan eğrisi: tepe saatinde tam etki, ±yayilim saatte sıfıra iner
            u = abs((s - tepe).total_seconds() / 3600) / yayilim
            w = 0.0 if u >= 1 else (1 + math.cos(math.pi * u)) / 2
            yeni[ad].append(None if t is None else round(t + fark * w, 1))
    return yeni


# ---------------------------------------------------------------- yardımcılar
def _iso(x):
    return x.isoformat(timespec="minutes") if isinstance(x, datetime) else x


def _ortalama(degerler: list) -> float | None:
    d = [v for v in degerler if v is not None]
    return round(sum(d) / len(d), 1) if d else None


def _jsonla(sonuc: dict) -> tuple[list, list]:
    pencereler = [{k: _iso(v) for k, v in p.items()} for p in sonuc["pencereler"]]
    saatlik = [{k: _iso(v) for k, v in h.items()} for h in sonuc["saatlik"]]
    return pencereler, saatlik


def _sera_listesi(s, sera_idleri: list[int] | None = None) -> list[dict]:
    q = (
        select(db.Sera.id, db.Sera.ad, db.Sera.urun, db.Sera.ilce,
               func.ST_Y(db.Sera.konum), func.ST_X(db.Sera.konum),
               db.Ciftci.telegram_chat_id, db.Ciftci.ad)
        .join(db.Ciftci, db.Sera.ciftci_id == db.Ciftci.id))
    if sera_idleri:
        q = q.where(db.Sera.id.in_(sera_idleri))
    satirlar = s.execute(q).all()
    return [dict(id=r[0], ad=r[1], urun=r[2], ilce=r[3], enlem=r[4], boylam=r[5],
                 chat_id=r[6], ciftci=r[7]) for r in satirlar]


# ---------------------------------------------------------------- bekleyen bildirimler
def kuyrugu_gonder(s, saat: int = 6) -> int:
    """Çevrim dışıyken 'kuyrukta' kalan (ya da hata alan) son `saat` saatin mesajlarını yeniden dener."""
    sinir = datetime.now(timezone.utc) - timedelta(hours=saat)
    bekleyen = s.execute(
        select(db.Bildirim, db.Ciftci.telegram_chat_id)
        .join(db.Sera, db.Bildirim.sera_id == db.Sera.id).join(db.Ciftci, db.Sera.ciftci_id == db.Ciftci.id)
        .where(db.Bildirim.durum.in_(("kuyrukta", "hata")), db.Bildirim.gonderim_zamani >= sinir)).all()
    n = 0
    for b, chat in bekleyen:
        durum = bildirim.telegram_gonder(chat, b.mesaj)
        if durum != b.durum:
            b.durum, b.gonderim_zamani = durum, datetime.now(timezone.utc)
            n += durum == "gonderildi"
    return n


# ---------------------------------------------------------------- hat
def calistir(senaryo: str | None = None, bildir: bool = True, sera_idleri: list[int] | None = None) -> dict:
    """Seralar için (varsayılan: hepsi) risk skorlarını hesaplar ve yazar; yüksek riskte bildirim gönderir."""
    if senaryo is not None and senaryo not in SENARYOLAR:
        raise ValueError(f"bilinmeyen senaryo: {senaryo}")
    a = skor.SkorAyari.yamldan(AYAR)
    s_ayar = AYAR.get("skor", {})
    simdi = simdi_yerel()
    ozet = {"zaman": _iso(simdi), "senaryo": senaryo, "sera_sayisi": 0, "kayit_sayisi": 0,
            "yuksek": 0, "bildirimler": [], "veri_kaynaklari": {}, "hatalar": []}

    try:
        duz_tablo = duzeltme.yukle()
    except Exception as e:
        duz_tablo = None
        ozet["hatalar"].append(f"tahmin düzeltme tablosu okunamadı: {e}")
    ozet["tahmin_duzeltme"] = duz_tablo is not None

    with db.oturum() as s:
        if bildir:
            try:
                ozet["kuyruktan_gonderilen"] = kuyrugu_gonder(s)
            except Exception as e:
                ozet["hatalar"].append(f"bekleyen bildirimler: {e}")
        seralar = _sera_listesi(s, sera_idleri)
        ozet["sera_sayisi"] = len(seralar)
        gruplar: dict[tuple, list[dict]] = {}
        for sera in seralar:
            gruplar.setdefault((round(sera["enlem"], 2), round(sera["boylam"], 2)), []).append(sera)

        uyarilacak = []
        for (enlem, boylam), grup in gruplar.items():
            try:
                v_ayar = AYAR.get("veri", {})
                tahmin = veri.tahmin_cek(enlem, boylam, gun=v_ayar.get("tahmin_gun", 3),
                                         gecmis_gun=v_ayar.get("gecmis_gun", 0),
                                         onbellek=veri.onbellek_yolu(enlem, boylam))
            except Exception as e:
                ozet["hatalar"].append(f"{enlem},{boylam}: tahmin alınamadı ({e})")
                continue
            ozet["veri_kaynaklari"][f"{enlem},{boylam}"] = tahmin["kaynak"]
            if tahmin["kaynak"] == "onbellek":
                ozet["onbellek_zamani"] = min(ozet.get("onbellek_zamani", "9999"), tahmin.get("onbellek_zamani", "9999"))
            # ham: ML modeli ham tahminle eğitildi; modeller: sistematik sapması düzeltilmiş tahmin (risk skoru için)
            ham = tahmin["modeller"]
            modeller = duzeltme.uygula(tahmin["saatler"], ham, duz_tablo)
            if senaryo:
                modeller = senaryo_uygula(tahmin["saatler"], modeller, senaryo, simdi)
                ham = senaryo_uygula(tahmin["saatler"], ham, senaryo, simdi)
            dinamik = iklim.dinamik_esikler(enlem, boylam, s_ayar.get("iklim_yili", 10),
                                            s_ayar.get("yuzdelik_soguk", 1), s_ayar.get("yuzdelik_sicak", 99))
            olasiliklar = {}
            for olay in skor.OLAYLAR:  # model olasılığı konuma bağlı, ürüne değil: grup başına bir kez
                try:
                    olasiliklar[olay] = cikarim.olasilik(tahmin["saatler"], ham, olay, dinamik)
                except Exception as e:
                    olasiliklar[olay] = None
                    ozet["hatalar"].append(f"{olay} modeli çalışmadı: {e}")
            dis_ort = [_ortalama([m[i] for m in modeller.values()]) for i in range(len(tahmin["saatler"]))]
            for sera in grup:
                # sensör varsa: dış tahmin + öğrenilmiş (iç − dış) farkı = sera içi tahmin
                try:
                    kal = sensor.sera_kalibrasyonu(s, sera["id"])
                except Exception as e:
                    kal = None
                    ozet["hatalar"].append(f"sera {sera['id']} kalibrasyonu: {e}")
                sera_modeller = sensor.kalibrasyon_uygula(tahmin["saatler"], modeller, kal)
                if kal:
                    ozet["kalibre_sera"] = ozet.get("kalibre_sera", 0) + 1
                sera["kalibre"] = kal is not None
                for olay in skor.OLAYLAR:
                    e, temsili = esik(sera["urun"], olay)
                    sonuc = skor.olay_degerlendir(tahmin["saatler"], sera_modeller, e, olay, a, dinamik, simdi,
                                                  olasiliklar[olay])
                    for h, d in zip(sonuc["saatlik"], dis_ort):
                        h["dis_c"] = d
                    pencereler, saatlik = _jsonla(sonuc)
                    s.add(db.RiskKaydi(
                        sera_id=sera["id"], olay=olay, en_yuksek_skor=sonuc["en_yuksek_skor"],
                        seviye=sonuc["seviye"], esik_c=e, temsili_esik=temsili,
                        dinamik_esik_var=dinamik is not None, model_var=sonuc["model_var"],
                        veri_kaynagi=tahmin["kaynak"], kalibrasyon=kal,
                        senaryo=senaryo, pencereler=pencereler, saatlik=saatlik,
                    ))
                    ozet["kayit_sayisi"] += 1
                    if sonuc["seviye"] == "yüksek":
                        ozet["yuksek"] += 1
                    for p in pencereler:
                        if p["seviye"] == "yüksek":
                            uyarilacak.append((sera, olay, p, temsili))
        s.flush()

        if bildir:
            for sera, olay, p, temsili in uyarilacak:
                bas = datetime.fromisoformat(p["baslangic"]).replace(tzinfo=TZ)
                onceki = s.scalar(select(db.Bildirim.id).where(
                    db.Bildirim.sera_id == sera["id"], db.Bildirim.olay == olay,
                    db.Bildirim.pencere_baslangic == bas))
                if onceki:
                    continue  # aynı pencere için ikinci mesaj yok
                u = bildirim.uyari_metni(sera, olay, p, temsili, senaryo, simdi, sera_ici=sera.get("kalibre", False))
                metin = u["metin"]
                durum = bildirim.telegram_gonder(sera["chat_id"], metin)
                s.add(db.Bildirim(sera_id=sera["id"], olay=olay, pencere_baslangic=bas,
                                  durum=durum, mesaj=metin))
                s.flush()
                ozet["bildirimler"].append({"sera_id": sera["id"], "olay": olay, "durum": durum, "mesaj": metin,
                                            "metin_kaynagi": u["kaynak"], "deneme": len(u["denemeler"])})

    try:
        gunluk.yaz("hesaplama", ozet)
    except Exception as e:  # günlük yazılamasa da hat durmaz
        log.warning("günlük yazılamadı: %s", e)
    log.info("Hesaplama bitti: %s sera, %s kayıt, %s yüksek, %s bildirim",
             ozet["sera_sayisi"], ozet["kayit_sayisi"], ozet["yuksek"], len(ozet["bildirimler"]))
    return ozet
