"""Uyarı adımı: risk çıktısını çiftçinin anlayacağı kısa bir mesaja çevirir.

Dil modeli yalnızca verilen değerleri kullanabilir. Her mesaj doğrulama adımından geçmek zorundadır.
Dil modeli tanımlı değilse ya da üç denemede doğrulamayı geçemezse sabit şablon kullanılır.
"""
from __future__ import annotations

import json
import os

ISTEM = """Sen seracılara don uyarısı yazan bir asistansın.
Aşağıdaki JSON'daki bilgileri kullanarak 2-3 cümlelik, sade Türkçe bir uyarı yaz.
Kurallar:
- Yalnızca JSON'daki saatleri ve sıcaklıkları kullan. Yeni sayı, saat ya da derece YAZMA.
- Saatleri SS:DD biçiminde, sıcaklıkları JSON'daki gibi tek ondalıkla yaz (ör. 1.2°C).
- İlçe ve ürün adını mutlaka geçir. Çiftçiye ne yapması gerektiğini ve hazırlık saatini söyle.
- Güven düzeyini belirt.
JSON:
{veri}
"""


def sablon_mesaj(risk: dict) -> str:
    """Değerleri doğrudan risk çıktısından alan, her zaman doğrulamayı geçen yedek mesaj."""
    p = risk["pencereler"][0]
    return (
        f"{risk['ilce']} {risk['urun']} seraları için don riski: "
        f"{p['baslangic'][11:16]}–{p['bitis'][11:16]} arası, en düşük {p['en_dusuk_c']}°C "
        f"({p['en_dusuk_saat'][11:16]}). Güven: {p['guven']}. "
        f"Isıtmayı {p['hazirlik_saati'][11:16]}'e kadar hazırlayın."
    )


def llm_cagir(istem: str) -> str:
    """Dil modeli çağrısı. Sağlayıcıyı takım seçecek (bulut API ya da yerel Ollama).

    Ortam değişkeni LLM_SAGLAYICI tanımlı değilse NotImplementedError fırlatır ve şablona düşülür.
    """
    saglayici = (os.getenv("LLM_SAGLAYICI") or "").lower()
    if not saglayici:
        raise NotImplementedError("Dil modeli tanımlı değil")
    if saglayici == "ollama":
        return ollama(istem)
    raise NotImplementedError(f"{saglayici} henüz bağlanmadı (desteklenen: ollama)")


def uyari_yaz(risk: dict) -> str:
    return llm_cagir(ISTEM.format(veri=json.dumps(risk, ensure_ascii=False)))


# ------------------------------------------------------------------ sera uyarıları (hesaplama hattı)
ISTEM_SERA = """Sen Antalya'daki seracılara zirai uyarı yazan bir asistansın. Aşağıdaki bilgilerle çiftçiye 2-3 cümlelik, sade ve samimi Türkçe bir Telegram uyarısı yaz.
KURALLAR:
- Yalnızca aşağıdaki saatleri ve sıcaklıkları kullan, aynen yazıldığı biçimde (SS:DD ve {ornek}°C gibi). Başka saat, tarih, sıcaklık ya da sayı YAZMA.
- İlçe ve ürün adını geçir. Ne yapması gerektiğini ve {hazirlik_kurali} söyle.
- Başlık, madde işareti, emoji kullanma. Selamlama ya da imza ekleme.
BİLGİLER:
Olay: {olay}
İlçe: {ilce}
Ürün: {urun}
Riskli aralık: {gun} {bas} ile {bit} arası
Beklenen {uc_ad} {yer} sıcaklık: {uc}°C ({uc_saat})
Güven: {guven}
{hazirlik_satiri}
Önerilen önlem: {onlem}"""

ONLEM = {"don": "ısıtmayı hazır tut, örtü ve kapıları kontrol et",
         "sicak": "havalandırma ve gölgelemeyi aç, sulamayı sabah erken yap"}
GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]


def sera_istemi(ilce: str, urun_adi: str, olay: str, p: dict, sera_ici: bool, hazirlik_gecti: bool) -> str:
    from datetime import datetime
    bas = datetime.fromisoformat(p["baslangic"])
    return ISTEM_SERA.format(
        ornek=p["uc_deger_c"], olay="don" if olay == "don" else "aşırı sıcak", ilce=ilce, urun=urun_adi,
        gun=f"{GUNLER[bas.weekday()]} {bas:%d.%m}", bas=p["baslangic"][11:16],
        bit=(p["bitis"][11:16] if p["bitis"][:10] == p["baslangic"][:10]
             else f"{GUNLER[datetime.fromisoformat(p['bitis']).weekday()]} {datetime.fromisoformat(p['bitis']):%d.%m} {p['bitis'][11:16]}"),
        uc_ad="en düşük" if olay == "don" else "en yüksek", yer="sera içi" if sera_ici else "dış",
        uc=p["uc_deger_c"], uc_saat=p["uc_saat"][11:16], guven=p["guven"], onlem=ONLEM[olay],
        hazirlik_kurali="hazırlığa hemen başlaması gerektiğini" if hazirlik_gecti else "en geç hangi saatte hazırlanması gerektiğini",
        hazirlik_satiri="Hazırlık: hemen" if hazirlik_gecti else f"Hazırlık saati: {p['hazirlik_saati'][11:16]}",
    )


def dogrulama_sozlugu(ilce: str, urun_adi: str, p: dict) -> dict:
    """dogrulama.dogrula'nın beklediği biçim (risk penceresi alanları)."""
    return {"ilce": ilce, "urun": urun_adi, "pencereler": [{
        "baslangic": p["baslangic"], "bitis": p["bitis"], "en_dusuk_c": p["uc_deger_c"],
        "en_dusuk_saat": p["uc_saat"], "hazirlik_saati": p["hazirlik_saati"]}]}


def llm_etkin() -> bool:
    return os.getenv("LLM_SAGLAYICI", "").lower() == "ollama"


def ollama(istem: str) -> str:
    """Yerel Ollama (internet gerekmez). temperature=0: aynı girdi → aynı metin."""
    import httpx
    adres = os.getenv("OLLAMA_ADRES", "http://host.docker.internal:11434").rstrip("/")
    r = httpx.post(f"{adres}/api/generate", timeout=float(os.getenv("LLM_ZAMAN_ASIMI", "90")), json={
        "model": os.getenv("OLLAMA_MODEL", "gemma3:4b"), "prompt": istem, "stream": False,
        "keep_alive": os.getenv("OLLAMA_KEEP_ALIVE", "24h"),   # model bellekte kalsın: soğuk açılış (~40 sn) bir kez
        "options": {"temperature": 0, "num_predict": 220}})
    r.raise_for_status()
    return r.json()["response"].strip()


def isit() -> None:
    """Açılışta modeli belleğe yükler (boş istem), böylece ilk uyarı soğuk açılışı beklemez. Hata yutulur."""
    if not llm_etkin():
        return
    import httpx
    adres = os.getenv("OLLAMA_ADRES", "http://host.docker.internal:11434").rstrip("/")
    try:
        httpx.post(f"{adres}/api/generate", timeout=120, json={
            "model": os.getenv("OLLAMA_MODEL", "gemma3:4b"), "prompt": "", "stream": False,
            "keep_alive": os.getenv("OLLAMA_KEEP_ALIVE", "24h")})
    except Exception:  # noqa: BLE001 — model yoksa şablonla devam
        pass
