"""Canlı tahmin düzeltme anahtarı (#4): varsayılan kapalı, ortam değişkeni ezer."""
from app import hesaplama


def test_varsayilan_kapali(monkeypatch):
    monkeypatch.delenv("TAHMIN_DUZELTME", raising=False)
    assert hesaplama.duzeltme_acik() is False


def test_ortam_degiskeni_ezer(monkeypatch):
    monkeypatch.setenv("TAHMIN_DUZELTME", "1")
    assert hesaplama.duzeltme_acik() is True
    monkeypatch.setenv("TAHMIN_DUZELTME", "0")
    assert hesaplama.duzeltme_acik() is False
