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
    "/start KOD — kurumunuzun verdiği kodla kaydınızı bağlayın\n"
    "/iptal — yarım kalan işlemi iptal edin\n\n"
    "Don ya da aşırı sıcak riski yaklaştığında, saat aralığı ve ne yapmanız gerektiğiyle size otomatik mesaj gelir."
)

# sohbet başına kayıt akışı durumu: {"adim": "ad"|"urun"|"konum", "ad": ..., "urun": ..., "ciftci_id": ...}
AKIS: dict[int, dict] = {}


# ------------------------------------------------------------------ Telegram ve API yardımcıları
def tg(yontem: str, **veri) -> dict:
    r = httpx.post(f"https://api.telegram.org/bot{TOKEN}/{yontem}", json=veri, timeout=40)
    r.raise_for_status()
    return r.json()


def gonder(chat_id: int | str, metin: str, **ek) -> None:
    try:
        tg("sendMessage", chat_id=chat_id, text=metin, **ek)
    except Exception as e:
        log.warning("mesaj gönderilemedi: %s", e)


def api(yontem: str, yol: str, **kw) -> httpx.Response:
    return httpx.request(yontem, f"{API}{yol}", headers={"X-Bot-Anahtari": ANAHTAR}, timeout=20, **kw)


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
def durum_metni(veri: dict) -> str:
    satirlar = [f"Merhaba {veri['ciftci']}, seralarınızın durumu:"]
    if not veri["seralar"]:
        satirlar.append("\nKayıtlı seranız yok. /seraekle ile ekleyin.")
    for s in veri["seralar"]:
        satirlar.append(f"\n🏡 {s['ad']} ({s['urun']})")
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
    if veri.startswith("urun:") and a and a.get("adim") == "urun":
        a["urun"], a["adim"] = veri.split(":", 1)[1], "konum"
        gonder(chat_id, f"{URUNLER[a['urun']]} seçildi.\nŞimdi seranızın yanındayken aşağıdaki düğmeyle konumunuzu gönderin "
                        "(ya da 📎 → Konum).", reply_markup=konum_klavyesi())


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
        else:
            gonder(chat_id, "Şu an kayıt yapılamıyor, biraz sonra tekrar deneyin.")
    elif komut == "/start":
        gonder(chat_id, "Hoş geldiniz! 🌱\n\n" + YARDIM)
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
        except Exception as e:
            log.warning("getUpdates hatası: %s — 5 sn sonra tekrar", e)
            time.sleep(5)


if __name__ == "__main__":
    calis()
