"""Demo için örnek kurum, çiftçi ve Kumluca seraları (veritabanı boşsa bir kez yüklenir).

Sera poligonları uydu görüntüsü üzerinden ölçeklenmiş temsili dikdörtgenlerdir (temsili=True);
gerçek sera konumları OSM / saha çalışmasıyla değiştirilecek.
"""
from __future__ import annotations

from sqlalchemy import func, select

from . import db

# (ad, ürün, enlem, boylam, çiftçi indeksi)
SERALAR = [
    ("Sera 1 · Beykonak yolu", "domates", 36.3555, 30.2805, 0),
    ("Sera 2 · Beykonak yolu", "biber", 36.3540, 30.2830, 0),
    ("Sera 3 · Sahil", "salatalik", 36.3480, 30.2950, 1),
    ("Sera 4 · Sahil", "domates", 36.3462, 30.2985, 1),
    ("Sera 5 · Merkez güney", "biber", 36.3620, 30.3010, 2),
    ("Sera 6 · Merkez güney", "domates", 36.3605, 30.3045, 2),
    ("Sera 7 · Batı", "salatalik", 36.3640, 30.2700, 0),
    ("Sera 8 · Batı", "domates", 36.3525, 30.2680, 1),
]
CIFTCILER = ["Örnek Çiftçi A", "Örnek Çiftçi B", "Örnek Çiftçi C"]
KURUM_ADI = "Örnek Üretici Kooperatifi (demo)"

D_ENLEM, D_BOYLAM = 0.000225, 0.00067  # ≈ 25 m × 60 m


def dikdortgen_wkt(enlem: float, boylam: float) -> str:
    a, b = D_ENLEM / 2, D_BOYLAM / 2
    k = [(boylam - b, enlem - a), (boylam + b, enlem - a), (boylam + b, enlem + a),
         (boylam - b, enlem + a), (boylam - b, enlem - a)]
    return "POLYGON((" + ", ".join(f"{x:.6f} {y:.6f}" for x, y in k) + "))"


def yukle_bossa() -> int:
    """Seralar tablosu boşsa örnek veriyi yükler; eklenen sera sayısını döndürür."""
    with db.oturum() as s:
        if s.scalar(select(func.count(db.Sera.id))):
            return 0
        kurum = db.Kurum(ad=KURUM_ADI, tur="kooperatif")
        s.add(kurum)
        ciftciler = [db.Ciftci(ad=ad, kurum=kurum) for ad in CIFTCILER]
        s.add_all(ciftciler)
        for ad, urun, enlem, boylam, ci in SERALAR:
            s.add(db.Sera(
                ad=ad, urun=urun, ilce="Kumluca", ciftci=ciftciler[ci], temsili=True,
                konum=func.ST_SetSRID(func.ST_MakePoint(boylam, enlem), 4326),
                alan=func.ST_GeomFromText(dikdortgen_wkt(enlem, boylam), 4326),
            ))
        return len(SERALAR)
