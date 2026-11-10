"""Referans veri kontrolü: Open-Meteo arşivi gerçek istasyon ölçümüyle ne kadar tutuyor?

Geriye dönük testte "gerçekleşen" değer olarak Open-Meteo arşivi kullanılıyor (`indir.py`, models verilmeden).
Bu betik:
  1. Kumluca'ya yakın, test dönemini kapsayan NOAA ISD istasyonlarını bulur,
  2. her istasyonun saatlik ölçümünü indirir,
  3. aynı konum için Open-Meteo arşivini (varsayılan istek ve ECMWF IFS, ERA5, ERA5-Land ayrı ayrı) çeker,
  4. gece en düşüklerini karşılaştırır,
  5. Kumluca noktasında varsayılan isteğin hangi veri setine denk geldiğini belirler.

    python backtest/istasyon_karsilastir.py
    python backtest/istasyon_karsilastir.py --baslangic 2025-02-01 --bitis 2025-02-28 --yaricap 120
    python backtest/istasyon_karsilastir.py --istasyon 17300099999        # tek istasyon (ISD kimliği)
    python backtest/istasyon_karsilastir.py --istasyon-csv olcum.csv --enlem 36.3 --boylam 30.1

İstasyon ölçümü: NOAA NCEI Integrated Surface Database (ISD, "global-hourly"); istasyon listesi isd-history.csv.
İstasyonun adı, konumu ve yüksekliği NOAA dosyalarından okunur. Yerel dosyada sütunlar: zaman (yerel saat,
Europe/Istanbul), sicaklik (°C).

Gece tanımı backtest/grafik.py ile aynı: 12:00–12:00 aralığı, gece yarısından sonraki tarihle adlandırılır.
Çıktılar: backtest/istasyon_karsilastirma.md ve backtest/veri/istasyon_gece_minimumlari.csv.
"""
from __future__ import annotations

import argparse
import io
import math
import sys
from pathlib import Path

import httpx
import pandas as pd

KOK = Path(__file__).resolve().parent
ARSIV = "https://archive-api.open-meteo.com/v1/archive"
ISD = "https://www.ncei.noaa.gov/data/global-hourly/access/{yil}/{istasyon}.csv"
ISD_LISTE = "https://www.ncei.noaa.gov/pub/data/noaa/isd-history.csv"
YEREL = "Europe/Istanbul"
KUMLUCA = (36.37, 30.29)                     # indir.py varsayılanı
VARSAYILAN = "Varsayılan (models yok)"
VERI_SETLERI = {                             # rapordaki ad: Open-Meteo `models` değeri (None = verilmez)
    VARSAYILAN: None,
    "ECMWF IFS": "ecmwf_ifs",
    "ERA5": "era5",
    "ERA5-Land": "era5_land",
}
ESIK = 2.0                                   # geriye dönük testteki temsili don eşiği
ISD_GECERSIZ_KALITE = {"2", "3", "6", "7"}   # ISD kalite kodları: şüpheli ya da hatalı
EN_FAZLA_ISTASYON = 5


# ---------------------------------------------------------------- yardımcılar
def mesafe_km(e1: float, b1: float, e2: float, b2: float) -> float:
    """İki nokta arası büyük daire mesafesi (km)."""
    p1, p2 = math.radians(e1), math.radians(e2)
    dp, db = p2 - p1, math.radians(b2 - b1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(db / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(a))


def sayi(x) -> str:
    return "–" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.1f}".replace(".", ",")


# ---------------------------------------------------------------- istasyon (NOAA ISD)
def isd_sicaklik(tmp) -> float | None:
    """ISD TMP alanı: '+0061,1' → 6.1 °C. Eksik (+9999) ya da şüpheli kalite → None."""
    if not isinstance(tmp, str) or "," not in tmp:
        return None
    deger, kalite = (x.strip() for x in tmp.split(",", 1))
    if deger.lstrip("+-") == "9999" or kalite in ISD_GECERSIZ_KALITE:
        return None
    return int(deger) / 10.0


def isd_oku(metin: str) -> tuple[pd.DataFrame, dict]:
    """ISD global-hourly CSV metni → (zaman [yerel, tz'siz], sicaklik) ve istasyon bilgisi."""
    ham = pd.read_csv(io.StringIO(metin), dtype=str, low_memory=False)
    bilgi = {}
    if len(ham):
        ilk = ham.iloc[0]
        bilgi = {"ad": ilk.get("NAME"), "enlem": float(ilk["LATITUDE"]), "boylam": float(ilk["LONGITUDE"]),
                 "yukseklik_m": float(ilk["ELEVATION"])}
    zaman = pd.to_datetime(ham["DATE"], utc=True).dt.tz_convert(YEREL).dt.tz_localize(None)
    df = pd.DataFrame({"zaman": zaman, "sicaklik": ham["TMP"].map(isd_sicaklik)}).dropna()
    return df.sort_values("zaman").reset_index(drop=True), bilgi


def isd_indir(istasyon: str, baslangic: str, bitis: str) -> tuple[pd.DataFrame, dict]:
    parcalar, bilgi = [], {}
    for yil in range(pd.Timestamp(baslangic).year, pd.Timestamp(bitis).year + 1):
        r = httpx.get(ISD.format(yil=yil, istasyon=istasyon), timeout=120, follow_redirects=True)
        r.raise_for_status()
        df, b = isd_oku(r.text)
        parcalar.append(df)
        bilgi = bilgi or b
    df = pd.concat(parcalar, ignore_index=True)
    return df[(df["zaman"] >= pd.Timestamp(baslangic) - pd.Timedelta(days=1))
              & (df["zaman"] < pd.Timestamp(bitis) + pd.Timedelta(days=1))], bilgi


def yakin_istasyonlar(liste_metni: str, merkez: tuple[float, float], yaricap_km: float,
                      baslangic: str, bitis: str) -> pd.DataFrame:
    """isd-history.csv içinden, merkeze yaricap_km içinde olup dönemi kapsayan istasyonlar (yakından uzağa)."""
    l = pd.read_csv(io.StringIO(liste_metni), dtype=str)
    l = l.dropna(subset=["LAT", "LON", "BEGIN", "END"])
    l["LAT"], l["LON"] = l["LAT"].astype(float), l["LON"].astype(float)
    l = l[(l["LAT"] != 0) | (l["LON"] != 0)]
    bas, bit = baslangic.replace("-", ""), bitis.replace("-", "")
    l = l[(l["BEGIN"] <= bas) & (l["END"] >= bit)].copy()
    l["km"] = [mesafe_km(merkez[0], merkez[1], e, b) for e, b in zip(l["LAT"], l["LON"])]
    l = l[l["km"] <= yaricap_km].sort_values("km")
    l["kimlik"] = l["USAF"].str.zfill(6) + l["WBAN"].str.zfill(5)
    return l[["kimlik", "STATION NAME", "LAT", "LON", "ELEV(M)", "BEGIN", "END", "km"]].reset_index(drop=True)


# ---------------------------------------------------------------- Open-Meteo arşivi
def arsiv_indir(enlem: float, boylam: float, baslangic: str, bitis: str, model: str | None) -> tuple[pd.DataFrame, dict]:
    """indir.py ile aynı istek; model verilirse `models` eklenir. İlk gecenin öğleden sonrası da gelsin diye
    bir gün önceden başlar."""
    bas = (pd.Timestamp(baslangic) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    p = {"latitude": enlem, "longitude": boylam, "start_date": bas, "end_date": bitis,
         "hourly": "temperature_2m", "timezone": YEREL}
    if model:
        p["models"] = model
    r = httpx.get(ARSIV, params=p, timeout=120)
    r.raise_for_status()
    j = r.json()
    h = j["hourly"]
    anahtar = next(k for k in h if k.startswith("temperature_2m"))
    df = pd.DataFrame({"zaman": pd.to_datetime(h["time"]), "sicaklik": h[anahtar]}).dropna()
    return df, {"enlem": j.get("latitude"), "boylam": j.get("longitude"), "yukseklik_m": j.get("elevation")}


# ---------------------------------------------------------------- karşılaştırma
def gece_minimumlari(df: pd.DataFrame, baslangic: str, bitis: str) -> pd.Series:
    """12:00–12:00 gecesinin en düşüğü; gece, gece yarısından sonraki tarihle adlandırılır (grafik.py ile aynı).
    00–08 saatlerinden en az 3 ölçümü olmayan gece atlanır (eksik gece yanlış minimum vermesin)."""
    d = df.copy()
    d["gece"] = (d["zaman"] + pd.Timedelta(hours=12)).dt.normalize()
    sabah = d[d["zaman"].dt.hour.between(0, 8)].groupby("gece").size()
    m = d.groupby("gece")["sicaklik"].min()
    m = m[m.index.isin(sabah[sabah >= 3].index)]
    return m[(m.index >= pd.Timestamp(baslangic)) & (m.index <= pd.Timestamp(bitis))]


def ozet(referans: pd.Series, istasyon: pd.Series, esik: float = ESIK) -> dict:
    ortak = referans.index.intersection(istasyon.index)
    if not len(ortak):
        return {"gece": 0, "ortalama_fark": None, "ortalama_mutlak_fark": None, "en_soguk_sapma": None,
                "yalniz_referansta": 0, "yalniz_istasyonda": 0, "ikisinde": 0}
    fark = referans[ortak] - istasyon[ortak]
    r_alt, i_alt = referans[ortak] < esik, istasyon[ortak] < esik
    return {
        "gece": int(len(ortak)),
        "ortalama_fark": round(float(fark.mean()), 2),
        "ortalama_mutlak_fark": round(float(fark.abs().mean()), 2),
        "en_soguk_sapma": round(float(fark.min()), 2),
        "yalniz_referansta": int((r_alt & ~i_alt).sum()),
        "yalniz_istasyonda": int((~r_alt & i_alt).sum()),
        "ikisinde": int((r_alt & i_alt).sum()),
    }


def en_buyuk_fark(a: pd.DataFrame, b: pd.DataFrame) -> float | None:
    """İki saatlik serinin ortak saatlerdeki en büyük mutlak farkı."""
    x, y = a.set_index("zaman")["sicaklik"], b.set_index("zaman")["sicaklik"]
    ortak = x.index.intersection(y.index)
    return round(float((x[ortak] - y[ortak]).abs().max()), 2) if len(ortak) else None


def istasyon_bolumu(bilgi: dict, kaynak: str, tablo: pd.DataFrame, ozetler: dict, grid: dict, hatalar: dict) -> list[str]:
    s = [f"## {bilgi.get('ad') or '?'} ({kaynak})", "",
         f"Konum {bilgi.get('enlem')}, {bilgi.get('boylam')} · {bilgi.get('yukseklik_m')} m"
         + (f" · Kumluca'ya {bilgi['km']:.0f} km" if "km" in bilgi else ""), "",
         f"| Veri seti | Izgara noktası (yükseklik) | Gece | Ortalama fark | Ortalama mutlak fark | En soğuk sapma | "
         f"Yalnız veri setinde < {ESIK:g} °C | Yalnız istasyonda < {ESIK:g} °C | İkisinde < {ESIK:g} °C |",
         "|---|---|---|---|---|---|---|---|---|"]
    for ad, o in ozetler.items():
        g = grid.get(ad, {})
        s.append(f"| {ad} | {g.get('enlem')}, {g.get('boylam')} ({g.get('yukseklik_m')} m) | {o['gece']} | "
                 f"{sayi(o['ortalama_fark'])} | {sayi(o['ortalama_mutlak_fark'])} | {sayi(o['en_soguk_sapma'])} | "
                 f"{o['yalniz_referansta']} | {o['yalniz_istasyonda']} | {o['ikisinde']} |")
    for ad, h in hatalar.items():
        s.append(f"| {ad} | indirilemedi: {h} | | | | | | | |")
    s += ["", "| Gece | " + " | ".join(tablo.columns) + " |", "|---|" + "---|" * len(tablo.columns)]
    for gece, satir in tablo.iterrows():
        isaret = " ◀" if gece.strftime("%m-%d") in {"02-13", "02-22"} else ""
        s.append(f"| {gece:%d.%m}{isaret} | " + " | ".join(sayi(v) for v in satir) + " |")
    return s + [""]


def karsilastir(ist: pd.DataFrame, bilgi: dict, kaynak: str, baslangic: str, bitis: str):
    sutunlar = {"İstasyon": gece_minimumlari(ist, baslangic, bitis)}
    ozetler, grid, hatalar = {}, {}, {}
    for ad, model in VERI_SETLERI.items():
        try:
            df, g = arsiv_indir(bilgi["enlem"], bilgi["boylam"], baslangic, bitis, model)
        except Exception as e:   # bir veri seti alınamazsa diğerleriyle devam
            hatalar[ad] = str(e)[:120]
            continue
        sutunlar[ad] = gece_minimumlari(df, baslangic, bitis)
        ozetler[ad] = ozet(sutunlar[ad], sutunlar["İstasyon"])
        grid[ad] = g
    tablo = pd.DataFrame(sutunlar)
    return tablo, istasyon_bolumu(bilgi, kaynak, tablo, ozetler, grid, hatalar)


def kumluca_kontrolu(baslangic: str, bitis: str) -> list[str]:
    seriler, hatalar = {}, {}
    for ad, model in VERI_SETLERI.items():
        try:
            seriler[ad], _ = arsiv_indir(*KUMLUCA, baslangic, bitis, model)
        except Exception as e:
            hatalar[ad] = str(e)[:120]
    s = ["## Testte kullanılan veri seti (Kumluca noktası)", "",
         "Varsayılan istek (models yok) ile her veri setinin saatlik serisi arasındaki en büyük mutlak fark. "
         "0'a yakın olan, geriye dönük testte \"gerçekleşen\" olarak kullanılan veri setidir.", "",
         "| Veri seti | En büyük fark (°C) | Kumluca gece en düşüğü 13.02 | 22.02 |", "|---|---|---|---|"]
    for ad, df in seriler.items():
        gm = gece_minimumlari(df, baslangic, bitis)
        fark = "–" if ad == VARSAYILAN or VARSAYILAN not in seriler else sayi(en_buyuk_fark(seriler[VARSAYILAN], df))
        g13 = gm.get(pd.Timestamp(baslangic[:5] + "02-13"))
        g22 = gm.get(pd.Timestamp(baslangic[:5] + "02-22"))
        s.append(f"| {ad} | {fark} | {sayi(g13)} | {sayi(g22)} |")
    for ad, h in hatalar.items():
        s.append(f"| {ad} | indirilemedi: {h} | | |")
    return s + [""]


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--baslangic", default="2025-02-01")
    a.add_argument("--bitis", default="2025-02-28")
    a.add_argument("--yaricap", type=float, default=120, help="Kumluca'ya en fazla kaç km (varsayılan 120)")
    a.add_argument("--istasyon", help="tek bir NOAA ISD istasyonu (USAF+WBAN, ör. 17300099999)")
    a.add_argument("--istasyon-csv", help="NOAA yerine yerel ölçüm dosyası: zaman (yerel saat), sicaklik")
    a.add_argument("--enlem", type=float, help="--istasyon-csv ile istasyonun enlemi")
    a.add_argument("--boylam", type=float, help="--istasyon-csv ile istasyonun boylamı")
    a.add_argument("--cikti", default=str(KOK / "istasyon_karsilastirma.md"))
    g = a.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):   # Windows konsolunda Türkçe karakter ve ◀ hata vermesin
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    istasyonlar: list[tuple[pd.DataFrame, dict, str]] = []
    if g.istasyon_csv:
        if g.enlem is None or g.boylam is None:
            a.error("--istasyon-csv ile --enlem ve --boylam da verin")
        ist = pd.read_csv(g.istasyon_csv, parse_dates=["zaman"])
        bilgi = {"ad": Path(g.istasyon_csv).name, "enlem": g.enlem, "boylam": g.boylam,
                 "km": mesafe_km(*KUMLUCA, g.enlem, g.boylam)}
        istasyonlar.append((ist, bilgi, "yerel dosya"))
    else:
        if g.istasyon:
            kimlikler = [(g.istasyon, None)]
        else:
            print(f"Kumluca'ya {g.yaricap:g} km içindeki NOAA ISD istasyonları aranıyor…")
            r = httpx.get(ISD_LISTE, timeout=120, follow_redirects=True)
            r.raise_for_status()
            yakin = yakin_istasyonlar(r.text, KUMLUCA, g.yaricap, g.baslangic, g.bitis)
            if yakin.empty:
                raise SystemExit("Bu yarıçapta dönemi kapsayan istasyon yok; --yaricap'ı büyütün.")
            print(yakin.to_string(index=False))
            kimlikler = list(zip(yakin["kimlik"], yakin["km"]))[:EN_FAZLA_ISTASYON]
        for kimlik, km in kimlikler:
            try:
                ist, bilgi = isd_indir(kimlik, g.baslangic, g.bitis)
            except Exception as e:
                print(f"  {kimlik}: indirilemedi ({str(e)[:100]})")
                continue
            if ist.empty or not bilgi:
                print(f"  {kimlik}: dönemde ölçüm yok")
                continue
            bilgi["km"] = km if km is not None else mesafe_km(*KUMLUCA, bilgi["enlem"], bilgi["boylam"])
            print(f"  {kimlik} {bilgi['ad']}: {len(ist)} ölçüm")
            istasyonlar.append((ist, bilgi, f"NOAA ISD {kimlik}"))
    if not istasyonlar:
        raise SystemExit("Karşılaştırılacak istasyon verisi alınamadı.")

    metin = [f"# Referans veri kontrolü: Open-Meteo arşivi ve istasyon ölçümü ({g.baslangic} – {g.bitis})", "",
             "Gece: 12:00–12:00, gece yarısından sonraki tarih (grafik.py ile aynı). "
             "Fark = veri seti − istasyon; eksi değer veri setinin istasyondan soğuk olduğunu gösterir. "
             "◀ işaretli geceler raporda don gecesi sayılan 13 ve 22 Şubat.", ""]
    print("Open-Meteo arşivi Kumluca noktası için indiriliyor…")
    metin += kumluca_kontrolu(g.baslangic, g.bitis)
    tablolar = []
    for ist, bilgi, kaynak in istasyonlar:
        print(f"Karşılaştırılıyor: {bilgi.get('ad')}…")
        tablo, bolum = karsilastir(ist, bilgi, kaynak, g.baslangic, g.bitis)
        metin += bolum
        tablolar.append(tablo.add_prefix(f"{bilgi.get('ad')} | "))
    (KOK / "veri").mkdir(exist_ok=True)
    pd.concat(tablolar, axis=1).to_csv(KOK / "veri" / "istasyon_gece_minimumlari.csv", index_label="gece")
    Path(g.cikti).write_text("\n".join(metin), encoding="utf-8")
    print("\n".join(metin))
    print(f"Rapor: {g.cikti}")


if __name__ == "__main__":
    main()
