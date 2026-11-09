# Geriye dönük test

Soru: Sistem geçmiş bir don gecesinde olaydan kaç saat önce uyarırdı ve bu uyarı üreticinin hangi kararını değiştirirdi?

## Kural

Sisteme yalnızca o gün elinde olacak tahmin verilir. Gerçekleşen sıcaklıklar sadece sonucu kontrol etmek için kullanılır.

## Çalıştırma

```bash
pip install -r backend/requirements.txt

# 1) Veri: olaydan 0–3 gün önceki tahminler (Previous Runs) + ERA5 gözlemi
python backtest/indir.py --baslangic 2025-01-01 --bitis 2025-03-31 --cikti backtest/veri/kumluca_2025q1.csv

# 2) Tek gece: kaç gün önce "yüksek" uyarı çıkardı?
python backtest/calistir.py --veri backtest/veri/kumluca_2025q1.csv --gece 2025-01-15 --urun domates \
    --rapor backtest/sonuc_2025-01-15.md

# 3) Dönem: her gece için isabet / kaçırma / yanlış alarm, POD ve FAR
python backtest/calistir.py --veri backtest/veri/kumluca_2025q1.csv --donem --gun-once 1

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
| Gerçekleşen sıcaklık | Open-Meteo Historical Weather (ERA5); mümkünse Kumluca/Finike istasyon ölçümü |

Notlar:
- Historical Forecast API her saat için en taze tahmini birleştirdiği için sistemi olduğundan iyi gösterir; "kaç saat önce" sorusu için Previous Runs kullanılır.
- "N gün önce" yaklaşık 24·N saat öncedir (Previous Runs model koşusu saatine göre birkaç saat oynar).
- ERA5 gece minimumlarını yumuşatır; seçilen gecede don olduğunu bir haber ya da istasyon kaydıyla ayrıca doğrulayın.
- Hangi modelin hangi tarihten beri arşivlendiğini Open-Meteo dokümantasyonundan kontrol edin.

## Yapılacaklar

- [ ] Don gecesi seçmek ve kaynağını `secilen_gece.md`'ye yazmak
- [x] `indir.py`: tahmin ve gerçekleşen veriyi `veri/` klasörüne indirmek
- [x] `calistir.py`: risk hesabını her tahmin günü için çalıştırıp ilk uyarı saatini bulmak; dönem için POD/FAR
- [ ] Gerçek veriyle sonuç tablosu ve sunum grafiği
