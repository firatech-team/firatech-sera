"""İl/ilçe canlı hava modülü (il_hava): statik veri + Open-Meteo toplu çağrı ayrıştırma + önbellek."""
from app import il_hava


class _Cevap:
    def __init__(self, n): self.n = n
    def raise_for_status(self): pass
    def json(self):
        # n konumluk çok-konum yanıtı: her konumun kendi "current" bloğu
        return [{"current": {"temperature_2m": 10.0 + i, "weather_code": (0 if i % 2 else 3), "is_day": 1}}
                for i in range(self.n)]


class _Istemci:
    def __init__(self): self.cagri = 0
    def get(self, adres, params=None, timeout=None):
        self.cagri += 1
        return _Cevap(len(params["latitude"].split(",")))


class _Bozuk:
    def get(self, *a, **k): raise ConnectionError("çevrim dışı")


def test_il_listesi_81_il_plakaya_gore():
    il = il_hava.il_listesi()
    assert len(il) == 81
    assert il[0] == {"plaka": 1, "ad": "Adana"}
    assert [x["plaka"] for x in il] == sorted(x["plaka"] for x in il)
    antalya = [x for x in il if x["ad"] == "Antalya"]
    assert antalya and antalya[0]["plaka"] == 7


def test_il_havasi_il_ve_ilceleri_dondurur():
    il_hava._onbellek.clear()
    r = il_hava.il_hava(7, istemci=_Istemci())            # Antalya
    assert r["il"]["plaka"] == 7 and r["il"]["ad"] == "Antalya"
    assert r["il"]["sicaklik_c"] == 10.0 and r["il"]["durum"] == "kapalı"
    assert r["kaynak"] == "canli"
    adlar = [ic["ad"] for ic in r["ilceler"]]
    assert "Kumluca" in adlar and len(r["ilceler"]) == 19
    for ic in r["ilceler"]:
        assert "sicaklik_c" in ic and "durum" in ic and "enlem" in ic


def test_onbellek_ikinci_cagriyi_aga_cikmadan_doner():
    il_hava._onbellek.clear()
    ist = _Istemci()
    il_hava.il_hava(34, istemci=ist)
    il_hava.il_hava(34, istemci=ist)
    assert ist.cagri == 1                                   # ikinci çağrı önbellekten


def test_onbellek_bayatken_hata_olursa_son_deger_onbellek_etiketiyle():
    il_hava._onbellek.clear()
    il_hava.il_hava(6, istemci=_Istemci())                 # Ankara: önbelleğe yaz
    r = il_hava.il_hava(6, onbellek_sn=0, istemci=_Bozuk())  # süre doldu + internet yok
    assert r is not None and r["kaynak"] == "onbellek"


def test_bilinmeyen_plaka_none():
    assert il_hava.il_hava(99, istemci=_Istemci()) is None
