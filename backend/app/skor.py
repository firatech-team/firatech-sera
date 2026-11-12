"""Risk skoru adımı: tahmin + ürün kritik sıcaklığı + dinamik eşik → 0–1 arası skor.

Her saat için:
    urun  = ürün eşiğine yakınlık (eşik + temkin payı + rampa uzaktayken 0, eşiğe ulaşınca 1)
    iklim = ayın dinamik eşiğine (1./99. yüzdelik) yakınlık; aynı rampa ile
    model = eğitilmiş modelin 24 saat ufukta olay olasılığı (app/model; model yoksa yok)
    uyum  = eşiği (temkin payıyla) aşan model oranı (0–1)
    skor  = (w_urun * urun + w_iklim * iklim + w_model * model) / Σw * (0.5 + 0.5 * uyum)

Dinamik eşik ya da eğitilmiş model yoksa ilgili terim düşer, ağırlıklar yeniden normalize edilir.
Pencere skoru, penceredeki saatlerin en yüksek skorudur. Seviye: yüksek / orta / düşük.
Tüm fonksiyonlar saf (I/O yok) ve ayrı ayrı test edilir.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from . import risk

OLAYLAR = ("don", "sicak")
OLAY_ADLARI = {"don": "don", "sicak": "aşırı sıcak"}


@dataclass
class SkorAyari:
    temkin_payi_c: float = 1.0
    rampa_c: float = 3.0
    urun_agirligi: float = 0.7
    iklim_agirligi: float = 0.3
    model_agirligi: float = 0.25
    seviye_yuksek: float = 0.6
    seviye_orta: float = 0.3
    onlem_temkin_payi_c: float = 0.5   # "önlem alın" kademesi: daha dar temkin payı ...
    onlem_en_az_model: int = 2         # ... ve en az bu kadar model (#4)
    onlem_en_kisa_sure_saat: int = 1   # ... en az bu kadar saat
    takip_en_fazla_gun: float = 3.0    # "takip edin" notu yalnızca bu kadar gün içinde başlayan pencereler için (#4)

    @classmethod
    def yamldan(cls, ayar: dict) -> "SkorAyari":
        s = ayar.get("skor", {})
        return cls(
            temkin_payi_c=ayar["ayarlar"]["temkin_payi_c"],
            rampa_c=s.get("rampa_c", 3.0),
            urun_agirligi=s.get("urun_agirligi", 0.7),
            iklim_agirligi=s.get("iklim_agirligi", 0.3),
            model_agirligi=s.get("model_agirligi", 0.25),
            seviye_yuksek=s.get("seviye_yuksek", 0.6),
            seviye_orta=s.get("seviye_orta", 0.3),
            onlem_temkin_payi_c=ayar.get("bildirim", {}).get("onlem", {}).get("temkin_payi_c", 0.5),
            onlem_en_az_model=ayar.get("bildirim", {}).get("onlem", {}).get("en_az_model", 2),
            onlem_en_kisa_sure_saat=ayar.get("bildirim", {}).get("onlem", {}).get("en_kisa_sure_saat", 1),
            takip_en_fazla_gun=ayar.get("bildirim", {}).get("takip_en_fazla_gun", 3),
        )


def _kirp(x: float) -> float:
    return max(0.0, min(1.0, x))


def yakinlik(t: float, esik: float, yon: str, pay: float, rampa: float) -> float:
    """t eşiğe ulaştığında 1, eşik ± (pay + rampa) uzağındayken 0; arası doğrusal."""
    genislik = pay + rampa
    if yon == "sicak":
        return _kirp((t - (esik - genislik)) / genislik)
    return _kirp(((esik + genislik) - t) / genislik)


def asiyor_mu(t: float, esik: float, yon: str, pay: float) -> bool:
    return t > esik - pay if yon == "sicak" else t < esik + pay


def seviye(skor: float, a: SkorAyari) -> str:
    if skor >= a.seviye_yuksek:
        return "yüksek"
    return "orta" if skor >= a.seviye_orta else "düşük"


def saatlik_skorlar(saatler: list[datetime], modeller: dict[str, list], esik: float, yon: str,
                    a: SkorAyari, dinamik: dict[int, dict] | None = None,
                    olasiliklar: list[float] | None = None) -> list[dict]:
    """Her saat için ortalama sıcaklık, bileşenler ve skor."""
    sonuc = []
    for i, s in enumerate(saatler):
        degerler = [m[i] for m in modeller.values() if m[i] is not None]
        if not degerler:
            sonuc.append({"saat": s, "sicaklik_c": None, "skor": 0.0, "uyum": 0.0})
            continue
        ort = sum(degerler) / len(degerler)
        urun = yakinlik(ort, esik, yon, a.temkin_payi_c, a.rampa_c)
        uyum = sum(asiyor_mu(t, esik, yon, a.temkin_payi_c) for t in degerler) / len(degerler)
        ay = dinamik.get(s.month) if dinamik else None
        agirlikli, toplam = a.urun_agirligi * urun, a.urun_agirligi
        d_esik = iklim = None
        if ay:
            d_esik = ay["sicak_c"] if yon == "sicak" else ay["soguk_c"]
            iklim = yakinlik(ort, d_esik, yon, 0.0, a.rampa_c)
            agirlikli, toplam = agirlikli + a.iklim_agirligi * iklim, toplam + a.iklim_agirligi
        model_p = olasiliklar[i] if olasiliklar is not None else None
        if model_p is not None:
            agirlikli, toplam = agirlikli + a.model_agirligi * model_p, toplam + a.model_agirligi
        skor = round(agirlikli / toplam * (0.5 + 0.5 * uyum), 3)
        sonuc.append({
            "saat": s, "sicaklik_c": round(ort, 1), "skor": skor, "uyum": round(uyum, 2),
            "urun_bileseni": round(urun, 3),
            "iklim_bileseni": None if iklim is None else round(iklim, 3),
            "dinamik_esik_c": d_esik,
            "model_olasiligi": model_p,
        })
    return sonuc


def olay_degerlendir(saatler: list[datetime], modeller: dict[str, list], esik: float, yon: str,
                     a: SkorAyari, dinamik: dict[int, dict] | None = None,
                     simdi: datetime | None = None, olasiliklar: list[float] | None = None) -> dict:
    """Tek olay (don / sıcak) için saatlik skorlar, risk pencereleri ve özet seviye.

    simdi verilirse bitmiş pencereler ve geçmiş saatler özet skora katılmaz; ayrıca takip_en_fazla_gun'den
    sonra başlayan "takip" pencereleri atılır (uzak günde tek modelin gördüğü düşüş çoğunlukla gürültü; "önlem"
    pencereleri tahmin ufkunun tamamında kalır). Geriye dönük testler simdi vermez, onları etkilemez.
    """
    risk.TEMKIN_PAYI = a.temkin_payi_c
    saatlik = saatlik_skorlar(saatler, modeller, esik, yon, a, dinamik, olasiliklar)
    skor_haritasi = {h["saat"]: h["skor"] for h in saatlik}
    onlem = risk.onlem_pencereleri(saatler, modeller, esik, yon, a.onlem_temkin_payi_c, a.onlem_en_az_model,
                                   a.onlem_en_kisa_sure_saat)
    pencereler = []
    takip_sinir = simdi + timedelta(days=a.takip_en_fazla_gun) if simdi else None
    for p in risk.risk_pencereleri(saatler, modeller, esik, yon):
        if simdi and p.bitis <= simdi:
            continue
        kademe = "onlem" if any(b < p.bitis and p.baslangic < e for b, e in onlem) else "takip"
        if kademe == "takip" and takip_sinir and p.baslangic > takip_sinir:
            continue
        p_skor = max(v for s, v in skor_haritasi.items() if p.baslangic <= s < p.bitis)
        pencereler.append({
            "baslangic": p.baslangic, "bitis": p.bitis, "sure_saat": p.sure_saat,
            "uc_deger_c": p.en_dusuk, "uc_saat": p.en_dusuk_saat,
            "model_sayisi": p.model_sayisi, "guven": p.guven,
            "hazirlik_saati": p.hazirlik_saati,
            "skor": round(p_skor, 3), "seviye": seviye(p_skor, a),
            # önlem: en az iki model eşiği dar payla aşıyor → "önlem alın"; takip: risk var ama henüz netleşmedi
            "kademe": kademe,
        })
    gelecek = [h["skor"] for h in saatlik if simdi is None or h["saat"] >= simdi.replace(minute=0, second=0, microsecond=0)]
    en_yuksek = max(gelecek, default=0.0)
    return {
        "olay": yon,
        "esik_c": esik,
        "en_yuksek_skor": round(en_yuksek, 3),
        "seviye": seviye(en_yuksek, a),
        "model_var": olasiliklar is not None,
        "pencereler": pencereler,
        "saatlik": saatlik,
    }
