// Fıratech donanım testi — Deneyap Kart 1A v2 (Arduino IDE)
//
// Asıl programı (sera_cihazi) yüklemeden ÖNCE bunu yükleyin. Wi-Fi ve sunucu gerektirmez.
// Seri Port Ekranı'nı açın (Araçlar > Seri Port Ekranı, 115200 baud). Program şunları yapar:
//   1) Takılı parçaları bulur: sıcaklık-nem, toprak nemi, ekran, saat. "YOK" yazan parçanın kablosunu kontrol edin.
//   2) Röleyi dener. Önce A adımı (3 sn), sonra B adımı (3 sn):
//        Tık sesi / ampulün yanması A adımında olduysa  → ayarlar.h: ROLE_TETIK_DUSUK 1   (varsayılan)
//        B adımında olduysa                              → ayarlar.h: ROLE_TETIK_DUSUK 0
//        İkisinde de olmadıysa                           → kablolar: röle VCC→5V, GND→GND, IN→D0
//      Karttaki düğmeye (GPKEY) her basışta röle testi yinelenir.
//   3) 2 saniyede bir ölçümleri yazar. "Toprak ham" sayısını iki durumda not edin:
//        sensör havada ve kuruyken → ayarlar.h: TOPRAK_KURU_HAM
//        sensör bir bardak suya (çizgiye kadar) batıkken → ayarlar.h: TOPRAK_ISLAK_HAM

#include <Arduino.h>
#include <Wire.h>
#include <Deneyap_SicaklikNemBasincOlcer.h>
#include <Deneyap_ToprakNemiOlcer.h>
#include <Deneyap_OLED.h>
#include <Deneyap_GercekZamanliSaat.h>

const int PIN_ROLE = D0;          // sera_cihazi/ayarlar.h içindeki PIN_ISITICI ile aynı olmalı
const int PIN_DUGME = GPKEY;

const uint8_t ADRES_SICAKLIK = 0x44, ADRES_TOPRAK = 0x0F, ADRES_OLED = 0x3D, ADRES_OLED_KUTUPHANE = 0x7A, ADRES_SAAT = 0x6F;

SHT4x sicaklikSensoru;
SoilMoisture toprakSensoru;
OLED ekran;
RTC saatModulu;
bool sicaklikVar = false, toprakVar = false, ekranVar = false, saatVar = false;
bool dugmeOnceki = HIGH;
uint32_t sonOlcum = 0;

bool i2cVar(uint8_t adres) {
  Wire.beginTransmission(adres);
  return Wire.endTransmission() == 0;
}

void satir(uint8_t no, const char *metin) {
  char s[17];
  snprintf(s, sizeof s, "%-16.16s", metin);
  if (!ekranVar) return;
  ekran.setTextXY(no, 0);
  ekran.putString(s);
}

void roleBirak() { pinMode(PIN_ROLE, INPUT); }      // boşta: iki tür röle kartında da "kapalı"

void roleTesti() {
  Serial.println("\n--- ROLE TESTI ---");
  Serial.println("A adimi (3 sn): pin GND'ye cekildi. Tik sesi / ampul yandi mi?");
  satir(5, "ROLE: A adimi");
  digitalWrite(PIN_ROLE, LOW);
  pinMode(PIN_ROLE, OUTPUT);
  digitalWrite(PIN_ROLE, LOW);
  delay(3000);
  roleBirak();
  Serial.println("   (ara, 2 sn: role kapali olmali)");
  satir(5, "ROLE: kapali");
  delay(2000);
  Serial.println("B adimi (3 sn): pin 3,3 V yapildi. Tik sesi / ampul yandi mi?");
  satir(5, "ROLE: B adimi");
  pinMode(PIN_ROLE, OUTPUT);
  digitalWrite(PIN_ROLE, HIGH);
  delay(3000);
  roleBirak();
  satir(5, "ROLE: kapali");
  Serial.println("Sonuc: A'da calistiysa ROLE_TETIK_DUSUK 1, B'de calistiysa 0. Dugmeye basinca test yinelenir.\n");
}

void setup() {
  roleBirak();
  pinMode(PIN_DUGME, INPUT_PULLUP);
  Serial.begin(115200);
  delay(500);
  Serial.println("\n=== Firatech donanim testi ===");
  Wire.begin();

  Serial.println("I2C taramasi:");
  int bulunan = 0;
  for (uint8_t a = 1; a < 127; a++) {
    if (!i2cVar(a)) continue;
    bulunan++;
    const char *ad = a == ADRES_SICAKLIK ? "sicaklik-nem (SHT4x)" : a == ADRES_TOPRAK ? "toprak nemi" : a == ADRES_OLED ? "OLED ekran"
                     : a == ADRES_SAAT ? "gercek zamanli saat" : a == 0x76 ? "barometre (kullanilmiyor)" : a == 0x0C ? "role (Deneyap I2C)" : "bilinmeyen";
    Serial.printf("  0x%02X  %s\n", a, ad);
  }
  if (!bulunan) Serial.println("  Hicbir parca bulunamadi: I2C kablosu kartin I2C soketine takili mi?");

  ekranVar = i2cVar(ADRES_OLED);
  if (ekranVar) { ekran.begin(ADRES_OLED_KUTUPHANE); ekran.clearDisplay(); }
  sicaklikVar = i2cVar(ADRES_SICAKLIK) && sicaklikSensoru.begin(ADRES_SICAKLIK);
  toprakVar = i2cVar(ADRES_TOPRAK) && toprakSensoru.begin(ADRES_TOPRAK);
  saatVar = i2cVar(ADRES_SAAT) && saatModulu.begin();
  if (saatVar && !saatModulu.deviceStatus()) saatModulu.deviceStart();
  Serial.printf("Ozet: sicaklik-nem:%s  toprak:%s  ekran:%s  saat:%s\n", sicaklikVar ? "VAR" : "YOK", toprakVar ? "VAR" : "YOK",
                ekranVar ? "VAR" : "YOK", saatVar ? "VAR" : "YOK");
  satir(0, "DONANIM TESTI");
  roleTesti();
}

void loop() {
  bool dugme = digitalRead(PIN_DUGME);
  if (dugme == LOW && dugmeOnceki == HIGH) { delay(50); roleTesti(); }
  dugmeOnceki = dugme;

  if (millis() - sonOlcum < 2000) { delay(20); return; }
  sonOlcum = millis();
  char s[40];

  if (sicaklikVar && sicaklikSensoru.measure() == SHT4X_STATUS_OK) {
    float t = sicaklikSensoru.TtoDegC(), n = sicaklikSensoru.RHtoPercent();
    Serial.printf("Sicaklik %.1f C   Nem %%%.0f   ", t, n);
    snprintf(s, sizeof s, "Ic %5.1fC  %%%2.0f", t, n);
  } else {
    Serial.print("Sicaklik-nem OKUNAMADI   ");
    snprintf(s, sizeof s, "Sicaklik YOK!");
  }
  satir(1, s);

  if (toprakVar) {
    long ham = (long)toprakSensoru.ReadSoilMoisture();
    Serial.printf("Toprak ham %ld   ", ham);
    snprintf(s, sizeof s, "Toprak ham %ld", ham);
  } else {
    Serial.print("Toprak YOK   ");
    snprintf(s, sizeof s, "Toprak YOK");
  }
  satir(2, s);

  if (saatVar) {
    DateTime z = saatModulu.now();
    Serial.printf("Saat modulu %04d-%02d-%02d %02d:%02d (ilk kez yanlis olabilir; asil program ayarlar)\n", z.year(), z.month(),
                  z.day(), z.hour(), z.minute());
    snprintf(s, sizeof s, "Saat %02d:%02d", z.hour(), z.minute());
  } else {
    Serial.println("Saat modulu YOK");
    snprintf(s, sizeof s, "Saat YOK");
  }
  satir(3, s);
}
