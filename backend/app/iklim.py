"""Dinamik eşik adımı: konum ve ay bazında "ekstrem" sıcaklık sınırlarını hesaplar.

Makaledeki yöntem (Demir ve ark., SCA'26): her bölge ve her ay için ekstrem ayrı tanımlanır;
soğuk için günlük en düşüklerin 1. yüzdeliği, sıcak için günlük en yükseklerin 99. yüzdeliği.

Veri: Open-Meteo geçmiş arşiv API'si (models verilmeden; Kumluca'da ECMWF IFS 9 km analizi — #4). Sonuç konuma özel dosyada önbelleğe alınır;
arşive ulaşılamazsa ve önbellek yoksa None döner ve risk skoru yalnızca ürün eşiğiyle hesaplanır
(çıktıda "dinamik_esik": null olarak görünür; uydurma iklim değeri kullanılmaz).
"""
from __future__ import annotations

import json
from datetime import date

import httpx

from .veri import VERI_DIZINI

ARSIV_ADRESI = "https://archive-api.open-meteo.com/v1/archive"


def _yuzdelik(degerler: list[float], q: float) -> float:
    """Doğrusal enterpolasyonlu yüzdelik (numpy gerektirmez)."""
    d = sorted(degerler)
    if not d:
        raise ValueError("boş liste")
    k = (len(d) - 1) * q / 100
    alt = int(k)
    ust = min(alt + 1, len(d) - 1)
    return d[alt] + (d[ust] - d[alt]) * (k - alt)


def aylik_esikler(gunler: list[str], en_dusukler: list, en_yuksekler: list,
                  q_soguk: float = 1, q_sicak: float = 99) -> dict[int, dict]:
    """Günlük seriden {ay: {"soguk_c", "sicak_c", "gun_sayisi"}} üretir."""
    aylar: dict[int, tuple[list, list]] = {}
    for g, tmin, tmax in zip(gunler, en_dusukler, en_yuksekler):
        ay = int(g[5:7])
        a = aylar.setdefault(ay, ([], []))
        if tmin is not None:
            a[0].append(tmin)
        if tmax is not None:
            a[1].append(tmax)
    return {
        ay: {
            "soguk_c": round(_yuzdelik(mn, q_soguk), 1),
            "sicak_c": round(_yuzdelik(mx, q_sicak), 1),
            "gun_sayisi": len(mn),
        }
        for ay, (mn, mx) in aylar.items() if mn and mx
    }


def dinamik_esikler(enlem: float, boylam: float, yil: int = 10,
                    q_soguk: float = 1, q_sicak: float = 99) -> dict[int, dict] | None:
    """Konum için aylık dinamik eşikleri döndürür; önbellek → arşiv API → None sırasıyla dener."""
    bugun = date.today()
    # yıl adı dosyada: her yeni yılda son 10 yıl yeniden hesaplanır (geçmiş veri güncel kalır)
    dosya = VERI_DIZINI / f"iklim_{enlem:.2f}_{boylam:.2f}_q{q_soguk:g}-{q_sicak:g}_{bugun.year}.json"
    if dosya.exists():
        return {int(k): v for k, v in json.loads(dosya.read_text()).items()}
    parametreler = {
        "latitude": enlem,
        "longitude": boylam,
        "start_date": f"{bugun.year - yil}-01-01",
        "end_date": f"{bugun.year - 1}-12-31",
        "daily": "temperature_2m_min,temperature_2m_max",
        "timezone": "Europe/Istanbul",
    }
    from . import ag
    try:
        if not ag.cevrimici():
            raise ConnectionError("çevrim dışı")
        cevap = httpx.get(ARSIV_ADRESI, params=parametreler, timeout=30)
        cevap.raise_for_status()
        g = cevap.json()["daily"]
    except Exception:
        return _eski_yil(enlem, boylam, q_soguk, q_sicak)   # yeni yılın dosyası yoksa geçen yılın eşikleri
    esikler = aylik_esikler(g["time"], g["temperature_2m_min"], g["temperature_2m_max"], q_soguk, q_sicak)
    dosya.parent.mkdir(parents=True, exist_ok=True)
    dosya.write_text(json.dumps(esikler))
    return esikler


def _eski_yil(enlem: float, boylam: float, q_soguk: float, q_sicak: float) -> dict[int, dict] | None:
    """Önbellekteki en yeni yılın eşikleri (çevrim dışıyken yıl dönümünde dinamik eşik kaybolmasın)."""
    dosyalar = sorted(VERI_DIZINI.glob(f"iklim_{enlem:.2f}_{boylam:.2f}_q{q_soguk:g}-{q_sicak:g}_*.json"))
    if not dosyalar:
        return None
    return {int(k): v for k, v in json.loads(dosyalar[-1].read_text()).items()}
