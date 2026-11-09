"""Ayar dosyasını (config/esikler.yaml) tek yerden yükler ve ürün eşiklerini sunar."""
from __future__ import annotations

from pathlib import Path

import yaml

AYAR_DOSYASI = Path(__file__).resolve().parent.parent / "config" / "esikler.yaml"
AYAR: dict = yaml.safe_load(AYAR_DOSYASI.read_text(encoding="utf-8"))

URUN_ADLARI = {"domates": "domates", "biber": "biber", "salatalik": "salatalık"}


def esik(urun: str, olay: str = "don") -> tuple[float, bool]:
    """(eşik °C, temsili_mi). Kaynaklı eşik yoksa temsili eşik kullanılır ve işaretlenir."""
    u = AYAR["urunler"][urun]
    alan, temsili_alan = ("sicak_esik_c", "temsili_sicak_esik_c") if olay == "sicak" else ("esik_c", "temsili_esik_c")
    if u.get(alan) is not None and u.get("kaynak"):
        return float(u[alan]), False
    return float(AYAR[temsili_alan]), True


def urun_tablosu() -> list[dict]:
    satirlar = []
    for kod, u in AYAR["urunler"].items():
        don, don_t = esik(kod, "don")
        sicak, sicak_t = esik(kod, "sicak")
        satirlar.append({
            "kod": kod, "ad": URUN_ADLARI.get(kod, kod),
            "don_esik_c": don, "sicak_esik_c": sicak,
            "temsili": don_t or sicak_t,
            "kaynak": u.get("kaynak"), "uzman_teyidi": u.get("uzman_teyidi"),
        })
    return satirlar
