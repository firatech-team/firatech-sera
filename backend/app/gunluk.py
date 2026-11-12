"""Günlük: her çalıştırmanın girdi ve çıktısını tek satır olarak SQLite'a yazar."""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path

DB = Path(os.getenv("VERI_DIZINI", Path(__file__).resolve().parent.parent)) / "gunluk.db"


def _baglan():
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.execute(
        "CREATE TABLE IF NOT EXISTS calistirmalar ("
        "id INTEGER PRIMARY KEY, zaman TEXT, tur TEXT, kayit TEXT)"
    )
    return con


def yaz(tur: str, kayit: dict) -> None:
    with _baglan() as con:
        con.execute(
            "INSERT INTO calistirmalar (zaman, tur, kayit) VALUES (?, ?, ?)",
            (datetime.now().isoformat(timespec="seconds"), tur, json.dumps(kayit, ensure_ascii=False, default=str)),
        )


def seralari_unut(sera_idleri: set[int]) -> int:
    """Silinen seraların uyarı metinlerini (sera adı, ilçe, ürün geçer) hesaplama kayıtlarından çıkarır.
    Bot /sil ve sera silme sonrası çağrılır; değişen kayıt sayısını döndürür."""
    if not sera_idleri:
        return 0
    degisen = 0
    with _baglan() as con:
        for kid, kayit in con.execute("SELECT id, kayit FROM calistirmalar WHERE tur = 'hesaplama'").fetchall():
            k = json.loads(kayit)
            eski = k.get("bildirimler") or []
            yeni = [b for b in eski if b.get("sera_id") not in sera_idleri]
            if len(yeni) != len(eski):
                k["bildirimler"] = yeni
                con.execute("UPDATE calistirmalar SET kayit = ? WHERE id = ?",
                            (json.dumps(k, ensure_ascii=False, default=str), kid))
                degisen += 1
    return degisen


def son(adet: int = 20) -> list[dict]:
    with _baglan() as con:
        satirlar = con.execute(
            "SELECT zaman, tur, kayit FROM calistirmalar ORDER BY id DESC LIMIT ?", (adet,)
        ).fetchall()
    return [{"zaman": z, "tur": t, "kayit": json.loads(k)} for z, t, k in satirlar]
