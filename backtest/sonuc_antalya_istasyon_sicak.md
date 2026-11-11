# Geriye dönük test — Antalya istasyonu (WMO 17300), ölçümle — aşırı sıcak

Tahmin: Open-Meteo Previous Runs (ECMWF, GFS, ICON; 1–3 gün önce), istasyon konumunda. Gerçekleşen: **istasyon ölçümü** (NOAA ISD; alınamazsa Meteostat, model kaynaklı satırlar atılarak). Olay: istasyonda gündüz sıcaklık eşiğin üstünde (12:00–12:00 aralığı). Uyarı ölçütü canlı sistemle aynı (`en_dusuk_seviye`). Düzeltme her dönem o dönem hariç öğrenildi.

## Veri kapsaması

| Dönem | İstasyon saat | Toplam saat | ECMWF d1 / d2 / d3 saat |
|---|---|---|---|
| 2024-05-01 – 2024-10-31 | 4414 | 4416 | 4416 / 4416 / 4416 |
| 2025-05-01 – 2025-10-31 | 4416 | 4416 | 4416 / 4416 / 4416 |

## Arşiv analizi − istasyon (gündüz maksimumu, °C)

| Dönem | Ortalama fark | Ortalama mutlak fark |
|---|---|---|
| 2024-05 | -0.02 | 0.72 |
| 2025-05 | -0.00 | 0.84 |

## Eşik 35 °C — her bildirim (takip notu + önlem uyarısı) — 2 dönem toplamı

| Durum | Gün önce | Olay günü | İsabet | Kaçırma | Yanlış alarm | POD | FAR |
|---|---|---|---|---|---|---|---|
| Ham tahmin | 1 | 78 | 78 | 0 | 114 | 1.00 | 0.59 |
| Ham tahmin | 2 | 78 | 78 | 0 | 115 | 1.00 | 0.60 |
| Ham tahmin | 3 | 78 | 77 | 1 | 111 | 0.99 | 0.59 |
| Düzeltme (analize göre, canlıdaki) | 1 | 78 | 78 | 0 | 65 | 1.00 | 0.45 |
| Düzeltme (analize göre, canlıdaki) | 2 | 78 | 78 | 0 | 70 | 1.00 | 0.47 |
| Düzeltme (analize göre, canlıdaki) | 3 | 78 | 75 | 3 | 62 | 0.96 | 0.45 |
| Düzeltme (istasyona göre) | 1 | 78 | 78 | 0 | 68 | 1.00 | 0.47 |
| Düzeltme (istasyona göre) | 2 | 78 | 78 | 0 | 68 | 1.00 | 0.47 |
| Düzeltme (istasyona göre) | 3 | 78 | 75 | 3 | 63 | 0.96 | 0.46 |

## Eşik 35 °C — yalnız "önlem alın" uyarısı (en az 2 model, 0,5 °C temkin) — 2 dönem toplamı

| Durum | Gün önce | Olay günü | İsabet | Kaçırma | Yanlış alarm | POD | FAR |
|---|---|---|---|---|---|---|---|
| Ham tahmin | 1 | 78 | 78 | 0 | 75 | 1.00 | 0.49 |
| Ham tahmin | 2 | 78 | 76 | 2 | 68 | 0.97 | 0.47 |
| Ham tahmin | 3 | 78 | 76 | 2 | 62 | 0.97 | 0.45 |
| Düzeltme (analize göre, canlıdaki) | 1 | 78 | 75 | 3 | 31 | 0.96 | 0.29 |
| Düzeltme (analize göre, canlıdaki) | 2 | 78 | 75 | 3 | 27 | 0.96 | 0.26 |
| Düzeltme (analize göre, canlıdaki) | 3 | 78 | 72 | 6 | 23 | 0.92 | 0.24 |
| Düzeltme (istasyona göre) | 1 | 78 | 74 | 4 | 34 | 0.95 | 0.31 |
| Düzeltme (istasyona göre) | 2 | 78 | 75 | 3 | 29 | 0.96 | 0.28 |
| Düzeltme (istasyona göre) | 3 | 78 | 72 | 6 | 24 | 0.92 | 0.25 |

## Eşik 30 °C — her bildirim (takip notu + önlem uyarısı) — 2 dönem toplamı

| Durum | Gün önce | Olay günü | İsabet | Kaçırma | Yanlış alarm | POD | FAR |
|---|---|---|---|---|---|---|---|
| Ham tahmin | 1 | 218 | 218 | 0 | 57 | 1.00 | 0.21 |
| Ham tahmin | 2 | 218 | 218 | 0 | 61 | 1.00 | 0.22 |
| Ham tahmin | 3 | 218 | 218 | 0 | 58 | 1.00 | 0.21 |
| Düzeltme (analize göre, canlıdaki) | 1 | 218 | 218 | 0 | 37 | 1.00 | 0.15 |
| Düzeltme (analize göre, canlıdaki) | 2 | 218 | 218 | 0 | 40 | 1.00 | 0.16 |
| Düzeltme (analize göre, canlıdaki) | 3 | 218 | 218 | 0 | 43 | 1.00 | 0.16 |
| Düzeltme (istasyona göre) | 1 | 218 | 218 | 0 | 38 | 1.00 | 0.15 |
| Düzeltme (istasyona göre) | 2 | 218 | 218 | 0 | 40 | 1.00 | 0.16 |
| Düzeltme (istasyona göre) | 3 | 218 | 218 | 0 | 41 | 1.00 | 0.16 |

## Eşik 30 °C — yalnız "önlem alın" uyarısı (en az 2 model, 0,5 °C temkin) — 2 dönem toplamı

| Durum | Gün önce | Olay günü | İsabet | Kaçırma | Yanlış alarm | POD | FAR |
|---|---|---|---|---|---|---|---|
| Ham tahmin | 1 | 218 | 218 | 0 | 40 | 1.00 | 0.16 |
| Ham tahmin | 2 | 218 | 218 | 0 | 37 | 1.00 | 0.15 |
| Ham tahmin | 3 | 218 | 218 | 0 | 34 | 1.00 | 0.13 |
| Düzeltme (analize göre, canlıdaki) | 1 | 218 | 216 | 2 | 21 | 0.99 | 0.09 |
| Düzeltme (analize göre, canlıdaki) | 2 | 218 | 215 | 3 | 21 | 0.99 | 0.09 |
| Düzeltme (analize göre, canlıdaki) | 3 | 218 | 214 | 4 | 19 | 0.98 | 0.08 |
| Düzeltme (istasyona göre) | 1 | 218 | 216 | 2 | 20 | 0.99 | 0.08 |
| Düzeltme (istasyona göre) | 2 | 218 | 216 | 2 | 22 | 0.99 | 0.09 |
| Düzeltme (istasyona göre) | 3 | 218 | 216 | 2 | 20 | 0.99 | 0.08 |
