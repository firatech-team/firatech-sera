"""backtest/istasyon_testi.py: önbellek (internetsiz tekrar) ve önlem kademesi raporu; ağ taklit edilir."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backtest"))
import istasyon_testi as it  # noqa: E402

from tests.test_istasyon_ayar_taramasi import _kis  # noqa: E402


def test_ikinci_calistirma_onbellekten_ve_ayni_rapor(tmp_path, monkeypatch):
    t = _kis(gun=10, don_geceleri=("2024-12-04",), yalanci_geceler=("2024-12-07",))
    egit = t.copy()
    for m in ("ecmwf", "gfs", "icon"):
        egit[m] = egit[f"{m}_d1"]
    egit["analiz"] = egit["gozlem"]
    cagri = []
    monkeypatch.setattr(it, "KISLAR", [("2024-12-01", "2024-12-10")])
    monkeypatch.setattr(it, "istasyon_indir", lambda *a: cagri.append("i") or t.set_index("zaman")["gozlem"])
    monkeypatch.setattr(it, "egitim_indir", lambda *a: cagri.append("e") or egit[["zaman", "ecmwf", "gfs", "icon", "analiz"]].copy())
    monkeypatch.setattr(it, "onceki_indir", lambda *a: cagri.append("o") or t.drop(columns=["gozlem"]).copy())
    ob = tmp_path / "o.pkl"
    assert it.main(["--rapor", str(tmp_path / "r1.md"), "--onbellek", str(ob)]) == 0
    assert len(cagri) == 3 and ob.exists()
    assert it.main(["--rapor", str(tmp_path / "r2.md"), "--onbellek", str(ob)]) == 0
    assert len(cagri) == 3                                                    # internete çıkılmadı
    r1 = (tmp_path / "r1.md").read_text(encoding="utf-8")
    assert r1 == (tmp_path / "r2.md").read_text(encoding="utf-8")
    assert 'yalnız "önlem alın" uyarısı' in r1
    monkeypatch.setattr(it, "KISLAR", [("2023-12-01", "2023-12-10")])          # kışlar değişti → önbellek geçersiz
    it.main(["--rapor", str(tmp_path / "r3.md"), "--onbellek", str(ob)])
    assert len(cagri) == 6
