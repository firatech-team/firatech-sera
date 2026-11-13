"""Ayar dosyasını (config/esikler.yaml) tek yerden yükler ve ürün eşiklerini sunar."""
from __future__ import annotations

from pathlib import Path

import yaml

AYAR_DOSYASI = Path(__file__).resolve().parent.parent / "config" / "esikler.yaml"
AYAR: dict = yaml.safe_load(AYAR_DOSYASI.read_text(encoding="utf-8"))

URUN_ADLARI = {"domates": "domates", "biber": "biber", "salatalik": "salatalık"}


def teyitli_mi(u: dict) -> bool:
    """Kural (esikler.yaml): eşik ancak kaynağı VE uzman teyidi varsa gerçek uyarıda kullanılır."""
    return bool(u.get("kaynak")) and bool(u.get("uzman_teyidi"))


def esik_bilgisi(urun: str, olay: str = "don") -> dict:
    """{"deger", "durum": teyitli | kaynakli | temsili, "kaynak", "baglanti"}."""
    u = AYAR["urunler"][urun]
    alan, temsili_alan = ("sicak_esik_c", "temsili_sicak_esik_c") if olay == "sicak" else ("esik_c", "temsili_esik_c")
    if u.get(alan) is not None and u.get("kaynak"):
        durum = "teyitli" if teyitli_mi(u) else "kaynakli"
        return {"deger": float(u[alan]), "durum": durum, "kaynak": u["kaynak"], "baglanti": u.get("baglanti")}
    return {"deger": float(AYAR[temsili_alan]), "durum": "temsili", "kaynak": None, "baglanti": None}


def esik(urun: str, olay: str = "don") -> tuple[float, bool]:
    """(eşik °C, teyitsiz_mi). Teyitsiz eşikler (kaynaklı ya da temsili) her çıktıda işaretlenir."""
    b = esik_bilgisi(urun, olay)
    return b["deger"], b["durum"] != "teyitli"


def isitici_acilis_payi(urun: str) -> float:
    """Isıtıcı, ürünün don (hasar) eşiğinin kaç °C üstünde açılsın? Ürün başına isitici_acilis_payi_c,
    yoksa isitma.acilis_payi_c. Varsayılan 3 °C GEÇİCİDİR: ziraat mühendisi teyidi bekliyor."""
    u = AYAR["urunler"].get(urun, {})
    return float(u.get("isitici_acilis_payi_c", AYAR.get("isitma", {}).get("acilis_payi_c", 3.0)))


def urun_tablosu() -> list[dict]:
    satirlar = []
    for kod, u in AYAR["urunler"].items():
        don, sicak = esik_bilgisi(kod, "don"), esik_bilgisi(kod, "sicak")
        durumlar = {don["durum"], sicak["durum"]}
        satirlar.append({
            "kod": kod, "ad": URUN_ADLARI.get(kod, kod),
            "don_esik_c": don["deger"], "sicak_esik_c": sicak["deger"],
            "isitici_acilis_c": don["deger"] + isitici_acilis_payi(kod),
            "durum": "temsili" if "temsili" in durumlar else ("kaynakli" if "kaynakli" in durumlar else "teyitli"),
            "temsili": durumlar != {"teyitli"},
            "kaynak": u.get("kaynak"), "baglanti": u.get("baglanti"), "uzman_teyidi": u.get("uzman_teyidi"),
        })
    return satirlar
