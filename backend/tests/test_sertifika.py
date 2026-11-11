"""Ek kök sertifikalar certifi paketiyle birleştirilip SSL_CERT_FILE'a verilir; yoksa hiçbir şey değişmez."""
import certifi

from app import sertifika

PEM = "-----BEGIN CERTIFICATE-----\nMIIBdGVzdA==\n-----END CERTIFICATE-----\n"


def test_ek_sertifika_yoksa_dokunmaz(tmp_path, monkeypatch):
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    assert sertifika.hazirla(tmp_path) is None
    assert sertifika.hazirla(tmp_path / "yok") is None


def test_ek_sertifika_birlestirilir(tmp_path, monkeypatch):
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    monkeypatch.setattr(sertifika.tempfile, "gettempdir", lambda: str(tmp_path))
    (tmp_path / "windows_kokler.pem").write_text(PEM)
    yol = sertifika.hazirla(tmp_path)
    metin = open(yol, encoding="utf-8").read()
    assert metin.startswith(open(certifi.where(), encoding="utf-8").read()[:200])
    assert metin.rstrip().endswith("-----END CERTIFICATE-----")
    import os
    assert os.environ["SSL_CERT_FILE"] == yol


def test_ortamda_varsa_ona_dokunmaz(tmp_path, monkeypatch):
    monkeypatch.setenv("SSL_CERT_FILE", "/baska.pem")
    (tmp_path / "a.pem").write_text(PEM)
    assert sertifika.hazirla(tmp_path) == "/baska.pem"
