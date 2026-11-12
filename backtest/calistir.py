"""Geriye dönük test: seçilen gecede sistem kaç gün önce uyarırdı + dönem boyunca isabet/yanlış alarm.

    python backtest/calistir.py --veri backtest/veri/kumluca_2025q1.csv --gece 2025-01-15 --urun domates
    python backtest/calistir.py --veri backtest/veri/kumluca_2025q1.csv --donem --gun-once 1
    python backtest/calistir.py --sentetik --gece 2026-01-15      # internet olmadan deneme

Sonuç ekrana Markdown tablo olarak yazılır; --rapor ile dosyaya da kaydedilir (sunum için).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app import geriye_donuk as gd, skor  # noqa: E402
from app.ayar import AYAR, esik_bilgisi  # noqa: E402


def sentetik_tablo(gece: str = "2026-01-15") -> pd.DataFrame:
    """SENTETİK: belirtilen gecede gerçek don, tahminler olaya yaklaştıkça netleşir. Yalnızca deneme içindir."""
    g = pd.Timestamp(gece)
    zaman = pd.date_range(g - pd.Timedelta(days=4), g + pd.Timedelta(days=3), freq="h", inclusive="left")
    saat = zaman.hour.to_numpy()
    temel = 9 + 5 * np.sin(2 * np.pi * (saat - 9) / 24)
    olay = np.exp(-(((zaman - (g + pd.Timedelta(hours=4))).total_seconds() / 3600) / 5) ** 2) * 9.5
    gozlem = temel - olay
    df = pd.DataFrame({"zaman": zaman, "gozlem": gozlem.round(1)})
    r = np.random.default_rng(3)
    for i, m in enumerate(gd.MODELLER):
        for n in range(4):
            # tahmin ne kadar erken yapıldıysa olayı o kadar zayıf görür ve o kadar gürültülü olur
            gorulen = olay * (1 - 0.22 * n) * (1 + 0.05 * (i - 1))
            df[f"{m}_d{n}"] = (temel - gorulen + r.normal(0, 0.3 + 0.25 * n, len(zaman))).round(1)
    return df


def sizinti_yok(duz_dosya: dict, tablo: pd.DataFrame) -> bool:
    """Düzeltme tablosu test edilen dönem hariç tutularak mı öğrenildi? ("haric": "BAS:BIT", duzeltme.py --haric)"""
    haric = duz_dosya.get("haric")
    if not haric:
        return False
    bas, bit = (pd.Timestamp(x) for x in haric.split(":"))
    return tablo["zaman"].min() >= bas and tablo["zaman"].max() < bit + pd.Timedelta(days=1)


def gece_tablosu(r: dict) -> str:
    satirlar = [f"### {r['gece']} gecesi · {r['olay']} · eşik {r['esik_c']}°C", ""]
    g = r["gercek"]
    satirlar.append(f"Gözlenen: {g['baslangic']:%d.%m %H:%M}–{g['bitis']:%H:%M}, {g['saat_sayisi']} saat, "
                    f"uç {g['uc_deger_c']}°C" if g else "Gözlenen: eşik aşılmadı")
    satirlar += ["", "| Tahmin | Skor | Seviye | Pencere | Tahmini uç | Güven | Uyarı | Zaman isabeti |",
                 "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for s in r["satirlar"]:
        ne = "en son tahmin" if s["gun_once"] == 0 else f"{s['gun_once']} gün önce (~{s['yaklasik_saat_once']} sa)"
        satirlar.append(f"| {ne} | {s['skor']:.2f} | {s['seviye']} | "
                        f"{s['pencere'] or '–'} | {s['tahmin_uc_c'] if s['tahmin_uc_c'] is not None else '–'}°C | "
                        f"{s['guven'] or '–'} | {'✅' if s['uyarir'] else '—'} | {'✅' if s['zaman_isabeti'] else '—'} |")
    satirlar += ["", f"**Sonuç:** {r['ozet']}"]
    return "\n".join(satirlar)


def donem_tablosu(d: dict) -> str:
    satirlar = [f"### Dönem testi · {d['gun_once']} gün önceki tahminle · {d['gece_sayisi']} gece · "
                f"uyarı: '{d['uyari_seviyesi']}' ve üstü seviyede risk penceresi", "",
                "| İsabet | Kaçırma | Yanlış alarm | Doğru sessizlik | Yakalama (POD) | Yanlış alarm oranı (FAR) |",
                "| --- | --- | --- | --- | --- | --- |",
                f"| {d['isabet']} | {d['kacirma']} | {d['yanlis_alarm']} | {d['dogru_sessizlik']} | {d['pod']} | {d['far']} |"]
    if d["detay"]:
        satirlar += ["", "| Gece | Sonuç | Skor | Gözlenen uç |", "| --- | --- | --- | --- |"]
        satirlar += [f"| {x['gece']} | {x['sonuc'].replace('_', ' ')} | {x['skor']:.2f} | "
                     f"{x['gozlenen_uc_c'] if x['gozlenen_uc_c'] is not None else '–'} |" for x in d["detay"]]
    return "\n".join(satirlar)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    k = a.add_mutually_exclusive_group(required=True)
    k.add_argument("--veri", type=Path)
    k.add_argument("--sentetik", action="store_true")
    a.add_argument("--gece", help="YYYY-AA-GG (don gece yarısından sonraki tarih)")
    a.add_argument("--donem", action="store_true", help="verideki tüm geceler için isabet / yanlış alarm")
    a.add_argument("--gun-once", type=int, default=1)
    a.add_argument("--olay", choices=("don", "sicak"), default="don")
    a.add_argument("--urun", default="domates")
    a.add_argument("--esik", type=float, help="ürün eşiğinin yerine elle eşik (°C)")
    a.add_argument("--rapor", type=Path, help="Markdown çıktısını bu dosyaya da yaz")
    a.add_argument("--duzeltme", type=Path, help="tahmin düzeltme tablosu (backend/modeller/duzeltme.json)")
    a.add_argument("--uyari-seviyesi", choices=("düşük", "orta", "yüksek"),
                   help="bu seviye ve üstündeki risk penceresi 'uyarı' sayılır (varsayılan: canlı sistemle aynı, "
                        "esikler.yaml → bildirim.en_dusuk_seviye)")
    g = a.parse_args()
    if not (g.gece or g.donem):
        a.error("--gece ya da --donem verin")

    tablo = sentetik_tablo(g.gece or "2026-01-15") if g.sentetik else pd.read_csv(g.veri, parse_dates=["zaman"])
    bilgi = {"deger": g.esik, "durum": "elle"} if g.esik is not None else esik_bilgisi(g.urun, g.olay)
    e = bilgi["deger"]
    ayar = skor.SkorAyari.yamldan(AYAR)
    duz_dosya = json.loads(g.duzeltme.read_text(encoding="utf-8")) if g.duzeltme else None
    duz = duz_dosya["tablo"] if duz_dosya else None
    seviye = g.uyari_seviyesi or gd.canli_uyari_seviyesi()
    parcalar = [f"> Uyarı ölçütü: '{seviye}' ve üstü seviyede risk penceresi"
                + (" (canlı sistemle aynı)." if seviye == gd.canli_uyari_seviyesi() else " (canlı sistemden FARKLI).")]
    if duz:
        parcalar.append(f"> Tahmin düzeltme açık ({g.duzeltme.name}).")
        if not sizinti_yok(duz_dosya, tablo):
            parcalar.append("> UYARI: düzeltme tablosu test edilen dönemi de içeren veriyle öğrenilmiş "
                            "(dosyada 'haric' aralığı yok ya da bu dönemi kapsamıyor). Sonuç olduğundan iyi görünür; "
                            "`python -m app.model.duzeltme --veri ... --haric BAS:BIT` ile yeniden öğrenin.")
    if g.sentetik:
        parcalar.append("> SENTETİK veri — yalnızca aracın denemesi, gerçek sonuç değildir.")
    if bilgi["durum"] == "temsili":
        parcalar.append(f"> Ürün eşiği temsili ({e}°C).")
    elif bilgi["durum"] == "kaynakli":
        parcalar.append(f"> Ürün eşiği kaynaklı; 11.11.2026'da ziraat mühendisi onayladı ({e}°C).")
    elif bilgi["durum"] == "elle":
        parcalar.append(f"> Eşik elle verildi ({e}°C).")
    if g.gece:
        parcalar.append(gece_tablosu(gd.gece_testi(tablo, g.gece, e, g.olay, ayar, duzeltme=duz, uyari_seviyesi=seviye)))
    if g.donem:
        parcalar.append(donem_tablosu(gd.donem_testi(tablo, e, g.olay, g.gun_once, ayar, duzeltme=duz,
                                                     uyari_seviyesi=seviye)))
    cikti = "\n\n".join(parcalar)
    print(cikti)
    if g.rapor:
        g.rapor.write_text(cikti + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
