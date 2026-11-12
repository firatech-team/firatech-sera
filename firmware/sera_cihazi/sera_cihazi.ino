// Fıratech sera cihazı - Deneyap Kart 1Av2 (Arduino IDE)
//
// Görevi: 60 saniyede bir sensörleri okuyup servise göndermek, servisten durumu çekip
// OLED'e yazmak ve ısıtıcı/pompayı MOSFET üzerinden sürmek.
//
// Güvenlik kuralları cihaz tarafında da uygulanır:
//  - Servise 5 dakika ulaşılamazsa ısıtıcı ve pompa kapanır.
//  - Acil kapatma butonuna basılırsa her şey kapanır.
//  - Pompa tek seferde en fazla POMPA_AZAMI_SN saniye çalışır.
//
// Sensör ve OLED kütüphaneleri: Arduino IDE > Kütüphane Yöneticisi'nde "Deneyap" diye aratıp
// Sıcaklık-Nem, Toprak Nemi, OLED ve Gerçek Zamanlı Saat kütüphanelerini kurun.
// Aşağıdaki "TODO(kutuphane)" satırları, kurulan kütüphanenin örnek koduna göre doldurulacak.

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>   // Kütüphane Yöneticisi: "ArduinoJson" (Benoit Blanchon)
#include "ayarlar.h"
#include "gizli.h"         // gizli.h.ornek dosyasını kopyalayıp doldurun; repoya eklenmez

unsigned long sonGonderim = 0;
unsigned long sonBasariliIletisim = 0;
unsigned long pompaBitis = 0;
bool isiticiAcik = false;

struct Olcum { float icSicaklik; float icNem; int toprakNemi; bool gecerli; };

// ---------- Sensörler ----------
void sensorleriBaslat() {
  // TODO(kutuphane): sıcaklık-nem sensörü, toprak nemi ölçer, OLED ve saat modülünü başlat
}

Olcum olc() {
  Olcum o = {NAN, NAN, -1, false};
  // TODO(kutuphane): o.icSicaklik = ...; o.icNem = ...;
  // TODO(kutuphane): o.toprakNemi = ...;  // yüzdeye çevrilmiş değer (0-100)
  o.gecerli = !isnan(o.icSicaklik);
  return o;
}

void oledYaz(const char* s1, const char* s2, const char* s3) {
  // TODO(kutuphane): ekranı temizle, üç satırı büyük ve okunur yaz
  Serial.printf("[OLED] %s | %s | %s\n", s1, s2, s3);
}

// ---------- Çıkışlar ----------
void isitici(bool ac) {
  isiticiAcik = ac;
  digitalWrite(PIN_ISITICI, ac ? HIGH : LOW);
}

void pompaCalistir(int saniye) {
  saniye = min(saniye, POMPA_AZAMI_SN);
  if (saniye <= 0) return;
  digitalWrite(PIN_POMPA, HIGH);
  pompaBitis = millis() + (unsigned long)saniye * 1000UL;
}

void hepsiniKapat() {
  isitici(false);
  digitalWrite(PIN_POMPA, LOW);
  pompaBitis = 0;
}

// ---------- Ağ ----------
void wifiBaglan() {
  if (WiFi.status() == WL_CONNECTED) return;
  WiFi.begin(WIFI_ADI, WIFI_SIFRE);
  for (int i = 0; i < 20 && WiFi.status() != WL_CONNECTED; i++) delay(500);
}

bool okumaGonder(const Olcum& o) {
  HTTPClient http;
  http.begin(String(SUNUCU) + "/okumalar");
  http.addHeader("Content-Type", "application/json");
#ifdef CIHAZ_ANAHTARI
  http.addHeader("X-Cihaz-Anahtari", CIHAZ_ANAHTARI);
#endif
  JsonDocument doc;
  doc["cihaz_id"] = CIHAZ_ID;
  doc["ic_sicaklik_c"] = o.icSicaklik;
  doc["ic_nem_yuzde"] = o.icNem;
  if (o.toprakNemi >= 0 && o.toprakNemi <= 100) {   // okunamadıysa (-1) hiç gönderilmez; servis "kuru" saymaz
    doc["toprak_nemi_yuzde"] = o.toprakNemi;
  }
  doc["isitici_acik"] = isiticiAcik;
  doc["pompa_acik"] = pompaBitis > millis();
  String govde; serializeJson(doc, govde);
  int kod = http.POST(govde);
  http.end();
  return kod == 200;
}

bool durumCekVeUygula() {
  HTTPClient http;
  // cihaz_id ile servis, bu cihazın bağlı olduğu seranın (POST /api/cihazlar) riskine göre karar verir
  http.begin(String(SUNUCU) + "/cihaz/durum?cihaz_id=" + CIHAZ_ID);
#ifdef CIHAZ_ANAHTARI
  http.addHeader("X-Cihaz-Anahtari", CIHAZ_ANAHTARI);
#endif
  int kod = http.GET();
  if (kod != 200) { http.end(); return false; }
  JsonDocument doc;
  DeserializationError hata = deserializeJson(doc, http.getString());
  http.end();
  if (hata) return false;
  oledYaz(doc["oled"][0] | "", doc["oled"][1] | "", doc["oled"][2] | "");
  isitici(String((const char*)(doc["isitici"] | "kapali")) == "acik");
  pompaCalistir(doc["pompa_sn"] | 0);
  return true;
}

// ---------- Ana döngü ----------
void setup() {
  Serial.begin(115200);
  pinMode(PIN_ISITICI, OUTPUT);
  pinMode(PIN_POMPA, OUTPUT);
  pinMode(PIN_ACIL_BUTON, INPUT_PULLUP);
  hepsiniKapat();
  sensorleriBaslat();
  oledYaz("Firatech", "Baglaniyor...", "");
  wifiBaglan();
  sonBasariliIletisim = millis();
}

void loop() {
  if (digitalRead(PIN_ACIL_BUTON) == LOW) {   // acil kapatma
    hepsiniKapat();
    oledYaz("ACIL KAPATMA", "Isitici/pompa kapali", "");
    delay(500);
    return;
  }
  if (pompaBitis && millis() > pompaBitis) { digitalWrite(PIN_POMPA, LOW); pompaBitis = 0; }

  if (millis() - sonGonderim >= GONDERIM_ARALIGI_MS) {
    sonGonderim = millis();
    wifiBaglan();
    Olcum o = olc();
    bool tamam = WiFi.status() == WL_CONNECTED && o.gecerli && okumaGonder(o) && durumCekVeUygula();
    if (tamam) sonBasariliIletisim = millis();
    // TODO: bağlantı yokken ölçümleri saat modülünün zaman damgasıyla hafızada biriktir, sonra toplu gönder
  }
  if (millis() - sonBasariliIletisim > SERVIS_ZAMAN_ASIMI_MS) {
    hepsiniKapat();
    oledYaz("Servise ulasilamiyor", "Isitici/pompa kapali", "");
  }
}
