# Geriye dönük test

> **Uyarı (#3, #4):** Bu sonuçlar doğrulanmış başarı oranı değildir. "Gerçekleşen" değer ölçüm değil, Open-Meteo arşivinin Kumluca noktasında döndürdüğü ECMWF IFS 9 km analizi; aynı ay ERA5 ve ERA5-Land'de hiç 2 °C altı gece yok, Antalya istasyonu 13 Şubat'ta 6,0 °C ölçtü. Oranlar istasyon ölçümüyle yapılacak test bitene kadar sunumda kullanılmaz.

Soru: Sistem geçmiş bir don gecesinde olaydan kaç saat önce uyarırdı ve bu uyarı üreticinin hangi kararını değiştirirdi?

## Kural

Sisteme yalnızca o gün elinde olacak tahmin verilir. Gerçekleşen sıcaklıklar sadece sonucu kontrol etmek için kullanılır.

## Çalıştırma

```bash
pip install -r backend/requirements.txt

# 1) Veri: olaydan 0–3 gün önceki tahminler (Previous Runs) + Open-Meteo arşivi (Kumluca'da ECMWF IFS 9 km analizi)
python backtest/indir.py --baslangic 2025-01-01 --bitis 2025-03-31 --cikti backtest/veri/kumluca_2025q1.csv

# 2) Tek gece: kaç gün önce "yüksek" uyarı çıkardı?
python backtest/calistir.py --veri backtest/veri/kumluca_2025q1.csv --gece 2025-01-15 --urun domates \
    --rapor backtest/sonuc_2025-01-15.md

# 3) Dönem: her gece için isabet / kaçırma / yanlış alarm, POD ve FAR
python backtest/calistir.py --veri backtest/veri/kumluca_2025q1.csv --donem --gun-once 1   # uyarı ölçütü: canlı sistemle aynı (--uyari-seviyesi ile değişir)

# Referans veri kontrolü: "gerçekleşen" olarak kullanılan Open-Meteo arşivi yakındaki istasyon ölçümleriyle
# (NOAA ISD) tutuyor mu, ve models verilmeyen istek hangi veri setini döndürüyor? → istasyon_karsilastirma.md
python backtest/istasyon_karsilastir.py --baslangic 2025-02-01 --bitis 2025-02-28

# İstasyon ölçümüyle test (Antalya WMO 17300): don (3 kış) ve aşırı sıcak (2024–2025 Mayıs–Ekim).
# Windows'ta ISTASYON_TESTI.bat ikisini de çalıştırır → sonuc_antalya_istasyon.md ve sonuc_antalya_istasyon_sicak.md;
# ISTASYON_AYAR.bat aynı veride uyarı ayarlarını tarar → istasyon_ayar_taramasi.md ve istasyon_ayar_taramasi_sicak.md
python backtest/istasyon_testi.py --olay sicak --rapor backtest/sonuc_antalya_istasyon_sicak.md

# İnternetsiz deneme (SENTETİK veri, gerçek sonuç değildir)
python backtest/calistir.py --sentetik --gece 2026-01-15 --donem
```

`--gece` don gece yarısından sonraki tarihtir; değerlendirme penceresi önceki gün 12:00 – o gün 12:00. Risk hesabı servisin kullandığı fonksiyonun aynısıdır (`backend/app/skor.py`); mantık `backend/app/geriye_donuk.py` içinde ve testli.

Çıktı örneği (sentetik):

| Tahmin | Skor | Seviye | Pencere | Tahmini uç | Güven | Uyarı | Zaman isabeti |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 3 gün önce (~72 sa) | 1.00 | yüksek | 15.01 01:00–06:00 | 0.5°C | yüksek | ✅ | ✅ |
| 1 gün önce (~24 sa) | 1.00 | yüksek | 15.01 00:00–09:00 | -3.3°C | yüksek | ✅ | ✅ |

## Veri

| Veri | Kaynak |
| --- | --- |
| Olaydan 1, 2, 3 gün önce yapılmış tahminler | Open-Meteo Previous Runs API (`temperature_2m_previous_day1` vb.) |
| Gerçekleşen sıcaklık | Open-Meteo Historical Weather, `models` verilmeden: Kumluca noktasında ECMWF IFS 9 km analizi (ERA5 değil, bkz. #4); mümkünse istasyon ölçümü |

Notlar:
- Historical Forecast API her saat için en taze tahmini birleştirdiği için sistemi olduğundan iyi gösterir; "kaç saat önce" sorusu için Previous Runs kullanılır.
- "N gün önce" yaklaşık 24·N saat öncedir (Previous Runs model koşusu saatine göre birkaç saat oynar).
- Model analizi ölçüm değildir: Kumluca'da birkaç km içinde gece minimumu 8 °C'ye kadar değişiyor (#4). Seçilen gecede soğuk olduğunu bir haber ya da istasyon kaydıyla ayrıca doğrulayın.
- Hangi modelin hangi tarihten beri arşivlendiğini Open-Meteo dokümantasyonundan kontrol edin.

## Sonuç: Kumluca, Şubat 2025 (gerçek veri)

Ayrıntı: [sonuc_kumluca_2025_subat.md](sonuc_kumluca_2025_subat.md). 23 gece, eşik 2 °C:

| Tahmin | Tahmin düzeltme | Yakalanan don | Yanlış alarm | POD | FAR |
| --- | --- | --- | --- | --- | --- |
| 1 gün önce | kapalı | 6 / 10 | 0 | 0,60 | 0,00 |
| 1 gün önce | **açık** | **9 / 10** | 1 | **0,90** | 0,10 |
| 3 gün önce | kapalı | 5 / 10 | 0 | 0,50 | 0,00 |
| 3 gün önce | **açık** | **10 / 10** | 1 | **1,00** | 0,09 |

Uyarı ölçütü canlı sistemle aynı (`bildirim.en_dusuk_seviye`, PR #2). Bu dönemde "düşük" ve "orta" aynı sonucu veriyor; yalnızca "yüksek" sayılsaydı düzeltmeli sistem 8/10 yakalardı.

Ham tahminler gece Kumluca'yı belirgin şekilde fazla sıcak gösteriyor (gece ortalama sapma ECMWF +4,1, GFS +2,4, ICON +1,4 °C; Şubat 2025'te ECMWF +6 °C). Model × ay × saat bazlı düzeltme (`backend/app/model/duzeltme.py`, Şubat–Mart 2025 hariç öğrenildi) bu sapmayı +0,7…+1,1 °C'ye indiriyor ve 13 Şubat gecesini (−2,5 °C) düzeltmesiz sistemin 2 gün önce düşük güvenle verdiği uyarı yerine 3 gün önceden yüksek güvenle yakalıyor.

Sınırlılık: Gerçekleşen değer olarak ECMWF IFS 9 km analizi kullanıldı (ERA5 ve ERA5-Land'de aynı ay hiç 2 °C altı gece yok, #4); sera bölgesindeki istasyon ya da sensör verisiyle teyit edilmeli. Tek bir kış dönemidir, istatistiksel genelleme için daha fazla sezon gerekir.

Bu tablo eski uyarı ölçütüyle (yalnızca "yüksek" seviye) hesaplandı; canlı sistem artık her risk penceresini güven etiketiyle bildiriyor. `calistir.py` varsayılan olarak canlı sistemin ölçütünü kullanır (`--uyari-seviyesi` ile değiştirilebilir) ve düzeltme tablosu test dönemini de içeren veriyle öğrenilmişse uyarı yazar. Haftalık güncelleme (`app/model/guncelle.py`) düzeltme tablosunu bütün veriyle yeniden öğrendiği için geriye dönük testte o dosya değil, `duzeltme.py --haric` ile üretilen dosya kullanılmalı. Ayrıntılı sınırlar: [sonuc_kumluca_2025_subat.md](sonuc_kumluca_2025_subat.md).

### Sunum grafikleri

`python backtest/grafik.py --veri backtest/veri/kumluca_2025_subat.csv --duzeltme backend/modeller_aday/duzeltme.json --egitim backend/veri/kumluca.csv`

| | |
| --- | --- |
| ![](grafikler/2_yakalama_orani.png) | ![](grafikler/3_13_subat_gecesi.png) |
| ![](grafikler/1_gece_minimumlari.png) | ![](grafikler/4_gece_sapmasi.png) |

## Yapılacaklar

- [ ] Don dönemi kaynağı: önceki "21–25 Şubat MGM sahil kesimi uyarısı" notu doğrulanamadı; bulunan MGM uyarısı (24.02.2025) Akdeniz sahilini kapsamıyor (#3). Kaynak bulunana kadar dönem "IFS analizinde soğuk geceler" olarak anılır.
- [x] `indir.py`: tahmin ve gerçekleşen veriyi `veri/` klasörüne indirmek
- [x] `calistir.py`: risk hesabını her tahmin günü için çalıştırıp ilk uyarı saatini bulmak; dönem için POD/FAR
- [x] Gerçek veriyle sonuç tablosu
- [x] Sunum grafikleri (`grafikler/`)
- [ ] İstasyon verisiyle teyit: Antalya (WMO 17300) ile 2022–2025 kışları (#4)
