"""Tarım asistanı (asistan.py) + /api/asistan ucu: Gemini yanıt ayrıştırma, kapalıyken davranış, giriş."""
import pytest
from fastapi.testclient import TestClient

from app import asistan


class _Cevap:
    def __init__(self, govde): self._g = govde
    def raise_for_status(self): pass
    def json(self): return self._g


class _Istemci:
    def __init__(self, govde): self.govde = govde; self.cagri = None
    def post(self, adres, headers=None, json=None, timeout=None):
        self.cagri = {"adres": adres, "headers": headers, "json": json}
        return _Cevap(self.govde)


def test_etkin_anahtara_bagli(monkeypatch):
    monkeypatch.delenv("GEMINI_API_ANAHTARI", raising=False)
    assert asistan.etkin() is False
    monkeypatch.setenv("GEMINI_API_ANAHTARI", "x")
    assert asistan.etkin() is True


def test_yanitla_metni_cozer_ve_anahtar_baslikta(monkeypatch):
    monkeypatch.setenv("GEMINI_API_ANAHTARI", "gizli-anahtar")
    ist = _Istemci({"candidates": [{"content": {"parts": [{"text": "Don için ısıtmayı hazır tutun."}]}}]})
    y = asistan.yanitla("Don riskine karşı ne yapmalıyım?", istemci=ist)
    assert y == "Don için ısıtmayı hazır tutun."
    # anahtar URL'ye değil x-goog-api-key başlığına konur
    assert ist.cagri["headers"]["x-goog-api-key"] == "gizli-anahtar"
    assert "gizli-anahtar" not in ist.cagri["adres"]
    assert ist.cagri["json"]["system_instruction"]["parts"][0]["text"].startswith("Sen FıraTech")


def test_yanitla_bos_yanitta_yedek_metin(monkeypatch):
    monkeypatch.setenv("GEMINI_API_ANAHTARI", "x")
    y = asistan.yanitla("soru", istemci=_Istemci({"candidates": []}))
    assert "yanıt üretemedim" in y


def test_yanitla_anahtar_yoksa_hata(monkeypatch):
    monkeypatch.delenv("GEMINI_API_ANAHTARI", raising=False)
    with pytest.raises(RuntimeError):
        asistan.yanitla("soru")


def test_yanitla_bos_soru_degerhatasi(monkeypatch):
    monkeypatch.setenv("GEMINI_API_ANAHTARI", "x")
    with pytest.raises(ValueError):
        asistan.yanitla("   ")


def test_yanitla_gecici_hatada_tekrar_dener(monkeypatch):
    import httpx
    monkeypatch.setenv("GEMINI_API_ANAHTARI", "x")
    monkeypatch.setattr(asistan.time, "sleep", lambda s: None)

    class IstemciGecici:
        def __init__(self): self.n = 0
        def post(self, *a, **k):
            self.n += 1
            if self.n == 1:  # ilk denemede 503 (aşırı yük)
                raise httpx.HTTPStatusError(
                    "503", request=httpx.Request("POST", "http://x"), response=httpx.Response(503))
            return _Cevap({"candidates": [{"content": {"parts": [{"text": "Tamam."}]}}]})

    ist = IstemciGecici()
    assert asistan.yanitla("Don için ne yapmalıyım?", istemci=ist) == "Tamam."
    assert ist.n == 2  # bir kez tekrar denedi


def test_yanitla_kalici_hatada_hemen_yukselir(monkeypatch):
    import httpx
    monkeypatch.setenv("GEMINI_API_ANAHTARI", "x")

    class Istemci400:
        def __init__(self): self.n = 0
        def post(self, *a, **k):
            self.n += 1
            raise httpx.HTTPStatusError(
                "400", request=httpx.Request("POST", "http://x"), response=httpx.Response(400))

    ist = Istemci400()
    with pytest.raises(httpx.HTTPStatusError):
        asistan.yanitla("soru", istemci=ist)
    assert ist.n == 1  # 400'de tekrar denemez


# ---- uç nokta ----

def test_uc_kapaliyken_503(monkeypatch):
    monkeypatch.delenv("GEMINI_API_ANAHTARI", raising=False)
    from app import main
    c = TestClient(main.app)
    r = c.post("/api/asistan", json={"soru": "Domates ne zaman ekilir?"})
    assert r.status_code == 503


def test_uc_yanit_dondurur(monkeypatch):
    monkeypatch.setenv("GEMINI_API_ANAHTARI", "x")
    monkeypatch.setattr(asistan, "yanitla", lambda soru: "Nisan sonu uygun.")
    from app import main
    c = TestClient(main.app)
    r = c.post("/api/asistan", json={"soru": "Domates ne zaman ekilir?"})
    assert r.status_code == 200 and r.json()["yanit"] == "Nisan sonu uygun."


def test_uc_giris_zorunluyken_oturumsuz_401(monkeypatch):
    monkeypatch.setenv("GEMINI_API_ANAHTARI", "x")
    monkeypatch.setenv("GIRIS_ZORUNLU", "1")
    from app import main
    c = TestClient(main.app)
    r = c.post("/api/asistan", json={"soru": "merhaba"})
    assert r.status_code == 401
