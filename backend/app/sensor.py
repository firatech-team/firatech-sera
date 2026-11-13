"""Sensör katmanı: sera içi sıcaklık/nem ve toprak nemi okumalarını saklar, kalibrasyonu öğrenir,
anlık uyarıları üretir.

Kalibrasyon: dış hava tahmini sera içini doğrudan temsil etmez (raporda "en büyük teknik risk").
Her okumada o anki canlı dış sıcaklık da kaydedilir; son N günün okumalarından günün saat dilimlerine göre
ortalama (iç − dış) farkı öğrenilir ve risk hesabında tahmine eklenir → "sera içi tahmin".
Isıtıcının açık olduğu okumalar öğrenmeye katılmaz (yoksa ısıtılan geceler riski olduğundan düşük gösterir).

Anlık uyarılar (tahmini beklemeden, ölçüme göre):
    ic_don   : iç sıcaklık ürün don eşiğinin temkin payı kadar üstüne indi
    ic_sicak : iç sıcaklık ürün sıcak eşiğini aştı
    kuru     : toprak nemi eşiğin altına indi
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from . import bildirim, canli, db
from .ayar import AYAR, esik, isitici_acilis_payi

log = logging.getLogger("firatech.sensor")
TZ = ZoneInfo("Europe/Istanbul")


def ayar() -> dict:
    return {"toprak_nemi_esik_yuzde": 30, "kalibrasyon_gun": 14, "kalibrasyon_en_az_okuma": 36,
            "kalibrasyon_dilim_saat": 3, "uyari_tekrar_saat": 6, "eskime_dakika": 15,
            "canli_hava_onbellek_dk": 10, **AYAR.get("sensor", {})}


# ------------------------------------------------------------------ kalibrasyon (saf fonksiyonlar)
def kalibrasyon_ogren(okumalar: list[tuple[datetime, float | None, float | None, bool | None]],
                      dilim_saat: int = 3, en_az: int = 36) -> dict | None:
    """okumalar: (yerel zaman, iç °C, dış °C, ısıtıcı açık mı). {"dilimler": {"0": fark, ...}, "ortalama", "okuma"}"""
    kullan = [(z, i - d) for z, i, d, isitici in okumalar if i is not None and d is not None and not isitici]
    if len(kullan) < en_az:
        return None
    ortalama = sum(f for _, f in kullan) / len(kullan)
    gruplar: dict[int, list[float]] = {}
    for z, f in kullan:
        gruplar.setdefault(z.hour // dilim_saat, []).append(f)
    # az örnekli dilim genel ortalamaya doğru çekilir (küçültme)
    dilimler = {str(g): round((sum(v) + ortalama * 3) / (len(v) + 3), 2) for g, v in gruplar.items()}
    return {"dilimler": dilimler, "ortalama": round(ortalama, 2), "okuma": len(kullan), "dilim_saat": dilim_saat}


def kalibrasyon_farki(kal: dict | None, zaman: datetime) -> float:
    if not kal:
        return 0.0
    return kal["dilimler"].get(str(zaman.hour // kal["dilim_saat"]), kal["ortalama"])


def kalibrasyon_uygula(saatler: list[datetime], modeller: dict[str, list], kal: dict | None) -> dict[str, list]:
    if not kal:
        return modeller
    return {m: [None if t is None else round(t + kalibrasyon_farki(kal, s), 1) for s, t in zip(saatler, seri)]
            for m, seri in modeller.items()}


def anlik_kontrol(urun: str, ic_c: float | None, toprak: float | None, maket_cihazi: bool = True,
                  otomatik_isitici: bool = False) -> list[tuple[str, str]]:
    """[(olay, açıklama)] — ölçüme göre hemen bildirilecek durumlar.
    maket_cihazi: okuma gerçek cihazdan mı geldi? Maket modu yalnızca gerçek cihaza (makete) uygulanır;
    simülasyon seraları gerçek don eşiğiyle değerlendirilmeye devam eder."""
    from .aksiyon import gecerli_toprak_nemi
    sonuc = []
    a = ayar()
    toprak = gecerli_toprak_nemi(toprak)   # okunamayan sensör (-1) "kuru" sayılmaz
    pay = AYAR["ayarlar"]["temkin_payi_c"]
    don, _ = esik(urun, "don")
    sicak, _ = esik(urun, "sicak")
    from .aksiyon import maket_esigi
    maket = maket_esigi() if maket_cihazi else None
    if maket is not None:
        # jüri demosu: gerçek don eşiği yerine maket eşiği; mesaj açıkça işaretlenir
        if ic_c is not None and ic_c < maket:
            sonuc.append(("ic_don", f"🧪 MAKET DEMOSU (eşik {maket:g}°C, gerçek don eşiği {don:g}°C): sera içi sıcaklık "
                                    f"{ic_c:.1f}°C, eşiğin altına indi. Isıtıcı açılıyor."))
    elif ic_c is not None and ic_c <= don + max(pay, isitici_acilis_payi(urun)):
        # Uyarı, ısıtıcının açıldığı sıcaklıkta gider (hasar eşiği + açılış payı). Eskiden hasar eşiğinin 1 °C
        # üstünde gidiyordu: otomatik ısıtıcısı olmayan çiftçi, ısıtıcılı seradan 2 °C daha geç haber alıyordu.
        # Otomatik ısıtıcılı serada ısıtıcı aynı sıcaklıkta kendiliğinden açılır; "başlatın" demek çelişkili.
        # Ölçümün o anki isitici_acik'ine bakılmaz: kart önce okumayı gönderir (ısıtıcı daha kapalı), açma kararı
        # bir sonraki adımda verilir, uyarı 6 saat yinelenmez. O yüzden seranın otomatik modu açık mı ona bakılır.
        ek = ("Isıtıcı otomatik açılıyor; sıcaklığı takip edin." if otomatik_isitici else "Isıtmayı şimdi başlatın.")
        sonuc.append(("ic_don", f"Sera içi sıcaklık {ic_c:.1f}°C; don eşiğine ({don:.1f}°C) yaklaşıyor. {ek}"))
    if ic_c is not None and ic_c >= sicak:
        sonuc.append(("ic_sicak", f"Sera içi sıcaklık {ic_c:.1f}°C, aşırı sıcak eşiğini ({sicak:.1f}°C) aştı. Havalandırma ve gölgelemeyi açın."))
    if toprak is not None and toprak < a["toprak_nemi_esik_yuzde"]:
        sonuc.append(("kuru", f"Toprak nemi %{toprak:.0f}, eşiğin (%{a['toprak_nemi_esik_yuzde']}) altında. Sulama gerekiyor."))
    return sonuc


# ------------------------------------------------------------------ veritabanı işlemleri
def sera_konumu(s, sera_id: int) -> tuple[float, float] | None:
    r = s.execute(select(func.ST_Y(db.Sera.konum), func.ST_X(db.Sera.konum)).where(db.Sera.id == sera_id)).first()
    return (r[0], r[1]) if r else None


def kaydet_okuma(s, cihaz_id: str, veri: dict, kaynak: str = "cihaz", zaman: datetime | None = None,
                 dis_c: float | None = None, uyar: bool = True) -> dict:
    """Okumayı cihazın bağlı olduğu seraya yazar; dış sıcaklığı ekler; anlık uyarıları gönderir."""
    cihaz = s.scalars(select(db.Cihaz).where(db.Cihaz.cihaz_id == cihaz_id)).first()
    if not cihaz:
        raise LookupError(f"'{cihaz_id}' bir seraya bağlı değil (POST /api/cihazlar)")
    zaman = zaman or datetime.now(timezone.utc)
    if dis_c is None:
        k = sera_konumu(s, cihaz.sera_id)
        h = canli.simdiki(*k, onbellek_sn=ayar()["canli_hava_onbellek_dk"] * 60) if k else None
        dis_c = h["sicaklik_c"] if h else None
    from .aksiyon import gecerli_toprak_nemi
    alanlar = {k: veri.get(k) for k in ("ic_sicaklik_c", "ic_nem_yuzde", "toprak_nemi_yuzde", "isitici_acik", "pompa_acik")}
    alanlar["toprak_nemi_yuzde"] = gecerli_toprak_nemi(alanlar["toprak_nemi_yuzde"])
    o = db.SensorOkuma(sera_id=cihaz.sera_id, cihaz_id=cihaz_id, zaman=zaman, dis_sicaklik_c=dis_c, kaynak=kaynak,
                       **alanlar)
    s.add(o)
    cihaz.son_gorulme = zaman
    s.flush()
    gonderilen = anlik_uyarilari_gonder(s, cihaz.sera_id, o) if uyar else []
    return {"sera_id": cihaz.sera_id, "okuma_id": o.id, "dis_sicaklik_c": dis_c, "uyarilar": gonderilen}


def _yer_adi(s, sera: db.Sera) -> str | None:
    """Risk uyarısıyla aynı kural (hesaplama.bolge_ilcesi): pilot bölge dışındaki serada konumdan bulunan yer adı."""
    from .hesaplama import bolge_ilcesi
    k = sera_konumu(s, sera.id)
    return bolge_ilcesi(sera.ilce, *(k or (None, None)))


def _otomatik_isitici_var(cihaz_id: str) -> bool:
    """Bu cihazın serasında ısıtıcı kendiliğinden açılır mı: gerçek cihaz + otomatik mod açık + elle kapatma yok.
    Mod durumu main.py'de (DURUM / CIHAZ_DURUMLARI) tutulur; döngüsel içe aktarmayı önlemek için yerel import."""
    try:
        from . import main
        d = main.CIHAZ_DURUMLARI.get(cihaz_id, main.DURUM)
        return bool(d.otomatik_mod and not d.elle_kapatma)
    except Exception:
        return False


def anlik_uyarilari_gonder(s, sera_id: int, o: db.SensorOkuma) -> list[dict]:
    sera = s.get(db.Sera, sera_id)
    ciftci = sera.ciftci
    from .aksiyon import maket_esigi
    # maket modunda demo art arda yapılabilsin diye maketin (gerçek cihazın) uyarısı 5 dakikada bir yinelenebilir
    maket_cihazi = o.kaynak == "cihaz"
    tekrar = (timedelta(minutes=5) if maket_cihazi and maket_esigi() is not None
              else timedelta(hours=ayar()["uyari_tekrar_saat"]))
    zaman = o.zaman if o.zaman.tzinfo else o.zaman.replace(tzinfo=timezone.utc)
    # tekrar penceresi: zaman uyari_tekrar_saat'lik dilimlere yuvarlanır → aynı dilimde ikinci mesaj yok
    dilim = datetime.fromtimestamp((zaman.timestamp() // tekrar.total_seconds()) * tekrar.total_seconds(), timezone.utc)
    gonderilen = []
    otomatik = o.kaynak == "cihaz" and _otomatik_isitici_var(o.cihaz_id)
    for olay, aciklama in anlik_kontrol(sera.urun, o.ic_sicaklik_c, o.toprak_nemi_yuzde, maket_cihazi, otomatik):
        if s.scalar(select(db.Bildirim.id).where(db.Bildirim.sera_id == sera_id, db.Bildirim.olay == olay,
                                                 db.Bildirim.pencere_baslangic == dilim)):
            continue
        on = "🧪 SİMÜLASYON — gerçek ölçüm değildir.\n" if o.kaynak == "simulasyon" else ""
        yer = _yer_adi(s, sera)
        metin = f"{on}📟 {sera.ad}{f' ({yer})' if yer else ''} sensör uyarısı:\n{aciklama}"
        durum = bildirim.telegram_gonder(ciftci.telegram_chat_id if ciftci.bildirim_acik is not False else None, metin)
        s.add(db.Bildirim(sera_id=sera_id, olay=olay, pencere_baslangic=dilim, durum=durum, mesaj=metin))
        s.flush()
        gonderilen.append({"olay": olay, "durum": durum})
    return gonderilen


def okumalar(s, sera_id: int, saat: int = 48) -> list[db.SensorOkuma]:
    sinir = datetime.now(timezone.utc) - timedelta(hours=saat)
    return list(s.scalars(select(db.SensorOkuma).where(db.SensorOkuma.sera_id == sera_id, db.SensorOkuma.zaman >= sinir)
                          .order_by(db.SensorOkuma.zaman)))


def son_okuma(s, sera_id: int) -> db.SensorOkuma | None:
    return s.scalars(select(db.SensorOkuma).where(db.SensorOkuma.sera_id == sera_id)
                     .order_by(db.SensorOkuma.zaman.desc()).limit(1)).first()


def sera_kalibrasyonu(s, sera_id: int) -> dict | None:
    """Maket modunda gerçek cihazın okumaları kalibrasyona girmez: masadaki maket oda sıcaklığındadır, Kumluca'daki
    dış havayla farkı (ör. +12 °C) gerçek bir seranın ısı farkı değildir ve o seranın don riskini sıfırlardı."""
    from .aksiyon import maket_esigi
    a = ayar()
    satirlar = okumalar(s, sera_id, saat=24 * a["kalibrasyon_gun"])
    if maket_esigi() is not None:
        satirlar = [o for o in satirlar if o.kaynak != "cihaz"]
    return kalibrasyon_ogren([(o.zaman.astimezone(TZ).replace(tzinfo=None), o.ic_sicaklik_c, o.dis_sicaklik_c, o.isitici_acik)
                              for o in satirlar], a["kalibrasyon_dilim_saat"], a["kalibrasyon_en_az_okuma"])


def okuma_sozlugu(o: db.SensorOkuma | None) -> dict | None:
    if o is None:
        return None
    yas = (datetime.now(timezone.utc) - o.zaman).total_seconds() / 60
    return {"zaman": o.zaman.astimezone(TZ).isoformat(timespec="minutes"), "yas_dk": round(yas),
            "cevrimici": yas <= ayar()["eskime_dakika"], "kaynak": o.kaynak, "cihaz_id": o.cihaz_id,
            "ic_sicaklik_c": o.ic_sicaklik_c, "ic_nem_yuzde": o.ic_nem_yuzde, "toprak_nemi_yuzde": o.toprak_nemi_yuzde,
            "dis_sicaklik_c": o.dis_sicaklik_c, "isitici_acik": o.isitici_acik, "pompa_acik": o.pompa_acik}
