"""Sunum grafikleri (gerçek veri): geriye dönük test ve tahmin düzeltme.

    python backtest/grafik.py --veri backtest/veri/kumluca_2025_subat.csv \\
        --duzeltme backend/modeller_aday/duzeltme.json --egitim backend/veri/kumluca.csv --cikti backtest/grafikler

Düzeltme tablosu backtest dönemi (Şubat–Mart 2025) HARİÇ öğrenilmiş olmalıdır (app.model.duzeltme --haric).
Üretilen PNG'ler (1920×1080, slayta hazır):
    1_gece_minimumlari.png    Şubat 2025 gece en düşükleri: gerçekleşen, ham tahmin, düzeltilmiş tahmin
    2_yakalama_orani.png      Don yakalama oranı: düzeltmesiz / düzeltmeli, 1–3 gün önce
    3_13_subat_gecesi.png     Düzeltmesiz sistemin kaçırdığı gece, saat saat
    4_gece_sapmasi.png        Modellerin saate göre sapması: düzeltme öncesi / sonrası
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app import geriye_donuk as gd  # noqa: E402
from app import skor  # noqa: E402
from app.ayar import AYAR  # noqa: E402
from app.model import duzeltme as mos  # noqa: E402

# Doğrulanmış kategorik palet (validate_palette: ilk üç yuva her çiftte geçer) + nötr mürekkep
YUZEY, MUREKKEP, IKINCIL, SOLUK, IZGARA = "#fcfcfb", "#0b0b0b", "#52514e", "#8a8984", "#e6e5e1"
MAVI, TURUNCU, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
MODEL_RENK = {"ecmwf": MAVI, "gfs": TURUNCU, "icon": AQUA}
MODEL_AD = {"ecmwf": "ECMWF", "gfs": "GFS", "icon": "ICON"}
ESIK = 2.0
SEVIYE = None   # main() → --uyari-seviyesi; None = canlı sistemin ölçütü (esikler.yaml → bildirim.en_dusuk_seviye)

plt.rcParams.update({
    "figure.facecolor": YUZEY, "axes.facecolor": YUZEY, "savefig.facecolor": YUZEY,
    "font.family": "DejaVu Sans", "font.size": 15, "axes.titlesize": 22, "axes.titleweight": "bold",
    "axes.titlelocation": "left", "axes.titlepad": 18, "axes.labelcolor": IKINCIL, "axes.edgecolor": IZGARA,
    "xtick.color": IKINCIL, "ytick.color": IKINCIL, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": IZGARA, "grid.linewidth": 1, "axes.axisbelow": True,
    "legend.frameon": False, "legend.fontsize": 14, "text.color": MUREKKEP,
})


def alt_yazi(fig, metin):
    import textwrap
    fig.text(0.012, 0.012, "\n".join(textwrap.wrap(metin, 190)), fontsize=11.5, color=SOLUK, ha="left", va="bottom")


def olay_bantlari(ax, zamanlar, maske, adim=pd.Timedelta(hours=1)):
    """Maskenin ardışık doğru olduğu her aralığı ayrı bant olarak boyar."""
    bas = None
    for z, m in zip(list(zamanlar) + [None], list(maske) + [False]):
        if m and bas is None:
            bas = z
        elif not m and bas is not None:
            ax.axvspan(bas, onceki + adim, color="#f3d7d3", alpha=.55, lw=0)
            bas = None
        onceki = z


def kaydet(fig, yol: Path):
    fig.savefig(yol, dpi=120)
    plt.close(fig)
    print("kaydedildi:", yol)


def ortalama_tahmin(df: pd.DataFrame, n: int, tablo: dict | None) -> pd.Series:
    saatler = [z.to_pydatetime() for z in df["zaman"]]
    m = {k: df[f"{k}_d{n}"].tolist() for k in MODEL_RENK}
    if tablo:
        m = mos.uygula(saatler, m, tablo)
    return pd.DataFrame(m).astype(float).mean(axis=1)


def grafik_gece_minimumlari(df, tablo, cikti):
    d = df.copy()
    d["ham"] = ortalama_tahmin(d, 1, None).values
    d["duz"] = ortalama_tahmin(d, 1, tablo).values
    d["gece"] = (d["zaman"] + pd.Timedelta(hours=12)).dt.normalize()   # 12:00–12:00 gecesi
    g = d.groupby("gece")[["gozlem", "ham", "duz"]].min().iloc[1:-1]
    fig, ax = plt.subplots(figsize=(16, 9))
    olay = g["gozlem"] < ESIK
    for gece in g.index[olay]:
        ax.axvspan(gece - pd.Timedelta(hours=10), gece + pd.Timedelta(hours=10), color="#f3d7d3", alpha=.55, lw=0)
    ax.axhline(ESIK, color=SOLUK, lw=1.5, ls=(0, (6, 4)))
    ax.text(g.index[0], ESIK + .25, f"don eşiği {ESIK:g} °C", color=IKINCIL, fontsize=13)
    seriler = [("gozlem", "Gerçekleşen (ECMWF IFS 9 km analizi)", MUREKKEP, 2.5), ("ham", "Ham tahmin (1 gün önce)", TURUNCU, 2),
               ("duz", "Düzeltilmiş tahmin (1 gün önce)", MAVI, 2)]
    for k, ad, renk, lw in seriler:
        ax.plot(g.index, g[k], color=renk, lw=lw, marker="o", ms=8, mec=YUZEY, mew=2, label=ad)
        ax.annotate(ad.split(" (")[0], (g.index[-1], g[k].iloc[-1]), xytext=(10, 0), textcoords="offset points",
                    va="center", fontsize=13, color=MUREKKEP)
    ax.set_title("Ham tahmin gece soğumasını kaçırıyor; düzeltme gerçeğe yaklaştırıyor")
    ax.set_ylabel("Gece en düşük sıcaklık (°C)")
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%d.%m"))
    ax.legend(loc="upper left", ncols=3)
    ax.margins(x=.06)
    alt_yazi(fig, "Kumluca, 10 Şubat – 5 Mart 2025 · tahmin: Open-Meteo Previous Runs (ECMWF+GFS+ICON ortalaması) · "
                  "gerçekleşen: ECMWF IFS 9 km analizi (ölçüm değil) · pembe: gece < 2 °C · düzeltme bu dönem hariç öğrenildi")
    fig.tight_layout(rect=(0, .03, 1, 1))
    kaydet(fig, cikti / "1_gece_minimumlari.png")


def grafik_yakalama(df, tablo, cikti):
    a = skor.SkorAyari.yamldan(AYAR)
    sonuc = {}
    for n in (1, 2, 3):
        for ad, t in (("Düzeltmesiz", None), ("Düzeltmeli", tablo)):
            sonuc[(n, ad)] = gd.donem_testi(df, ESIK, "don", n, a, duzeltme=t, uyari_seviyesi=SEVIYE)
    fig, ax = plt.subplots(figsize=(16, 9))
    genislik, bosluk = .36, .02
    for i, (ad, renk) in enumerate((("Düzeltmesiz", TURUNCU), ("Düzeltmeli", MAVI))):
        xs = [n + (i - .5) * (genislik + bosluk) for n in (1, 2, 3)]
        ys = [100 * (sonuc[(n, ad)]["pod"] or 0) for n in (1, 2, 3)]
        ax.bar(xs, ys, width=genislik, color=renk, label=ad, zorder=2)
        for x, y, n in zip(xs, ys, (1, 2, 3)):
            r = sonuc[(n, ad)]
            ax.text(x, y + 2, f"%{y:.0f}", ha="center", fontsize=18, fontweight="bold", color=MUREKKEP)
            ax.text(x, y + 8, f"{r['isabet']}/{r['isabet'] + r['kacirma']} gece\n{r['yanlis_alarm']} yanlış alarm",
                    ha="center", fontsize=11.5, color=IKINCIL, linespacing=1.3)
    ax.set_xticks((1, 2, 3), ["1 gün önce", "2 gün önce", "3 gün önce"])
    ax.set_ylim(0, 135)   # %100 çubuğun etiketleri lejantla çakışmasın
    ax.set_yticks(range(0, 101, 20), [f"%{v}" for v in range(0, 101, 20)])
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("Yakalanan soğuk gece (< 2 °C)")
    r3 = sonuc[(3, "Düzeltmeli")]
    # Başlık veriden ve temkinli: en iyi çubuğu değil, 1–3 gün aralığındaki EN DÜŞÜK oranı öne çıkarır.
    pod = {ad: [round(100 * (sonuc[(n, ad)]["pod"] or 0)) for n in (1, 2, 3)] for ad in ("Düzeltmesiz", "Düzeltmeli")}

    def aralik(v):
        return f"%{min(v)}" if min(v) == max(v) else f"%{min(v)}–{max(v)}"

    ax.set_title(f"Düzeltmeyle 1–3 gün önce yakalanan 2 °C altı gece: en az %{min(pod['Düzeltmeli'])} "
                 f"(düzeltmesiz {aralik(pod['Düzeltmesiz'])})")
    ax.legend(loc="upper left", ncols=2)
    olay_sayisi = r3["isabet"] + r3["kacirma"]
    kacan = {}   # düzeltmeli sistemin kaçırdığı geceler → hangi günlerde, gerçekleşen
    alarm = set()
    for n in (1, 2, 3):
        for d in sonuc[(n, "Düzeltmeli")]["detay"]:
            g = pd.Timestamp(d["gece"])
            if d["sonuc"] == "kacirma":
                kacan.setdefault(g, {"gun": [], "c": d["gozlenen_uc_c"]})["gun"].append(n)
            elif d["sonuc"] == "yanlis_alarm":
                alarm.add(g)
    notlar = [f"Tek kış dönemi, {olay_sayisi} olay; gün önceleri arasındaki ±1 gecelik fark örneklem gürültüsüdür."]
    for g, k in sorted(kacan.items()):
        notlar.append(f"Düzeltmeli sistemin kaçırdığı gece: {g.day} Şubat ({', '.join(map(str, k['gun']))} gün önce; "
                      f"gerçekleşen {k['c']:.1f} °C, eşiğe yakın).")
    if alarm:
        notlar.append("Yanlış alarm: " + ", ".join(f"{g.day} Şubat" for g in sorted(alarm)) + ".")
    alt_yazi(fig, " ".join(notlar) + f"  Kumluca, Şubat 2025, {sonuc[(1, 'Düzeltmeli')]['gece_sayisi']} gece · olay: "
                  f"IFS 9 km analizinde gece < {ESIK:g} °C (ölçüm değil, temsili eşik) · uyarı: '{r3['uyari_seviyesi']}' ve üstü seviyede "
                  f"risk penceresi")
    fig.tight_layout(rect=(0, .06, 1, 1))
    kaydet(fig, cikti / "2_yakalama_orani.png")


def grafik_tek_gece(df, tablo, cikti, gece="2025-02-13"):
    bas, bit = gd.gece_araligi(gece)
    d = df[(df["zaman"] >= bas - pd.Timedelta(hours=6)) & (df["zaman"] < bit)].reset_index(drop=True)
    ham, duz = ortalama_tahmin(d, 1, None), ortalama_tahmin(d, 1, tablo)
    fig, ax = plt.subplots(figsize=(16, 9))
    olay_bantlari(ax, d["zaman"], d["gozlem"] < ESIK)
    ax.axhline(ESIK, color=SOLUK, lw=1.5, ls=(0, (6, 4)))
    ax.text(d["zaman"].iloc[0], ESIK + .3, f"don eşiği {ESIK:g} °C", color=IKINCIL, fontsize=13)
    for seri, ad, renk, lw in ((d["gozlem"], "Gerçekleşen", MUREKKEP, 2.5), (ham, "Ham tahmin", TURUNCU, 2),
                               (duz, "Düzeltilmiş tahmin", MAVI, 2)):
        ax.plot(d["zaman"], seri, color=renk, lw=lw, label=ad)
        ax.annotate(f"{ad}  {seri.min():.1f} °C", (d["zaman"].iloc[-1], seri.iloc[-1]), xytext=(10, 0),
                    textcoords="offset points", va="center", fontsize=13)
    r_ham = gd.gece_testi(df, gece, ESIK, gunler=(3, 1), uyari_seviyesi=SEVIYE)
    r_duz = gd.gece_testi(df, gece, ESIK, gunler=(3, 1), duzeltme=tablo, uyari_seviyesi=SEVIYE)

    def durum(r):
        return "uyarmazdı" if r["ilk_uyari_gun_once"] is None else f"{r['ilk_uyari_gun_once']} gün önceden uyarırdı"
    ax.set_title(f"{pd.Timestamp(gece).day} Şubat 2025: düzeltmesiz sistem {durum(r_ham)}, düzeltmeli {durum(r_duz)}")
    ax.set_ylabel("Sıcaklık (°C)")
    ax.xaxis.set_major_locator(matplotlib.dates.HourLocator(byhour=range(0, 24, 3)))
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%H:%M\n%d.%m"))
    ax.legend(loc="upper right", ncols=3)
    ax.margins(x=.02)
    satirlar = [f"{s['gun_once']} gün önce: düzeltmesiz {s['seviye']} ({s['skor']:.2f}) → düzeltmeli {t['seviye']} ({t['skor']:.2f})"
                for s, t in zip(r_ham["satirlar"], r_duz["satirlar"])]
    ax.text(.01, .04, "\n".join(satirlar), transform=ax.transAxes, fontsize=13, color=IKINCIL, va="bottom",
            bbox={"boxstyle": "round,pad=.6", "fc": YUZEY, "ec": IZGARA})
    alt_yazi(fig, "Kumluca · 1 gün önceki tahmin (ECMWF+GFS+ICON ortalaması) · gerçekleşen: ECMWF IFS 9 km analizi (ölçüm değil) · pembe: 2 °C altı saatler")
    fig.tight_layout(rect=(0, .03, 1, 1))
    kaydet(fig, cikti / "3_13_subat_gecesi.png")


def grafik_sapma(egitim_csv, cikti):
    df = pd.read_csv(egitim_csv, parse_dates=["zaman"])
    kes = df["zaman"].quantile(.8)
    tablo = mos.ogren(df[df["zaman"] < kes])
    test = df[df["zaman"] >= kes].dropna(subset=["gozlem"]).copy()
    saatler = [z.to_pydatetime() for z in test["zaman"]]
    duz = mos.uygula(saatler, {m: test[m].tolist() for m in MODEL_RENK}, tablo)
    test["saat"] = test["zaman"].dt.hour
    fig, eksenler = plt.subplots(1, 2, figsize=(16, 9), sharey=True)
    for ax, baslik, kaynak in ((eksenler[0], "Düzeltme öncesi", None), (eksenler[1], "Düzeltme sonrası", duz)):
        ax.axhline(0, color=SOLUK, lw=1.2)
        for m, renk in MODEL_RENK.items():
            seri = test[m] if kaynak is None else pd.Series(kaynak[m], index=test.index, dtype=float)
            s = (seri - test["gozlem"]).groupby(test["saat"]).mean()
            ax.plot(s.index, s.values, color=renk, lw=2.2, marker="o", ms=6, mec=YUZEY, mew=1.5, label=MODEL_AD[m])
            ax.annotate(MODEL_AD[m], (23, s.iloc[-1]), xytext=(8, 0), textcoords="offset points", va="center", fontsize=13)
        ax.set_title(baslik, fontsize=18)
        ax.set_xticks(range(0, 24, 3), [f"{h:02d}:00" for h in range(0, 24, 3)])
        ax.set_xlabel("Saat")
        ax.set_xlim(-.5, 25)
    eksenler[0].set_ylabel("Ortalama hata: tahmin − gerçekleşen (°C)")
    eksenler[0].legend(loc="upper center", ncols=3)
    gece = test["saat"].between(0, 6)
    ham_gece = {m: (test[m] - test["gozlem"])[gece].mean() for m in MODEL_RENK}
    duz_gece = {m: (pd.Series(duz[m], index=test.index, dtype=float) - test["gozlem"])[gece].mean() for m in MODEL_RENK}
    fig.suptitle(f"Modeller Kumluca'yı gece {min(ham_gece.values()):.1f}–{max(ham_gece.values()):.1f} °C fazla sıcak gösteriyor; "
                 f"düzeltme sonrası {min(duz_gece.values()):.1f}–{max(duz_gece.values()):.1f} °C".replace(".", ","),
                 x=.012, ha="left", fontsize=20, fontweight="bold")
    alt_yazi(fig, f"Kumluca · öğrenme 2022 – {kes:%m.%Y}, değerlendirme {kes:%m.%Y} – {df['zaman'].max():%m.%Y} (görülmemiş veri) · "
                  "gerçekleşen: ECMWF IFS 9 km analizi · Open-Meteo geçmiş tahminleri")
    fig.tight_layout(rect=(0, .03, 1, .95))
    kaydet(fig, cikti / "4_gece_sapmasi.png")


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--veri", type=Path, required=True)
    a.add_argument("--duzeltme", type=Path, required=True)
    a.add_argument("--egitim", type=Path)
    a.add_argument("--cikti", type=Path, default=Path(__file__).parent / "grafikler")
    a.add_argument("--uyari-seviyesi", choices=("düşük", "orta", "yüksek"),
                   help="varsayılan: canlı sistemle aynı (esikler.yaml → bildirim.en_dusuk_seviye)")
    g = a.parse_args()
    global SEVIYE
    SEVIYE = g.uyari_seviyesi
    g.cikti.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(g.veri, parse_dates=["zaman"])
    duz_dosya = json.loads(g.duzeltme.read_text(encoding="utf-8"))
    tablo = duz_dosya["tablo"]
    from calistir import sizinti_yok
    if not sizinti_yok(duz_dosya, df):
        raise SystemExit("Düzeltme tablosu test dönemini de içeren veriyle öğrenilmiş ('haric' yok ya da kapsamıyor); "
                         "grafikler olduğundan iyi görünür. app.model.duzeltme --haric BAS:BIT ile yeniden öğrenin.")
    grafik_gece_minimumlari(df, tablo, g.cikti)
    grafik_yakalama(df, tablo, g.cikti)
    grafik_tek_gece(df, tablo, g.cikti)
    if g.egitim:
        grafik_sapma(g.egitim, g.cikti)


if __name__ == "__main__":
    main()
