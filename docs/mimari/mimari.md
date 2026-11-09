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

## Otomatik aksiyon kuralları

Otomatik kararları dil modeli değil, aşağıdaki kurallar verir.

**Isıtma (don riski):**
- Isıtıcı yalnızca şu koşulların hepsi sağlanırsa açılır: risk penceresinin içindeyiz, güven yüksek, otomatik mod açık **ya da** sera içi sensör sıcaklığı ürün eşiğinin altına düşmüş.
- Sensör ölçümü eşik + 2°C'nin üstüne çıkınca ısıtıcı kapanır (açıp kapanmayı önleyen histerezis).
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
| `POST /mod` | Otomatik modu açar/kapatır, elle kapatma |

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
| Zamanlama | APScheduler, saatte bir | Ek altyapı gerektirmez |
| Veritabanı | Finalde SQLite, sonrasında PostgreSQL/PostGIS | Kurulum yok |
| Dil modeli | Bulut API + yerel yedek (Ollama) + sabit şablon | İnternet kesilse de demo durmaz |
| Cihaz iletişimi | HTTP, 60 saniyede bir | MQTT'den basit |
| Final günü | Telefon hotspot'u, önbellekte son tahmin, kayıtlı bir çalıştırma | Her şey çökerse kayıt oynatılır |
