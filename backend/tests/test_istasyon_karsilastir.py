"""backtest/istasyon_karsilastir.py: ISD ayrıştırma, gece minimumu, özet ve uçtan uca (ağ taklit edilerek)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backtest"))
import istasyon_karsilastir as ik  # noqa: E402

BAS, BIT = "2025-02-12", "2025-02-14"


def test_isd_sicaklik():
    assert ik.isd_sicaklik("+0061,1") == 6.1
    assert ik.isd_sicaklik("-0025,5") == -2.5
    assert ik.isd_sicaklik("+9999,9") is None        # eksik
    assert ik.isd_sicaklik("+0061,3") is None        # hatalı kalite
    assert ik.isd_sicaklik(None) is None


def _isd_metni(saatler_utc, sicakliklar):
    bas = '"STATION","DATE","SOURCE","LATITUDE","LONGITUDE","ELEVATION","NAME","REPORT_TYPE","TMP"\n'
    satirlar = [f'"17300099999","{z:%Y-%m-%dT%H:%M:%S}","4","36.9","30.8","64.0","ANTALYA, TU","FM-12","{t}"'
                for z, t in zip(saatler_utc, sicakliklar)]
    return bas + "\n".join(satirlar) + "\n"


def test_isd_oku_utc_yerel_saate_cevrilir():
    metin = _isd_metni([pd.Timestamp("2025-02-12 21:00")], ["+0061,1"])
    df, bilgi = ik.isd_oku(metin)
    assert df["zaman"].iloc[0] == pd.Timestamp("2025-02-13 00:00")   # UTC+3
    assert df["sicaklik"].iloc[0] == 6.1
    assert bilgi == {"ad": "ANTALYA, TU", "enlem": 36.9, "boylam": 30.8, "yukseklik_m": 64.0}


def test_gece_minimumu_grafik_ile_ayni_tanim_ve_eksik_gece_atlanir():
    zaman = pd.date_range("2025-02-12 12:00", "2025-02-14 11:00", freq="h")
    sic = np.full(len(zaman), 10.0)
    sic[zaman == pd.Timestamp("2025-02-13 05:00")] = -1.0       # 13.02 gecesi
    sic[zaman == pd.Timestamp("2025-02-13 13:00")] = -5.0       # öğleden sonra: 14.02 gecesine düşer
    df = pd.DataFrame({"zaman": zaman, "sicaklik": sic})
    m = ik.gece_minimumlari(df, BAS, BIT)
    assert m[pd.Timestamp("2025-02-13")] == -1.0
    assert m[pd.Timestamp("2025-02-14")] == -5.0
    # 14.02 sabahı ölçümü olmayan seride o gece atlanır
    m2 = ik.gece_minimumlari(df[df["zaman"] < pd.Timestamp("2025-02-14 00:00")], BAS, BIT)
    assert pd.Timestamp("2025-02-14") not in m2.index


def test_ozet_isaret_ve_esik_sayilari():
    gece = pd.to_datetime(["2025-02-13", "2025-02-14", "2025-02-15"])
    ist = pd.Series([6.0, 1.0, 5.0], index=gece)
    ref = pd.Series([-2.0, 0.5, 5.0], index=gece)
    o = ik.ozet(ref, ist)
    assert o["gece"] == 3
    assert o["ortalama_fark"] == round((-8.0 - 0.5 + 0) / 3, 2)
    assert o["en_soguk_sapma"] == -8.0
    assert (o["yalniz_referansta"], o["yalniz_istasyonda"], o["ikisinde"]) == (1, 0, 1)
    assert ik.ozet(ref, pd.Series(dtype=float))["gece"] == 0


LISTE = ('"USAF","WBAN","STATION NAME","CTRY","STATE","ICAO","LAT","LON","ELEV(M)","BEGIN","END"\n'
         '"173000","99999","ANTALYA","TU","","","+36.900","+30.800","+0064.0","19570101","20260101"\n')


def test_meteostat_oku_model_satirlari_atilir_ve_utc_cevrilir():
    ham = pd.DataFrame({"year": [2025, 2025, 2025], "month": [2, 2, 2], "day": [12, 12, 12], "hour": [21, 22, 23],
                        "temp": [6.1, 5.0, 4.0], "temp_source": ["synop", "dwd_mosmix", "isd_lite"]})
    df, bilgi = ik.meteostat_oku(ham)
    assert list(df["zaman"]) == [pd.Timestamp("2025-02-13 00:00"), pd.Timestamp("2025-02-13 02:00")]
    assert list(df["sicaklik"]) == [6.1, 4.0]
    assert bilgi["atilan_model_satiri"] == 1 and set(bilgi["kaynaklar"]) == {"synop", "isd_lite"}
    with pytest.raises(ValueError):
        ik.meteostat_oku(pd.DataFrame({"x": [1], "temp": [1.0]}))


def test_noaa_csv_vermezse_meteostat_kullanilir(monkeypatch):
    import gzip
    ham = pd.DataFrame({"time": pd.date_range("2025-02-11 21:00", periods=72, freq="h").strftime("%Y-%m-%d %H:%M:%S"),
                        "temp": 8.0, "temp_source": "synop"}).to_csv(index=False).encode()

    class Cevap:
        def __init__(self, metin="", icerik=b""):
            self.text, self.content, self.status_code, self.url = metin, icerik, 200, "u"

        def raise_for_status(self):
            pass

    def sahte_get(url, **kw):
        return Cevap(metin="<html>bakım</html>") if "global-hourly" in url else Cevap(icerik=gzip.compress(ham))

    monkeypatch.setattr(ik.httpx, "get", sahte_get)
    sat = pd.Series({"kimlik": "17375099999", "STATION NAME": "TEST", "LAT": 36.3, "LON": 30.15,
                     "ELEV(M)": "2", "km": 15.0})
    ist, bilgi, kaynak = ik.istasyon_verisi(sat, BAS, BIT)
    assert kaynak == "Meteostat 17375" and len(ist) > 0 and bilgi["enlem"] == 36.3


def test_yakin_istasyonlar_mesafe_ve_donem():
    liste = ('"USAF","WBAN","STATION NAME","CTRY","STATE","ICAO","LAT","LON","ELEV(M)","BEGIN","END"\n'
             '"100000","99999","UZAK KIYI","TU","","","+36.900","+30.800","+0064.0","19570101","20260101"\n'
             '"200000","99999","YAKIN","TU","","","+36.300","+30.150","+0002.0","19730101","20260101"\n'
             '"300000","99999","KAPANMIS","TU","","","+36.300","+30.150","+0002.0","19730101","20100101"\n'
             '"400000","99999","IC ANADOLU","TU","","","+40.100","+32.900","+0950.0","19570101","20260101"\n')
    y = ik.yakin_istasyonlar(liste, ik.KUMLUCA, 120, "2025-02-01", "2025-02-28")
    assert list(y["kimlik"]) == ["20000099999", "10000099999"]     # yakından uzağa; kapalı ve uzak olan yok
    assert y["km"].iloc[0] < 20 < y["km"].iloc[1] < 100


def test_uctan_uca_ag_taklidi(tmp_path, monkeypatch):
    """Ağ taklit edilir: istasyon 13.02'de 6 °C, Open-Meteo aynı gece −2 °C → soğuk sapma ve yalnız-veri-setinde sayısı."""
    zaman_yerel = pd.date_range("2025-02-11 00:00", "2025-02-14 23:00", freq="h")
    utc = zaman_yerel - pd.Timedelta(hours=3)
    ist_sic = ["+0060,1" if z.date() == pd.Timestamp("2025-02-13").date() and z.hour < 9 else "+0100,1"
               for z in zaman_yerel]
    isd = _isd_metni(utc, ist_sic)

    def om(model):
        s = [(-2.0 if z.date() == pd.Timestamp("2025-02-13").date() and z.hour < 9 else 10.0) for z in zaman_yerel]
        if model == "era5":
            s = [x + 0.5 for x in s]
        return {"latitude": 36.9, "longitude": 30.8, "elevation": 50.0,
                "hourly": {"time": [z.strftime("%Y-%m-%dT%H:%M") for z in zaman_yerel],
                           "temperature_2m": s}}

    class Cevap:
        def __init__(self, metin=None, js=None):
            self.text, self._js = metin, js

        def raise_for_status(self):
            pass

        def json(self):
            return self._js

    def sahte_get(url, params=None, **kw):
        if "global-hourly" in url:
            return Cevap(metin=isd)
        if "isd-history" in url:
            return Cevap(metin=LISTE)
        return Cevap(js=om((params or {}).get("models")))

    monkeypatch.setattr(ik.httpx, "get", sahte_get)
    monkeypatch.setattr(ik, "KOK", tmp_path)
    cikti = tmp_path / "rapor.md"
    ik.main(["--istasyon", "17300099999", "--baslangic", BAS, "--bitis", BIT, "--cikti", str(cikti)])
    metin = cikti.read_text(encoding="utf-8")
    assert "ANTALYA, TU" in metin
    assert "| ERA5 | 36.9, 30.8 (50.0 m) | 0,5 | -1,5 |" in metin     # Kumluca: varsayılan ile ERA5 farkı
    assert "| ECMWF IFS | 36.9, 30.8 (50.0 m) | 0,0 | -2,0 |" in metin
    assert "## Kumluca çevresinde nokta duyarlılığı" in metin and "Finike istasyonu" in metin
    assert "| 13.02 ◀ | 6,0 | -2,0 |" in metin                         # istasyon 6, varsayılan −2
    assert (tmp_path / "veri" / "istasyon_gece_minimumlari.csv").exists()


def test_istasyon_alinamazsa_kumluca_bolumleri_yine_yazilir(tmp_path, monkeypatch):
    zaman = pd.date_range("2025-02-11 00:00", "2025-02-14 23:00", freq="h")

    class Cevap:
        def __init__(self, metin="", js=None, hata=False):
            self.text, self._js, self.hata, self.status_code, self.url = metin, js, hata, 200, "u"

        def raise_for_status(self):
            if self.hata:
                raise RuntimeError("404")

        def json(self):
            return self._js

    def sahte_get(url, params=None, **kw):
        if "isd-history" in url:
            return Cevap(metin=LISTE)
        if "global-hourly" in url:
            return Cevap(metin="<html></html>")
        if "meteostat" in url:
            return Cevap(hata=True)
        return Cevap(js={"latitude": 36.4, "longitude": 30.3, "elevation": 20.0,
                         "hourly": {"time": [z.strftime("%Y-%m-%dT%H:%M") for z in zaman],
                                    "temperature_2m": [5.0] * len(zaman)}})

    monkeypatch.setattr(ik.httpx, "get", sahte_get)
    monkeypatch.setattr(ik, "KOK", tmp_path)
    cikti = tmp_path / "rapor.md"
    ik.main(["--baslangic", BAS, "--bitis", BIT, "--cikti", str(cikti)])
    metin = cikti.read_text(encoding="utf-8")
    assert "## Testte kullanılan veri seti" in metin and "## Kumluca çevresinde nokta duyarlılığı" in metin
