# Geriye dönük test — Kumluca, 10 Şubat – 5 Mart 2025 (gerçek veri)

Tahmin: Open-Meteo Previous Runs (ECMWF, GFS, ICON; 1–3 gün önce). Gerçekleşen: ERA5. Tahmin düzeltme 2022–2026 verisinden, Şubat–Mart 2025 HARİÇ öğrenildi.

> **Bu tablolar hangi koşullarda üretildi (sunumda bu sınırlarla anlatılmalı):**
> - **Uyarı ölçütü eski:** Burada "uyarı" = skoru "yüksek" seviyede bir pencere. Canlı sistem artık her risk penceresini güven etiketiyle bildiriyor (`esikler.yaml → bildirim.en_dusuk_seviye: düşük`). Aynı ölçütle yeniden üretmek için: `python backtest/calistir.py --veri ... --donem --duzeltme ... --esik 2` (eski ölçüt: `--uyari-seviyesi yüksek`). Yeni ölçütte yakalama artabilir, yanlış alarm da artabilir.
> - **"Don" tanımı:** ERA5'te gece sıcaklığının 2 °C (ya da 0 °C) altına inmesi. 2 °C temsili eşiktir; `esikler.yaml`'daki domates (−2 °C) ve biber (0 °C) eşikleri değildir.
> - **Referans ERA5:** ERA5 yaklaşık 28 km'lik hücre ortalamasıdır ve gece minimumlarını yumuşatır; kıyıdaki sera alanını tam temsil etmeyebilir. Tahmin düzeltme de ERA5'e göre öğrenildiği için test ölçütüyle aynı referansa yaklaşır. 13 ve 22 Şubat 2025 gecelerinde Kumluca'da gerçekten don olduğu bir istasyon kaydı ya da haberle doğrulanmalıdır (henüz doğrulanmadı).
> - **Örneklem küçük:** 23 gecenin 10'unda olay var; yüzdeler (%30 → %80) 10 olaya dayanır. "Başarı" değil, "bu dönemde gözlenen" olarak sunulmalı.

## Özet (eşik 2 °C)

| Tahmin | Düzeltme | İsabet | Kaçırma | Yanlış alarm | Doğru sessizlik | POD | FAR |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 gün önce | kapalı | 3 | 7 | 0 | 13 | 0.3 | 0.0 |
| 1 gün önce | **açık** | 8 | 2 | 1 | 12 | 0.8 | 0.11 |
| 2 gün önce | kapalı | 3 | 7 | 0 | 13 | 0.3 | 0.0 |
| 2 gün önce | **açık** | 7 | 3 | 1 | 12 | 0.7 | 0.12 |
| 3 gün önce | kapalı | 3 | 7 | 0 | 13 | 0.3 | 0.0 |
| 3 gün önce | **açık** | 8 | 2 | 1 | 12 | 0.8 | 0.11 |

## Özet (eşik 0 °C)

| Tahmin | Düzeltme | İsabet | Kaçırma | Yanlış alarm | Doğru sessizlik | POD | FAR |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 gün önce | kapalı | 0 | 6 | 0 | 17 | 0.0 | None |
| 1 gün önce | **açık** | 4 | 2 | 1 | 16 | 0.67 | 0.2 |
| 2 gün önce | kapalı | 0 | 6 | 0 | 17 | 0.0 | None |
| 2 gün önce | **açık** | 3 | 3 | 1 | 16 | 0.5 | 0.25 |
| 3 gün önce | kapalı | 0 | 6 | 0 | 17 | 0.0 | None |
| 3 gün önce | **açık** | 3 | 3 | 1 | 16 | 0.5 | 0.25 |

## En soğuk gece: 22 Şubat 2025 (eşik 2 °C, düzeltmeli)

### 2025-02-22 gecesi · don · eşik 2.0°C

Gözlenen: 22.02 02:00–10:00, 8 saat, uç -2.8°C

| Tahmin | Skor | Seviye | Pencere | Tahmini uç | Güven | Uyarı | Zaman isabeti |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 3 gün önce (~72 sa) | 1.00 | yüksek | 21.02 23:00–10:00 | -0.9°C | yüksek | ✅ | ✅ |
| 2 gün önce (~48 sa) | 1.00 | yüksek | 21.02 21:00–10:00 | -1.4°C | yüksek | ✅ | ✅ |
| 1 gün önce (~24 sa) | 1.00 | yüksek | 21.02 23:00–10:00 | -1.5°C | yüksek | ✅ | ✅ |
| 0 gün önce (~0 sa) | 1.00 | yüksek | 21.02 23:00–10:00 | -0.9°C | yüksek | ✅ | ✅ |

**Sonuç:** Sistem bu olayı yaklaşık 72 saat (3 gün) önce 'yüksek' olarak uyarırdı.

## Düzeltmesiz sistemin kaçırdığı gece: 13 Şubat 2025 (−2.5 °C)

Düzeltmesiz:
| Tahmin | Skor | Seviye | Pencere | Tahmini uç | Güven | Uyarı | Zaman isabeti |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 3 gün önce (~72 sa) | 0.23 | düşük | – | –°C | – | — | — |
| 2 gün önce (~48 sa) | 0.35 | orta | 13.02 07:00–09:00 | 3.9°C | düşük | — | ✅ |
| 1 gün önce (~24 sa) | 0.38 | orta | 13.02 02:00–09:00 | 3.7°C | düşük | — | ✅ |
| 0 gün önce (~0 sa) | 0.44 | orta | 13.02 06:00–09:00 | 3.3°C | düşük | — | ✅ |

**Sonuç:** Sistem bu olayı kaçırırdı.

Düzeltmeli:
| Tahmin | Skor | Seviye | Pencere | Tahmini uç | Güven | Uyarı | Zaman isabeti |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 3 gün önce (~72 sa) | 1.00 | yüksek | 13.02 01:00–09:00 | 1.5°C | yüksek | ✅ | ✅ |
| 2 gün önce (~48 sa) | 1.00 | yüksek | 13.02 00:00–10:00 | 1.2°C | yüksek | ✅ | ✅ |
| 1 gün önce (~24 sa) | 1.00 | yüksek | 12.02 23:00–09:00 | 1.0°C | yüksek | ✅ | ✅ |
| 0 gün önce (~0 sa) | 1.00 | yüksek | 13.02 00:00–10:00 | 0.7°C | yüksek | ✅ | ✅ |

**Sonuç:** Sistem bu olayı yaklaşık 72 saat (3 gün) önce 'yüksek' olarak uyarırdı.
