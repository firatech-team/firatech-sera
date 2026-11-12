# Geriye dönük test — Kumluca, 10 Şubat – 5 Mart 2025 (gerçek veri)

> **Uyarı (#3, #4):** Bu sonuçlar doğrulanmış başarı oranı değildir. "Gerçekleşen" değer ölçüm değil, Open-Meteo arşivinin Kumluca noktasında döndürdüğü ECMWF IFS 9 km analizi; aynı ay ERA5 ve ERA5-Land'de hiç 2 °C altı gece yok, Antalya istasyonu 13 Şubat'ta 6,0 °C ölçtü. Oranlar istasyon ölçümüyle yapılacak test bitene kadar sunumda kullanılmaz.

Tahmin: Open-Meteo Previous Runs (ECMWF, GFS, ICON; 1–3 gün önce). Gerçekleşen: Open-Meteo arşivi varsayılanı, Kumluca noktasında ECMWF IFS 9 km analizi (ERA5 değil, bkz. #4). Tahmin düzeltme 2022–2026 verisinden, Şubat–Mart 2025 HARİÇ öğrenildi (`haric: 2025-02-01:2025-03-31`).

Uyarı ölçütü canlı sistemle aynı (PR #2): `bildirim.en_dusuk_seviye = "düşük"` — bu seviye ve üstündeki risk penceresi, gözlenen olayla çakışıyorsa isabet.

## Özet — eşik 2 °C, uyarı seviyesi "düşük" (canlı sistem)

| Tahmin | Düzeltme | İsabet | Kaçırma | Yanlış alarm | Doğru sessizlik | POD | FAR |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 gün önce | kapalı | 6 | 4 | 0 | 13 | 0.6 | 0.0 |
| 1 gün önce | **açık** | 9 | 1 | 1 | 12 | 0.9 | 0.1 |
| 3 gün önce | kapalı | 5 | 5 | 0 | 13 | 0.5 | 0.0 |
| 3 gün önce | **açık** | 10 | 0 | 1 | 12 | 1.0 | 0.09 |

## Özet — eşik 0 °C, uyarı seviyesi "düşük"

| Tahmin | Düzeltme | İsabet | Kaçırma | Yanlış alarm | Doğru sessizlik | POD | FAR |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 gün önce | kapalı | 3 | 3 | 0 | 17 | 0.5 | 0.0 |
| 1 gün önce | **açık** | 5 | 1 | 1 | 16 | 0.83 | 0.17 |
| 3 gün önce | kapalı | 3 | 3 | 0 | 17 | 0.5 | 0.0 |
| 3 gün önce | **açık** | 5 | 1 | 1 | 16 | 0.83 | 0.17 |

## Bildirim politikası karşılaştırması (düzeltme açık, eşik 2 °C)

| Uyarı seviyesi | 1 gün önce yakalanan | 3 gün önce yakalanan | Yanlış alarm |
| --- | --- | --- | --- |
| düşük | 9/10 | 10/10 | 1 / 1 |
| orta | 9/10 | 10/10 | 1 / 1 |
| yüksek | 8/10 | 8/10 | 1 / 1 |

Bu dönemde "düşük" ve "orta" aynı sonucu veriyor; "yüksek" 1–2 soğuk geceyi (< 2 °C) kaçırıyor, yanlış alarmı azaltmıyor.

## En soğuk gece: 22 Şubat 2025 (eşik 2 °C, düzeltmeli)

### 2025-02-22 gecesi · don · eşik 2.0°C

Gözlenen: 22.02 02:00–10:00, 8 saat, uç -2.8°C

| Tahmin | Skor | Seviye | Pencere | Tahmini uç | Güven | Uyarı | Zaman isabeti |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 3 gün önce (~72 sa) | 1.00 | yüksek | 21.02 23:00–10:00 | -0.9°C | yüksek | ✅ | ✅ |
| 2 gün önce (~48 sa) | 1.00 | yüksek | 21.02 21:00–10:00 | -1.4°C | yüksek | ✅ | ✅ |
| 1 gün önce (~24 sa) | 1.00 | yüksek | 21.02 23:00–10:00 | -1.5°C | yüksek | ✅ | ✅ |
| en son tahmin | 1.00 | yüksek | 21.02 23:00–10:00 | -0.9°C | yüksek | ✅ | ✅ |

**Sonuç:** Sistem bu olayı yaklaşık 72 saat (3 gün) önce uyarırdı (seviye yüksek, güven yüksek).

## Düzeltmesiz sistemin geç yakaladığı gece: 13 Şubat 2025

Düzeltmesiz:

| Tahmin | Skor | Seviye | Pencere | Tahmini uç | Güven | Uyarı | Zaman isabeti |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 3 gün önce (~72 sa) | 0.23 | düşük | – | –°C | – | — | — |
| 2 gün önce (~48 sa) | 0.35 | orta | 13.02 07:00–09:00 | 3.9°C | düşük | ✅ | ✅ |
| 1 gün önce (~24 sa) | 0.38 | orta | 13.02 02:00–09:00 | 3.7°C | düşük | ✅ | ✅ |
| en son tahmin | 0.44 | orta | 13.02 06:00–09:00 | 3.3°C | düşük | ✅ | ✅ |

**Sonuç:** Sistem bu olayı yaklaşık 48 saat (2 gün) önce uyarırdı (seviye orta, güven düşük).

Düzeltmeli:

| Tahmin | Skor | Seviye | Pencere | Tahmini uç | Güven | Uyarı | Zaman isabeti |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 3 gün önce (~72 sa) | 1.00 | yüksek | 13.02 01:00–09:00 | 1.5°C | yüksek | ✅ | ✅ |
| 2 gün önce (~48 sa) | 1.00 | yüksek | 13.02 00:00–10:00 | 1.2°C | yüksek | ✅ | ✅ |
| 1 gün önce (~24 sa) | 1.00 | yüksek | 12.02 23:00–09:00 | 1.0°C | yüksek | ✅ | ✅ |
| en son tahmin | 1.00 | yüksek | 13.02 00:00–10:00 | 0.7°C | yüksek | ✅ | ✅ |

**Sonuç:** Sistem bu olayı yaklaşık 72 saat (3 gün) önce uyarırdı (seviye yüksek, güven yüksek).

## Sınırlar

- Eşik 2 °C temsili bir değerdir; ürün eşikleri (domates −2, biber/salatalık 0 °C) 11.11.2026'da ziraat mühendisi tarafından onaylandı.
- Gerçekleşen değer ECMWF IFS 9 km analizi; ölçüm değil. Izgara noktası kasabanın kuzeyine (dağ eteği) düşüyor; ERA5 ve ERA5-Land aynı ayda 2 °C altı gece göstermiyor (#4). Sonuçlar doğrulanmış başarı oranı değildir.
- Tek kış dönemi, 10 olay gecesi: oranlar küçük örneklemdir, istatistiksel genelleme için daha fazla sezon gerekir.
- 13 ve 22 Şubat 2025 donları henüz bir haber ya da istasyon kaydıyla doğrulanmadı; bulunabilen MGM zirai don uyarısı (24 Şubat 2025) Akdeniz sahilini kapsamıyor. Antalya istasyonu (WMO 17300) 13 Şubat'ta 6,0 °C ölçtü.
