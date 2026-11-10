"""Sera sensör verisini Fıratech servisine gönderir — hangi kart ya da sensör kullanılırsa kullanılsın.

Yalnızca Python standart kütüphanesi gerekir (seri port için ayrıca: pip install pyserial).

1) Cihazı seraya bağla (bir kez; panel yönetici hesabı ister):
    python araclar/sensor_gonder.py bagla --cihaz sera-01 --sera 1 --kullanici admin --sifre ...

2) Veri gönder — üç yoldan biri:
    # tek okuma (elle ya da başka bir programdan)
    python araclar/sensor_gonder.py tek --cihaz sera-01 --sicaklik 4.2 --nem 81 --toprak 37

    # kayıt dosyası (veri kaydedici / Excel'den CSV): zaman,ic_sicaklik_c,ic_nem_yuzde,toprak_nemi_yuzde
    python araclar/sensor_gonder.py csv --cihaz sera-01 --dosya olcumler.csv

    # USB seri port: kart her satıra "sicaklik,nem,toprak" ya da JSON basar
    python araclar/sensor_gonder.py seri --cihaz sera-01 --port COM3 --hiz 115200

Ortak seçenekler: --adres (varsayılan http://localhost:8000), --anahtar (CIHAZ_API_ANAHTARI; ortamdan da okunur).
Boş bırakılan ölçüm gönderilmez (ör. toprak nemi okunamadıysa). Servis her okumaya o anki dış havayı ekler,
kalibrasyonu günceller ve sera içi don / aşırı sıcak / kuru toprak durumunda anında uyarı yollar.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.request
from http.cookiejar import CookieJar

ALANLAR = ("ic_sicaklik_c", "ic_nem_yuzde", "toprak_nemi_yuzde")


class Istemci:
    def __init__(self, adres: str, anahtar: str | None = None):
        self.adres = adres.rstrip("/")
        self.anahtar = anahtar
        self.acici = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))

    def post(self, yol: str, govde: dict) -> tuple[int, dict]:
        basliklar = {"Content-Type": "application/json"}
        if self.anahtar:
            basliklar["X-Cihaz-Anahtari"] = self.anahtar
        istek = urllib.request.Request(self.adres + yol, json.dumps(govde).encode(), basliklar, method="POST")
        try:
            with self.acici.open(istek, timeout=20) as y:
                return y.status, json.loads(y.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read() or b"{}")
            except ValueError:
                return e.code, {"detail": e.reason}


def satir_coz(satir: str) -> dict | None:
    """Seri port / dosya satırı → ölçüm sözlüğü. 'sicaklik,nem,toprak' ya da JSON; boş alan atlanır."""
    satir = satir.strip()
    if not satir or satir.startswith("#"):
        return None
    if satir.startswith("{"):
        try:
            v = json.loads(satir)
        except ValueError:
            return None
        esle = {"sicaklik": "ic_sicaklik_c", "nem": "ic_nem_yuzde", "toprak": "toprak_nemi_yuzde"}
        return {esle.get(k, k): float(x) for k, x in v.items() if esle.get(k, k) in ALANLAR and x is not None}
    parcalar = [p.strip() for p in satir.replace(";", ",").split(",")]
    try:
        return {a: float(p) for a, p in zip(ALANLAR, parcalar) if p not in ("", "-", "nan")}
    except ValueError:
        return None          # başlık satırı ya da bozuk satır


def gonder(ist: Istemci, cihaz: str, olcum: dict, zaman: str | None = None) -> bool:
    if not olcum:
        return False
    govde = {"cihaz_id": cihaz, **olcum}
    if zaman:
        govde["zaman"] = zaman
    kod, yanit = ist.post("/api/sensor/okuma", govde)
    if kod == 201:
        uyari = yanit.get("uyarilar") or []
        dis = yanit.get("dis_sicaklik_c")
        print(f"✓ {cihaz}: {olcum} · dış {dis if dis is not None else '?'} °C"
              + (f" · {len(uyari)} uyarı gönderildi" if uyari else ""))
        return True
    ipucu = {401: "cihaz anahtarı yanlış (--anahtar / CIHAZ_API_ANAHTARI)",
             404: "cihaz bir seraya bağlı değil: önce 'bagla' komutunu çalıştırın",
             422: "değer aralık dışında (sıcaklık −30…70 °C, nem ve toprak 0…100 %)"}.get(kod, "")
    print(f"✗ {kod}: {yanit.get('detail', yanit)} {('→ ' + ipucu) if ipucu else ''}", file=sys.stderr)
    return False


def main(argv=None) -> int:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--adres", default=os.getenv("FIRATECH_ADRES", "http://localhost:8000"))
    a.add_argument("--anahtar", default=os.getenv("CIHAZ_API_ANAHTARI"))
    alt = a.add_subparsers(dest="komut", required=True)

    b = alt.add_parser("bagla", help="cihazı seraya bağla")
    b.add_argument("--cihaz", required=True)
    b.add_argument("--sera", type=int, required=True)
    b.add_argument("--kullanici")
    b.add_argument("--sifre")

    t = alt.add_parser("tek", help="tek okuma gönder")
    t.add_argument("--cihaz", required=True)
    t.add_argument("--sicaklik", type=float)
    t.add_argument("--nem", type=float)
    t.add_argument("--toprak", type=float)
    t.add_argument("--zaman", help="ISO 8601; boşsa şimdi")

    c = alt.add_parser("csv", help="CSV dosyasındaki okumaları gönder")
    c.add_argument("--cihaz", required=True)
    c.add_argument("--dosya", required=True)

    s = alt.add_parser("seri", help="USB seri porttan sürekli oku ve gönder")
    s.add_argument("--cihaz", required=True)
    s.add_argument("--port", required=True)
    s.add_argument("--hiz", type=int, default=115200)
    s.add_argument("--aralik", type=float, default=60, help="en az kaç saniyede bir gönderilsin")

    g = a.parse_args(argv)
    ist = Istemci(g.adres, g.anahtar)

    if g.komut == "bagla":
        if g.kullanici:
            kod, y = ist.post("/api/giris", {"kullanici": g.kullanici, "sifre": g.sifre or ""})
            if kod != 200:
                print(f"✗ giriş: {y.get('detail', y)}", file=sys.stderr)
                return 1
        kod, y = ist.post("/api/cihazlar", {"cihaz_id": g.cihaz, "sera_id": g.sera})
        print(f"✓ {g.cihaz} → sera {g.sera}" if kod == 201 else f"✗ {kod}: {y.get('detail', y)}")
        return 0 if kod == 201 else 1

    if g.komut == "tek":
        olcum = {k: v for k, v in zip(ALANLAR, (g.sicaklik, g.nem, g.toprak)) if v is not None}
        return 0 if gonder(ist, g.cihaz, olcum, g.zaman) else 1

    if g.komut == "csv":
        tamam = hata = 0
        with open(g.dosya, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                olcum = {k: float(r[k]) for k in ALANLAR if r.get(k) not in (None, "", "-")}
                if gonder(ist, g.cihaz, olcum, r.get("zaman") or None):
                    tamam += 1
                else:
                    hata += 1
        print(f"{tamam} okuma gönderildi, {hata} hata")
        return 0 if tamam and not hata else 1

    try:
        import serial  # pyserial
    except ImportError:
        print("Seri port için: pip install pyserial", file=sys.stderr)
        return 1
    son = 0.0
    with serial.Serial(g.port, g.hiz, timeout=2) as port:
        print(f"{g.port} dinleniyor (Ctrl+C ile çık)")
        while True:
            olcum = satir_coz(port.readline().decode("utf-8", "ignore"))
            if olcum and time.monotonic() - son >= g.aralik:
                gonder(ist, g.cihaz, olcum)
                son = time.monotonic()


if __name__ == "__main__":
    sys.exit(main())
