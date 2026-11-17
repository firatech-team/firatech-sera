"""Bildirim adımı: risk pencereleri için çiftçiye Telegram mesajı, iki kademeli (#4).

  önlem ("⚠️ ... Önlem alın: ...") : en az iki model eşiği dar payla aşıyor (skor.olay_degerlendir → kademe)
  takip ("👀 Takip edin: ...")     : risk var ama henüz netleşmedi; önlem istenmez, gece tahminleri izlenir.
                                     Netleşirse aynı gece için "önlem alın" güncellemesi gider (hesaplama).

Mesajdaki her saat ve sıcaklık doğrudan risk çıktısından gelir (dil modeli yok, uydurma sayı yok).
TELEGRAM_BOT_TOKEN tanımlı değilse ya da "DUMMY" ile başlıyorsa mesaj gönderilmez, "kuru_calisma"
olarak günlüğe ve bildirimler tablosuna yazılır — demo ve test böylece token olmadan çalışır.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone

import httpx

from .ayar import URUN_ADLARI

log = logging.getLogger("firatech.bildirim")

GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
AKSIYONLAR = {
    "don": "Önlem alın: ısıtmayı {hazirlik} hazır tutun; örtü ve kapıları kontrol edin.",
    "sicak": "Önlem alın: havalandırma ve gölgelemeyi {hazirlik} açın; sulamayı sabah erken yapın.",
}
TAKIP = {
    "don": "Şimdilik önlem gerekmiyor; ısıtmanın çalıştığını kontrol edin. Tahminler netleşirse \"önlem alın\" uyarısı gelecek.",
    "sicak": "Şimdilik önlem gerekmiyor; havalandırmanın çalıştığını kontrol edin. Tahminler netleşirse \"önlem alın\" uyarısı gelecek.",
}


def _dt(x) -> datetime:
    return x if isinstance(x, datetime) else datetime.fromisoformat(x)


def bulunma_eki(ad: str) -> str:
    """'Kumluca' → "Kumluca'daki", 'Serik' → "Serik'teki" (ünlü uyumu + sert ünsüz)."""
    unluler = [h for h in ad.lower() if h in "aıoueiöü"]
    kalin = not unluler or unluler[-1] in "aıou"
    sert = ad[-1].lower() in "fstkçşhp"
    return f"{ad}'{'t' if sert else 'd'}{'a' if kalin else 'e'}ki"


def gun_tarih(x) -> str:
    """'Salı 17.11': gün adı tek başına bir hafta sonrasıyla karışıyor (7 günlük tahmin), tarih eklenir."""
    d = _dt(x)
    return f"{GUNLER[d.weekday()]} {d:%d.%m}"


def aralik(bas, bit) -> str:
    """'Salı 17.11 02:00–10:00' ya da gün değişiyorsa 'Çarşamba 11.11 21:00 – Perşembe 12.11 10:00'."""
    bas, bit = _dt(bas), _dt(bit)
    if bas.date() == bit.date():
        return f"{gun_tarih(bas)} {bas:%H:%M}–{bit:%H:%M}"
    return f"{gun_tarih(bas)} {bas:%H:%M} – {gun_tarih(bit)} {bit:%H:%M}"


def gun_saat(x) -> str:
    d = _dt(x)
    return f"{gun_tarih(d)} {d:%H:%M}"


def mesaj_olustur(sera: dict, olay: str, pencere: dict, temsili_esik: bool = False,
                  senaryo: str | None = None, simdi: datetime | None = None, sera_ici: bool = False) -> str:
    """Ör.: Perşembe 02:00–06:00 arası Kumluca'daki domates seranızda (Sera 3) don riski yüksek ...

    pencere["kademe"] == "takip" ise "Takip edin" notu; yoksa (önlem ya da eski kayıt) önlem uyarısı.
    """
    bas, bit = _dt(pencere["baslangic"]), _dt(pencere["bitis"])
    urun = URUN_ADLARI.get(sera["urun"], sera["urun"])
    olay_adi = "don" if olay == "don" else "aşırı sıcak"
    uc = "en düşük" if olay == "don" else "en yüksek"
    takip = pencere.get("kademe") == "takip"
    satirlar = []
    if senaryo and demo_etiketi():
        satirlar.append("🧪 DEMO SENARYOSU — gerçek tahmin değildir.")
    # pilot bölge dışındaki serada ilçe adı yok (hesaplama.bolge_ilcesi → None)
    yer = f"{aralik(bas, bit)} arası {bulunma_eki(sera['ilce']) + ' ' if sera.get('ilce') else ''}{urun} seranızda ({sera['ad']})"
    if takip:
        satirlar.append(f"👀 Takip edin: {yer} {olay_adi} ihtimali var (risk skoru {pencere['skor']:.2f}).")
    else:
        satirlar.append(f"⚠️ {yer} {olay_adi} riski {pencere['seviye']} (risk skoru {pencere['skor']:.2f}).")
    satirlar.append(
        f"Beklenen {uc} {'sera içi' if sera_ici else 'dış'} sıcaklık {pencere['uc_deger_c']}°C ({_dt(pencere['uc_saat']):%H:%M}"
        f"{', sensörle kalibre' if sera_ici else ''}); "
        f"{pencere['model_sayisi']} hava modeli eşiğe yaklaşıyor (güven {pencere['guven']}), "
        f"ama tahminler önlem gerektirecek kadar {'düşmüyor' if olay == 'don' else 'yükselmiyor'}."
        if takip else
        f"Beklenen {uc} {'sera içi' if sera_ici else 'dış'} sıcaklık {pencere['uc_deger_c']}°C ({_dt(pencere['uc_saat']):%H:%M}"
        f"{', sensörle kalibre' if sera_ici else ''}); "
        f"{pencere['model_sayisi']} hava modeli eşiği aşıyor, güven {pencere['guven']}."
    )
    if takip:
        satirlar.append(TAKIP[olay])
    else:
        hazirlik = _dt(pencere["hazirlik_saati"])
        zaman = "hemen" if simdi and hazirlik <= simdi else f"{gun_saat(hazirlik)} itibarıyla"
        satirlar.append(AKSIYONLAR[olay].format(hazirlik=zaman))
    if temsili_esik:
        satirlar.append("Not: ürün eşiği uzman teyidi bekliyor.")
    return "\n".join(satirlar)


def demo_etiketi() -> bool:
    """Senaryo mesajlarının başına 'DEMO SENARYOSU' satırı eklensin mi (DEMO_ETIKETI, varsayılan 1).

    0 yapılırsa demo mesajı gerçek uyarıyla aynı görünür (sunum için). Gerçek çiftçiler kayıtlıyken
    senaryo çalıştırılacaksa açık bırakın: aksi halde sahte bir uyarıyı gerçek sanabilirler. Panel ve
    veritabanı senaryoyu her durumda işaretler.
    """
    return os.getenv("DEMO_ETIKETI", "1").strip().lower() not in ("0", "false", "hayir", "hayır")


def token() -> str | None:
    t = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    return None if not t or t.upper().startswith("DUMMY") else t


def telegram_gonder(chat_id: str | None, metin: str) -> str:
    """Durum döndürür: gonderildi | kuru_calisma | sohbet_yok | kuyrukta (çevrim dışı) | hata."""
    if not chat_id:
        return "sohbet_yok"
    t = token()
    if t is None:
        log.info("[kuru çalışma] %s ← %s", chat_id, metin.replace("\n", " | "))
        return "kuru_calisma"
    from . import ag
    if not ag.cevrimici("api.telegram.org"):
        return "kuyrukta"
    try:
        r = httpx.post(f"https://api.telegram.org/bot{t}/sendMessage",
                       json={"chat_id": chat_id, "text": metin}, timeout=10)
        r.raise_for_status()
        return "gonderildi"
    except Exception as e:  # ağ hatası uyarıyı kaybettirmez; durum tabloya yazılır
        log.warning("Telegram hatası: %s", e)
        return "hata"


# ------------------------------------------------------------------ dil modeliyle metin + doğrulama
_llm_onbellek: dict[tuple, dict] = {}
_llm_isler: dict[tuple, "Future"] = {}       # arka planda üretilmekte olan metinler
_llm_havuz = None                            # tek işçi: yerel model zaten sırayla çalışır


def _havuz():
    global _llm_havuz
    if _llm_havuz is None:
        from concurrent.futures import ThreadPoolExecutor
        _llm_havuz = ThreadPoolExecutor(max_workers=1, thread_name_prefix="llm")
    return _llm_havuz


def llm_bekleme_sn() -> float:
    """Uyarıyı dil modeli için en fazla kaç saniye bekletiriz (LLM_BEKLEME_SN, varsayılan 4).

    Süre dolarsa uyarı şablonla HEMEN gider; metin arka planda üretilmeye devam eder ve aynı
    pencere için sonraki mesajlarda (güncelleme, panel, sonraki saat) kullanılır. Uyarı hiç gecikmez.
    """
    try:
        return max(0.0, float(os.getenv("LLM_BEKLEME_SN", "4")))
    except ValueError:
        return 4.0


def _llm_uret(istem: str, risk: dict) -> dict:
    from . import dogrulama, uyari
    try:
        return dogrulama.dogrulanmis_uyari(risk, lambda _: uyari.llm_cagir(istem), lambda _: "")
    except Exception as e:  # dil modeline ulaşılamadı → şablon
        log.warning("dil modeli: %s", e)
        return {"mesaj": "", "kaynak": "sablon", "denemeler": [{"hata": str(e)}]}


def _llm_sonucu(anahtar: tuple, istem: str, risk: dict, bekleme: float | None = None) -> dict | None:
    """Önbellekte varsa onu, yoksa arka planda üretimi başlatıp en fazla `bekleme` (varsayılan llm_bekleme_sn()) bekler."""
    from concurrent.futures import TimeoutError as ZamanAsimi
    if anahtar in _llm_onbellek:
        return _llm_onbellek[anahtar]
    is_ = _llm_isler.get(anahtar)
    if is_ is None:
        is_ = _havuz().submit(_llm_uret, istem, risk)
        _llm_isler[anahtar] = is_

        def bitti(f, k=anahtar):
            _llm_onbellek[k] = f.result()
            _llm_isler.pop(k, None)
        is_.add_done_callback(bitti)
    bekleme = llm_bekleme_sn() if bekleme is None else max(0.0, bekleme)
    try:
        return is_.result(timeout=bekleme)
    except ZamanAsimi:
        log.info("dil modeli %.1f sn içinde yetişmedi; uyarı şablonla gidiyor, metin arka planda", bekleme)
        return None


def uyari_metni(sera: dict, olay: str, pencere: dict, temsili_esik: bool = False, senaryo: str | None = None,
                simdi: datetime | None = None, sera_ici: bool = False, bekleme: float | None = None) -> dict:
    """{"metin", "kaynak": dil_modeli | sablon, "denemeler"}.

    Dil modeli (LLM_SAGLAYICI=ollama) yalnızca uyarı cümlelerini yazar; metindeki her saat ve sıcaklık,
    ilçe ve ürün dogrulama.dogrula ile risk çıktısına karşı kontrol edilir (en fazla 3 deneme), tutmazsa
    sabit şablon kullanılır. Sera adı, skor, demo ve "teyit bekliyor" notları kodla eklenir.
    Aynı ilçe/ürün/pencere için üretilen metin önbellekten kullanılır (çok sera = tek çağrı).
    """
    from . import uyari
    sablon = mesaj_olustur(sera, olay, pencere, temsili_esik, senaryo, simdi, sera_ici)
    if not uyari.llm_etkin() or pencere.get("kademe") == "takip":   # takip notu kısa ve sabit: dil modeli yok
        return {"metin": sablon, "kaynak": "sablon", "denemeler": []}
    urun_adi = URUN_ADLARI.get(sera["urun"], sera["urun"])
    hazirlik_gecti = bool(simdi and _dt(pencere["hazirlik_saati"]) <= simdi)
    anahtar = (sera["ilce"], urun_adi, olay, pencere["baslangic"], pencere["bitis"], pencere["uc_deger_c"],
               pencere["guven"], sera_ici, hazirlik_gecti)
    istem = uyari.sera_istemi(sera.get("ilce") or "belirtilmedi (ilçe adı yazma)", urun_adi, olay, pencere, sera_ici, hazirlik_gecti)
    risk = uyari.dogrulama_sozlugu(sera.get("ilce") or "", urun_adi, pencere)
    s = _llm_sonucu(anahtar, istem, risk, bekleme)
    if s is None:   # model henüz yazıyor → bekletme, şablonla gönder
        return {"metin": sablon, "kaynak": "sablon", "denemeler": [{"hata": "arka planda üretiliyor"}]}
    if s["kaynak"] != "dil_modeli":
        return {"metin": sablon, "kaynak": "sablon", "denemeler": s["denemeler"]}
    satirlar = []
    if senaryo and demo_etiketi():
        satirlar.append("🧪 DEMO SENARYOSU — gerçek tahmin değildir.")
    satirlar.append(f"⚠️ Önlem alın · {sera['ad']} · {'don' if olay == 'don' else 'aşırı sıcak'} riski {pencere['seviye']}")
    satirlar.append(s["mesaj"])
    satirlar.append(f"(risk skoru {pencere['skor']:.2f} · {pencere['model_sayisi']} hava modeli"
                    f"{' · sensörle kalibre' if sera_ici else ''})")
    if temsili_esik:
        satirlar.append("Not: ürün eşiği uzman teyidi bekliyor.")
    return {"metin": "\n".join(satirlar), "kaynak": "dil_modeli", "denemeler": s["denemeler"]}


# ---------------------------------------------------------------- cihaz çevrimdışı bildirimi
# Okuma göndermeyi kesen (sensörü kapanan / bağlantısı kopan) cihaz için çiftçiye Telegram bilgisi,
# yeniden veri gelince "aktif" bilgisi. Durum bellekte tutulur; sunucu yeniden başlarsa ilk tarama
# sessizce mevcut durumu kaydeder (açılışta eski çevrimdışı cihazlar için mesaj yağmuru olmaz).
_CEVRIMDISI_BILDIRILEN: set[str] = set()
_cevrimdisi_ilk_tarama = True


def cihaz_cevrimdisi_esigi_dk() -> int:
    """Bir cihaz kaç dakika veri göndermezse 'çevrimdışı' sayılır (CIHAZ_CEVRIMDISI_DK, varsayılan 10)."""
    try:
        return max(1, int(os.getenv("CIHAZ_CEVRIMDISI_DK", "10")))
    except ValueError:
        return 10


def _cihaz_durum_bildir(s, cihaz, kapandi: bool) -> None:
    from . import db
    sera = s.get(db.Sera, cihaz.sera_id)
    if sera is None:
        return
    ciftci = sera.ciftci
    if ciftci is None or not ciftci.telegram_chat_id or not ciftci.bildirim_acik:
        return
    if kapandi:
        metin = (f"⚠️ \"{sera.ad}\" serasının sensöründen {cihaz_cevrimdisi_esigi_dk()} dakikadır veri gelmiyor; "
                 "bağlantısı kopmuş olabilir. Cihazın elektriğini ve Wi-Fi bağlantısını kontrol edin.")
    else:
        metin = f"✅ \"{sera.ad}\" serasının sensörü yeniden veri göndermeye başladı."
    telegram_gonder(ciftci.telegram_chat_id, metin)


def cihaz_cevrimdisi_tara() -> None:
    """Son CIHAZ_CEVRIMDISI_DK dakikadır veri göndermeyen cihazlar için çiftçiye 'sensör kapandı',
    yeniden veri gelince 'sensör aktif' bildirir. Yalnızca en az bir kez bağlanmış gerçek cihazları izler."""
    global _cevrimdisi_ilk_tarama
    from sqlalchemy import select

    from . import db
    if not db.veritabani_adresi():
        return
    esik = timedelta(minutes=cihaz_cevrimdisi_esigi_dk())
    simdi = datetime.now(timezone.utc)
    with db.oturum() as s:
        for c in s.scalars(select(db.Cihaz).where(db.Cihaz.tur == "cihaz")).all():
            if c.son_gorulme is None:
                continue                                   # hiç veri göndermemiş: "kapandı" sayılmaz
            cevrimdisi = (simdi - c.son_gorulme) > esik
            bildirilmis = c.cihaz_id in _CEVRIMDISI_BILDIRILEN
            if _cevrimdisi_ilk_tarama:
                if cevrimdisi:
                    _CEVRIMDISI_BILDIRILEN.add(c.cihaz_id)  # açılışta sessizce kaydet
                continue
            if cevrimdisi and not bildirilmis:
                _CEVRIMDISI_BILDIRILEN.add(c.cihaz_id)
                _cihaz_durum_bildir(s, c, kapandi=True)
            elif not cevrimdisi and bildirilmis:
                _CEVRIMDISI_BILDIRILEN.discard(c.cihaz_id)
                _cihaz_durum_bildir(s, c, kapandi=False)
    _cevrimdisi_ilk_tarama = False
