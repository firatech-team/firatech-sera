"""Fıratech sera erken uyarı servisi."""
from .sertifika import hazirla as _sertifika_hazirla

_sertifika_hazirla()   # HTTPS'i araya giren yazılım varsa bilgisayarın kök sertifikaları (bkz. sertifika.py)
