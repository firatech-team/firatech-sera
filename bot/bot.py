"""Fıratech Telegram botu (uzun yoklama / long polling, bağımlılık: yalnızca httpx).

Komutlar
    /start KOD   çiftçinin sohbetini kayda bağlar (KOD: /api/register-farmer cevabındaki kayit_kodu)
    /durum       seraların güncel don ve aşırı sıcak riskini gösterir
    /yardim      komut listesi

Uyarı mesajlarını bot değil backend gönderir (backend/app/bildirim.py); bot yalnızca eşleştirme ve sorgu yapar.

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

logging.basicConfig(level=os.getenv("LOG_SEVIYESI", "INFO"), format="%(asctime)s bot %(levelname)s %(message)s")
log = logging.getLogger("firatech.bot")

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
API = os.getenv("API_ADRESI", "http://backend:8000").rstrip("/")
ANAHTAR = os.getenv("BOT_API_ANAHTARI", "")
OLAY = {"don": "❄️ Don", "sicak": "☀️ Aşırı sıcak"}
SEVIYE_ISARETI = {"yüksek": "🔴", "orta": "🟠", "düşük": "🟢"}

YARDIM = (
    "Fıratech sera erken uyarı botu\n\n"
    "/start KOD — kaydınızı bu sohbete bağlar\n"
    "/durum — seralarınızın güncel riskini gösterir\n"
    "/yardim — bu mesaj\n\n"
    "Riskli bir saat aralığı yaklaştığında size otomatik mesaj gelir."
)


def tg(yontem: str, **veri) -> dict:
    r = httpx.post(f"https://api.telegram.org/bot{TOKEN}/{yontem}", json=veri, timeout=40)
    r.raise_for_status()
    return r.json()


def gonder(chat_id: int | str, metin: str) -> None:
    try:
        tg("sendMessage", chat_id=chat_id, text=metin)
    except Exception as e:
        log.warning("mesaj gönderilemedi: %s", e)


def api(yontem: str, yol: str, **kw) -> httpx.Response:
    return httpx.request(yontem, f"{API}{yol}", headers={"X-Bot-Anahtari": ANAHTAR}, timeout=15, **kw)


def durum_metni(veri: dict) -> str:
    satirlar = [f"Merhaba {veri['ciftci']}, seralarınızın durumu:"]
    for s in veri["seralar"]:
        satirlar.append(f"\n🏡 {s['ad']} ({s['urun']})")
        for o in ("don", "sicak"):
            r = s.get(o)
            if not r:
                satirlar.append(f"  {OLAY[o]}: henüz hesaplanmadı")
                continue
            p = r.get("ilk_pencere")
            aralik = f" · {p['baslangic'][5:16].replace('T', ' ')}–{p['bitis'][11:16]}" if p else ""
            satirlar.append(f"  {OLAY[o]}: {SEVIYE_ISARETI.get(r['seviye'], '')} {r['seviye']} ({r['skor']:.2f}){aralik}")
    return "\n".join(satirlar)


def isle(mesaj: dict) -> None:
    chat_id = mesaj["chat"]["id"]
    metin = (mesaj.get("text") or "").strip()
    komut, _, arguman = metin.partition(" ")
    komut = komut.split("@")[0].lower()

    if komut == "/start":
        if not arguman:
            gonder(chat_id, "Hoş geldiniz! Kayıt sırasında verilen kodu şöyle yazın:\n/start KOD\n\n" + YARDIM)
            return
        r = api("POST", "/api/telegram/bagla", json={"kayit_kodu": arguman.strip(), "chat_id": str(chat_id)})
        if r.status_code == 200:
            v = r.json()
            gonder(chat_id, f"✅ {v['ad']}, kaydınız bağlandı ({v['sera_sayisi']} sera). "
                            "Don ve aşırı sıcak riskinde size buradan haber vereceğiz.\n/durum ile güncel durumu görebilirsiniz.")
        elif r.status_code == 404:
            gonder(chat_id, "❌ Bu kod bulunamadı. Kodu kontrol edip tekrar deneyin.")
        else:
            gonder(chat_id, "Şu an kayıt yapılamıyor, biraz sonra tekrar deneyin.")
    elif komut == "/durum":
        r = api("GET", "/api/telegram/durum", params={"chat_id": str(chat_id)})
        if r.status_code == 200:
            gonder(chat_id, durum_metni(r.json()))
        elif r.status_code == 404:
            gonder(chat_id, "Bu sohbet bir kayda bağlı değil. Önce /start KOD yazın.")
        else:
            gonder(chat_id, "Şu an durum alınamıyor, biraz sonra tekrar deneyin.")
    else:
        gonder(chat_id, YARDIM)


def calis() -> None:
    if not TOKEN or TOKEN.upper().startswith("DUMMY"):
        log.warning("TELEGRAM_BOT_TOKEN tanımlı değil (dummy). Bot beklemede; .env'e gerçek token yazıp yeniden başlatın.")
        while True:
            time.sleep(3600)
    log.info("Bot başladı, API: %s", API)
    ofset = None
    while True:
        try:
            cevap = tg("getUpdates", timeout=30, offset=ofset, allowed_updates=["message"])
            for g in cevap.get("result", []):
                ofset = g["update_id"] + 1
                if "message" in g:
                    try:
                        isle(g["message"])
                    except Exception:
                        log.exception("mesaj işlenemedi")
        except Exception as e:
            log.warning("getUpdates hatası: %s — 5 sn sonra tekrar", e)
            time.sleep(5)


if __name__ == "__main__":
    calis()
