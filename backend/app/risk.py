"""Fıratech - risk penceresi hesabı.

Saatlik tahminden, ürünün kritik eşiğinin altında (don) ya da üstünde (aşırı sıcak) kalan saat aralıklarını bulur.
Üç model ayrı ayrı değerlendirilir; güven, eşiğin altına inen model sayısına göre verilir.
Saatler Europe/Istanbul saatidir (Open-Meteo'dan timezone=Europe/Istanbul ile istenir).
"""
from dataclasses import dataclass
from datetime import datetime, timedelta

BOSLUK_TOLERANSI = 1   # arada en fazla 1 saat eşiğin üstüne çıkarsa iki pencere birleşir
EN_KISA_SURE = 1       # en az 1 saatlik pencere uyarı sayılır
TEMKIN_PAYI = 1.0      # °C: dış tahmin belirsizliği için eşik bu kadar yukarı çekilir
HAZIRLIK_SURESI = 2    # saat: çiftçiye "şu saate kadar hazırlan" demek için


@dataclass
class Pencere:
    baslangic: datetime        # eşiğin altına inilen ilk saat
    bitis: datetime            # eşiğin üstüne çıkılan ilk saat (dahil değil)
    en_dusuk: float
    en_dusuk_saat: datetime
    model_sayisi: int          # bu aralıkta eşiği aşan model sayısı
    guven: str
    yon: str = "don"           # "don" ya da "sicak"; sıcakta en_dusuk alanı en yüksek değeri tutar

    @property
    def sure_saat(self) -> int:
        return int((self.bitis - self.baslangic).total_seconds() // 3600)

    @property
    def hazirlik_saati(self) -> datetime:
        return self.baslangic - timedelta(hours=HAZIRLIK_SURESI)


def riskli_saatler(saatler, sicakliklar, esik, yon: str = "don", temkin: float | None = None):
    """Eşiği (temkin payıyla) aşan saatleri döndürür. Eksik veri (None) riskli sayılmaz ama işaretlenir.

    don  : sıcaklık < eşik + temkin payı
    sicak: sıcaklık > eşik - temkin payı
    temkin verilmezse modül ayarı TEMKIN_PAYI kullanılır.
    """
    pay = TEMKIN_PAYI if temkin is None else temkin
    if yon == "sicak":
        sinir = esik - pay
        return [s for s, t in zip(saatler, sicakliklar) if t is not None and t > sinir]
    sinir = esik + pay
    return [s for s, t in zip(saatler, sicakliklar) if t is not None and t < sinir]


def birlestir(riskli, saatler, en_kisa_sure: int | None = None):
    """Ardışık riskli saatleri aralıklara çevirir; küçük boşlukları kapatır. en_kisa_sure verilmezse EN_KISA_SURE."""
    sure = EN_KISA_SURE if en_kisa_sure is None else en_kisa_sure
    if not riskli:
        return []
    araliklar, bas, son = [], riskli[0], riskli[0]
    for s in riskli[1:]:
        if s - son <= timedelta(hours=1 + BOSLUK_TOLERANSI):
            son = s
        else:
            araliklar.append((bas, son + timedelta(hours=1)))
            bas = son = s
    araliklar.append((bas, son + timedelta(hours=1)))
    return [a for a in araliklar if (a[1] - a[0]) >= timedelta(hours=sure)]


def risk_pencereleri(saatler, modeller: dict, esik: float, yon: str = "don", temkin: float | None = None,
                     en_kisa_sure: int | None = None):
    """modeller: {"ecmwf": [...], "gfs": [...], "icon": [...]} saatlik sıcaklıklar."""
    model_riskleri = {ad: set(riskli_saatler(saatler, t, esik, yon, temkin)) for ad, t in modeller.items()}
    herhangi = sorted(set().union(*model_riskleri.values()))
    pencereler = []
    for bas, bit in birlestir(herhangi, saatler, en_kisa_sure):
        aralik = [s for s in saatler if bas <= s < bit]
        sayi = sum(1 for r in model_riskleri.values() if r & set(aralik))
        # uç değer (don: en düşük, sıcak: en yüksek): modellerin saatlik ortalamasından.
        # Boşluk toleransıyla pencereye katılan bir saatte her üç model de eksik olabilir (Open-Meteo veri
        # boşluğu); o saat ortalamaya girmez, yoksa 0'a bölme olur ve bütün risk hesabı çökerdi.
        ort = []
        for s in aralik:
            i = saatler.index(s)
            degerler = [t[i] for t in modeller.values() if t[i] is not None]
            if degerler:
                ort.append((s, sum(degerler) / len(degerler)))
        if not ort:
            continue
        sec = max if yon == "sicak" else min
        uc_saat, uc_deger = sec(ort, key=lambda x: x[1])
        guven = "yüksek" if sayi == len(modeller) else ("orta" if sayi >= 2 else "düşük")
        pencereler.append(Pencere(bas, bit, round(uc_deger, 1), uc_saat, sayi, guven, yon))
    return pencereler


def onlem_pencereleri(saatler, modeller: dict, esik: float, yon: str = "don", temkin: float = 0.5,
                     en_az_model: int = 2, en_kisa_sure: int = 1) -> list[tuple[datetime, datetime]]:
    """Önlem kademesindeki aralıklar (#4): eşik daha dar temkin payıyla (varsayılan 0,5 °C) en az `en_kisa_sure`
    saat aşılıyor ve bunu en az `en_az_model` model gösteriyor. Verisi olan model sayısı daha azsa hepsi yeter.

    Antalya istasyon ölçümüyle (3 kış) yapılan taramada bu kural, temkin 1 °C + tek model kuralının yakaladığı
    olayları korurken yanlış alarmı yaklaşık 12'den 3–4'e indirdi (backtest/istasyon_ayar_taramasi.py).
    """
    veri_olan = sum(1 for t in modeller.values() if any(x is not None for x in t))
    gerekli = max(1, min(en_az_model, veri_olan))
    return [(p.baslangic, p.bitis) for p in risk_pencereleri(saatler, modeller, esik, yon, temkin, en_kisa_sure)
            if p.model_sayisi >= gerekli]


if __name__ == "__main__":
    # Temsili örnek gece: 18:00'den ertesi gün 09:00'a
    t0 = datetime(2026, 1, 14, 18)
    saatler = [t0 + timedelta(hours=i) for i in range(16)]
    modeller = {
        "ecmwf": [9.0, 8.1, 7.2, 6.4, 5.6, 4.9, 4.2, 3.6, 3.0, 1.9, 1.2, 1.6, 3.0, 4.4, 6.0, 7.6],
        "gfs":   [9.4, 8.5, 7.5, 6.6, 5.9, 5.1, 4.5, 3.8, 3.2, 2.2, 1.5, 1.9, 3.3, 4.7, 6.3, 7.9],
        "icon":  [8.7, 7.9, 7.0, 6.1, 5.3, 4.6, 3.9, 3.3, 2.7, 1.7, 1.0, 1.4, 2.8, 4.2, 5.8, 7.4],
    }
    ESIK = 2.0  # temsili ürün eşiği; gerçek değer kaynaklı ayar dosyasından gelecek
    for p in risk_pencereleri(saatler, modeller, ESIK):
        print(f"Risk: {p.baslangic:%d.%m %H:%M} – {p.bitis:%H:%M} ({p.sure_saat} saat), "
              f"en düşük {p.en_dusuk}°C ({p.en_dusuk_saat:%H:%M}), "
              f"{p.model_sayisi}/3 model, güven {p.guven}, hazırlık {p.hazirlik_saati:%H:%M}'e kadar")
