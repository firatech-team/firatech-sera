"""Ek kök sertifikalar: HTTPS'i araya girip inceleyen bir yazılımın (antivirüs, kurum proxy'si) olduğu
bilgisayarlarda container dış sitelere "unable to get local issuer certificate" hatasıyla bağlanamaz.

Windows betikleri (kurulum/sertifika.ps1) bilgisayarın güvendiği kök sertifikaları kurulum/sertifika/*.pem
olarak dışa aktarır; docker-compose bu klasörü /app/sertifika'ya bağlar. Burada certifi paketi + bu sertifikalar
tek dosyada birleştirilir ve SSL_CERT_FILE ile httpx'e verilir. Klasör yoksa ya da boşsa hiçbir şey değişmez.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path


def hazirla(dizin: str | os.PathLike | None = None) -> str | None:
    """Birleşik sertifika dosyasının yolunu döndürür (ve SSL_CERT_FILE'a yazar); ek sertifika yoksa None."""
    if os.getenv("SSL_CERT_FILE"):
        return os.environ["SSL_CERT_FILE"]
    d = Path(dizin or os.getenv("EK_SERTIFIKA_DIZINI", "/app/sertifika"))
    try:
        pemler = sorted(d.glob("*.pem")) if d.is_dir() else []
        ek = "".join(p.read_text(encoding="utf-8", errors="ignore") for p in pemler)
        if "BEGIN CERTIFICATE" not in ek:
            return None
        import certifi
        hedef = Path(tempfile.gettempdir()) / "firatech_ca.pem"
        hedef.write_text(Path(certifi.where()).read_text(encoding="utf-8") + "\n" + ek, encoding="utf-8")
    except OSError:
        return None
    os.environ["SSL_CERT_FILE"] = str(hedef)
    return str(hedef)
