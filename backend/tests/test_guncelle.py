from datetime import date

import pandas as pd

from app.model import guncelle
from app.model import ozellikler as oz


def sahte_indir(kayit):
    def indir(enlem, boylam, bas, bit):
        kayit.append((bas, bit))
        z = pd.date_range(bas, pd.Timestamp(bit) + pd.Timedelta(hours=23), freq="h")
        return pd.DataFrame({"zaman": z, "ecmwf": 10.0, "gfs": 10.0, "icon": 10.0, "gozlem": 9.0})
    return indir


def test_eksik_gunler_eklenir_ve_tekrar_indirilmez(tmp_path, monkeypatch):
    monkeypatch.setattr(guncelle, "TOHUM", tmp_path / "yok.csv")
    csv = tmp_path / "egitim" / "k.csv"
    csv.parent.mkdir()
    pd.DataFrame({"zaman": pd.date_range("2026-10-01", "2026-10-31 23:00", freq="h"),
                  "ecmwf": 1.0, "gfs": 1.0, "icon": 1.0, "gozlem": 1.0}).to_csv(csv, index=False)
    kayit = []
    r = guncelle.veriyi_uzat(csv, bugun=date(2026, 11, 10), indirici=sahte_indir(kayit))
    assert kayit == [("2026-11-01", "2026-11-04")]          # ERA5 gecikmesi: son 6 gün yok
    assert r["eklenen_saat"] == 96 and r["yeni_son"].startswith("2026-11-04 23")
    kayit.clear()
    r2 = guncelle.veriyi_uzat(csv, bugun=date(2026, 11, 10), indirici=sahte_indir(kayit))
    assert kayit == [] and r2["eklenen_saat"] == 0 and r2["satir"] == r["satir"]


def test_modeller_ve_duzeltme_yenilenir(tmp_path):
    csv = tmp_path / "k.csv"
    oz.sentetik_veri(gun=500).to_csv(csv, index=False)
    sonuc = guncelle.modelleri_yenile(csv, tmp_path / "m")
    assert (tmp_path / "m" / "duzeltme.json").exists()
    assert (tmp_path / "m" / "don.joblib").exists() and (tmp_path / "m" / "sicak.joblib").exists()
    assert sonuc["don"]["pr_auc"] > 0


def test_etkin_algoritma_korunur(tmp_path):
    from app.model import egitim
    csv = tmp_path / "k.csv"
    df = oz.sentetik_veri(gun=500)
    df.to_csv(csv, index=False)
    egitim.kaydet(egitim.egit(df, "don", "lightgbm", kaynak="sentetik"), tmp_path / "m", etkin=True)
    sonuc = guncelle.modelleri_yenile(csv, tmp_path / "m")
    assert sonuc["don"]["algoritma"] == "lightgbm" and sonuc["sicak"]["algoritma"] == "lojistik"
    assert guncelle.etkin_algoritma(tmp_path / "m", "don") == "lightgbm"
