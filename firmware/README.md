# Sera cihazı (Deneyap Kart 1Av2)

## Kurulum

1. Arduino IDE'ye Deneyap kart paketini ekleyin ve kart olarak **Deneyap Kart 1A v2**'yi seçin.
2. Kütüphane Yöneticisi'nden `ArduinoJson` (sürüm 7) ve kullanılan Deneyap modüllerinin kütüphanelerini kurun (Sıcaklık-Nem, Toprak Nemi, OLED, Gerçek Zamanlı Saat).
3. `sera_cihazi/gizli.h.ornek` dosyasını `gizli.h` adıyla kopyalayın, Wi-Fi ve sunucu adresini yazın.
4. `ayarlar.h` içindeki pin numaralarını kartın pin şemasına göre doldurun.
5. Kodda `TODO(kutuphane)` yazan yerleri, kurulan kütüphanelerin örnek kodlarına bakarak doldurun.

## Akış

Her 60 saniyede: ölç → `POST /okumalar` → `GET /cihaz/durum` → OLED'e yaz, ısıtıcı ve pompayı uygula.

## Cihaz tarafındaki güvenlik

- Servise 5 dakika ulaşılamazsa ısıtıcı ve pompa kapanır.
- Acil kapatma butonu her şeyi kapatır.
- Pompa tek seferde en fazla 10 saniye çalışır.

Bağlantı şeması ve malzeme listesi: [docs/donanim/malzeme-listesi.md](../docs/donanim/malzeme-listesi.md)
