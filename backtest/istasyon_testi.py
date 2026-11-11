"""Geriye dönük test — "gerçekleşen" olarak İSTASYON ÖLÇÜMÜ (#4).

Kumluca'da istasyon kaydı yok; bu yüzden test Antalya istasyonunun (WMO 17300, Meteostat) konumunda yapılır.
Aynı konum için Open-Meteo'dan 1–3 gün önceki tahminler (Previous Runs) indirilir ve sistemin risk hesabı
her kış gecesi için çalıştırılır. Üç durum karşılaştırılır:

  ham       : tahmin olduğu gibi
  dz_analiz : tahmin düzeltme, Open-Meteo arşiv analizine göre öğrenilmiş (canlıdaki yöntem)
  dz_istasyon: tahmin düzeltme, istasyon ölçümüne göre öğrenilmiş

Düzeltme her kış için o kış HARİÇ tutularak öğrenilir (sızıntı yok). Olay: istasyonda gece < eşik.

    python backtest/istasyon_testi.py --rapor backtest/sonuc_antalya_istasyon.md [--onbellek dosya.pkl] [--yeniden-indir]
    # container içinden (internet orada): Get-Content backtest\\istasyon_testi.py -Raw | docker compose exec -T backend python - --rapor -
"""
from __future__ import annotations

import argparse
import io
import sys
import time
from pathlib import Path

import httpx
import pandas as pd

try:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
except NameError:  # stdin'den çalışırken (container: /app/backend zaten çalışma dizini)
    pass
sys.path.insert(0, ".")
from app import geriye_donuk as gd  # noqa: E402
from app.model import duzeltme as mos  # noqa: E402
from app.veri import MODELLER  # noqa: E402

ONCEKI = "https://previous-runs-api.open-meteo.com/v1/forecast"
GECMIS_TAHMIN = "https://historical-forecast-api.open-meteo.com/v1/forecast"
ARSIV = "https://archive-api.open-meteo.com/v1/archive"
METEOSTAT = "https://data.meteostat.net/hourly/{yil}/{istasyon}.csv.gz"
MODEL_KAYNAKLARI = ("model", "mosmix", "forecast", "gfs", "icon", "ecmwf", "gdps", "era5")
YEREL = "Europe/Istanbul"
ISTASYON = {"wmo": "17300", "ad": "Antalya", "enlem": 36.906, "boylam": 30.799}
KISLAR = [("2022-12-01", "2023-02-28"), ("2023-12-01", "2024-02-29"), ("2024-12-01", "2025-02-28")]


def _get(url: str, **params) -> httpx.Response:
    """Geçici ağ hatası ya da sunucu yoğunluğunda (429, 5xx) dört kez dener (15, 30, 60 sn arayla)."""
    beklemeler = (15, 30, 60)
    for deneme in range(len(beklemeler) + 1):
        try:
            r = httpx.get(url, params=params or None, timeout=180, follow_redirects=True)
            if r.status_code == 429 or r.status_code >= 500:
                raise httpx.HTTPStatusError(f"HTTP {r.status_code}", request=r.request, response=r)
            r.raise_for_status()
            return r
        except (httpx.TransportError, httpx.HTTPStatusError) as e:
            kalici = isinstance(e, httpx.HTTPStatusError) and e.response.status_code < 500 and e.response.status_code != 429
            if kalici or deneme == len(beklemeler):
                raise
            print(f"  {url.split('/')[2]}: {e}; {beklemeler[deneme]} sn sonra tekrar", file=sys.stderr)
            time.sleep(beklemeler[deneme])


def istasyon_indir(wmo: str, bas: str, bit: str) -> pd.Series:
    """Meteostat saatlik ölçüm (model kaynaklı satırlar atılır) → yerel saatli seri."""
    parcalar = []
    for yil in range(pd.Timestamp(bas).year, pd.Timestamp(bit).year + 1):
        ham = pd.read_csv(io.BytesIO(_get(METEOSTAT.format(yil=yil, istasyon=wmo)).content), compression="gzip")
        if "time" in ham:
            zaman = pd.to_datetime(ham["time"], utc=True)
        elif {"year", "month", "day", "hour"} <= set(ham.columns):
            zaman = pd.to_datetime(ham[["year", "month", "day", "hour"]].astype(int), utc=True)
        else:
            zaman = pd.to_datetime(ham["date"], utc=True) + pd.to_timedelta(ham["hour"].astype(int), unit="h")
        df = pd.DataFrame({"zaman": zaman.dt.tz_convert(YEREL).dt.tz_localize(None),
                           "t": pd.to_numeric(ham["temp"], errors="coerce")})
        if "temp_source" in ham:
            k = ham["temp_source"].astype(str).str.lower()
            df = df[~k.apply(lambda x: any(m in x for m in MODEL_KAYNAKLARI)).to_numpy()]
        parcalar.append(df.dropna())
    s = pd.concat(parcalar).drop_duplicates("zaman").set_index("zaman")["t"].sort_index()
    return s[(s.index >= pd.Timestamp(bas)) & (s.index < pd.Timestamp(bit) + pd.Timedelta(days=1))]


def onceki_indir(enlem: float, boylam: float, bas: str, bit: str) -> pd.DataFrame:
    """Previous Runs: ecmwf_d0..d3, gfs_d0..d3, icon_d0..d3."""
    gunler = (0, 1, 2, 3)
    deg = ["temperature_2m"] + [f"temperature_2m_previous_day{n}" for n in gunler if n]
    h = _get(ONCEKI, latitude=enlem, longitude=boylam, start_date=bas, end_date=bit, timezone=YEREL,
             hourly=",".join(deg), models=",".join(MODELLER.values())).json()["hourly"]
    df = pd.DataFrame({"zaman": pd.to_datetime(h["time"])})
    for kisa, uzun in MODELLER.items():
        for n in gunler:
            ad = "temperature_2m" if n == 0 else f"temperature_2m_previous_day{n}"
            df[f"{kisa}_d{n}"] = h.get(f"{ad}_{uzun}")
    return df


def egitim_indir(enlem: float, boylam: float, bas: str, bit: str) -> pd.DataFrame:
    """Düzeltme eğitimi: geçmiş tahmin (3 model) + arşiv analizi (varsayılan, models yok), 6 aylık parçalarla."""
    parcalar, t, son = [], pd.Timestamp(bas), pd.Timestamp(bit)
    while t <= son:
        u = min(t + pd.DateOffset(months=6) - pd.Timedelta(days=1), son)
        ortak = dict(latitude=enlem, longitude=boylam, start_date=f"{t:%Y-%m-%d}", end_date=f"{u:%Y-%m-%d}",
                     hourly="temperature_2m", timezone=YEREL)
        th = _get(GECMIS_TAHMIN, **ortak, models=",".join(MODELLER.values())).json()["hourly"]
        gh = _get(ARSIV, **ortak).json()["hourly"]
        df = pd.DataFrame({"zaman": pd.to_datetime(th["time"])})
        for kisa, uzun in MODELLER.items():
            df[kisa] = th.get(f"temperature_2m_{uzun}")
        df["analiz"] = df["zaman"].map(pd.Series(gh["temperature_2m"], index=pd.to_datetime(gh["time"])))
        parcalar.append(df)
        t = u + pd.Timedelta(days=1)
    return pd.concat(parcalar, ignore_index=True)


def gece_min(s: pd.Series) -> pd.Series:
    """Gece (18:00–09:59) minimumu, gece yarısından sonraki tarihe göre."""
    g = s[(s.index.hour >= 18) | (s.index.hour < 10)]
    return g.groupby((g.index + pd.Timedelta(hours=12)).date).min()


ONBELLEK = "/veri/istasyon_testi_onbellek.pkl"   # container'ın kalıcı /veri klasörü; ISTASYON_AYAR.bat da kullanır


def veri_hazirla(onbellek: Path | None) -> tuple[list[tuple[str, str, pd.DataFrame]], pd.DataFrame]:
    """([(kış başı, kış sonu, Previous Runs + istasyon)], düzeltme eğitim tablosu: 3 model + analiz + istasyon).

    Önbellek varsa ve aynı kışları içeriyorsa oradan okunur (internet gerekmez); yoksa indirilip yazılır.
    """
    if onbellek and onbellek.exists():
        d = pd.read_pickle(onbellek)
        if [(b, e) for b, e, _ in d["kislar"]] == list(KISLAR):
            print(f"Veri önbellekten: {onbellek}", file=sys.stderr)
            return d["kislar"], d["egit"]
    i = ISTASYON
    print(f"İstasyon {i['ad']} ({i['wmo']}) verisi indiriliyor…", file=sys.stderr)
    ist = istasyon_indir(i["wmo"], "2022-01-01", KISLAR[-1][1])
    print("Düzeltme eğitim verisi indiriliyor…", file=sys.stderr)
    egit = egitim_indir(i["enlem"], i["boylam"], "2022-01-01", KISLAR[-1][1])
    egit["istasyon"] = egit["zaman"].map(ist)
    kislar = []
    for bas, bit in KISLAR:
        print(f"Kış {bas} – {bit}…", file=sys.stderr)
        t = onceki_indir(i["enlem"], i["boylam"], bas, bit)
        t["gozlem"] = t["zaman"].map(ist)
        kislar.append((bas, bit, t))
    if onbellek:
        try:
            onbellek.parent.mkdir(parents=True, exist_ok=True)
            pd.to_pickle({"kislar": kislar, "egit": egit}, onbellek)
        except OSError as e:   # yazılamazsa test yine sürer
            print(f"önbellek yazılamadı: {e}", file=sys.stderr)
    return kislar, egit


def main(argv=None) -> int:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--esik", type=float, nargs="+", default=[2.0, 0.0])
    a.add_argument("--rapor", default="-", help="Markdown çıktı dosyası; '-' ekrana")
    a.add_argument("--onbellek", default=ONBELLEK, help="indirilen veri için önbellek; '' verilirse her seferinde indirilir")
    a.add_argument("--yeniden-indir", action="store_true", help="önbelleği yok sayıp veriyi yeniden indir")
    g = a.parse_args(argv)
    i = ISTASYON
    onbellek = Path(g.onbellek) if g.onbellek else None
    if g.yeniden_indir and onbellek and onbellek.exists():
        onbellek.unlink()
    kislar, egit = veri_hazirla(onbellek)

    sonuc, kapsama, analiz_fark = {}, [], []
    for bas, bit, tablo in kislar:
        kapsama.append((bas, bit, int(tablo["gozlem"].notna().sum()), len(tablo),
                        {n: int(tablo[f"ecmwf_d{n}"].notna().sum()) for n in (1, 2, 3)}))
        haric = (egit["zaman"] >= pd.Timestamp(bas) - pd.Timedelta(days=15)) & \
                (egit["zaman"] < pd.Timestamp(bit) + pd.Timedelta(days=16))
        dz = {"ham": None,
              "dz_analiz": mos.ogren(egit[~haric].rename(columns={"analiz": "gozlem"})),
              "dz_istasyon": mos.ogren(egit[~haric].rename(columns={"istasyon": "gozlem"}).dropna(subset=["gozlem"]))}
        donem = egit[(egit["zaman"] >= pd.Timestamp(bas)) & (egit["zaman"] < pd.Timestamp(bit) + pd.Timedelta(days=1))]
        gm_a, gm_i = gece_min(donem.set_index("zaman")["analiz"]), gece_min(donem.set_index("zaman")["istasyon"])
        ortak = gm_a.index.intersection(gm_i.dropna().index)
        analiz_fark.append((bas, float((gm_a[ortak] - gm_i[ortak]).mean()), float((gm_a[ortak] - gm_i[ortak]).abs().mean())))
        for esik in g.esik:
            for ad, tab in dz.items():
                for n in (1, 2, 3):
                    for kademe in (None, "onlem"):   # None: her bildirim (takip + önlem); "onlem": yalnız "önlem alın"
                        d = gd.donem_testi(tablo, esik, "don", gun_once=n, duzeltme=tab, kademe=kademe)
                        k = sonuc.setdefault((esik, ad, n, kademe),
                                             {"isabet": 0, "kacirma": 0, "yanlis_alarm": 0, "dogru_sessizlik": 0})
                        for x in k:
                            k[x] += d[x]

    satir = [f"# Geriye dönük test — {i['ad']} istasyonu (WMO {i['wmo']}), ölçümle", "",
             "Tahmin: Open-Meteo Previous Runs (ECMWF, GFS, ICON; 1–3 gün önce), istasyon konumunda. "
             "Gerçekleşen: **istasyon ölçümü** (Meteostat, model kaynaklı satırlar atıldı). "
             "Uyarı ölçütü canlı sistemle aynı (`en_dusuk_seviye`). Düzeltme her kış o kış hariç öğrenildi.", "",
             "## Veri kapsaması", "", "| Kış | İstasyon saat | Toplam saat | ECMWF d1 / d2 / d3 saat |", "|---|---|---|---|"]
    satir += [f"| {b} – {s} | {o} | {t} | {k[1]} / {k[2]} / {k[3]} |" for b, s, o, t, k in kapsama]
    satir += ["", "## Arşiv analizi − istasyon (gece minimumu, °C)", "", "| Kış | Ortalama fark | Ortalama mutlak fark |", "|---|---|---|"]
    satir += [f"| {b[:7]} | {m:+.2f} | {mm:.2f} |" for b, m, mm in analiz_fark]
    adlar = {"ham": "Ham tahmin", "dz_analiz": "Düzeltme (analize göre, canlıdaki)", "dz_istasyon": "Düzeltme (istasyona göre)"}
    basliklar = {None: "her bildirim (takip notu + önlem uyarısı)",
                 "onlem": "yalnız \"önlem alın\" uyarısı (en az 2 model, 0,5 °C temkin)"}
    for esik, kademe in [(e, k) for e in g.esik for k in (None, "onlem")]:
        satir += ["", f"## Eşik {esik:g} °C — {basliklar[kademe]} — 3 kış toplamı", "",
                  "| Durum | Gün önce | Olay gecesi | İsabet | Kaçırma | Yanlış alarm | POD | FAR |", "|---|---|---|---|---|---|---|---|"]
        for ad in adlar:
            for n in (1, 2, 3):
                k = sonuc[(esik, ad, n, kademe)]
                olay = k["isabet"] + k["kacirma"]
                uyari = k["isabet"] + k["yanlis_alarm"]
                pod = f"{k['isabet'] / olay:.2f}" if olay else "—"
                far = f"{k['yanlis_alarm'] / uyari:.2f}" if uyari else "—"
                satir.append(f"| {adlar[ad]} | {n} | {olay} | {k['isabet']} | {k['kacirma']} | {k['yanlis_alarm']} | {pod} | {far} |")
    metin = "\n".join(satir) + "\n"
    if g.rapor == "-":
        sys.stdout.write(metin)
    else:
        Path(g.rapor).write_text(metin, encoding="utf-8")
        print(f"rapor → {g.rapor}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
