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
    saglayici = os.getenv("LLM_SAGLAYICI")
    if not saglayici:
        raise NotImplementedError("Dil modeli tanımlı değil")
    # TODO: seçilen sağlayıcıya göre çağrı (temperature=0)
    raise NotImplementedError(f"{saglayici} henüz bağlanmadı")


def uyari_yaz(risk: dict) -> str:
    return llm_cagir(ISTEM.format(veri=json.dumps(risk, ensure_ascii=False)))
