# Sistem mimarisi

Sistem, saatte bir sırayla çalışan küçük adımlardan oluşan bir hattır. Dil modeli yalnızca uyarı metnini yazar. Sayıları üreten ve kontrol eden her şey koddur.

## Adımlar

| Adım | Girdi | Çıktı | Kural | Dosya |
| --- | --- | --- | --- | --- |
| Veri | Koordinat | 3 modelin saatlik `temperature_2m` tahmini | Eksik, imkânsız ve ani sıçrayan değerler işaretlenir; saatler `Europe/Istanbul` | `backend/app/veri.py` |
| Risk | Tahmin, `esikler.yaml`, sensör farkı | Risk pencereleri | Eşik + temkin payı; 1 saatlik boşluklar birleşir; güven 3/3 yüksek, 2/3 orta, 1/3 düşük | `backend/app/risk.py` |
| Uyarı | Risk çıktısı | 2–3 cümlelik mesaj | Yalnızca verilen değerler kullanılır, yeni sayı üretilmez | `backend/app/uyari.py` |
| Doğrulama | Mesaj + risk çıktısı | Onay ya da ret | Mesajdaki her saat ve sıcaklık birebir tutmalı; en fazla 3 deneme, sonra sabit şablon | `backend/app/dogrulama.py` |
| Bildirim ve aksiyon | Onaylanmış mesaj, sensör okumaları | OLED mesajı, ısıtıcı ve pompa komutu | Açık kurallar; azami süre; elle kapatma | `backend/app/aksiyon.py` |
| Günlük | Her adımın girdi ve çıktısı | Tek satırlık kayıt | Eşik sürümü ve doğrulama sonucu dahil | `backend/app/gunluk.py` |

Risk penceresi tanımı: "02:00–06:00" demek 02, 03, 04 ve 05 saatleri riskli, 06:00'da sıcaklık eşiğin üstüne çıkmış demek.

## Risk skoru (0–1)

`backend/app/skor.py`. Her saat için modellerin ortalama sıcaklığı `T` ile:

| Bileşen | Tanım |
| --- | --- |
| Ürün | Don: `T` ≥ eşik + temkin payı + rampa (3 °C) iken 0, `T` ≤ eşik iken 1, arası doğrusal. Sıcak için ayna. |
| İklim (dinamik eşik) | Aynı rampa, ama eşik olarak o konum ve ayın 1. (soğuk) / 99. (sıcak) yüzdeliği. Open-Meteo arşivinden son 10 yıl, `backend/app/iklim.py`. Arşive ulaşılamazsa bu terim düşer. |
| Uyum | Eşiği (temkin payıyla) aşan model oranı |

| Model | Eğitilmiş modelin "sonraki 24 saatte olay" olasılığı (`backend/app/model/`); model yoksa bu terim düşer |

`skor = (0.7·ürün + 0.3·iklim + 0·model) / Σağırlık · (0.5 + 0.5·uyum)`. Model ağırlığı şu an 0: model, gece donu için güvenilmez bulunan ızgara verisiyle eğitildiği için istasyon verisiyle doğrulanana kadar skora girmiyor. Eksik terimler düşer, ağırlıklar yeniden normalize edilir. Pencere skoru penceredeki en yüksek saatlik skordur. Seviye: ≥ 0,6 yüksek, ≥ 0,3 orta, altı düşük (harita renkleri). Telegram'a seviyeden bağımsız olarak her risk penceresi güven etiketiyle gider (`config/esikler.yaml → bildirim.en_dusuk_seviye`). Mesaj iki kademelidir: pencerede en az iki model eşiği 0,5 °C temkin payıyla aşıyorsa "önlem alın" uyarısı, aşmıyorsa "takip edin" notu gider; takipten önleme geçişte güncelleme gönderilir (`bildirim.onlem`). Otomatik ısıtmayı ölçüm açar (bkz. Otomasyon); tahmin penceresi ısıtıcıyı tek başına açmaz, yalnızca cihaz ekranında "DON TAKIP"/"DON RISKI" olarak görünür ve çiftçiye hazırlık uyarısı gider. Kural Antalya istasyon ölçümüyle yapılan taramadan seçildi (`backtest/istasyon_ayar_taramasi.py`, #4). Ağırlıklar `config/esikler.yaml → skor`.

Güvenlik özelliği: skor temelde ürün eşiği ve iklim terimine dayanır; model yalnızca sınırdaki durumları yukarı ya da aşağı itebilir, bir eşik aşımını tek başına sessize alamaz. (Model ağırlığı şu an 0 olduğundan skora hiç girmiyor.)

## Model katmanı

| Dosya | Görev |
| --- | --- |
| `model/ozellikler.py` | Saatlik çok modelli tahminden özellikler (model ortalaması, modeller arası std, ileriye bakan 3/6/12/24 saatlik min-maks, eğilim, saat/ay döngüsü, dinamik eşiğe uzaklık) ve 24 saat ufuklu etiket. Eğitim ve canlı çıkarım aynı fonksiyonu kullanır. |
| `model/egitim.py` | Lojistik regresyon, LightGBM (tekdüzelik kısıtlı: daha uç tahmin olasılığı düşüremez), 1D-CNN. Zamana göre bölme, PR-AUC, kazanç, ROC-AUC, Brier. |
| `model/cnn.py` | PyTorch 1D-CNN; her saat için ileriye 24 saatlik özellik dizisi |
| `model/duzeltme.py` | Tahmin düzeltme (MOS): model × ay × saat sistematik sapması öğrenilir, canlı tahminden risk hesabı öncesi çıkarılır (canlıda şu an kapalı: `veri.tahmin_duzeltme: false`; panel tablo hazır olsa da "kapalı" gösterir). ML modeli ham tahminle eğitildiği için olasılık ham tahminden, skor düzeltilmiş tahminden hesaplanır. |
| `model/cikarim.py` | `MODEL_DIZINI/{olay}.joblib` varsa yükler (dosya değişince yeniden), yoksa `None` |
| `model/veri_hazirla.py` | Open-Meteo geçmiş tahmin (3 model) + arşiv analizi (ECMWF IFS 9 km) → eğitim CSV'si |

Ürün eşiği bilerek model özelliği değildir: model bölgesel iklim ekstremini öğrenir, ürün eşiği skor adımında birleşir; böylece yeni ürün eklemek yeniden eğitim gerektirmez.

## Veritabanı (PostgreSQL + PostGIS)

`backend/app/db.py`. Tablolar: `kurumlar`, `ciftciler` (Telegram sohbet kimliği, eşleştirme kodu), `seralar` (`alan` POLYGON + `konum` POINT, EPSG:4326, ürün), `risk_kayitlari` (her saatlik çalıştırmada sera × olay: skor, pencereler, saatlik seri; JSONB), `bildirimler` (örtüşen ya da 3 saatten yakın pencere aynı olay sayılır, ikinci mesaj gitmez; güven artarsa tek bir güncelleme gider; demo mesajları gerçek uyarıyı engellemez). Şema servis açılışında oluşturulur.

## Sensör katmanı

`backend/app/sensor.py`, `canli.py`, `sensor_sim.py`. Tablolar: `cihazlar` (CIHAZ_ID ↔ sera), `sensor_okumalari` (iç sıcaklık/nem, toprak nemi, okuma anındaki canlı dış sıcaklık, ısıtıcı/pompa, kaynak: cihaz | simulasyon).

Kalibrasyon: `fark(dilim) = ortalama(iç − dış)` son 14 gün, 3 saatlik dilimler, ısıtıcı kapalı okumalar; az örnekli dilim genel ortalamaya çekilir; en az 36 okuma. Hesaplamada `sera içi tahmin = ham dış tahmin + fark(saat)`: fark, okuma anındaki ham canlı dış sıcaklığa göre öğrenildiği için ham tahmine eklenir (düzeltilmiş tahmine eklenirse modelin gece sapması iki kez çıkarılır). Sensör yoksa risk dış tahminle hesaplanır (tahmin düzeltme açıksa düzeltilmiş tahminle). ML olasılığı dış ham tahminden kalır. **Bilinen sınırlama:** kalibrasyon yalnızca don (soğuk) yönünde yapılır; aşırı sıcak riski, sensörsüz serada dış hava tahminiyle hesaplanır. Güneşli günde sera içi dışarıdan belirgin daha sıcak olduğundan sensörsüz serada sıcak riski geç yakalanabilir; sensörlü serada anlık ölçüm (`anlik_kontrol`) gerçek iç sıcaklıkla uyarır. `risk_kayitlari.kalibrasyon` hangi farkın kullanıldığını saklar, `saatlik[].dis_c` dış tahmini tutar.

| Uç nokta | Ne yapar |
| --- | --- |
| `POST /api/cihazlar` | Cihazı seraya bağlar / taşır |
| `POST /api/sensor/okuma` | Okuma (isteğe bağlı `X-Cihaz-Anahtari`); anlık uyarılar kontrol edilir |
| `GET /api/seralar/{id}/canli` | Canlı dış hava + son okuma + son 48 saat + kalibrasyon |
| `GET /cihaz/durum?cihaz_id=` | Firmware: bağlı seranın riskine göre ısıtıcı/pompa ve OLED |

## Otomatik aksiyon kuralları

Otomatik kararları dil modeli değil, aşağıdaki kurallar verir.

**Isıtma (don riski):**
- Isıtıcıyı ölçüm açar: sera içi sensör sıcaklığı **açılış sıcaklığının** altına inince. Açılış sıcaklığı = ürünün don (hasar) eşiği + açılış payı (`esikler.yaml → isitma.acilis_payi_c`, varsayılan 3 °C; domateste +1 °C). Otomatik mod kapalıysa pay uygulanmaz, ısıtıcı yalnızca hasar eşiğinde açılır.
- Tahmindeki "önlem" penceresi ısıtıcıyı tek başına açmaz; çiftçiye hazırlık uyarısı gider, cihaz ekranında görünür.
- Sensör ölçümü açılış sıcaklığı + 2 °C'ye ulaşınca ısıtıcı kapanır (açıp kapanmayı önleyen histerezis).
- Cihaz servise 2 dakika ulaşamazsa aynı iki sıcaklıkla ısıtıcıyı kendisi sürer (yerel termostat).
- Çiftçiye "ısıtmayı başlatın" sensör uyarısı da aynı açılış sıcaklığında gider.
- Isıtıcı tek seferde en fazla 3 saat çalışır, sonra en az 15 dakika bekler.
- Sensör 5 dakikadan uzun süre veri göndermezse ısıtıcı kapanır.

**Sulama (kuraklık ve aşırı sıcak):**
- Toprak nemi eşiğin altına inince pompa en fazla 10 saniye çalışır, sonra 10 dakika bekler ve tekrar ölçer.
- Don riski penceresinde ve gece sulama yapılmaz.

**Her durumda:**
- Elle kapatma her zaman mümkün (servis üzerinden ve kart üzerindeki düğmeyle).
- Her aksiyon gerekçesiyle birlikte günlüğe yazılır.

## Servis uç noktaları (FastAPI)

| Uç nokta | Ne yapar |
| --- | --- |
| `POST /okumalar` | Cihaz sera içi sıcaklık, nem ve toprak nemi ölçümünü gönderir |
| `GET /cihaz/durum` | Cihaz OLED mesajını ve ısıtıcı/pompa komutunu çeker |
| `POST /calistir` | Hattı elle tetikler (canlı demo için) |
| `GET /gunluk` | Son çalıştırmaların kayıtları |
| `GET /mod` | Otomatik mod, elle kapatma ve bağlı cihazların ısıtıcı durumu |
| `POST /mod` | Otomatik modu açar/kapatır, elle kapatma; `cihaz_id` verilmezse bütün cihazlara uygulanır (panelde "Isıtma ve sulama") |
| `GET /api/risk-map?olay=hepsi\|don\|sicak` | GeoJSON: sera poligonları + son skor ve seviye (panel haritası) |
| `GET /api/seralar/{id}/risk` | Seranın son değerlendirmesi, pencereler ve saatlik seri (panel grafiği) |
| `GET /api/seralar/yakin?enlem=&boylam=&km=` | PostGIS `ST_DWithin` ile yakındaki seralar |
| `POST /api/register-farmer` | Çiftçi + seralar (nokta ya da GeoJSON poligon); bot eşleştirme kodu döner |
| `POST /api/ciftciler/{id}/seralar`, `POST /api/kurumlar` | Sera ve kurum ekleme |
| `POST /api/hesapla?senaryo=don\|sicak` | Hattı hemen çalıştırır; senaryo demo amaçlı yapay olay ekler (işaretli). Varsayılan yalnızca örnek seralar; `DEMO_GERCEK_SERALAR=1` gerçek seraları da katar ve bağlı çiftçilere "DEMO" mesajı gider (yalnızca sunum; ısıtıcı kararı ölçüme bağlı olduğu için cihaz çalışmaz) |
| `GET /api/ozet`, `GET /api/urunler`, `GET /api/saglik` | Panel özeti (`demo_gercek_seralar` bayrağı dahil; `ilce` yalnızca bütün seralar pilot bölgedeyse dolu, değilse `null`), ürün eşikleri, sağlık. Pilot bölge dışındaki seraların yer adı (`/api/risk-map`, `/api/seralar/{id}/risk`, bot) koordinattan bulunur (`hesaplama.bolge_ilcesi`) |
| `GET /api/hesaplar/telegram` | Telegram'dan kaydolmuş, web hesabı olmayan çiftçiler (panelde Hesaplar tablosu, yalnızca yönetici); web hesabını bota `/web` yazarak açarlar |
| `GET /api/zaman-cizelgesi` | Bölge zaman çizelgesi: saat başına yüksek riskli sera sayısı |
| `GET /api/model` | Etkin modeller ve test metrikleri; `skora_giriyor` (model ağırlığı > 0) ve `duzeltme_acik` (tahmin düzeltme canlıda kullanılıyor mu) |
| `POST /api/telegram/bagla`, `GET /api/telegram/durum` | Bot uçları (`X-Bot-Anahtari` başlığı). `durum` her sera için `anlik` alanı döner: `dis_c` şu anki saatin dış hava tahmini (ölçüm değil; `demo` senaryo kaydıysa işaretli), `ic_c`/`ic_kaynak` yalnızca taze sensör okuması (`cihaz` ya da `simulasyon`) |
| `GET /` | Karşılama sayfası (`frontend/anasayfa.html`, herkese açık); panel `/panel/` altında |

## Veri formatları

Adımlar arasında aşağıdaki JSON yapıları kullanılır. Değiştirmeden önce takıma haber verin.

**Risk çıktısı (risk → uyarı, doğrulama, aksiyon):**

```json
{
  "ilce": "Kumluca",
  "urun": "domates",
  "esik_c": 2.0,
  "esik_kaynagi": "esikler.yaml#domates",
  "kalibrasyon_farki_c": 0.0,
  "pencereler": [
    {
      "baslangic": "2026-01-15T02:00",
      "bitis": "2026-01-15T07:00",
      "sure_saat": 5,
      "en_dusuk_c": 1.2,
      "en_dusuk_saat": "2026-01-15T04:00",
      "model_sayisi": 3,
      "guven": "yüksek",
      "hazirlik_saati": "2026-01-15T00:00"
    }
  ]
}
```

**Cihaz okuması (cihaz → servis):**

```json
{
  "cihaz_id": "sera-01",
  "zaman": "2026-11-17T21:40:00+03:00",
  "ic_sicaklik_c": 6.4,
  "ic_nem_yuzde": 71,
  "toprak_nemi_yuzde": 38,
  "isitici_acik": false,
  "pompa_acik": false
}
```

**Cihaz durumu (servis → cihaz):**

```json
{
  "oled": ["DON RISKI: YUKSEK", "02:00-07:00", "Ic: 6.4C  Guven: Y"],
  "isitici": "kapali",
  "pompa": "kapali",
  "otomatik_mod": true
}
```

OLED'de Türkçe karakter sorunu yaşamamak için cihaza giden metin ASCII'ye çevrilir.

## Teknik kararlar

| Konu | Karar | Neden |
| --- | --- | --- |
| Ajan çerçevesi | Yok; düz Python fonksiyonları | Her adım ayrı test edilir, 24 saatte hata ayıklamak kolay |
| Zamanlama | APScheduler, saatte bir + açılışta bir kez (`backend/app/zamanlayici.py`) | Ek altyapı gerektirmez |
| Veritabanı | PostgreSQL/PostGIS (Docker Compose); cihaz günlüğü SQLite'ta kalır | Sera poligonları ve mekânsal sorgular; tek komutla kurulum |
| Dil modeli | Yerel Ollama (`LLM_SAGLAYICI=ollama`) + sabit şablon; bulut API bağlanmadı | İnternet kesilse de demo durmaz |
| Cihaz iletişimi | HTTP, 60 saniyede bir | MQTT'den basit |
| Final günü | Telefon hotspot'u, önbellekte son tahmin, kayıtlı bir çalıştırma | Her şey çökerse kayıt oynatılır |
