"""Fıratech Telegram botu (uzun yoklama / long polling, bağımlılık: yalnızca httpx).

Komutlar
    /kayit       Telegram üzerinden kayıt: ad → ürün (düğme) → sera konumu (konum paylaş)
    /seraekle    kayıtlı çiftçiye yeni sera ekler (ürün → konum)
    /start KOD   kurumun panelden/API'den yaptığı kaydı bu sohbete bağlar
    /durum       seraların güncel don ve aşırı sıcak riski
    /iptal       yarım kalan kaydı iptal eder
    /yardim      komut listesi

Uyarı mesajlarını bot değil backend gönderir (backend/app/bildirim.py); bot kayıt ve sorgu yapar.

Ortam değişkenleri
    TELEGRAM_BOT_TOKEN   BotFather token'ı. Boş ya da "DUMMY..." ise bot beklemede kalır, çökmez.
    API_ADRESI           backend adresi (varsayılan http://backend:8000)
    BOT_API_ANAHTARI     backend'in /api/telegram/* uçları için paylaşılan anahtar
"""
from __future__ import annotations

import logging
import os
import time

import httpx


def _ek_sertifikalar() -> None:
    """HTTPS'i araya giren yazılım (antivirüs, proxy) varsa bilgisayarın kök sertifikalarını certifi'ye ekler.

    Ayrıntı: backend/app/sertifika.py. kurulum/sertifika/*.pem yoksa hiçbir şey değişmez.
    """
    import tempfile
    from pathlib import Path
    if os.getenv("SSL_CERT_FILE"):
        return
    d = Path(os.getenv("EK_SERTIFIKA_DIZINI", "/app/sertifika"))
    try:
        ek = "".join(p.read_text(encoding="utf-8", errors="ignore") for p in sorted(d.glob("*.pem"))) if d.is_dir() else ""
        if "BEGIN CERTIFICATE" not in ek:
            return
        import certifi
        hedef = Path(tempfile.gettempdir()) / "firatech_ca.pem"
        hedef.write_text(Path(certifi.where()).read_text(encoding="utf-8") + "\n" + ek, encoding="utf-8")
        os.environ["SSL_CERT_FILE"] = str(hedef)
    except OSError:
        pass


_ek_sertifikalar()

logging.basicConfig(level=os.getenv("LOG_SEVIYESI", "INFO"), format="%(asctime)s bot %(levelname)s %(message)s")
# httpx her isteğin adresini INFO düzeyinde yazar; Telegram adresinde bot token'ı geçer. Log'a sızmasın.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
log = logging.getLogger("firatech.bot")

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
API = os.getenv("API_ADRESI", "http://backend:8000").rstrip("/")
ANAHTAR = os.getenv("BOT_API_ANAHTARI", "")
OLAY = {"don": "❄️ Don", "sicak": "☀️ Aşırı sıcak"}
SEVIYE_ISARETI = {"yüksek": "🔴", "orta": "🟠", "düşük": "🟢"}
URUNLER = {"domates": "🍅 Domates", "biber": "🌶️ Biber", "salatalik": "🥒 Salatalık"}

GUNLER = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]


def _aralik(bas: str, bit: str) -> str:
    """'Per 12.11 00:00–07:00' ya da gün değişiyorsa 'Çar 11.11 21:00 – Per 12.11 10:00'."""
    from datetime import datetime
    b, s = datetime.fromisoformat(bas), datetime.fromisoformat(bit)
    gun = lambda d: f"{GUNLER[d.weekday()]} {d:%d.%m}"
    return f"{gun(b)} {b:%H:%M}–{s:%H:%M}" if b.date() == s.date() else f"{gun(b)} {b:%H:%M} – {gun(s)} {s:%H:%M}"


YARDIM = (
    "Fıratech sera erken uyarı botu\n\n"
    "/kayit — kaydolun (ad, ürün, sera konumu)\n"
    "/seraekle — yeni sera ekleyin\n"
    "/durum — seralarınızın güncel riski\n"
    "/seralar — seralarınızı görün, ürününü değiştirin ya da silin\n"
    "/durdur — uyarıları durdurun (/devam ile yeniden açın)\n"
    "/web — web sitesinde şifre oluşturmak ya da yenilemek için kod alın\n"
    "/sil — kaydınızı ve verilerinizi silin\n"
    "/start KOD — kurumunuzun verdiği kodla kaydınızı bağlayın\n"
    "/iptal — yarım kalan işlemi iptal edin\n\n"
    "Don ya da aşırı sıcak riski yaklaştığında, saat aralığı ve ne yapmanız gerektiğiyle size otomatik mesaj gelir."
)

# sohbet başına kayıt akışı durumu: {"adim": "ad"|"urun"|"konum", "ad": ..., "urun": ..., "ciftci_id": ...}
AKIS: dict[int, dict] = {}


# ------------------------------------------------------------------ Telegram ve API yardımcıları
# Bağlantılar açık tutulur (keep-alive): her istekte yeniden TLS el sıkışması yapılmaz, yanıt hızlanır.
_TG = httpx.Client(timeout=40)
_API = httpx.Client(timeout=20)
TEKRAR = 3            # geçici ağ hatasında deneme sayısı
TEKRAR_BEKLEME = 0.6  # saniye; her denemede katlanır


def tg(yontem: str, **veri) -> dict:
    r = _TG.post(f"https://api.telegram.org/bot{TOKEN}/{yontem}", json=veri)
    r.raise_for_status()
    return r.json()


def gonder(chat_id: int | str, metin: str, **ek) -> bool:
    """Mesajı gönderir; geçici ağ hatasında yeniden dener. Eskiden tek deneme vardı ve hata sessizce yutuluyordu:
    kullanıcı komutu yazıyor, yanıt gelmiyor, ikinci kez yazınca çalışıyordu."""
    for deneme in range(TEKRAR):
        try:
            tg("sendMessage", chat_id=chat_id, text=metin, **ek)
            return True
        except httpx.HTTPStatusError as e:
            if e.response.status_code < 500 and e.response.status_code != 429:
                log.warning("mesaj reddedildi (%s): %s", e.response.status_code, e.response.text[:200])
                return False                       # 4xx: yeniden denemek sonucu değiştirmez
            log.warning("mesaj gönderilemedi (deneme %s): %s", deneme + 1, e)
        except Exception as e:
            log.warning("mesaj gönderilemedi (deneme %s): %s", deneme + 1, e)
        time.sleep(TEKRAR_BEKLEME * (deneme + 1))
    return False


def api(yontem: str, yol: str, **kw) -> httpx.Response:
    """Backend çağrısı. Bağlantı kurulamazsa (kopmuş keep-alive, backend yeniden başlıyor) yeniden dener; bu hata
    istek sunucuya ulaşmadan oluştuğu için POST'ta da güvenlidir. Zaman aşımı yalnızca okumalarda (GET) yinelenir."""
    for deneme in range(TEKRAR):
        try:
            return _API.request(yontem, f"{API}{yol}", headers={"X-Bot-Anahtari": ANAHTAR}, **kw)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.RemoteProtocolError) as e:
            hata = e
        except httpx.TimeoutException as e:
            if yontem.upper() != "GET":
                raise
            hata = e
        log.warning("backend isteği başarısız (%s %s, deneme %s): %s", yontem, yol, deneme + 1, hata)
        time.sleep(TEKRAR_BEKLEME * (deneme + 1))
    raise hata


def urun_klavyesi() -> dict:
    return {"inline_keyboard": [[{"text": ad, "callback_data": f"urun:{kod}"}] for kod, ad in URUNLER.items()]}


def konum_klavyesi() -> dict:
    return {"keyboard": [[{"text": "📍 Sera konumumu gönder", "request_location": True}], [{"text": "/iptal"}]],
            "resize_keyboard": True, "one_time_keyboard": True}


KLAVYE_KALDIR = {"remove_keyboard": True}


def kayitli_mi(chat_id: int) -> dict | None:
    r = api("GET", "/api/telegram/durum", params={"chat_id": str(chat_id)})
    return r.json() if r.status_code == 200 else None


# ------------------------------------------------------------------ metinler
def _anlik_satiri(a: dict) -> str | None:
    """Şu anki sıcaklık satırı. Sera içi yalnızca taze sensör okuması varsa; dış hava tahminden gelir (ölçüm değil)."""
    parcalar = []
    if a.get("ic_c") is not None:
        kaynak = "simülasyon" if a.get("ic_kaynak") == "simulasyon" else "sensör"
        parcalar.append(f"sera içi {a['ic_c']:.1f}°C ({kaynak})")
    if a.get("dis_c") is not None:
        parcalar.append(f"dış hava {a['dis_c']:.1f}°C ({'demo senaryosu' if a.get('demo') else 'tahmin'})")
    return "  🌡 Şu an: " + " · ".join(parcalar) if parcalar else None


def durum_metni(veri: dict) -> str:
    satirlar = [f"Merhaba {veri['ciftci']}, seralarınızın durumu:"]
    if veri.get("bildirim_acik") is False:
        satirlar.append("🔕 Uyarılar durdurulmuş (/devam ile açın).")
    if not veri["seralar"]:
        satirlar.append("\nKayıtlı seranız yok. /seraekle ile ekleyin.")
    for s in veri["seralar"]:
        satirlar.append(f"\n🏡 {s['ad']} ({s['urun']})")
        anlik = _anlik_satiri(s.get("anlik") or {})
        if anlik:
            satirlar.append(anlik)
        for o in ("don", "sicak"):
            r = s.get(o)
            if not r:
                satirlar.append(f"  {OLAY[o]}: henüz hesaplanmadı")
                continue
            p = r.get("ilk_pencere")
            aralik = f" · {_aralik(p['baslangic'], p['bitis'])}" if p else ""
            aralik += {"onlem": " · önlem alın", "takip": " · takip edin"}.get((p or {}).get("kademe"), "")
            satirlar.append(f"  {OLAY[o]}: {SEVIYE_ISARETI.get(r['seviye'], '')} {r['seviye']} ({r['skor']:.2f}){aralik}")
    return "\n".join(satirlar)


# ------------------------------------------------------------------ akışlar
def kayit_baslat(chat_id: int) -> None:
    if kayitli_mi(chat_id):
        gonder(chat_id, "Zaten kayıtlısınız. Yeni sera için /seraekle, durum için /durum yazın.")
        return
    AKIS[chat_id] = {"adim": "ad"}
    gonder(chat_id, "Kayda başlayalım. Adınız ve soyadınız nedir?")


def sera_ekle_baslat(chat_id: int) -> None:
    k = kayitli_mi(chat_id)
    if not k:
        gonder(chat_id, "Önce /kayit ile kaydolun.")
        return
    AKIS[chat_id] = {"adim": "urun", "ciftci_id": k["ciftci_id"], "ad": k["ciftci"]}
    gonder(chat_id, "Yeni serada hangi ürün var?", reply_markup=urun_klavyesi())


def konum_al(chat_id: int, enlem: float, boylam: float) -> None:
    a = AKIS.get(chat_id)
    if not a or a.get("adim") != "konum":
        gonder(chat_id, "Konumu aldım ama devam eden bir kayıt yok. /kayit ya da /seraekle yazın.", reply_markup=KLAVYE_KALDIR)
        return
    sera = {"ad": f"{URUNLER[a['urun']].split(' ', 1)[1]} serası", "urun": a["urun"], "enlem": enlem, "boylam": boylam}
    if a.get("ciftci_id"):
        r = api("POST", f"/api/ciftciler/{a['ciftci_id']}/seralar", json=sera)
    else:
        r = api("POST", "/api/register-farmer", json={"ad": a["ad"], "telegram_chat_id": str(chat_id), "seralar": [sera]})
    if r.status_code == 201:
        AKIS.pop(chat_id, None)
        gonder(chat_id, f"✅ Kaydedildi: {sera['ad']} ({enlem:.4f}, {boylam:.4f}).\n"
                        "İlk risk hesabı birkaç saniye içinde yapılır, sonra saat başı yenilenir; riskli bir saat yaklaşınca size buradan yazacağız.\n"
                        "/durum ile güncel durumu görebilirsiniz.", reply_markup=KLAVYE_KALDIR)
    elif r.status_code == 422:
        gonder(chat_id, "Bu konum hizmet bölgesi dışında görünüyor (Türkiye dışı). Seranızın yerinde tekrar deneyin.")
    else:
        log.warning("kayıt hatası %s: %s", r.status_code, r.text[:200])
        gonder(chat_id, "Şu an kayıt yapılamıyor, biraz sonra tekrar deneyin.", reply_markup=KLAVYE_KALDIR)


def geri_cagirim(cq: dict) -> None:
    chat_id = cq["message"]["chat"]["id"]
    try:
        tg("answerCallbackQuery", callback_query_id=cq["id"])
    except Exception:
        pass
    veri = cq.get("data", "")
    a = AKIS.get(chat_id)
    if veri.startswith(("sera:", "sil:", "urunyap:")):
        sera_islemi(chat_id, veri)
        return
    if veri.startswith("urun:") and a and a.get("adim") == "urun":
        a["urun"], a["adim"] = veri.split(":", 1)[1], "konum"
        gonder(chat_id, f"{URUNLER[a['urun']]} seçildi.\nŞimdi seranızın yanındayken aşağıdaki düğmeyle konumunuzu gönderin "
                        "(ya da 📎 → Konum).", reply_markup=konum_klavyesi())
        return
    # Akış bellekte tutulur; bot yeniden başlarsa eski klavyedeki düğme sessiz kalmasın.
    if veri.startswith("urun:"):
        gonder(chat_id, "Bu adımın süresi doldu. Yeni sera için /seraekle, henüz kayıtlı değilseniz /kayit yazın.")
        return
    gonder(chat_id, "Bu düğme artık geçerli değil. Komutlar için /yardim yazın.")


def seralar_metni(chat_id: int) -> None:
    """/seralar: her sera için ürün değiştir / sil düğmeleri."""
    k = kayitli_mi(chat_id)
    if not k:
        gonder(chat_id, "Bu sohbet bir kayda bağlı değil. /kayit ile kaydolun.")
        return
    if not k["seralar"]:
        gonder(chat_id, "Kayıtlı seranız yok. /seraekle ile ekleyin.")
        return
    for sr in k["seralar"]:
        gonder(chat_id, f"🏡 {sr['ad']} ({sr['urun']})", reply_markup={"inline_keyboard": [[
            {"text": "🔄 Ürünü değiştir", "callback_data": f"sera:urun:{sr['id']}"},
            {"text": "🗑 Sil", "callback_data": f"sera:sil:{sr['id']}"}]]})


def sera_islemi(chat_id: int, veri: str) -> None:
    """Düğmeler: sera:urun:ID → ürün seç, urunyap:ID:kod → kaydet, sera:sil:ID → onay, sil:sera:ID / sil:kayit → sil."""
    p = veri.split(":")
    if p[:2] == ["sera", "urun"]:
        gonder(chat_id, "Yeni ürünü seçin:", reply_markup={"inline_keyboard": [
            [{"text": ad, "callback_data": f"urunyap:{p[2]}:{kod}"}] for kod, ad in URUNLER.items()]})
    elif p[0] == "urunyap":
        r = api("PATCH", f"/api/telegram/seralar/{p[1]}", json={"chat_id": str(chat_id), "urun": p[2]})
        gonder(chat_id, f"✅ {r.json()['ad']} olarak güncellendi; risk yeniden hesaplanıyor." if r.status_code == 200
               else "❌ Sera bulunamadı ya da şu an güncellenemiyor.")
    elif p[:2] == ["sera", "sil"]:
        gonder(chat_id, "Bu sera ve geçmiş uyarıları silinsin mi?", reply_markup={"inline_keyboard": [[
            {"text": "Evet, sil", "callback_data": f"sil:sera:{p[2]}"}, {"text": "Vazgeç", "callback_data": "sil:vazgec"}]]})
    elif p[:2] == ["sil", "sera"]:
        r = api("DELETE", f"/api/telegram/seralar/{p[2]}", params={"chat_id": str(chat_id)})
        gonder(chat_id, f"🗑 {r.json()['ad']} silindi." if r.status_code == 200 else "❌ Sera bulunamadı.")
    elif p[:2] == ["sil", "kayit"]:
        r = api("DELETE", "/api/telegram/kayit", params={"chat_id": str(chat_id)})
        AKIS.pop(chat_id, None)
        gonder(chat_id, "🗑 Kaydınız silindi: adınız, seralarınız ve konumları, uyarı geçmişiniz sistemden kaldırıldı. "
                        "Daha önce gönderilen mesajlar bu sohbette durur; isterseniz sohbeti Telegram'dan silebilirsiniz. "
                        "Yeniden kaydolmak için /kayit yazın." if r.status_code == 200
               else "Silinecek bir kayıt bulunamadı.", reply_markup=KLAVYE_KALDIR)
    elif p[:2] == ["sil", "vazgec"]:
        gonder(chat_id, "Vazgeçildi, hiçbir şey silinmedi.")


def bildirim_ayarla(chat_id: int, acik: bool) -> None:
    r = api("POST", "/api/telegram/bildirim", json={"chat_id": str(chat_id), "acik": acik})
    if r.status_code != 200:
        gonder(chat_id, "Bu sohbet bir kayda bağlı değil. /kayit ile kaydolun.")
    elif acik:
        gonder(chat_id, "🔔 Uyarılar yeniden açık. Riskli bir saat yaklaşınca size yazacağız.")
    else:
        gonder(chat_id, "🔕 Uyarılar durduruldu. Risk hesaplanmaya devam ediyor; /durum ile bakabilir, /devam ile açabilirsiniz.")


def isle(mesaj: dict) -> None:
    chat_id = mesaj["chat"]["id"]
    if "location" in mesaj:
        konum_al(chat_id, mesaj["location"]["latitude"], mesaj["location"]["longitude"])
        return
    metin = (mesaj.get("text") or "").strip()
    komut, _, arguman = metin.partition(" ")
    komut = komut.split("@")[0].lower()

    if komut == "/iptal":
        AKIS.pop(chat_id, None)
        gonder(chat_id, "İptal edildi.", reply_markup=KLAVYE_KALDIR)
    elif komut == "/kayit":
        kayit_baslat(chat_id)
    elif komut == "/seraekle":
        sera_ekle_baslat(chat_id)
    elif komut == "/start" and arguman:
        r = api("POST", "/api/telegram/bagla", json={"kayit_kodu": arguman.strip(), "chat_id": str(chat_id)})
        if r.status_code == 200:
            v = r.json()
            gonder(chat_id, f"✅ {v['ad']}, kaydınız bağlandı ({v['sera_sayisi']} sera). "
                            "Don ve aşırı sıcak riskinde size buradan haber vereceğiz.\n/durum ile güncel durumu görebilirsiniz.")
        elif r.status_code == 404:
            gonder(chat_id, "❌ Bu kod bulunamadı. Kodu kontrol edin ya da /kayit ile kendiniz kaydolun.")
        elif r.status_code == 409:
            gonder(chat_id, "Bu kod ya da bu Telegram hesabı zaten bir kayda bağlı.\n\n"
                            "• Mevcut kaydınıza yeni sera eklemek için yeni koda gerek yok: /seraekle yazın.\n"
                            "• Telefonunuz değiştiyse eski cihazdan sitede \"Telegram bağlantısını kaldır\" deyip yeni kod alın.")
        else:
            gonder(chat_id, "Şu an kayıt yapılamıyor, biraz sonra tekrar deneyin.")
    elif komut == "/start":
        gonder(chat_id, "Hoş geldiniz! 🌱\n\n" + YARDIM)
    elif komut == "/seralar":
        seralar_metni(chat_id)
    elif komut == "/durdur":
        bildirim_ayarla(chat_id, False)
    elif komut == "/devam":
        bildirim_ayarla(chat_id, True)
    elif komut == "/sil":
        if not kayitli_mi(chat_id):
            gonder(chat_id, "Silinecek bir kayıt bulunamadı.")
        else:
            gonder(chat_id, "⚠️ Adınız, seralarınız ve konumları, uyarı geçmişiniz sistemden kalıcı olarak silinecek. "
                            "Bu sohbetteki eski mesajlar Telegram'da kalır. Emin misiniz?", reply_markup={"inline_keyboard": [[
                                {"text": "Evet, hepsini sil", "callback_data": "sil:kayit"},
                                {"text": "Vazgeç", "callback_data": "sil:vazgec"}]]})
    elif komut == "/web":
        r = api("POST", "/api/telegram/web-kodu", json={"chat_id": str(chat_id)})
        if r.status_code == 404:
            gonder(chat_id, "Bu sohbet bir kayda bağlı değil. Önce /kayit ile kaydolun.")
        elif r.status_code == 429:
            gonder(chat_id, "Kısa sürede çok fazla kod istendi. 15 dakika sonra yeniden deneyin.")
        elif r.status_code != 200 or r.json().get("durum") not in ("gonderildi", "kuru_calisma"):
            gonder(chat_id, "❌ Kod şu an gönderilemedi, biraz sonra yeniden deneyin.")
        # 200: kodu backend doğrudan bu sohbete gönderdi; burada ayrıca mesaj atılmaz
    elif komut == "/durum":
        k = kayitli_mi(chat_id)
        gonder(chat_id, durum_metni(k) if k else "Bu sohbet bir kayda bağlı değil. /kayit ile kaydolun.")
    elif AKIS.get(chat_id, {}).get("adim") == "ad" and metin and not metin.startswith("/"):
        AKIS[chat_id].update(ad=metin[:200], adim="urun")
        gonder(chat_id, f"Teşekkürler {metin.split()[0]}. Seranızda hangi ürün var?", reply_markup=urun_klavyesi())
    elif AKIS.get(chat_id, {}).get("adim") == "konum":
        gonder(chat_id, "Konum bekliyorum: aşağıdaki 📍 düğmesine basın ya da /iptal yazın.", reply_markup=konum_klavyesi())
    else:
        gonder(chat_id, YARDIM)


def komutlari_tanit() -> None:
    try:
        tg("setMyCommands", commands=[
            {"command": "durum", "description": "Seralarımın riski"},
            {"command": "kayit", "description": "Kaydol"},
            {"command": "seraekle", "description": "Yeni sera ekle"},
            {"command": "seralar", "description": "Seralarım: ürün değiştir / sil"},
            {"command": "durdur", "description": "Uyarıları durdur"},
            {"command": "devam", "description": "Uyarıları yeniden aç"},
            {"command": "sil", "description": "Kaydımı ve verilerimi sil"},
            {"command": "iptal", "description": "İşlemi iptal et"},
            {"command": "yardim", "description": "Yardım"},
        ])
    except Exception as e:
        log.warning("komutlar tanıtılamadı: %s", e)
    try:   # "Başlat"a basmadan önce görünen tanıtım ve profil satırı
        tg("setMyDescription", description=(
            "Fıratech sera erken uyarı: seranızın konumu ve ürününe göre zirai don ve aşırı sıcak riskini "
            "saatler önceden haber verir. Başlat'a basın, /kayit ile ad, ürün ve sera konumunu gönderin."))
        tg("setMyShortDescription", short_description="Sera don ve aşırı sıcak erken uyarısı (Kumluca pilot)")
    except Exception as e:
        log.warning("bot tanıtımı yazılamadı: %s", e)


def _hata_bildir(g: dict) -> None:
    """Komut işlenirken hata olduysa kullanıcıya haber verir (eskiden hiçbir yanıt gitmiyordu)."""
    try:
        m = g.get("message") or (g.get("callback_query") or {}).get("message") or {}
        chat_id = (m.get("chat") or {}).get("id")
        if chat_id:
            gonder(chat_id, "Şu an yanıt veremedim, lütfen komutu yeniden gönderin.")
    except Exception:
        log.exception("hata bildirimi gönderilemedi")


def calis() -> None:
    if not TOKEN or TOKEN.upper().startswith("DUMMY"):
        log.warning("TELEGRAM_BOT_TOKEN tanımlı değil (dummy). Bot beklemede; .env'e gerçek token yazıp yeniden başlatın.")
        while True:
            time.sleep(3600)
    log.info("Bot başladı, API: %s", API)
    komutlari_tanit()
    ofset = None
    while True:
        try:
            cevap = tg("getUpdates", timeout=30, offset=ofset, allowed_updates=["message", "callback_query"])
            for g in cevap.get("result", []):
                ofset = g["update_id"] + 1
                try:
                    if "message" in g:
                        isle(g["message"])
                    elif "callback_query" in g:
                        geri_cagirim(g["callback_query"])
                except Exception:
                    log.exception("güncelleme işlenemedi")
                    _hata_bildir(g)                # kullanıcı sessizlikle karşılaşmasın
        except Exception as e:
            log.warning("getUpdates hatası: %s — 5 sn sonra tekrar", e)
            time.sleep(5)


if __name__ == "__main__":
    calis()
