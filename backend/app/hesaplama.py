"""Hat: veri çek → tahmin düzeltme / sensör kalibrasyonu → risk skoru → veritabanına yaz → risk penceresinde Telegram.

Zamanlayıcı bu modüldeki `calistir()` fonksiyonunu saat başı çağırır; aynı fonksiyon
POST /api/hesapla ile elle de tetiklenebilir. Yakın seralar (≈1 km) tek tahmin çağrısını paylaşır.
"""
from __future__ import annotations

import threading

import logging
import math
import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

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

    don  : en az 5 saat sonraki ilk 04:00 çevresinde (±14 saat) ortalaması en düşük ürün don eşiğinin
           0.5°C altına inen kademeli soğuma (soğuk hava girişi gibi: gündüz de serinler, gece eşiğin altına iner)
    sicak: en az 5 saat sonraki ilk 14:00 çevresinde (±10 saat) en yüksek ürün sıcak eşiğinin 2.5°C üstüne
           çıkan sıcak hava dalgası
    Hedef ürün eşiklerinden türetilir; eşikler değişse de senaryo her ürün için uyarı üretir.
    Modeller arasındaki fark korunur, böylece güven hesabı anlamlı kalır.
    """
    urunler = list(AYAR["urunler"])
    if senaryo == "don":
        tepe_saat, yayilim, hedef = 4, 14, min(esik(u, "don")[0] for u in urunler) - 0.5
    else:
        tepe_saat, yayilim, hedef = 14, 10, max(esik(u, "sicak")[0] for u in urunler) + 2.5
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


def sera_ici_tahmin(saatler: list[datetime], ham: dict, duzeltilmis: dict, kal: dict | None) -> dict:
    """Risk hesabına girecek tahmin.

    Sensör kalibrasyonu varsa: ham dış tahmin + öğrenilmiş (iç − dış) farkı. Fark, okuma anındaki ham canlı
    dış sıcaklığa göre öğrenildiği için ham tahmine eklenir; düzeltilmiş tahmine eklenseydi modelin
    sistematik sapması iki kez çıkarılmış olurdu. Sensör ölçümü sera içini doğrudan gösterdiği için
    tahmin düzeltmenin (arşiv analizine göre) yerini alır.
    Kalibrasyon yoksa: tahmin düzeltme uygulanmış dış tahmin.
    """
    if not kal:
        return duzeltilmis
    return sensor.kalibrasyon_uygula(saatler, ham, kal)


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


def _sera_listesi(s, sera_idleri: list[int] | None = None, yalniz_ornek: bool = False) -> list[dict]:
    q = (
        select(db.Sera.id, db.Sera.ad, db.Sera.urun, db.Sera.ilce,
               func.ST_Y(db.Sera.konum), func.ST_X(db.Sera.konum),
               db.Ciftci.telegram_chat_id, db.Ciftci.ad, db.Ciftci.bildirim_acik)
        .join(db.Ciftci, db.Sera.ciftci_id == db.Ciftci.id))
    if sera_idleri:
        q = q.where(db.Sera.id.in_(sera_idleri))
    if yalniz_ornek:
        q = q.where(db.Sera.temsili.is_(True))
    satirlar = s.execute(q).all()
    return [dict(id=r[0], ad=r[1], urun=r[2], ilce=bolge_ilcesi(r[3], r[4], r[5]), enlem=r[4], boylam=r[5],
                 chat_id=r[6] if r[8] is not False else None, ciftci=r[7]) for r in satirlar]   # /durdur


def bolge_ilcesi(ilce: str | None, enlem: float | None, boylam: float | None) -> str | None:
    """Kayıtta ilçe verilmezse pilot ilçe (Kumluca) yazılıyor. Sera pilot merkezinden konum.yaricap_km'den
    uzaksa (ör. Telegram'dan Elazığ'dan kaydedilen sera) yer adı konumdan bulunur ("Elazığ");
    bulunamazsa None döner ve mesajda yer adı geçmez."""
    if ilce != AYAR.get("konum", {}).get("ilce") or pilot_bolgede(ilce, enlem, boylam):
        return ilce
    from . import yer_adi
    return yer_adi.bul(enlem, boylam)


def pilot_bolgede(ilce: str | None, enlem: float | None, boylam: float | None) -> bool:
    """Sera pilot bölgede mi: ilçesi pilot ilçe (Kumluca) ve konumu merkezden konum.yaricap_km içinde
    (konum yoksa ilçe yeterli). Panel başlığı yalnızca bütün seralar böyleyse pilot ilçe adını yazar."""
    k = AYAR.get("konum", {})
    if ilce != k.get("ilce"):
        return False
    if enlem is None or boylam is None or "enlem" not in k:
        return True
    dy = (enlem - k["enlem"]) * 111.0
    dx = (boylam - k["boylam"]) * 111.0 * math.cos(math.radians(k["enlem"]))
    return math.hypot(dx, dy) <= float(k.get("yaricap_km", 40))


# ---------------------------------------------------------------- bildirim kuralları
SEVIYE_SIRASI = {"düşük": 0, "orta": 1, "yüksek": 2}
KADEME_SIRASI = {"takip": 0, "onlem": 1}


def bildirim_ayari() -> dict:
    """esikler.yaml → bildirim. en_dusuk_seviye: bu seviyeden itibaren her risk penceresi bildirilir
    ("düşük" = her pencere; kural: modeller ayrışsa da uyarı silinmez, güven etiketiyle gider).
    tolerans_saat: pencereler arasında bu kadar boşluk varsa bile aynı olay sayılır."""
    return {"en_dusuk_seviye": "düşük", "tolerans_saat": 3, **AYAR.get("bildirim", {})}


def onceki_bildirim(s, sera_id: int, olay: str, bas: datetime, bit: datetime, senaryo: str | None,
                    tolerans: timedelta) -> tuple[bool, str | None, str | None]:
    """Aynı olay için daha önce bildirim gitti mi? (var_mi, gönderilen en yüksek güven, en yüksek kademe).

    Aynı olay = aynı sera ve olay türü, aynı senaryo durumu (demo mesajı gerçek uyarıyı engellemez) ve
    örtüşen ya da en fazla `tolerans` aralıklı pencere. Tahmin her saat güncellenip pencere birkaç saat
    kaysa da aynı gece için ikinci mesaj gitmez. Bitişi kayıtlı olmayan eski kayıtlarda pencere 6 saat sayılır.
    Kademesi kayıtlı olmayan eski kayıtlar "onlem" sayılır (o sürümün her mesajı önlem uyarısıydı).
    """
    bitis = func.coalesce(db.Bildirim.pencere_bitis, db.Bildirim.pencere_baslangic + timedelta(hours=6))
    kosul = [db.Bildirim.sera_id == sera_id, db.Bildirim.olay == olay,
             db.Bildirim.pencere_baslangic < bit + tolerans, bitis > bas - tolerans]
    kosul.append(db.Bildirim.senaryo.is_(None) if senaryo is None else db.Bildirim.senaryo == senaryo)
    kayitlar = s.execute(select(db.Bildirim.guven, db.Bildirim.kademe).where(*kosul)).all()
    if not kayitlar:
        return False, None, None
    bilinen = [g for g, _ in kayitlar if g in SEVIYE_SIRASI]
    kademe = max((k if k in KADEME_SIRASI else "onlem" for _, k in kayitlar), key=KADEME_SIRASI.get)
    return True, (max(bilinen, key=SEVIYE_SIRASI.get) if bilinen else None), kademe


# ---------------------------------------------------------------- bekleyen bildirimler
def kuyrugu_gonder(s, saat: int = 6) -> int:
    """Çevrim dışıyken 'kuyrukta' kalan (ya da hata alan) son `saat` saatin mesajlarını yeniden dener."""
    sinir = datetime.now(timezone.utc) - timedelta(hours=saat)
    bekleyen = s.execute(
        select(db.Bildirim, db.Ciftci.telegram_chat_id)
        .join(db.Sera, db.Bildirim.sera_id == db.Sera.id).join(db.Ciftci, db.Sera.ciftci_id == db.Ciftci.id)
        .where(db.Bildirim.durum.in_(("kuyrukta", "hata")), db.Bildirim.gonderim_zamani >= sinir,
               db.Ciftci.bildirim_acik.isnot(False))).all()
    n = 0
    for b, chat in bekleyen:
        durum = bildirim.telegram_gonder(chat, b.mesaj)
        if durum != b.durum:
            b.durum, b.gonderim_zamani = durum, datetime.now(timezone.utc)
            n += durum == "gonderildi"
    return n


# ---------------------------------------------------------------- hat
def duzeltme_acik() -> bool:
    """Canlı hesapta tahmin düzeltme açık mı: TAHMIN_DUZELTME ortam değişkeni, yoksa veri.tahmin_duzeltme (#4)."""
    e = os.getenv("TAHMIN_DUZELTME", "").strip().lower()
    if e:
        return e in ("1", "true", "evet", "acik", "açık")
    return bool(AYAR.get("veri", {}).get("tahmin_duzeltme", False))


def demo_gercek_seralar() -> bool:
    """Demo senaryosu gerçek (örnek olmayan) seralara da uygulansın mı? DEMO_GERCEK_SERALAR=1 (varsayılan 0).
    Sunum için: ekibin telefonu bir örnek çiftçiye değil kendi serasına bağlıysa demo mesajı ancak böyle gider.
    Isıtıcı kararı ölçüme bağlı olduğu için sahte risk kaydı ısıtıcıyı açmaz. Cihaz yine de son risk kaydını okur:
    demo don penceresi boyunca bağlı serada pompa sulama yapmaz ve OLED'de don uyarısı görünür.
    Gerçek çiftçilerin olduğu bir kurulumda açık bırakmayın."""
    return os.getenv("DEMO_GERCEK_SERALAR", "0").strip().lower() in ("1", "true", "evet")


_KILIT = threading.Lock()
_SON_TAHMIN_YASI: dict = {"saat": None, "zaman": None}


def onbellek_azami_saat() -> float:
    return float(AYAR.get("veri", {}).get("onbellek_azami_saat", 12))


def tahmin_eski_mi() -> dict | None:
    """Son hesap, onbellek_azami_saat'ten eski bir kayıtlı tahminle mi yapıldı? {"saat": yaş} ya da None.
    İnternet uzun süre kesilince sistem eski tahminle sessizce "risk yok" demesin; panel bunu kırmızı gösterir."""
    y = _SON_TAHMIN_YASI["saat"]
    return {"saat": round(y)} if y is not None and y > onbellek_azami_saat() else None


def calistir(senaryo: str | None = None, bildir: bool = True, sera_idleri: list[int] | None = None) -> dict:
    """Aynı anda tek hesap çalışır. Saatlik hesap, panelden elle tetikleme, demo senaryosu ve yeni sera hesabı
    çakışırsa ikisi de aynı pencere için "bildirim yok" görüp aynı uyarıyı iki kez gönderebiliyordu
    (Telegram mesajı veritabanı kaydından önce gider). Sonraki çağrı öncekinin bitmesini bekler."""
    with _KILIT:
        return _calistir(senaryo, bildir, sera_idleri)


def _calistir(senaryo: str | None = None, bildir: bool = True, sera_idleri: list[int] | None = None) -> dict:
    """Seralar için (varsayılan: hepsi) risk skorlarını hesaplar ve yazar; risk penceresi için bildirim gönderir.

    Demo senaryosu varsayılan olarak yalnızca örnek (temsili) seralara uygulanır: gerçek çiftçinin serasına sahte
    risk kaydı yazılmaz ve "DEMO" işaretli de olsa ona mesaj gitmez. Sunumda ekibin kendi Telegram'ı gerçek bir
    seraya bağlıysa DEMO_GERCEK_SERALAR=1 ile senaryo bütün seralara uygulanır (bkz. demo_gercek_seralar).

    Bildirim kuralı (bildirim_ayari): seviyesi en_dusuk_seviye ve üstü olan her pencere, güven etiketiyle
    bildirilir. Kademe (skor.olay_degerlendir): en az iki model eşiği dar payla aşıyorsa "önlem alın",
    değilse "takip edin" notu. Aynı olay için tekrar mesaj gitmez; takipten önleme geçerse ya da önlem
    kademesinde güven artarsa güncelleme gider (onceki_bildirim).
    """
    if senaryo is not None and senaryo not in SENARYOLAR:
        raise ValueError(f"bilinmeyen senaryo: {senaryo}")
    a = skor.SkorAyari.yamldan(AYAR)
    s_ayar = AYAR.get("skor", {})
    b_ayar = bildirim_ayari()
    simdi = simdi_yerel()
    ozet = {"zaman": _iso(simdi), "senaryo": senaryo, "sera_sayisi": 0, "kayit_sayisi": 0,
            "yuksek": 0, "bildirimler": [], "veri_kaynaklari": {}, "hatalar": []}

    duz_tablo = None
    if duzeltme_acik():
        try:
            duz_tablo = duzeltme.yukle()
        except Exception as e:
            ozet["hatalar"].append(f"tahmin düzeltme tablosu okunamadı: {e}")
    ozet["tahmin_duzeltme"] = duz_tablo is not None

    with db.oturum() as s:
        if bildir:
            try:
                ozet["kuyruktan_gonderilen"] = kuyrugu_gonder(s)
            except Exception as e:
                ozet["hatalar"].append(f"bekleyen bildirimler: {e}")
        seralar = _sera_listesi(s, sera_idleri, yalniz_ornek=senaryo is not None and not demo_gercek_seralar())
        ozet["sera_sayisi"] = len(seralar)
        gruplar: dict[tuple, list[dict]] = {}
        for sera in seralar:
            gruplar.setdefault((round(sera["enlem"], 2), round(sera["boylam"], 2)), []).append(sera)

        uyarilacak = []
        en_eski_yas = 0.0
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
                yas = (datetime.now() - datetime.fromisoformat(tahmin["onbellek_zamani"])).total_seconds() / 3600
                en_eski_yas = max(en_eski_yas, yas)
                if yas > onbellek_azami_saat():
                    ozet["hatalar"].append(f"{enlem},{boylam}: tahmin {yas:.0f} saattir güncellenemedi; "
                                           "risk bilgisi eski tahmine dayanıyor")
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
                # Bir seranın skor/kayıt adımı beklenmedik bir veriyle hata verirse yalnızca o sera atlanır;
                # diğer seraların hesabı ve bildirimi sürer. begin_nested: o seranın yarım kalan kayıtları geri
                # alınır (sayaçlar ve uyarı listesi ancak sera tümüyle başarılıysa güncellenir).
                try:
                    with s.begin_nested():
                        sera_modeller = sera_ici_tahmin(tahmin["saatler"], ham, modeller, kal)
                        yerel_kayit = yerel_yuksek = 0
                        sera_adaylar = []
                        for olay in skor.OLAYLAR:
                            e, temsili = esik(sera["urun"], olay)
                            sonuc = skor.olay_degerlendir(tahmin["saatler"], sera_modeller, e, olay, a, dinamik,
                                                          simdi, olasiliklar[olay])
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
                            yerel_kayit += 1
                            if sonuc["seviye"] == "yüksek":
                                yerel_yuksek += 1
                            en_dusuk = SEVIYE_SIRASI.get(b_ayar["en_dusuk_seviye"], 0)
                            # Model sayısı mesajı engellemez: iki modelin uyuşmadığı pencere "takip" notu gider (#4)
                            adaylar = [p for p in pencereler if SEVIYE_SIRASI.get(p["seviye"], 0) >= en_dusuk]
                            if senaryo:
                                # demo: yalnızca senaryonun eklediği olay (en güçlü pencere) gider; gerçek
                                # tahmindeki başka pencereler "DEMO" etiketiyle gönderilmesin
                                adaylar = [max(adaylar, key=lambda p: p["skor"])] if adaylar and olay == senaryo else []
                            for p in adaylar:
                                sera_adaylar.append((sera, olay, p, temsili))
                except Exception as hata:
                    ozet["hatalar"].append(f"sera {sera['id']} risk hesabı atlandı: {hata}")
                    continue
                if kal:
                    ozet["kalibre_sera"] = ozet.get("kalibre_sera", 0) + 1
                sera["kalibre"] = kal is not None
                ozet["kayit_sayisi"] += yerel_kayit
                ozet["yuksek"] += yerel_yuksek
                uyarilacak.extend(sera_adaylar)
        s.flush()

        if bildir:
            import time
            tolerans = timedelta(hours=b_ayar["tolerans_saat"])
            # Dil modeli için bekleme bütçesi ÇALIŞTIRMA başına toplamdır (mesaj başına değil): 8 sera × 2 olay
            # her biri ayrı ayrı beklerse senaryo dakikalar sürer. Bütçe bitince kalan mesajlar şablonla gider.
            llm_son = time.monotonic() + bildirim.llm_bekleme_sn()
            if senaryo and uyarilacak:
                # demo her çalıştırmada yeniden gönderilir (prova + sunum): önceki demo kayıtları silinir.
                # Gerçek uyarı kayıtlarına (senaryo boş) dokunulmaz.
                s.execute(delete(db.Bildirim).where(db.Bildirim.senaryo == senaryo,
                                                    db.Bildirim.sera_id.in_({x[0]["id"] for x in uyarilacak})))
            for sera, olay, p, temsili in uyarilacak:
                bas = datetime.fromisoformat(p["baslangic"]).replace(tzinfo=TZ)
                bit = datetime.fromisoformat(p["bitis"]).replace(tzinfo=TZ)
                var, eski_guven, eski_kademe = onceki_bildirim(s, sera["id"], olay, bas, bit, senaryo, tolerans)
                kademe = p.get("kademe", "onlem")
                # Aynı olay için bildirim gittiyse yeni mesaj yalnızca durum ağırlaştığında gider: takip → önlem,
                # ya da önlem kademesindeyken güven artışı. Takipte kalınırken güven artarsa ikinci not gitmez
                # (gürültü olur; netleşirse zaten "önlem alın" gelecek). Önlemden takibe inişte mesaj gitmez.
                # Güveni kayıtlı olmayan eski kayıtlar (önceki sürüm yalnızca 'yüksek' seviyeyi bildiriyordu)
                # güncelleme sebebi sayılmaz.
                kademe_artti = var and KADEME_SIRASI[kademe] > KADEME_SIRASI[eski_kademe]
                guven_artti = (var and kademe == "onlem" and eski_guven is not None
                               and SEVIYE_SIRASI.get(p["guven"], 0) > SEVIYE_SIRASI[eski_guven])
                if var and (KADEME_SIRASI[kademe] < KADEME_SIRASI[eski_kademe] or not (kademe_artti or guven_artti)):
                    continue
                u = bildirim.uyari_metni(sera, olay, p, temsili, senaryo, simdi, sera_ici=sera.get("kalibre", False),
                                         bekleme=llm_son - time.monotonic())
                metin = u["metin"]
                if kademe_artti:
                    metin = f"🔁 Güncelleme: tahminler netleşti, artık önlem alın.\n{metin}"
                elif guven_artti:
                    metin = f"🔁 Güncelleme: modeller artık daha uyumlu, güven {eski_guven} → {p['guven']}.\n{metin}"
                durum = bildirim.telegram_gonder(sera["chat_id"], metin)
                try:
                    with s.begin_nested():  # eşzamanlı iki hesaplama aynı kaydı yazarsa hat durmasın
                        s.add(db.Bildirim(sera_id=sera["id"], olay=olay, pencere_baslangic=bas, pencere_bitis=bit,
                                          guven=p["guven"], kademe=kademe, senaryo=senaryo, durum=durum, mesaj=metin))
                except IntegrityError:
                    ozet["hatalar"].append(f"sera {sera['id']} {olay}: bildirim kaydı zaten var")
                    continue
                ozet["bildirimler"].append({"sera_id": sera["id"], "olay": olay, "durum": durum, "mesaj": metin,
                                            "guven": p["guven"], "kademe": kademe, "guncelleme": var,
                                            "metin_kaynagi": u["kaynak"], "deneme": len(u["denemeler"])})

    # yalnızca gerçek hesapta tahmin yaşını güncelle (demo senaryosu tahmini değiştirir)
    if senaryo is None:
        canli = any(k == "canli" for k in ozet["veri_kaynaklari"].values())
        _SON_TAHMIN_YASI["saat"] = 0.0 if canli else (en_eski_yas if ozet["veri_kaynaklari"] else None)
        _SON_TAHMIN_YASI["zaman"] = ozet.get("onbellek_zamani") if not canli else None
    try:
        gunluk.yaz("hesaplama", ozet)
    except Exception as e:  # günlük yazılamasa da hat durmaz
        log.warning("günlük yazılamadı: %s", e)
    log.info("Hesaplama bitti: %s sera, %s kayıt, %s yüksek, %s bildirim",
             ozet["sera_sayisi"], ozet["kayit_sayisi"], ozet["yuksek"], len(ozet["bildirimler"]))
    return ozet
