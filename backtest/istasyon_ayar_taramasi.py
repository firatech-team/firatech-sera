"""İstasyon ölçümüyle uyarı ayarı taraması (#4): yanlış alarm nasıl azalır, kaç olay kaçar?

istasyon_testi.py ile aynı veri (Antalya WMO 17300 ölçümü, Open-Meteo Previous Runs, aynı kışlar) üzerinde
uyarı kuralının dört ayarı birlikte denenir:

  uyarı seviyesi   : düşük / orta / yüksek (bu seviye ve üstündeki pencere uyarı sayılır)
  temkin payı      : 1,0 / 0,5 / 0 °C (eşik bu kadar yukarı çekilir)
  en az model      : 1 / 2 / 3 (pencerede eşiğin altına inen model sayısı)
  en kısa süre     : 1 / 2 saat

Her ayar için: olay (don: istasyonda gece < eşik; sıcak: gündüz > eşik), isabet, kaçırma, yanlış alarm ve
"yakın" yanlış alarm (istasyon eşiğe 1 °C kadar yaklaşmış: üretici büyük ihtimalle yine önlem alırdı).
İstasyon ölçümü 24 saatlik aralığın %80'inden azını kapsıyorsa o gün değerlendirilmez.
--olay sicak: istasyon_testi.py'deki sıcak dönemler (2024 ve 2025 Mayıs–Ekim), varsayılan eşikler 35 ve 30 °C.

Veri bir kez indirilip önbelleğe yazılır (--onbellek), sonraki çalıştırmalar internetsiz ve hızlıdır.

    # Windows'ta: ISTASYON_AYAR.bat (servisleri açar, aşağıdakileri yapar, raporu backtest\\istasyon_ayar_taramasi.md'ye yazar)
    docker compose cp backtest/. backend:/tmp/backtest
    docker compose exec backend python /tmp/backtest/istasyon_ayar_taramasi.py --rapor -
    docker compose exec backend python /tmp/backtest/istasyon_ayar_taramasi.py --olay sicak --rapor -
"""
from __future__ import annotations

import argparse
import sys
from datetime import timedelta
from itertools import product
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
sys.path.insert(0, ".")
import istasyon_testi as it  # noqa: E402
from app import risk, skor  # noqa: E402
from app.model import duzeltme as mos  # noqa: E402
from app.veri import MODELLER  # noqa: E402

SEVIYELER = ("düşük", "orta", "yüksek")
SEVIYE_SIRASI = {"düşük": 0, "orta": 1, "yüksek": 2}
TEMKINLER = (1.0, 0.5, 0.0)
EN_AZ_MODEL = (1, 2, 3)
SURELER = (1, 2)
SIMDIKI = ("düşük", 1.0, 1, 1)          # canlı sistemin bugünkü ayarı
EN_AZ_KAPSAMA = 0.8                      # gecenin en az %80'inde istasyon ölçümü olmalı


def veri_hazirla(onbellek: Path | None, olay: str = "don"):
    """istasyon_testi.py ile aynı veri ve aynı önbellek dosyası."""
    return it.veri_hazirla(onbellek, it.donemler(olay))


def gece_kayitlari(tablo: pd.DataFrame, gun: int, duzeltme: dict | None, esik: float, olay: str = "don") -> list[dict]:
    """Her 24 saatlik aralık (12:00–12:00) ve her (temkin, süre) için risk pencereleri; seviye ve model filtresi
    sonradan uygulanır. gozlem_uc / tahmin_uc: don için en düşük, sıcak için en yüksek değer."""
    sec = max if olay == "sicak" else min
    kayitlar = []
    geceler = sorted({(z + timedelta(hours=12)).date() for z in tablo["zaman"]})[1:-1]
    sutunlar = {m: f"{m}_d{gun}" for m in MODELLER if f"{m}_d{gun}" in tablo}
    for g in geceler:
        bas = pd.Timestamp(g) - pd.Timedelta(hours=12)
        df = tablo[(tablo["zaman"] >= bas) & (tablo["zaman"] < bas + pd.Timedelta(hours=24))]
        if len(df) < 20 or df["gozlem"].notna().mean() < EN_AZ_KAPSAMA:
            continue
        modeller = {m: [None if pd.isna(v) else float(v) for v in df[c]] for m, c in sutunlar.items()}
        modeller = {m: v for m, v in modeller.items() if any(x is not None for x in v)}
        if not modeller:
            continue
        saatler = [z.to_pydatetime() for z in df["zaman"]]
        modeller = mos.uygula(saatler, modeller, duzeltme)
        k = {"gece": g, "gozlem_uc": float(sec(df["gozlem"].dropna())), "model_sayisi": len(modeller),
             "tahmin_uc": sec(sec(x for x in v if x is not None) for v in modeller.values()), "pencereler": {}}
        for temkin, sure in product(TEMKINLER, SURELER):
            risk.EN_KISA_SURE = sure
            sonuc = skor.olay_degerlendir(saatler, modeller, esik, olay, skor.SkorAyari(temkin_payi_c=temkin))
            k["pencereler"][(temkin, sure)] = [(p["seviye"], p["model_sayisi"]) for p in sonuc["pencereler"]]
        kayitlar.append(k)
    risk.EN_KISA_SURE = 1
    return kayitlar


def say(kayitlar: list[dict], ayar: tuple, esik: float, olay: str = "don") -> dict:
    sev, temkin, en_az, sure = ayar
    s = {"gece": 0, "olay": 0, "isabet": 0, "kacirma": 0, "yanlis": 0, "yakin": 0, "yanlis_geceler": []}
    for k in kayitlar:
        uyari = any(SEVIYE_SIRASI[pv] >= SEVIYE_SIRASI[sev] and ms >= min(en_az, k["model_sayisi"])
                    for pv, ms in k["pencereler"][(temkin, sure)])
        uc = k["gozlem_uc"]
        var = uc > esik if olay == "sicak" else uc < esik
        s["gece"] += 1
        s["olay"] += var
        if var:
            s["isabet" if uyari else "kacirma"] += 1
        elif uyari:
            s["yanlis"] += 1
            s["yakin"] += (uc > esik - 1) if olay == "sicak" else (uc < esik + 1)
            s["yanlis_geceler"].append(k)
    return s


def oran(a: int, b: int) -> str:
    return f"{a / b:.2f}".replace(".", ",") if b else "—"


def main(argv=None) -> int:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--olay", choices=("don", "sicak"), default="don")
    a.add_argument("--esik", type=float, nargs="+", help="varsayılan: don 2 °C, sıcak 35 ve 30 °C")
    a.add_argument("--onbellek", help="varsayılan: istasyon_testi.py ile aynı dosya")
    a.add_argument("--rapor", default="-")
    g = a.parse_args(argv)
    olay = g.olay
    sicak = olay == "sicak"
    esikler = g.esik or ([35.0, 30.0] if sicak else [2.0])
    yol = g.onbellek if g.onbellek is not None else (it.ONBELLEK_SICAK if sicak else it.ONBELLEK)
    kislar, egit = veri_hazirla(Path(yol) if yol else None, olay)

    sonuc: dict = {}
    for bas, bit, tablo in kislar:
        haric = (egit["zaman"] >= pd.Timestamp(bas) - pd.Timedelta(days=15)) & \
                (egit["zaman"] < pd.Timestamp(bit) + pd.Timedelta(days=16))
        dz = {"ham": None,
              "dz_istasyon": mos.ogren(egit[~haric].rename(columns={"istasyon": "gozlem"}).dropna(subset=["gozlem"]))}
        for esik in esikler:
            for ad, tab in dz.items():
                for gun in (1, 2, 3):
                    print(f"  {bas[:7]} · {esik:g} °C · {ad} · {gun} gün önce", file=sys.stderr)
                    sonuc.setdefault((esik, ad, gun), []).extend(gece_kayitlari(tablo, gun, tab, esik, olay))

    adlar = {"ham": "Ham tahmin (canlıdaki)", "dz_istasyon": "İstasyona göre düzeltilmiş"}
    gun_adi = "gün" if sicak else "gece"
    s = [f"# Uyarı ayarı taraması — {it.ISTASYON['ad']} istasyonu (WMO {it.ISTASYON['wmo']}), "
         f"{'aşırı sıcak' if sicak else 'don'}, eşik " + " ve ".join(f"{e:g} °C" for e in esikler), "",
         f"Gerçekleşen: istasyon ölçümü. {'Dönemler' if sicak else 'Kışlar'}: "
         + ", ".join(f"{b[:7]}…{e[:7]}" for b, e, _ in kislar) + ". "
         + (f"\"Yakın\" yanlış alarm: istasyonun eşiğe 1 °C kadar yaklaştığı {gun_adi}. ")
         + "Bugünkü ayar: seviye düşük, temkin 1 °C, en az 1 model, en az 1 saat.", "",
         f"**Dikkat:** olay sayısı küçükse bir {'günün' if sicak else 'gecenin'} yakalanıp yakalanmaması oranı belirgin değiştirir. "
         "Ayar seçerken yalnızca bu tabloya değil, fiziksel gerekçeye de bakılmalı.", ""]
    for (esik, ad, gun), kayitlar in sonuc.items():
        if not kayitlar:
            continue
        satirlar = [(ayar, say(kayitlar, ayar, esik, olay)) for ayar in product(SEVIYELER, TEMKINLER, EN_AZ_MODEL, SURELER)]
        simdiki = dict(satirlar)[SIMDIKI]
        # Bugünkü kadar olay yakalayan ayarlar, en az yanlış alarmdan çoğa; sonra bir kaçırmaya razı olanlar
        ayni = sorted([x for x in satirlar if x[1]["isabet"] >= simdiki["isabet"]], key=lambda x: (x[1]["yanlis"], -x[1]["isabet"]))
        bir_eksik = sorted([x for x in satirlar if x[1]["isabet"] == simdiki["isabet"] - 1], key=lambda x: x[1]["yanlis"])
        s += [f"## Eşik {esik:g} °C · {adlar[ad]} · {gun} gün önce", "",
              f"{simdiki['gece']} {gun_adi} değerlendirildi, {simdiki['olay']} olay {gun_adi}{'ü' if sicak else 'si'}.", "",
              "| Ayar (seviye · temkin · en az model · en kısa süre) | İsabet | Kaçırma | Yanlış alarm | Bunun yakın olanı | POD | FAR |",
              "|---|---|---|---|---|---|---|"]

        def satir(ayar, r, etiket=""):
            sev, tm, mm, su = ayar
            tm_yazi = f"{tm:g}".replace(".", ",")
            return (f"| {etiket}{sev} · {tm_yazi} °C · {mm} · {su} sa | {r['isabet']} | {r['kacirma']} | {r['yanlis']} | "
                    f"{r['yakin']} | {oran(r['isabet'], r['olay'])} | {oran(r['yanlis'], r['isabet'] + r['yanlis'])} |")

        s.append(satir(SIMDIKI, simdiki, "**bugünkü** "))
        goruldu = {SIMDIKI}
        oneri = ("düşük", 0.5, 2, 1)                                     # canlı sistemin "önlem alın" kuralı
        if oneri in dict(satirlar):
            s.append(satir(oneri, dict(satirlar)[oneri], "**önlem kuralı** "))
            goruldu.add(oneri)
        for ayar, r in ayni[:6] + bir_eksik[:3]:
            if ayar not in goruldu:
                s.append(satir(ayar, r))
                goruldu.add(ayar)
        s.append("")
        if ad == "ham" and gun == 1 and simdiki["yanlis_geceler"]:
            ist_ad, tah_ad = ("en yüksek", "en yükseği") if sicak else ("en düşük", "en düşüğü")
            s += [f"Bugünkü ayarla yanlış alarm verilen {gun_adi}ler (1 gün önce, ham tahmin):", "",
                  f"| {'Gün' if sicak else 'Gece'} | İstasyon {ist_ad} | Tahminlerin {tah_ad} | Model sayısı |", "|---|---|---|---|"]
            s += [f"| {k['gece']} | {k['gozlem_uc']:.1f} | {k['tahmin_uc']:.1f} | {k['model_sayisi']} |".replace(".", ",")
                  for k in simdiki["yanlis_geceler"]]
            s.append("")
    metin = "\n".join(s) + "\n"
    if g.rapor == "-":
        sys.stdout.write(metin)
    else:
        Path(g.rapor).write_text(metin, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
