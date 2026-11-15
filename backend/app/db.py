"""Veritabanı katmanı: PostgreSQL + PostGIS şeması (SQLAlchemy 2 + GeoAlchemy2).

Bağlantı DATABASE_URL ortam değişkeninden okunur, ör.
    postgresql+psycopg://firatech:firatech@db:5432/firatech

Tablolar
    kurumlar        kooperatif, belediye vb.
    ciftciler       çiftçi kaydı, Telegram sohbet kimliği, bot eşleştirme kodu
    kullanicilar    web hesapları (yönetici, kurum, çiftçi) ve şifre özetleri
    dogrulama_kodlari botun /web komutuyla verilen tek kullanımlık şifre kodları (özet)
    seralar         sera poligonu (alan) + merkez noktası (konum), ürün
    risk_kayitlari  her hesaplamada sera × olay başına skor, pencereler ve saatlik seri
    bildirimler     gönderilen uyarılar (aynı olay için tekrar yok; güven artınca güncelleme)
    cihazlar        sera cihazı (Deneyap Kart) ↔ sera eşlemesi
    sensor_okumalari sera içi sıcaklık/nem, toprak nemi, o anki dış sıcaklık, ısıtıcı/pompa durumu
"""
from __future__ import annotations

import os
import secrets
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import lru_cache

from geoalchemy2 import Geometry
from sqlalchemy import (Boolean, DateTime, Float, ForeignKey, Integer, String, Text,
                        UniqueConstraint, create_engine, text)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

URUNLER = ("domates", "biber", "salatalik")


def _simdi() -> datetime:
    return datetime.now(timezone.utc)


def kayit_kodu_uret() -> str:
    # 40 bit (10 onaltılık): kod çiftçi hesabını sahiplenmeye yarar (sitede kayıt, Telegram /start KOD), kalıcıdır
    # ve internete açık sistemde tahmin/kaba kuvvet hedefidir; token_hex(3)=24 bit zayıftı. Ör. "A1B2C3D4E5".
    return secrets.token_hex(5).upper()


class Taban(DeclarativeBase):
    pass


class Kurum(Taban):
    __tablename__ = "kurumlar"
    id: Mapped[int] = mapped_column(primary_key=True)
    ad: Mapped[str] = mapped_column(String(200))
    tur: Mapped[str] = mapped_column(String(50), default="kooperatif")  # kooperatif | belediye | sigorta | diger
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_simdi)
    ciftciler: Mapped[list["Ciftci"]] = relationship(back_populates="kurum")


class Ciftci(Taban):
    __tablename__ = "ciftciler"
    id: Mapped[int] = mapped_column(primary_key=True)
    ad: Mapped[str] = mapped_column(String(200))
    telefon: Mapped[str | None] = mapped_column(String(30))
    telegram_chat_id: Mapped[str | None] = mapped_column(String(40), index=True)
    # /durdur ile False: Telegram'a mesaj gitmez (risk yine hesaplanır), /devam ile True
    bildirim_acik: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    kayit_kodu: Mapped[str] = mapped_column(String(12), unique=True, default=kayit_kodu_uret)
    kurum_id: Mapped[int | None] = mapped_column(ForeignKey("kurumlar.id"))
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_simdi)
    kurum: Mapped[Kurum | None] = relationship(back_populates="ciftciler")
    seralar: Mapped[list["Sera"]] = relationship(back_populates="ciftci", cascade="all, delete-orphan")


class Sera(Taban):
    __tablename__ = "seralar"
    id: Mapped[int] = mapped_column(primary_key=True)
    ad: Mapped[str] = mapped_column(String(200))
    ciftci_id: Mapped[int] = mapped_column(ForeignKey("ciftciler.id", ondelete="CASCADE"))
    urun: Mapped[str] = mapped_column(String(30))
    ilce: Mapped[str] = mapped_column(String(60), default="Kumluca")
    alan = mapped_column(Geometry("POLYGON", srid=4326), nullable=True)
    konum = mapped_column(Geometry("POINT", srid=4326), nullable=False)
    temsili: Mapped[bool] = mapped_column(Boolean, default=False)  # demo için elle çizilmiş örnek
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_simdi)
    ciftci: Mapped[Ciftci] = relationship(back_populates="seralar")


class RiskKaydi(Taban):
    __tablename__ = "risk_kayitlari"
    id: Mapped[int] = mapped_column(primary_key=True)
    sera_id: Mapped[int] = mapped_column(ForeignKey("seralar.id", ondelete="CASCADE"), index=True)
    olay: Mapped[str] = mapped_column(String(10))  # don | sicak
    hesaplama_zamani: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_simdi, index=True)
    en_yuksek_skor: Mapped[float] = mapped_column(Float)
    seviye: Mapped[str] = mapped_column(String(10))
    esik_c: Mapped[float] = mapped_column(Float)
    temsili_esik: Mapped[bool] = mapped_column(Boolean)
    dinamik_esik_var: Mapped[bool] = mapped_column(Boolean)
    model_var: Mapped[bool] = mapped_column(Boolean, default=False)
    kalibrasyon: Mapped[dict | None] = mapped_column(JSONB, nullable=True)  # sensörden öğrenilen iç-dış farkı
    veri_kaynagi: Mapped[str] = mapped_column(String(20))  # canli | onbellek
    senaryo: Mapped[str | None] = mapped_column(String(20))  # demo senaryosu uygulandıysa
    pencereler: Mapped[list] = mapped_column(JSONB, default=list)
    saatlik: Mapped[list] = mapped_column(JSONB, default=list)


class Cihaz(Taban):
    __tablename__ = "cihazlar"
    id: Mapped[int] = mapped_column(primary_key=True)
    cihaz_id: Mapped[str] = mapped_column(String(60), unique=True)       # firmware'deki CIHAZ_ID
    sera_id: Mapped[int] = mapped_column(ForeignKey("seralar.id", ondelete="CASCADE"), index=True)
    tur: Mapped[str] = mapped_column(String(20), default="cihaz")         # cihaz | simulasyon
    son_gorulme: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_simdi)


class SensorOkuma(Taban):
    __tablename__ = "sensor_okumalari"
    id: Mapped[int] = mapped_column(primary_key=True)
    sera_id: Mapped[int] = mapped_column(ForeignKey("seralar.id", ondelete="CASCADE"), index=True)
    cihaz_id: Mapped[str] = mapped_column(String(60))
    zaman: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_simdi, index=True)
    ic_sicaklik_c: Mapped[float | None] = mapped_column(Float)
    ic_nem_yuzde: Mapped[float | None] = mapped_column(Float)
    toprak_nemi_yuzde: Mapped[float | None] = mapped_column(Float)
    dis_sicaklik_c: Mapped[float | None] = mapped_column(Float)          # okuma anındaki canlı dış hava
    isitici_acik: Mapped[bool | None] = mapped_column(Boolean)
    pompa_acik: Mapped[bool | None] = mapped_column(Boolean)
    kaynak: Mapped[str] = mapped_column(String(20), default="cihaz")      # cihaz | simulasyon


class Bildirim(Taban):
    """Gönderilen uyarılar. Aynı olay (örtüşen pencere) için yeniden mesaj atılmaz; kademe (takip → önlem) ya da
    güven (düşük → orta → yüksek) artarsa bir güncelleme mesajı gider. Tekrar kuralı hesaplama.onceki_bildirim içinde."""
    __tablename__ = "bildirimler"
    __table_args__ = (UniqueConstraint("sera_id", "olay", "pencere_baslangic", "guven", "kademe", "senaryo",
                                       name="tek_bildirim_v3", postgresql_nulls_not_distinct=True),)
    id: Mapped[int] = mapped_column(primary_key=True)
    sera_id: Mapped[int] = mapped_column(ForeignKey("seralar.id", ondelete="CASCADE"))
    olay: Mapped[str] = mapped_column(String(10))
    pencere_baslangic: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    pencere_bitis: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    guven: Mapped[str | None] = mapped_column(String(10))       # risk penceresi uyarılarında: düşük | orta | yüksek
    kademe: Mapped[str | None] = mapped_column(String(10))      # onlem ("önlem alın") | takip ("takip edin"); boş = eski kayıt
    senaryo: Mapped[str | None] = mapped_column(String(20))     # demo senaryosu mesajları gerçek uyarıyı engellemez
    gonderim_zamani: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_simdi)
    kanal: Mapped[str] = mapped_column(String(20), default="telegram")
    durum: Mapped[str] = mapped_column(String(20))  # gonderildi | sohbet_yok | hata | kuru_calisma
    mesaj: Mapped[str] = mapped_column(Text)


class Kullanici(Taban):
    """Web hesabı. rol: yonetici (her şey) | kurum (kendi kurumunun çiftçileri) | ciftci (kendi seraları).
    Giriş kimliği telefon (çiftçi) ya da e-posta (kurum, yönetici). Kurum hesabı yönetici onaylayınca açılır.
    Çiftçi kaydı silinince (bot /sil, hesabım › sil) hesap da veritabanında zincirleme silinir."""
    __tablename__ = "kullanicilar"
    id: Mapped[int] = mapped_column(primary_key=True)
    ad: Mapped[str] = mapped_column(String(200))
    telefon: Mapped[str | None] = mapped_column(String(20), unique=True)     # 5xxxxxxxxx (10 hane)
    eposta: Mapped[str | None] = mapped_column(String(200), unique=True)     # küçük harf
    sifre_ozet: Mapped[str] = mapped_column(String(200))
    rol: Mapped[str] = mapped_column(String(20))
    kurum_id: Mapped[int | None] = mapped_column(ForeignKey("kurumlar.id", ondelete="CASCADE"))
    ciftci_id: Mapped[int | None] = mapped_column(ForeignKey("ciftciler.id", ondelete="CASCADE"), unique=True)
    onayli: Mapped[bool] = mapped_column(Boolean, default=True)
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_simdi)
    son_giris: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    kurum: Mapped[Kurum | None] = relationship()
    ciftci: Mapped[Ciftci | None] = relationship()


class DogrulamaKodu(Taban):
    """Botun /web komutuyla verilen tek kullanımlık kod: çiftçi sitede şifre oluşturur ya da yeniler.
    Kodun kendisi saklanmaz, özeti saklanır."""
    __tablename__ = "dogrulama_kodlari"
    id: Mapped[int] = mapped_column(primary_key=True)
    ciftci_id: Mapped[int] = mapped_column(ForeignKey("ciftciler.id", ondelete="CASCADE"), index=True)
    kod_ozet: Mapped[str] = mapped_column(String(64), index=True)
    son_gecerlilik: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    deneme: Mapped[int] = mapped_column(Integer, default=0)
    kullanildi: Mapped[bool] = mapped_column(Boolean, default=False)
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_simdi)


def eski_kayitlari_sil(risk_gun: int = 14, okuma_gun: int = 30) -> dict:
    """Saatlik hat her sera için iki risk kaydı yazar (günde ~48 / sera) ve sensör 5 dakikada bir okur; tablo
    sonsuza dek büyümesin. Silinmeyenler: her sera ve olayın en son risk kaydı (sistem uzun süre kapalı
    kalsa da panel boş açılmasın) ve son okuma_gun günün okumaları (kalibrasyon kalibrasyon_gun kadarını
    kullanır). Bildirimler silinmez: aynı gece için ikinci mesaj gitmesini onlar engeller."""
    with oturum() as s:
        r = s.execute(text("""
            DELETE FROM risk_kayitlari r
            WHERE r.hesaplama_zamani < now() - make_interval(days => :gun)
              AND EXISTS (SELECT 1 FROM risk_kayitlari y
                          WHERE y.sera_id = r.sera_id AND y.olay = r.olay
                            AND (y.hesaplama_zamani, y.id) > (r.hesaplama_zamani, r.id))"""), {"gun": risk_gun})
        o = s.execute(text("DELETE FROM sensor_okumalari WHERE zaman < now() - make_interval(days => :gun)"),
                      {"gun": okuma_gun})
        return {"risk_kayitlari": r.rowcount, "sensor_okumalari": o.rowcount}


def veritabani_adresi() -> str | None:
    return os.getenv("DATABASE_URL")


@lru_cache
def motor():
    adres = veritabani_adresi()
    if not adres:
        raise RuntimeError("DATABASE_URL tanımlı değil")
    return create_engine(adres, pool_pre_ping=True, future=True)


@lru_cache
def _oturum_fabrikasi():
    return sessionmaker(bind=motor(), expire_on_commit=False)


@contextmanager
def oturum():
    s: Session = _oturum_fabrikasi()()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def kur() -> None:
    """PostGIS uzantısını ve tabloları oluşturur (idempotent)."""
    with motor().begin() as b:
        b.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
    Taban.metadata.create_all(motor())
    with motor().begin() as b:  # önceki sürümden kalan tablolar için küçük göç
        b.execute(text("ALTER TABLE risk_kayitlari ADD COLUMN IF NOT EXISTS model_var BOOLEAN DEFAULT FALSE"))
        b.execute(text("ALTER TABLE risk_kayitlari ADD COLUMN IF NOT EXISTS kalibrasyon JSONB"))
        b.execute(text("CREATE INDEX IF NOT EXISTS sensor_sera_zaman ON sensor_okumalari (sera_id, zaman DESC)"))
        # panelin "her sera ve olay için en son kayıt" sorgusu ve eski kayıt temizliği için
        b.execute(text("CREATE INDEX IF NOT EXISTS risk_sera_olay_zaman "
                       "ON risk_kayitlari (sera_id, olay, hesaplama_zamani DESC, id DESC)"))
        b.execute(text("ALTER TABLE bildirimler ADD COLUMN IF NOT EXISTS pencere_bitis TIMESTAMPTZ"))
        b.execute(text("ALTER TABLE bildirimler ADD COLUMN IF NOT EXISTS guven VARCHAR(10)"))
        b.execute(text("ALTER TABLE bildirimler ADD COLUMN IF NOT EXISTS senaryo VARCHAR(20)"))
        b.execute(text("ALTER TABLE bildirimler ADD COLUMN IF NOT EXISTS kademe VARCHAR(10)"))
        b.execute(text("ALTER TABLE ciftciler ADD COLUMN IF NOT EXISTS bildirim_acik BOOLEAN NOT NULL DEFAULT TRUE"))
        b.execute(text("ALTER TABLE bildirimler DROP CONSTRAINT IF EXISTS tek_bildirim"))
        # v2 kademeyi içermiyordu: aynı pencere ve güvenle "takip" sonrası "önlem" kaydı reddedilirdi (#4)
        b.execute(text("ALTER TABLE bildirimler DROP CONSTRAINT IF EXISTS tek_bildirim_v2"))
        b.execute(text("""
            DO $$ BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'tek_bildirim_v3') THEN
                    ALTER TABLE bildirimler ADD CONSTRAINT tek_bildirim_v3
                        UNIQUE NULLS NOT DISTINCT (sera_id, olay, pencere_baslangic, guven, kademe, senaryo);
                END IF;
            END $$"""))
