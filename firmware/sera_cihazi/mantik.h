// Fıratech sera cihazı: donanımdan bağımsız mantık.
// Bu dosyada Arduino'ya özgü hiçbir şey yoktur; bilgisayarda da derlenip test edilir
// (firmware/test/mantik_test.cpp). Kartta denenemeyen hesaplar burada tutulur.
#pragma once
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define EKRAN_SUTUN 16          // Deneyap OLED, 8x8 yazı tipi: 16 sütun x 8 satır
#define KUYRUK_BOYU 120         // bağlantı yokken biriktirilecek en çok okuma (dakikada 1 → 2 saat)

// millis() yaklaşık 49 günde sıfırlanır; çıkarma işlemi taşmada da doğru sonuç verir.
inline bool sureDoldu(uint32_t simdi, uint32_t once, uint32_t aralik) {
  return (uint32_t)(simdi - once) >= aralik;
}

// Servisin kabul ettiği aralık (backend/app/main.py Okuma): -30…70 °C. Kopuk sensör ya da
// bozuk okuma (NaN, -45, 130 gibi) gönderilmez.
inline bool sicaklikGecerli(float c) {
  return !isnan(c) && c >= -30.0f && c <= 70.0f;
}

inline bool nemGecerli(float yuzde) {
  return !isnan(yuzde) && yuzde >= 0.0f && yuzde <= 100.0f;
}

// Toprak nemi ölçerin ham değerini yüzdeye çevirir. kuruHam: sensör havadayken (kuru) okunan değer,
// islakHam: suya batırılmışken okunan değer (donanim_testi bunları gösterir). Hangi yönün büyük olduğu
// fark etmez. Kalibrasyon yapılmadıysa (iki değer eşit) -1 döner; -1 servise gönderilmez.
inline int toprakYuzde(long ham, long kuruHam, long islakHam) {
  if (kuruHam == islakHam) return -1;
  long y = (ham - kuruHam) * 100L / (islakHam - kuruHam);
  if (y < 0) y = 0;
  if (y > 100) y = 100;
  return (int)y;
}

// Ekran satırı: tam 16 karaktere tamamlar ya da keser; böylece ekranı silmeden üstüne yazılır (titreme olmaz).
// hedef en az EKRAN_SUTUN + 1 bayt olmalı.
inline void satirDoldur(char *hedef, const char *metin) {
  size_t n = metin ? strlen(metin) : 0;
  if (n > EKRAN_SUTUN) n = EKRAN_SUTUN;
  if (n) memcpy(hedef, metin, n);
  for (size_t i = n; i < EKRAN_SUTUN; i++) hedef[i] = ' ';
  hedef[EKRAN_SUTUN] = '\0';
}

// Unix zamanı (UTC, 1970'ten saniye) → "2026-11-14T09:30:00Z". hedef en az 21 bayt.
inline void epochIso(uint32_t epoch, char *hedef) {
  uint32_t gun = epoch / 86400UL, sn = epoch % 86400UL;
  // gün sayısından takvim tarihi (Howard Hinnant, days_from_civil'in tersi)
  int64_t z = (int64_t)gun + 719468;
  int64_t era = (z >= 0 ? z : z - 146096) / 146097;
  unsigned doe = (unsigned)(z - era * 146097);
  unsigned yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
  int y = (int)yoe + (int)era * 400;
  unsigned doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
  unsigned mp = (5 * doy + 2) / 153;
  unsigned d = doy - (153 * mp + 2) / 5 + 1;
  unsigned m = mp < 10 ? mp + 3 : mp - 9;
  if (m <= 2) y += 1;
  char g[48];   // derleyici en kötü durumu hesaplar; geniş ara bellek, sonra tam 20 karakter kopyalanır
  snprintf(g, sizeof g, "%04d-%02u-%02uT%02u:%02u:%02uZ", y, m, d,
           (unsigned)(sn / 3600), (unsigned)(sn % 3600 / 60), (unsigned)(sn % 60));
  memcpy(hedef, g, 20);
  hedef[20] = '\0';
}

// Unix zamanı + saat dilimi farkı (Türkiye: +10800 sn) → "14:32". hedef en az 6 bayt.
inline void saatDakika(uint32_t epoch, long ofsetSn, char *hedef) {
  uint32_t sn = (uint32_t)((int64_t)epoch + ofsetSn) % 86400UL;
  char g[24];
  snprintf(g, sizeof g, "%02u:%02u", (unsigned)(sn / 3600), (unsigned)(sn % 3600 / 60));
  memcpy(hedef, g, 5);
  hedef[5] = '\0';
}

// Geçerli bir saat mi? (2026-01-01'den sonra; saat modülü hiç ayarlanmamışsa 2000 yılını gösterir)
inline bool saatGecerli(uint32_t epoch) {
  return epoch >= 1767225600UL && epoch < 4102444800UL;   // 2026-01-01 … 2100-01-01
}

// Yerel termostat: servisle bağlantı koptuğunda kart, servisin EN SON gönderdiği açılış/kapanış sıcaklıklarıyla
// kendi kararını verir (don gecesi Wi-Fi ya da bilgisayar giderse koruma sürsün). Histerezis servise aittir:
// açılış < kapanış. esikGecerli: servisten en az bir kez eşik alındı mı? Alınmadıysa ya da servis elle kapatma
// yüzünden eşik göndermediyse kart açmaz. Üst güvenlik sınırı (45 °C) ve sensör/düğme kontrolü ayrıca uygulanır.
inline bool yerelTermostat(bool suAnAcik, float ic, float acC, float kapatC, bool esikGecerli) {
  if (!esikGecerli || isnan(ic) || isnan(acC) || isnan(kapatC)) return false;
  if (suAnAcik) return ic < kapatC;     // açıkken kapanış sıcaklığına ulaşınca kapanır
  return ic < acC;                      // kapalıyken açılış sıcaklığının altına inince açılır
}

// Bağlantı yokken biriktirilen okuma (küçük tutulur: 120 okuma ≈ 1,4 KB)
struct KayitliOkuma {
  uint32_t epoch;        // UTC
  int16_t sicaklikX10;   // 23,4 °C → 234
  int8_t nem;            // % ; -1: yok
  int8_t toprak;         // % ; -1: yok
  uint8_t isitici;       // 0/1
};

// Halka kuyruk: dolunca en eski okuma silinir (en yeni veri daha değerlidir).
class OkumaKuyrugu {
 public:
  void ekle(const KayitliOkuma &o) {
    _veri[(_bas + _adet) % KUYRUK_BOYU] = o;
    if (_adet < KUYRUK_BOYU) _adet++;
    else _bas = (_bas + 1) % KUYRUK_BOYU;
  }
  bool bos() const { return _adet == 0; }
  int adet() const { return _adet; }
  const KayitliOkuma &ilk() const { return _veri[_bas]; }
  void cikar() {
    if (_adet == 0) return;
    _bas = (_bas + 1) % KUYRUK_BOYU;
    _adet--;
  }
  void temizle() { _bas = 0; _adet = 0; }

 private:
  KayitliOkuma _veri[KUYRUK_BOYU];
  int _bas = 0;
  int _adet = 0;
};

// Sunucu adresi: "http://192.168.43.120:8000/" → sondaki eğik çizgiler atılır. hedef en az boyut bayt.
inline void adresDuzelt(const char *adres, char *hedef, size_t boyut) {
  if (!boyut) return;
  size_t n = adres ? strlen(adres) : 0;
  while (n && (adres[n - 1] == '/' || adres[n - 1] == ' ')) n--;
  if (n >= boyut) n = boyut - 1;
  if (n) memcpy(hedef, adres, n);
  hedef[n] = '\0';
}
