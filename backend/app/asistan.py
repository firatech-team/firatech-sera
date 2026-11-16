"""Tarım/sera sohbet asistanı: Google Gemini (ücretsiz katman) ile tarım sorularına yanıt.

Yalnızca girişli kullanıcılar için (uç nokta api.py'de giriş ister). API anahtarı GEMINI_API_ANAHTARI
ortam değişkeninde tutulur, repoya girmez; tanımlı değilse asistan kapalıdır ve uç 503 döner.

Alarm/uyarı hattından (uyari.py) bağımsızdır: burada LLM_SAGLAYICI'ya dokunulmaz, bu modül yalnızca
GEMINI_API_ANAHTARI varlığına bakar. Model ücretsiz katmanda Flash olmalı (ör. gemini-2.5-flash).
"""
from __future__ import annotations

import os
import time

import httpx

SISTEM = (
    "Sen FıraTech Sera sisteminin tarım asistanısın. Her zaman Türkçe, sade ve samimi yanıt ver. "
    "Yalnızca tarım ve seracılık konularında yardımcı ol: bitki yetiştirme, don ve aşırı sıcak "
    "koruması, sulama, gübreleme, toprak, zararlı ve hastalıklar, hasat ve hava koşullarının "
    "bitkilere etkisi. Soru tarım dışıysa kibarca 'Ben tarım konusunda yardımcı olan bir asistanım' "
    "de ve konuyu tarıma getir. Bilmediğin ya da emin olmadığın şeyi uydurma; gerekirse bir ziraat "
    "mühendisine veya yerel tarım/orman müdürlüğüne danışmayı öner. İlaç ve doz gibi riskli konularda "
    "kesin reçete verme, uzmanı işaret et. Yanıtı kısa tut: en fazla birkaç cümle ya da kısa maddeler."
)
ADRES = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
SORU_SINIRI = 2000


def etkin() -> bool:
    """Asistan yalnızca API anahtarı tanımlıysa açıktır."""
    return bool(os.getenv("GEMINI_API_ANAHTARI"))


def model_adi() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-2.5-flash")


def yanitla(soru: str, istemci=httpx) -> str:
    """Soruyu Gemini'ye sorar ve metin yanıtı döndürür.

    Anahtar yoksa RuntimeError, soru boşsa ValueError. Ağ/HTTP hatası çağırana (httpx.HTTPError) yükselir.
    Anahtar URL'ye değil x-goog-api-key başlığına konur (sır sorgu dizesine girmez).
    """
    anahtar = os.getenv("GEMINI_API_ANAHTARI")
    if not anahtar:
        raise RuntimeError("asistan kapalı: GEMINI_API_ANAHTARI yok")
    soru = (soru or "").strip()
    if not soru:
        raise ValueError("boş soru")

    govde = {
        "system_instruction": {"parts": [{"text": SISTEM}]},
        "contents": [{"role": "user", "parts": [{"text": soru[:SORU_SINIRI]}]}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 512},
    }
    basliklar = {"Content-Type": "application/json", "x-goog-api-key": anahtar}
    zaman_asimi = float(os.getenv("GEMINI_ZAMAN_ASIMI", "30"))

    # Gemini ücretsiz katmanı ara sıra geçici hata (429/5xx) ya da zaman aşımı döndürür;
    # bunlarda kısa aralıkla birkaç kez tekrar dener, kalıcı hatada (400/401/403) hemen yükselir.
    for deneme in range(3):
        try:
            r = istemci.post(ADRES.format(model=model_adi()), headers=basliklar, json=govde, timeout=zaman_asimi)
            r.raise_for_status()
            j = r.json()
        except httpx.HTTPStatusError as e:
            kod = e.response.status_code if e.response is not None else None
            if kod in (429, 500, 502, 503, 504) and deneme < 2:
                time.sleep(0.8 * (deneme + 1))
                continue
            raise
        except httpx.RequestError:                       # zaman aşımı / ağ hatası
            if deneme < 2:
                time.sleep(0.8 * (deneme + 1))
                continue
            raise
        try:
            parcalar = j["candidates"][0]["content"]["parts"]
            metin = "".join(p.get("text", "") for p in parcalar).strip()
        except (KeyError, IndexError, TypeError):
            metin = ""
        return metin or "Bu soruya şu an yanıt üretemedim. Lütfen biraz farklı sorun."
