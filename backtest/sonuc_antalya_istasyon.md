# Geriye dönük test — Antalya istasyonu (WMO 17300), ölçümle — don

Tahmin: Open-Meteo Previous Runs (ECMWF, GFS, ICON; 1–3 gün önce), istasyon konumunda. Gerçekleşen: **istasyon ölçümü** (NOAA ISD; alınamazsa Meteostat, model kaynaklı satırlar atılarak). Olay: istasyonda gece sıcaklık eşiğin altında (12:00–12:00 aralığı). Uyarı ölçütü canlı sistemle aynı (`en_dusuk_seviye`). Düzeltme her kış o kış hariç öğrenildi.

## Veri kapsaması

| Kış | İstasyon saat | Toplam saat | ECMWF d1 / d2 / d3 saat |
|---|---|---|---|
| 2022-12-01 – 2023-02-28 | 2159 | 2160 | 0 / 0 / 0 |
| 2023-12-01 – 2024-02-29 | 2184 | 2184 | 621 / 597 / 573 |
| 2024-12-01 – 2025-02-28 | 2159 | 2160 | 2160 / 2160 / 2160 |

## Arşiv analizi − istasyon (gece minimumu, °C)

| Kış | Ortalama fark | Ortalama mutlak fark |
|---|---|---|
| 2022-12 | +0.71 | 1.03 |
| 2023-12 | +0.06 | 0.71 |
| 2024-12 | +0.54 | 0.91 |

## Eşik 2 °C — her bildirim (takip notu + önlem uyarısı) — 3 kış toplamı

| Durum | Gün önce | Olay gecesi | İsabet | Kaçırma | Yanlış alarm | POD | FAR |
|---|---|---|---|---|---|---|---|
| Ham tahmin | 1 | 5 | 4 | 1 | 12 | 0.80 | 0.75 |
| Ham tahmin | 2 | 5 | 4 | 1 | 12 | 0.80 | 0.75 |
| Ham tahmin | 3 | 5 | 4 | 1 | 15 | 0.80 | 0.79 |
| Düzeltme (analize göre, canlıdaki) | 1 | 5 | 4 | 1 | 13 | 0.80 | 0.76 |
| Düzeltme (analize göre, canlıdaki) | 2 | 5 | 4 | 1 | 13 | 0.80 | 0.76 |
| Düzeltme (analize göre, canlıdaki) | 3 | 5 | 4 | 1 | 12 | 0.80 | 0.75 |
| Düzeltme (istasyona göre) | 1 | 5 | 4 | 1 | 10 | 0.80 | 0.71 |
| Düzeltme (istasyona göre) | 2 | 5 | 4 | 1 | 10 | 0.80 | 0.71 |
| Düzeltme (istasyona göre) | 3 | 5 | 4 | 1 | 10 | 0.80 | 0.71 |

## Eşik 2 °C — yalnız "önlem alın" uyarısı (en az 2 model, 0,5 °C temkin) — 3 kış toplamı

| Durum | Gün önce | Olay gecesi | İsabet | Kaçırma | Yanlış alarm | POD | FAR |
|---|---|---|---|---|---|---|---|
| Ham tahmin | 1 | 5 | 4 | 1 | 4 | 0.80 | 0.50 |
| Ham tahmin | 2 | 5 | 4 | 1 | 3 | 0.80 | 0.43 |
| Ham tahmin | 3 | 5 | 4 | 1 | 3 | 0.80 | 0.43 |
| Düzeltme (analize göre, canlıdaki) | 1 | 5 | 4 | 1 | 3 | 0.80 | 0.43 |
| Düzeltme (analize göre, canlıdaki) | 2 | 5 | 4 | 1 | 3 | 0.80 | 0.43 |
| Düzeltme (analize göre, canlıdaki) | 3 | 5 | 4 | 1 | 4 | 0.80 | 0.50 |
| Düzeltme (istasyona göre) | 1 | 5 | 4 | 1 | 3 | 0.80 | 0.43 |
| Düzeltme (istasyona göre) | 2 | 5 | 4 | 1 | 3 | 0.80 | 0.43 |
| Düzeltme (istasyona göre) | 3 | 5 | 4 | 1 | 3 | 0.80 | 0.43 |

## Eşik 0 °C — her bildirim (takip notu + önlem uyarısı) — 3 kış toplamı

| Durum | Gün önce | Olay gecesi | İsabet | Kaçırma | Yanlış alarm | POD | FAR |
|---|---|---|---|---|---|---|---|
| Ham tahmin | 1 | 0 | 0 | 0 | 4 | — | 1.00 |
| Ham tahmin | 2 | 0 | 0 | 0 | 4 | — | 1.00 |
| Ham tahmin | 3 | 0 | 0 | 0 | 4 | — | 1.00 |
| Düzeltme (analize göre, canlıdaki) | 1 | 0 | 0 | 0 | 4 | — | 1.00 |
| Düzeltme (analize göre, canlıdaki) | 2 | 0 | 0 | 0 | 3 | — | 1.00 |
| Düzeltme (analize göre, canlıdaki) | 3 | 0 | 0 | 0 | 3 | — | 1.00 |
| Düzeltme (istasyona göre) | 1 | 0 | 0 | 0 | 3 | — | 1.00 |
| Düzeltme (istasyona göre) | 2 | 0 | 0 | 0 | 3 | — | 1.00 |
| Düzeltme (istasyona göre) | 3 | 0 | 0 | 0 | 3 | — | 1.00 |

## Eşik 0 °C — yalnız "önlem alın" uyarısı (en az 2 model, 0,5 °C temkin) — 3 kış toplamı

| Durum | Gün önce | Olay gecesi | İsabet | Kaçırma | Yanlış alarm | POD | FAR |
|---|---|---|---|---|---|---|---|
| Ham tahmin | 1 | 0 | 0 | 0 | 1 | — | 1.00 |
| Ham tahmin | 2 | 0 | 0 | 0 | 1 | — | 1.00 |
| Ham tahmin | 3 | 0 | 0 | 0 | 1 | — | 1.00 |
| Düzeltme (analize göre, canlıdaki) | 1 | 0 | 0 | 0 | 1 | — | 1.00 |
| Düzeltme (analize göre, canlıdaki) | 2 | 0 | 0 | 0 | 1 | — | 1.00 |
| Düzeltme (analize göre, canlıdaki) | 3 | 0 | 0 | 0 | 0 | — | — |
| Düzeltme (istasyona göre) | 1 | 0 | 0 | 0 | 1 | — | 1.00 |
| Düzeltme (istasyona göre) | 2 | 0 | 0 | 0 | 0 | — | — |
| Düzeltme (istasyona göre) | 3 | 0 | 0 | 0 | 0 | — | — |
