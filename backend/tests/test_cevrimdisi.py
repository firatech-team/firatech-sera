import json
import time

from app import ag, bildirim, canli, veri


def test_zorla_cevrimdisi(monkeypatch):
    monkeypatch.setenv("CEVRIMDISI", "1")
    assert ag.cevrimici() is False


def test_tahmin_cevrimdisi_hemen_onbellege_duser(tmp_path, monkeypatch):
    monkeypatch.setenv("CEVRIMDISI", "1")
    yol = tmp_path / "t.json"
    yol.write_text(json.dumps({"hourly": {"time": ["2026-11-10T00:00"], "temperature_2m_ecmwf_ifs025": [5.0]}}))
    bas = time.time()
    t = veri.tahmin_cek(36.3, 30.3, onbellek=yol)
    assert time.time() - bas < 1 and t["kaynak"] == "onbellek" and t["onbellek_zamani"]


def test_canli_hava_yeniden_baslatmadan_sonra_diskten(tmp_path, monkeypatch):
    monkeypatch.setattr(canli, "VERI_DIZINI", tmp_path)
    canli._onbellek.clear()

    class Cevap:
        def raise_for_status(self): pass
        def json(self):
            return {"current": {"time": "2026-11-10T02:00", "temperature_2m": 8.7, "weather_code": 3, "is_day": 0},
                    "hourly": {"time": ["2026-11-10T01:00"], "temperature_2m": [9.0]}}

    class Istemci:
        def get(self, *a, **k): return Cevap()

    assert canli.simdiki(36.35, 30.28, istemci=Istemci())["kaynak"] == "canli"
    canli._onbellek.clear()                                   # servis yeniden başladı

    class Bozuk:
        def get(self, *a, **k): raise ConnectionError

    h = canli.simdiki(36.35, 30.28, istemci=Bozuk())
    assert h["kaynak"] == "onbellek" and h["sicaklik_c"] == 8.7 and h["durum"] == "kapalı"


def test_telegram_cevrimdisi_kuyruga_alinir(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:gercek")
    monkeypatch.setenv("CEVRIMDISI", "1")
    assert bildirim.telegram_gonder("42", "x") == "kuyrukta"
