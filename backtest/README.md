# Geriye dönük test

Soru: Sistem geçmiş bir don gecesinde olaydan kaç saat önce uyarırdı ve bu uyarı üreticinin hangi kararını değiştirirdi?

## Kural

Sisteme yalnızca o gün elinde olacak tahmin verilir. Gerçekleşen sıcaklıklar sadece sonucu kontrol etmek için kullanılır.

## Veri

| Veri | Kaynak |
| --- | --- |
| Olaydan 1, 2, 3 gün önce yapılmış tahminler | Open-Meteo Previous Runs API (`temperature_2m_previous_day1` vb.) |
| Gerçekleşen sıcaklık | Open-Meteo Historical Weather (ERA5); mümkünse Kumluca/Finike istasyon ölçümü |

Notlar:
- Historical Forecast API her saat için en taze tahmini birleştirdiği için sistemi olduğundan iyi gösterir; "kaç saat önce" sorusu için Previous Runs kullanılmalı.
- ERA5 gece minimumlarını yumuşatır; seçilen gecede don olduğunu bir haber ya da istasyon kaydıyla ayrıca doğrulayın.
- Hangi modelin hangi tarihten beri arşivlendiğini Open-Meteo dokümantasyonundan kontrol edin.

## Yapılacaklar

- [ ] Don gecesi seçmek ve kaynağını `secilen_gece.md`'ye yazmak
- [ ] `indir.py`: tahmin ve gerçekleşen veriyi `veri/` klasörüne indirmek
- [ ] `calistir.py`: `backend/app/risk.py`'yi her tahmin günü için çalıştırıp ilk uyarı saatini bulmak
- [ ] Sonuç tablosu ve grafik
