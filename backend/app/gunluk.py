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


def son(adet: int = 20) -> list[dict]:
    with _baglan() as con:
        satirlar = con.execute(
            "SELECT zaman, tur, kayit FROM calistirmalar ORDER BY id DESC LIMIT ?", (adet,)
        ).fetchall()
    return [{"zaman": z, "tur": t, "kayit": json.loads(k)} for z, t, k in satirlar]
