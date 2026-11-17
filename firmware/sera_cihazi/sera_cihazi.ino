// Fıratech sera cihazı — Deneyap Kart 1A v2 (Arduino IDE)
//
// Ne yapar:
//   • 2 saniyede bir sera içi sıcaklığı, nemi ve toprak nemini okur, OLED ekrana yazar.
//   • 15 saniyede bir okumayı servise gönderir (POST /okumalar) ve servisten komut alır
//     (GET /cihaz/durum): ısıtıcı açık mı kapalı mı, ekranda gösterilecek risk satırları, saat.
//   • Isıtıcıyı (ampuller) röle üzerinden açıp kapatır. Kararı servis verir; kart yalnızca uygular.
//   • Servisin adresini bilmiyorsa ya da adres değiştiyse aynı Wi-Fi'da arayıp bulur ve hatırlar.
//   • Bağlantı kesilirse okumaları saat damgasıyla hafızada biriktirir, bağlantı gelince gönderir.
//
// Güvenlik (servis ne derse desin kartın kendi uyguladığı kurallar):
//   • Servisten 2 dakika yanıt gelmezse kart YEREL TERMOSTATA geçer: servisin en son gönderdiği açılış/kapanış
//     sıcaklıklarıyla ısıtıcıyı kendi açıp kapatır (don gecesi Wi-Fi/bilgisayar giderse koruma sürer). Eşik hiç
//     alınmadıysa ya da panelden "elle kapatma" açıksa ısıtıcı kapalı kalır.
//   • Sıcaklık sensörü okunamıyorsa ısıtıcı kapanır.
//   • Sera içi 45 °C'ye ulaşırsa ısıtıcı kapanır.
//   • Karttaki düğmeye basılınca ısıtıcı kapanır ve yeniden basılana kadar kilitli kalır.
//   • Kart açılırken ve yeniden başlarken röle kapalıdır.
//
// Kurulum adımları: firmware/README.md

#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include <Wire.h>
#include <Preferences.h>
#include <ArduinoJson.h>                       // Kütüphane Yöneticisi: "ArduinoJson" (Benoit Blanchon), sürüm 7
#include <Deneyap_SicaklikNemBasincOlcer.h>    // "Deneyap Sicaklik Nem Basinc Olcer"
#include <Deneyap_ToprakNemiOlcer.h>           // "Deneyap Toprak Nemi Olcer"
#include <Deneyap_OLED.h>                      // "Deneyap OLED Ekran"
#include <Deneyap_GercekZamanliSaat.h>         // "Deneyap Gercek Zamanli Saat"

#include "ayarlar.h"
#include "gizli.h"                             // gizli.h.ornek dosyasını "gizli.h" adıyla kopyalayıp doldurun
#include "mantik.h"
#if ROLE_I2C
#include <Deneyap_Role.h>                      // "Deneyap Role"
#endif

// ---------------------------------------------------------------- I2C adresleri
const uint8_t ADRES_SICAKLIK = 0x44;           // SHT4x (sıcaklık ve nem)
const uint8_t ADRES_TOPRAK = 0x0F;
const uint8_t ADRES_OLED_KUTUPHANE = 0x7A;     // kütüphane bu değeri bekler (gerçek adres 0x3D)
const uint8_t ADRES_OLED = 0x3D;
const uint8_t ADRES_SAAT = 0x6F;               // MCP7940

SHT4x sicaklikSensoru;
SoilMoisture toprakSensoru;
OLED ekran;
RTC saatModulu;
#if ROLE_I2C
Relay roleModulu;
#endif
bool roleVar = false;           // I2C röle modülü bulundu mu
Preferences depo;
static OkumaKuyrugu kuyruk;

// ---------------------------------------------------------------- durum
bool sicaklikVar = false, toprakVar = false, ekranVar = false, saatVar = false;

float icSicaklik = NAN, icNem = NAN;
int toprakNemi = -1;             // yüzde; -1: yok ya da kalibre edilmedi
long toprakHam = -1;
bool olcumGecerli = false;
uint8_t ardArdaSensorHatasi = 0;

bool isiticiIstenen = false;     // servisin son kararı
bool isiticiAcik = false;        // rölenin şu anki durumu
float yerelAcC = NAN, yerelKapatC = NAN;   // servisin en son gönderdiği eşikler (bağlantı koparsa kullanılır)
bool yerelEsikGecerli = false;   // servisten en az bir kez eşik alındı ve elle kapatma kapalı mı
bool yerelModda = false;         // şu an yerel termostatla mı karar veriliyor (ekran için)
bool acilKapali = false;         // düğmeyle kilit
uint32_t pompaBitis = 0;         // 0: çalışmıyor

char sunucu[64] = "";            // "http://192.168.43.120:8000"; boş: henüz bulunamadı
bool servisBagli = false;        // son istek başarılı mı
bool anahtarHatasi = false;      // servis 401 döndürdü
bool cihazBagliDegil = false;    // servis: bu cihaz bir seraya bağlanmamış
uint8_t ardArdaBaglantiHatasi = 0;
char servisSatiri[3][EKRAN_SUTUN + 1] = {"", "", ""};

bool saatBilinen = false;        // servisten en az bir kez saat alındı mı (saat modülü yoksa kullanılır)
uint32_t saatEpoch = 0, saatMillis = 0;

uint32_t sonOlcum = 0, sonGonderim = 0, sonBasarili = 0, sonKayit = 0, sonTarama = 0, sonWifiDeneme = 0;
bool taramaYapildi = false;
bool dugmeOnceki = HIGH;
uint32_t dugmeZamani = 0;
char ekranOnbellek[8][EKRAN_SUTUN + 1];

// ---------------------------------------------------------------- bildirimler (.ino dışı derleyiciler için)
bool i2cVar(uint8_t adres);
void roleYaz(int pin, bool ac);
void isiticiUygula();
void pompaCalistir(int saniye);
uint32_t simdiEpoch();
void saatAyarla(uint32_t sunucuEpoch);
void sensorleriBaslat();
void olc();
void satirYaz(uint8_t satir, const char *metin);
void ekranCiz();
void wifiBaglan(bool bekle);
int httpIstek(const char *taban, const char *yol, const String *govde, String *yanit, uint16_t zamanAsimiMs);
bool sunucuDene(const char *adres);
bool sunucuBul();
bool okumaGonder();
bool durumCek();
void kuyrukGonder();
void kuyrugaEkle();
void dugmeKontrol();

// ---------------------------------------------------------------- donanım
bool i2cVar(uint8_t adres) {
  Wire.beginTransmission(adres);
  return Wire.endTransmission() == 0;
}

// Röleyi sürer. Düşük seviye tetiklemeli kartta "kapalı" durumda pin giriş (boşta) bırakılır: bu kartlar
// 5 V ile çalışır ve 3,3 V'luk "HIGH" bazılarında röleyi tam bıraktırmaz; boşta bırakmak her kartta bıraktırır.
void roleYaz(int pin, bool ac) {
  if (pin < 0) return;
#if ROLE_I2C
  if (pin == PIN_ISITICI) {        // ısıtıcı I2C röle modülünde
    if (roleVar) roleModulu.RelayDrive(ac ? 1 : 0);
    return;
  }
#endif
#if ROLE_TETIK_DUSUK
  if (ac) {
    digitalWrite(pin, LOW);
    pinMode(pin, OUTPUT);
    digitalWrite(pin, LOW);
  } else {
    pinMode(pin, INPUT);
  }
#else
  pinMode(pin, OUTPUT);
  digitalWrite(pin, ac ? HIGH : LOW);
#endif
}

// Isıtıcının gerçekte açık olup olmayacağı. Güvenlik önce: acil düğme, sensör ve 45 °C sınırı her yolu keser.
// Servis tazeyse servisin kararı; bağlantı koptuysa yerel termostat son bilinen eşiklerle karar verir.
void isiticiUygula() {
  bool servisTaze = servisBagli && !sureDoldu(millis(), sonBasarili, SERVIS_ZAMAN_ASIMI_MS);
  bool ac;
  if (acilKapali || !olcumGecerli) {
    ac = false;
    yerelModda = false;
  } else if (servisTaze) {
    ac = isiticiIstenen;
    yerelModda = false;
  } else {
    ac = yerelTermostat(isiticiAcik, icSicaklik, yerelAcC, yerelKapatC, yerelEsikGecerli);
    yerelModda = true;
  }
  if (icSicaklik >= ISITICI_AZAMI_C) ac = false;   // üst güvenlik sınırı her durumda
  if (ac != isiticiAcik) {
    isiticiAcik = ac;
    roleYaz(PIN_ISITICI, ac);
    Serial.printf("[isitici] %s%s\n", ac ? "ACIK" : "kapali", yerelModda ? " (yerel termostat)" : "");
  }
#if ROLE_I2C
  else if (roleVar) roleModulu.RelayDrive(isiticiAcik ? 1 : 0);   // I2C: durumu her ölçümde yinele
#endif
}

void pompaCalistir(int saniye) {
  if (PIN_POMPA < 0 || acilKapali) return;
  if (saniye > POMPA_AZAMI_SN) saniye = POMPA_AZAMI_SN;
  if (saniye <= 0) return;
  roleYaz(PIN_POMPA, true);
  pompaBitis = millis() + (uint32_t)saniye * 1000UL;
  if (pompaBitis == 0) pompaBitis = 1;
}

// ---------------------------------------------------------------- saat
// Saat modülü UTC tutar. Modül yoksa ya da hiç ayarlanmamışsa servisten alınan saat + geçen süre kullanılır.
uint32_t simdiEpoch() {
  if (saatVar) {
    uint32_t e = saatModulu.now().unixtime();
    if (saatGecerli(e)) return e;
  }
  if (saatBilinen) return saatEpoch + (uint32_t)(millis() - saatMillis) / 1000UL;
  return 0;
}

void saatAyarla(uint32_t sunucuEpoch) {
  if (!saatGecerli(sunucuEpoch)) return;
  saatEpoch = sunucuEpoch;
  saatMillis = millis();
  saatBilinen = true;
  if (!saatVar) return;
  uint32_t modul = saatModulu.now().unixtime();
  uint32_t fark = modul > sunucuEpoch ? modul - sunucuEpoch : sunucuEpoch - modul;
  if (!saatGecerli(modul) || fark > 5) {
    saatModulu.adjust(DateTime(sunucuEpoch));
    Serial.println("[saat] saat modulu servis saatine ayarlandi");
  }
}

// ---------------------------------------------------------------- sensörler
void sensorleriBaslat() {
  Wire.begin();
  ekranVar = i2cVar(ADRES_OLED);
  if (ekranVar) {
    ekran.begin(ADRES_OLED_KUTUPHANE);
    ekran.clearDisplay();
  }
  sicaklikVar = i2cVar(ADRES_SICAKLIK) && sicaklikSensoru.begin(ADRES_SICAKLIK);
  saatVar = i2cVar(ADRES_SAAT) && saatModulu.begin();
  if (saatVar && !saatModulu.deviceStatus()) saatModulu.deviceStart();
  toprakVar = i2cVar(ADRES_TOPRAK) && toprakSensoru.begin(ADRES_TOPRAK);
#if ROLE_I2C
  roleVar = i2cVar(ROLE_I2C_ADRES) && roleModulu.begin(ROLE_I2C_ADRES);
  if (roleVar) roleModulu.RelayDrive(0);       // açılışta röle kapalı
  Serial.printf("[i2c] role (I2C 0x%02X): %s\n", ROLE_I2C_ADRES, roleVar ? "var" : "YOK - isitici calismaz!");
#endif
  Serial.printf("[i2c] sicaklik-nem:%s  toprak:%s  ekran:%s  saat:%s\n", sicaklikVar ? "var" : "YOK",
                toprakVar ? "var" : "YOK", ekranVar ? "var" : "YOK", saatVar ? "var" : "YOK");
}

void olc() {
  // Sıcaklık ve nem. Kablo çıkıp takılırsa kendiliğinden yeniden bulunur.
  bool tamam = false;
  if (!sicaklikVar) sicaklikVar = i2cVar(ADRES_SICAKLIK) && sicaklikSensoru.begin(ADRES_SICAKLIK);
  if (sicaklikVar) {
    if (sicaklikSensoru.measure() == SHT4X_STATUS_OK) {
      float t = sicaklikSensoru.TtoDegC();
      float n = sicaklikSensoru.RHtoPercent();
      if (sicaklikGecerli(t)) {
        icSicaklik = t;
        icNem = nemGecerli(n) ? n : NAN;
        tamam = true;
      }
    } else if (!i2cVar(ADRES_SICAKLIK)) {
      sicaklikVar = false;
    }
  }
  if (tamam) {
    ardArdaSensorHatasi = 0;
    olcumGecerli = true;
  } else if (ardArdaSensorHatasi < 255) {
    ardArdaSensorHatasi++;
    if (ardArdaSensorHatasi >= SENSOR_HATA_SINIRI) olcumGecerli = false;
  }

  // Toprak nemi
  toprakVar = i2cVar(ADRES_TOPRAK) && (toprakVar || toprakSensoru.begin(ADRES_TOPRAK));
  if (toprakVar) {
    toprakHam = (long)toprakSensoru.ReadSoilMoisture();
    toprakNemi = toprakYuzde(toprakHam, TOPRAK_KURU_HAM, TOPRAK_ISLAK_HAM);
  } else {
    toprakHam = -1;
    toprakNemi = -1;
  }
}

// ---------------------------------------------------------------- ekran
// Satır yalnızca değiştiyse yazılır; her satır 16 karaktere tamamlandığı için ekran silinmez, titremez.
void satirYaz(uint8_t satir, const char *metin) {
  char s[EKRAN_SUTUN + 1];
  satirDoldur(s, metin);
  if (satir >= 8 || strcmp(s, ekranOnbellek[satir]) == 0) return;
  strcpy(ekranOnbellek[satir], s);
  if (!ekranVar) return;
  ekran.setTextXY(satir, 0);
  ekran.putString(s);
}

void ekranCiz() {
  char s[40];
  char hm[6] = "--:--";
  uint32_t e = simdiEpoch();
  if (e) saatDakika(e, SAAT_DILIMI_SN, hm);
  snprintf(s, sizeof s, "FIRATECH   %s", hm);
  satirYaz(0, s);

  if (olcumGecerli) {
    if (isnan(icNem)) snprintf(s, sizeof s, "Ic %5.1fC", icSicaklik);
    else snprintf(s, sizeof s, "Ic %5.1fC  %%%2.0f", icSicaklik, icNem);
  } else {
    snprintf(s, sizeof s, "Ic sensoru YOK!");
  }
  satirYaz(1, s);

  if (!toprakVar) snprintf(s, sizeof s, "Toprak  yok");
  else if (toprakNemi < 0) snprintf(s, sizeof s, "Toprak ham %ld", toprakHam);
  else snprintf(s, sizeof s, "Toprak    %%%d", toprakNemi);
  satirYaz(2, s);

  if (acilKapali) snprintf(s, sizeof s, "ACIL KAPATMA!");
  else snprintf(s, sizeof s, "Isitici  %s", isiticiAcik ? "ACIK" : "kapali");
  satirYaz(3, s);

  bool servisTaze = servisBagli && !sureDoldu(millis(), sonBasarili, SERVIS_ZAMAN_ASIMI_MS);
  if (WiFi.status() != WL_CONNECTED) snprintf(s, sizeof s, "Wi-Fi yok");
  else if (anahtarHatasi) snprintf(s, sizeof s, "Anahtar hatali!");
  else if (sunucu[0] == '\0') snprintf(s, sizeof s, "Sunucu araniyor");
  else if (!servisTaze) snprintf(s, sizeof s, "Sunucu yok");
  else if (cihazBagliDegil) snprintf(s, sizeof s, "Seraya bagla!");
  else if (!kuyruk.bos()) snprintf(s, sizeof s, "Bagli  bekl.%d", kuyruk.adet());
  else snprintf(s, sizeof s, "Bagli");
  satirYaz(4, s);

  if (servisTaze) {
    for (uint8_t i = 0; i < 3; i++) satirYaz(5 + i, servisSatiri[i]);
  } else if (yerelModda && yerelEsikGecerli) {
    satirYaz(5, "Baglanti yok");
    satirYaz(6, "Yerel termostat");
    char t[40];
    snprintf(t, sizeof t, "Ac %.0f Kapat %.0f", yerelAcC, yerelKapatC);
    satirYaz(7, t);
  } else {
    satirYaz(5, "");
    satirYaz(6, WiFi.status() == WL_CONNECTED ? "Servise ulasilmi" : "Baglanti bekleni");
    satirYaz(7, yerelEsikGecerli ? "Isitici kapali" : "Esik bekleniyor");
  }
}

// ---------------------------------------------------------------- ağ
void wifiBaglan(bool bekle) {
  if (WiFi.status() == WL_CONNECTED) return;
  if (!bekle && !sureDoldu(millis(), sonWifiDeneme, 15000UL)) return;
  sonWifiDeneme = millis();
  Serial.printf("[wifi] baglaniliyor: %s\n", WIFI_ADI);
  WiFi.disconnect();
  WiFi.begin(WIFI_ADI, WIFI_SIFRE);
  if (!bekle) return;
  for (int i = 0; i < 24 && WiFi.status() != WL_CONNECTED; i++) delay(500);   // en çok 12 sn
  if (WiFi.status() == WL_CONNECTED) Serial.printf("[wifi] baglandi, kart adresi: %s\n", WiFi.localIP().toString().c_str());
  else Serial.println("[wifi] baglanamadi (ad/sifre dogru mu, hotspot 2,4 GHz mi?)");
}

// HTTP isteği. govde verilirse POST (JSON), verilmezse GET. HTTP durum kodunu döndürür (bağlantı hatasında < 0).
int httpIstek(const char *taban, const char *yol, const String *govde, String *yanit, uint16_t zamanAsimiMs) {
  if (WiFi.status() != WL_CONNECTED || taban[0] == '\0') return -1;
  // Bulut sunucu (https://...) için şifreli bağlantı; yerel ağdaki bilgisayar (http://...) için düz bağlantı.
  bool guvenli = strncmp(taban, "https://", 8) == 0;
  if (guvenli && zamanAsimiMs < 8000) zamanAsimiMs = 8000;   // TLS el sıkışması kartta 1-3 sn sürer
  WiFiClient duz;
  WiFiClientSecure sifreli;
  if (guvenli) {
#ifdef SUNUCU_KOK_SERTIFIKA
    sifreli.setCACert(SUNUCU_KOK_SERTIFIKA);   // gizli.h'de tanımlıysa sunucunun kimliği de doğrulanır
#else
    sifreli.setInsecure();                     // bağlantı şifreli, ancak sertifika doğrulanmaz (prototip)
#endif
    sifreli.setHandshakeTimeout(zamanAsimiMs / 1000);
  }
  WiFiClient &istemci = guvenli ? static_cast<WiFiClient &>(sifreli) : duz;
  HTTPClient http;
  http.setConnectTimeout(zamanAsimiMs);
  http.setTimeout(zamanAsimiMs);
  http.setReuse(false);
  if (!http.begin(istemci, String(taban) + yol)) return -1;
  if (strlen(CIHAZ_ANAHTARI) > 0) http.addHeader("X-Cihaz-Anahtari", CIHAZ_ANAHTARI);
  int kod;
  if (govde) {
    http.addHeader("Content-Type", "application/json");
    kod = http.POST(*govde);
  } else {
    kod = http.GET();
  }
  if (yanit && kod > 0) *yanit = http.getString();
  http.end();
  return kod;
}

// Verilen adreste bizim servis mi çalışıyor? (/api/saglik anahtar istemez)
bool sunucuDene(const char *adres) {
  String yanit;
  int kod = httpIstek(adres, "/api/saglik", nullptr, &yanit, 2500);
  return kod == 200 && yanit.indexOf("\"durum\"") >= 0;
}

// Servisi bulur: 1) gizli.h'deki SUNUCU, 2) daha önce bulunup hatırlanan adres, 3) aynı Wi-Fi'ı tarama.
// Tarama en çok ~35 saniye sürer; bu sırada güvenlik zaman aşımı işlemeye devam eder.
bool sunucuBul() {
  if (WiFi.status() != WL_CONNECTED) return false;
  char aday[64];

  adresDuzelt(SUNUCU, aday, sizeof aday);
  if (aday[0] && sunucuDene(aday)) {
    strcpy(sunucu, aday);
    Serial.printf("[sunucu] gizli.h adresi calisiyor: %s\n", sunucu);
    return true;
  }
  if (strncmp(aday, "https://", 8) == 0) {   // bulut adresi verilmiş: yerel bilgisayara/taramaya düşme
    Serial.printf("[sunucu] bulut sunucusuna ulasilamadi: %s (internet var mi?)\n", aday);
    return false;
  }
  String kayitli = depo.getString("sunucu", "");
  adresDuzelt(kayitli.c_str(), aday, sizeof aday);
  if (aday[0] && sunucuDene(aday)) {
    strcpy(sunucu, aday);
    Serial.printf("[sunucu] hatirlanan adres calisiyor: %s\n", sunucu);
    return true;
  }

  Serial.println("[sunucu] ag taraniyor (8000 numarali kapi)...");
  satirYaz(4, "Sunucu araniyor");
  IPAddress ben = WiFi.localIP();
  for (int i = 1; i <= 254; i++) {
    if (i == ben[3]) continue;
    if (sureDoldu(millis(), sonBasarili, SERVIS_ZAMAN_ASIMI_MS)) isiticiUygula();   // tarama sürerken de güvenlik
    dugmeKontrol();
    IPAddress ip(ben[0], ben[1], ben[2], i);
    WiFiClient deneme;
    bool acik = deneme.connect(ip, SUNUCU_PORT, 120);
    deneme.stop();
    if (!acik) continue;
    snprintf(aday, sizeof aday, "http://%u.%u.%u.%u:%u", ip[0], ip[1], ip[2], ip[3], (unsigned)SUNUCU_PORT);
    if (sunucuDene(aday)) {
      strcpy(sunucu, aday);
      depo.putString("sunucu", sunucu);
      Serial.printf("[sunucu] bulundu ve kaydedildi: %s\n", sunucu);
      return true;
    }
  }
  Serial.println("[sunucu] bulunamadi. Bilgisayar ayni Wi-Fi'da mi, Docker calisiyor mu, guvenlik duvari 8000'e izin veriyor mu?");
  return false;
}

// Şimdiki okumayı gönderir. Servis 200 döndürürse true.
bool okumaGonder() {
  JsonDocument doc;
  doc["cihaz_id"] = CIHAZ_ID;
  doc["ic_sicaklik_c"] = round(icSicaklik * 10.0f) / 10.0;
  if (!isnan(icNem)) doc["ic_nem_yuzde"] = round(icNem);
  if (toprakNemi >= 0) doc["toprak_nemi_yuzde"] = toprakNemi;     // kalibre edilmediyse hiç gönderilmez
  doc["isitici_acik"] = isiticiAcik;
  doc["pompa_acik"] = pompaBitis != 0;
  String govde, yanit;
  serializeJson(doc, govde);
  int kod = httpIstek(sunucu, "/okumalar", &govde, &yanit, 4000);
  anahtarHatasi = (kod == 401);
  if (kod == 200) {
    cihazBagliDegil = yanit.indexOf("bir seraya ba") >= 0;      // servis: "cihaz bir seraya bağlı değil"
    return true;
  }
  Serial.printf("[servis] okuma gonderilemedi, kod %d %s\n", kod,
                kod == 401 ? "(gizli.h'deki CIHAZ_ANAHTARI .env ile ayni degil)" : kod == 422 ? "(okuma reddedildi)" : "");
  return false;
}

// Servisten komutu alır: ısıtıcı, pompa, ekran satırları, saat.
bool durumCek() {
  String yanit;
  int kod = httpIstek(sunucu, "/cihaz/durum?cihaz_id=" CIHAZ_ID, nullptr, &yanit, 4000);
  anahtarHatasi = (kod == 401);
  if (kod != 200) {
    Serial.printf("[servis] durum alinamadi, kod %d\n", kod);
    return false;
  }
  JsonDocument doc;
  if (deserializeJson(doc, yanit)) {
    Serial.println("[servis] yanit okunamadi");
    return false;
  }
  const char *istek = doc["isitici"] | "kapali";
  isiticiIstenen = strcmp(istek, "acik") == 0;
  for (uint8_t i = 0; i < 3; i++) {
    const char *satir = doc["ekran"][i] | "";
    satirDoldur(servisSatiri[i], satir);
  }
  saatAyarla(doc["saat"] | 0UL);
  pompaCalistir(doc["pompa_sn"] | 0);
  // Yerel termostat için açılış/kapanış eşikleri. null (elle kapatma ya da veri yok) → yerelde de açma.
  if (doc["isitici_ac_c"].is<float>() && doc["isitici_kapat_c"].is<float>()) {
    float yeniAc = doc["isitici_ac_c"], yeniKapat = doc["isitici_kapat_c"];
    if (yeniAc != yerelAcC || yeniKapat != yerelKapatC || !yerelEsikGecerli) {
      yerelAcC = yeniAc;
      yerelKapatC = yeniKapat;
      depo.putFloat("ac", yerelAcC);
      depo.putFloat("kapat", yerelKapatC);
    }
    yerelEsikGecerli = true;
  } else {
    // Servis eşik göndermedi (elle kapatma ya da veri yok): yerelde açma, ayrıca saklanan eşikleri de sil.
    // Böylece elle kapatma açıkken bağlantı kopup kart yeniden başlarsa eski eşiklerle ısıtıcı açılmaz.
    yerelEsikGecerli = false;
    yerelAcC = NAN;
    yerelKapatC = NAN;
    depo.remove("ac");
    depo.remove("kapat");
  }
  return true;
}

// Bağlantı yokken biriktirilen okumaları gönderir (her seferinde en çok 5 tane; ana döngüyü tıkamasın).
void kuyrukGonder() {
  for (uint8_t i = 0; i < 5 && !kuyruk.bos(); i++) {
    const KayitliOkuma &o = kuyruk.ilk();
    char zaman[21];
    epochIso(o.epoch, zaman);
    JsonDocument doc;
    doc["cihaz_id"] = CIHAZ_ID;
    doc["zaman"] = zaman;
    doc["ic_sicaklik_c"] = o.sicaklikX10 / 10.0;
    if (o.nem >= 0) doc["ic_nem_yuzde"] = o.nem;
    if (o.toprak >= 0) doc["toprak_nemi_yuzde"] = o.toprak;
    doc["isitici_acik"] = o.isitici != 0;
    String govde;
    serializeJson(doc, govde);
    int kod = httpIstek(sunucu, "/api/sensor/okuma", &govde, nullptr, 4000);
    if (kod == 201 || kod == 422) kuyruk.cikar();            // 422: servis bu okumayı kabul etmiyor; atla
    else if (kod == 404) { kuyruk.temizle(); return; }       // cihaz bir seraya bağlı değil: saklamanın anlamı yok
    else return;                                             // bağlantı sorunu: sonra yeniden denenir
  }
}

// Bağlantı yokken şimdiki okumayı hafızaya yazar (saat biliniyorsa; saatsiz okuma işe yaramaz).
void kuyrugaEkle() {
  uint32_t e = simdiEpoch();
  if (!e || !olcumGecerli) return;
  KayitliOkuma o;
  o.epoch = e;
  o.sicaklikX10 = (int16_t)lroundf(icSicaklik * 10.0f);
  o.nem = isnan(icNem) ? -1 : (int8_t)lroundf(icNem);
  o.toprak = (int8_t)toprakNemi;
  o.isitici = isiticiAcik ? 1 : 0;
  kuyruk.ekle(o);
}

// ---------------------------------------------------------------- düğme
void dugmeKontrol() {
  bool simdi = digitalRead(PIN_ACIL_BUTON);
  if (simdi == LOW && dugmeOnceki == HIGH && sureDoldu(millis(), dugmeZamani, 300UL)) {
    dugmeZamani = millis();
    acilKapali = !acilKapali;
    Serial.printf("[dugme] acil kapatma %s\n", acilKapali ? "ACIK: isitici kilitli" : "kaldirildi");
    if (acilKapali && PIN_POMPA >= 0) { roleYaz(PIN_POMPA, false); pompaBitis = 0; }
    isiticiUygula();
    ekranCiz();
  }
  dugmeOnceki = simdi;
}

// ---------------------------------------------------------------- ana program
void setup() {
  roleYaz(PIN_ISITICI, false);                 // ilk iş: röleler kapalı
  roleYaz(PIN_POMPA, false);
  pinMode(PIN_ACIL_BUTON, INPUT_PULLUP);
  Serial.begin(115200);
  delay(300);
  Serial.println("\n=== Firatech sera cihazi: " CIHAZ_ID " ===");
  for (uint8_t i = 0; i < 8; i++) ekranOnbellek[i][0] = '\0';
  depo.begin("firatech", false);
  // Bağlantı kesikken yeniden başlarsa en son eşikleri hatırla (koruma sürsün)
  yerelAcC = depo.getFloat("ac", NAN);
  yerelKapatC = depo.getFloat("kapat", NAN);
  yerelEsikGecerli = !isnan(yerelAcC) && !isnan(yerelKapatC);

  sensorleriBaslat();
  satirYaz(0, "FIRATECH");
  satirYaz(2, "Wi-Fi'a");
  satirYaz(3, "baglaniyor...");

  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  wifiBaglan(true);
  satirYaz(2, "");
  satirYaz(3, "");
  if (WiFi.status() == WL_CONNECTED) {
    sunucuBul();
    taramaYapildi = true;
  }
  uint32_t simdi = millis();
  sonTarama = simdi;
  sonBasarili = simdi - SERVIS_ZAMAN_ASIMI_MS;        // servisle konuşulana kadar "taze" sayılmaz
  sonGonderim = simdi - GONDERIM_ARALIGI_MS;          // ilk gönderim hemen
  sonOlcum = simdi - OLCUM_ARALIGI_MS;
  sonKayit = simdi;
}

void loop() {
  uint32_t simdi = millis();
  dugmeKontrol();

  if (pompaBitis && (int32_t)(simdi - pompaBitis) >= 0) {
    roleYaz(PIN_POMPA, false);
    pompaBitis = 0;
  }

  if (sureDoldu(simdi, sonOlcum, OLCUM_ARALIGI_MS)) {
    sonOlcum = simdi;
    olc();
    isiticiUygula();
    ekranCiz();
  }

  if (sureDoldu(simdi, sonGonderim, GONDERIM_ARALIGI_MS)) {
    sonGonderim = simdi;
    wifiBaglan(false);
    bool tamam = false;
    if (WiFi.status() == WL_CONNECTED) {
      bool aranmali = sunucu[0] == '\0' || ardArdaBaglantiHatasi >= TARAMA_ICIN_HATA;
      if (aranmali && (!taramaYapildi || sureDoldu(millis(), sonTarama, TARAMA_ARALIGI_MS))) {
        taramaYapildi = true;
        if (sunucuBul()) ardArdaBaglantiHatasi = 0;
        sonTarama = millis();
      }
      if (sunucu[0] != '\0') {
        // Sensör bozuksa okuma gönderilmez ama komut yine alınır (ekran ve saat güncel kalsın);
        // servis taze okuma görmediği için ısıtıcıyı zaten kapatır.
        tamam = (olcumGecerli ? okumaGonder() : true) && durumCek();
      }
    }
    if (tamam) {
      servisBagli = true;
      sonBasarili = millis();
      ardArdaBaglantiHatasi = 0;
      kuyrukGonder();
    } else {
      servisBagli = false;
      if (ardArdaBaglantiHatasi < 255) ardArdaBaglantiHatasi++;
    }
    isiticiUygula();
    ekranCiz();
    Serial.printf("[durum] ic=%.1fC nem=%.0f toprak=%d (ham %ld) isitici=%s servis=%s bekleyen=%d\n", icSicaklik, icNem,
                  toprakNemi, toprakHam, isiticiAcik ? "ACIK" : "kapali", tamam ? "bagli" : "YOK", kuyruk.adet());
  }

  // Bağlantı yokken dakikada bir okuma hafızaya yazılır
  if (!servisBagli && sureDoldu(simdi, sonKayit, KAYIT_ARALIGI_MS)) {
    sonKayit = simdi;
    kuyrugaEkle();
  }
  if (servisBagli) sonKayit = simdi;

  // Servisten uzun süre yanıt yoksa ısıtıcı kapanır (isiticiUygula içinde denetlenir)
  if (isiticiAcik && sureDoldu(simdi, sonBasarili, SERVIS_ZAMAN_ASIMI_MS)) {
    isiticiUygula();
    ekranCiz();
  }
  delay(20);
}
