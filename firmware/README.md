# Sera cihazı (Deneyap Kart 1Av2)

## Kurulum

1. Arduino IDE'ye Deneyap kart paketini ekleyin ve kart olarak **Deneyap Kart 1A v2**'yi seçin.
2. Kütüphane Yöneticisi'nden `ArduinoJson` (sürüm 7) ve kullanılan Deneyap modüllerinin kütüphanelerini kurun (Sıcaklık-Nem, Toprak Nemi, OLED, Gerçek Zamanlı Saat).
3. `sera_cihazi/gizli.h.ornek` dosyasını `gizli.h` adıyla kopyalayın, Wi-Fi ve sunucu adresini yazın.
4. `ayarlar.h` içindeki pin numaralarını kartın pin şemasına göre doldurun.
5. Kodda `TODO(kutuphane)` yazan yerleri, kurulan kütüphanelerin örnek kodlarına bakarak doldurun.

## Akış

Her 60 saniyede: ölç → `POST /okumalar` → `GET /cihaz/durum?cihaz_id=…` → OLED'e yaz, ısıtıcı ve pompayı uygula.

## Cihazı seraya bağlama

Cihaz okumalarının risk hesabına girmesi için `ayarlar.h`'deki `CIHAZ_ID` bir seraya bağlanır (bir kez):

```bash
curl -X POST http://localhost:8000/api/cihazlar -H 'content-type: application/json' \
     -d '{"cihaz_id": "sera-01", "sera_id": 1}'
```

Sonra her okuma o seraya yazılır, okuma anındaki canlı dış hava eklenir ve:
- son 14 günün okumalarından seranın iç−dış sıcaklık farkı öğrenilir; risk dış hava yerine **sera içi tahminle** hesaplanır (ısıtıcı açıkken alınan okumalar öğrenmeye katılmaz),
- iç sıcaklık don eşiğine yaklaşırsa, sıcak eşiğini aşarsa ya da toprak nemi eşiğin altına inerse tahmin beklenmeden Telegram uyarısı gider.

Backend'de `CIHAZ_API_ANAHTARI` tanımlıysa `gizli.h`'ye aynı değeri `CIHAZ_ANAHTARI` olarak yazın.

## Cihaz tarafındaki güvenlik

- Servise 5 dakika ulaşılamazsa ısıtıcı ve pompa kapanır.
- Acil kapatma butonu her şeyi kapatır.
- Pompa tek seferde en fazla 10 saniye çalışır.

Bağlantı şeması ve malzeme listesi: [docs/donanim/malzeme-listesi.md](../docs/donanim/malzeme-listesi.md)
