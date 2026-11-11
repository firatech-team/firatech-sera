"""Geriye dönük test mantığı: geçmiş bir gecede sistem kaç gün/saat önce uyarırdı?

Girdi tablosu (backtest/indir.py üretir): zaman, gozlem, {model}_d{N}
    {model}_d{N}: o saat için N gün önce yapılmış tahmin (Open-Meteo Previous Runs, N = 0..3)
Kural: her N için sisteme yalnızca o gün elinde olacak tahmin verilir; gözlem yalnızca sonucu kontrol eder.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd

from . import skor
from .ayar import AYAR
from .model import duzeltme as mos

MODELLER = ("ecmwf", "gfs", "icon")
SEVIYE_SIRASI = {"düşük": 0, "orta": 1, "yüksek": 2}


def canli_uyari_seviyesi() -> str:
    """Canlı sistemin bildirim ölçütü (esikler.yaml → bildirim.en_dusuk_seviye); test aynı ölçütle ölçer."""
    return AYAR.get("bildirim", {}).get("en_dusuk_seviye", "düşük")


def gece_araligi(gece: str) -> tuple[datetime, datetime]:
    """'2025-01-15' gecesi: 14 Ocak 12:00 – 15 Ocak 12:00 (don gece yarısından sonra olur)."""
    g = datetime.fromisoformat(gece)
    return g - timedelta(hours=12), g + timedelta(hours=12)


def gozlenen_pencere(df: pd.DataFrame, esik: float, olay: str = "don") -> dict | None:
    """Gözlemde eşiğin aşıldığı saatler (temkin payı olmadan, gerçek olay)."""
    k = df[df["gozlem"] < esik] if olay == "don" else df[df["gozlem"] > esik]
    if k.empty:
        return None
    uc = df["gozlem"].min() if olay == "don" else df["gozlem"].max()
    return {"baslangic": k["zaman"].min(), "bitis": k["zaman"].max() + timedelta(hours=1),
            "saat_sayisi": int(len(k)), "uc_deger_c": round(float(uc), 1)}


def gece_testi(tablo: pd.DataFrame, gece: str, esik: float, olay: str = "don",
               a: skor.SkorAyari | None = None, dinamik: dict | None = None, gunler=(3, 2, 1, 0),
               duzeltme: dict | None = None, uyari_seviyesi: str | None = None, kademe: str | None = None) -> dict:
    """uyari_seviyesi: bu seviye ve üstündeki bir risk penceresi "uyarı" sayılır (varsayılan: canlı sistemle aynı).
    kademe: None → her bildirilen pencere (takip + önlem) uyarı sayılır; "onlem" → yalnızca "önlem alın" uyarıları."""
    a = a or skor.SkorAyari()
    uyari_seviyesi = uyari_seviyesi or canli_uyari_seviyesi()
    en_dusuk = SEVIYE_SIRASI[uyari_seviyesi]
    bas, bit = gece_araligi(gece)
    df = tablo[(tablo["zaman"] >= bas) & (tablo["zaman"] < bit)].sort_values("zaman").reset_index(drop=True)
    if df.empty:
        raise ValueError(f"{gece} için veri yok")
    gercek = gozlenen_pencere(df, esik, olay)
    saatler = [z.to_pydatetime() for z in df["zaman"]]
    satirlar = []
    for n in gunler:
        sutunlar = {m: f"{m}_d{n}" for m in MODELLER if f"{m}_d{n}" in df}
        if not sutunlar:
            continue
        modeller = {m: [None if pd.isna(v) else float(v) for v in df[c]] for m, c in sutunlar.items()}
        if all(all(v is None for v in s) for s in modeller.values()):
            continue
        modeller = mos.uygula(saatler, modeller, duzeltme)
        sonuc = skor.olay_degerlendir(saatler, modeller, esik, olay, a, dinamik)
        uyaranlar = [x for x in sonuc["pencereler"] if SEVIYE_SIRASI[x["seviye"]] >= en_dusuk
                     and (kademe is None or x.get("kademe") == kademe)]
        p = max(uyaranlar or sonuc["pencereler"], key=lambda x: x["skor"], default=None)
        isabet = bool(p and gercek and p["baslangic"] < gercek["bitis"] and gercek["baslangic"] < p["bitis"])
        satirlar.append({
            "gun_once": n,
            # Previous Runs "N gün önce" = tahmin olaydan yaklaşık 24·N saat önce üretildi
            "yaklasik_saat_once": 24 * n,
            "skor": sonuc["en_yuksek_skor"], "seviye": sonuc["seviye"],
            "pencere": None if p is None else f"{p['baslangic']:%d.%m %H:%M}–{p['bitis']:%H:%M}",
            "tahmin_uc_c": None if p is None else p["uc_deger_c"],
            "guven": None if p is None else p["guven"],
            "kademe": None if p is None else p.get("kademe"),
            "uyarir": bool(uyaranlar),
            "zaman_isabeti": isabet,
        })
    ilk = next((s for s in satirlar if s["uyarir"]), None)
    return {
        "gece": gece, "olay": olay, "esik_c": esik, "gercek": gercek, "uyari_seviyesi": uyari_seviyesi,
        "satirlar": satirlar,
        "ilk_uyari_gun_once": ilk["gun_once"] if ilk else None,
        "ozet": (f"Sistem bu olayı {ne_zaman(ilk['gun_once'])} uyarırdı (seviye {ilk['seviye']}, güven {ilk['guven']})."
                 if ilk and gercek else
                 "Gözlemde olay yok; sistem yanlış alarm verirdi." if ilk else
                 "Sistem bu olayı kaçırırdı." if gercek else "Olay yok, uyarı yok (doğru sessizlik)."),
    }


def ne_zaman(gun_once: int) -> str:
    """Previous Runs: "N gün önce" ≈ 24·N saat önce üretilmiş tahmin; 0 = olaydan önceki en son model koşusu."""
    return "en son tahminle (olaydan birkaç saat önce)" if gun_once == 0 else f"yaklaşık {24 * gun_once} saat ({gun_once} gün) önce"


def donem_testi(tablo: pd.DataFrame, esik: float, olay: str = "don", gun_once: int = 1,
                a: skor.SkorAyari | None = None, dinamik: dict | None = None, duzeltme: dict | None = None,
                uyari_seviyesi: str | None = None, kademe: str | None = None) -> dict:
    """Bir dönemdeki her gece için uyarı/olay tablosu: isabet, kaçırma, yanlış alarm, POD, FAR."""
    geceler = sorted({(z + timedelta(hours=12)).date() for z in tablo["zaman"]})[1:-1]
    sayac = {"isabet": 0, "kacirma": 0, "yanlis_alarm": 0, "dogru_sessizlik": 0}
    detay = []
    for g in geceler:
        try:
            r = gece_testi(tablo, g.isoformat(), esik, olay, a, dinamik, gunler=(gun_once,), duzeltme=duzeltme,
                           uyari_seviyesi=uyari_seviyesi, kademe=kademe)
        except ValueError:
            continue
        if not r["satirlar"]:
            continue
        uyari, olay_var = r["satirlar"][0]["uyarir"], r["gercek"] is not None
        anahtar = ("isabet" if olay_var else "yanlis_alarm") if uyari else ("kacirma" if olay_var else "dogru_sessizlik")
        sayac[anahtar] += 1
        if anahtar != "dogru_sessizlik":
            detay.append({"gece": g.isoformat(), "sonuc": anahtar, "skor": r["satirlar"][0]["skor"],
                          "gozlenen_uc_c": r["gercek"]["uc_deger_c"] if olay_var else None})
    olaylar = sayac["isabet"] + sayac["kacirma"]
    uyarilar = sayac["isabet"] + sayac["yanlis_alarm"]
    return {
        **sayac, "gece_sayisi": sum(sayac.values()), "gun_once": gun_once,
        "uyari_seviyesi": uyari_seviyesi or canli_uyari_seviyesi(),
        "pod": round(sayac["isabet"] / olaylar, 2) if olaylar else None,           # yakalama oranı
        "far": round(sayac["yanlis_alarm"] / uyarilar, 2) if uyarilar else None,   # yanlış alarm oranı
        "detay": detay,
    }
