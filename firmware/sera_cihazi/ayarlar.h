// Fıratech sera cihazı ayarları (Deneyap Kart 1A v2).
// Wi-Fi adı, şifresi ve cihaz anahtarı burada DEĞİL, gizli.h dosyasındadır.
#pragma once

// ---------------------------------------------------------------- bağlantılar
// Sensörler, ekran ve saat modülü kartın I2C soketine kabloyla zincirleme takılır; pin seçmek gerekmez.
//
// Röle modülü (mavi, 5 V, tek kanal):
//   Röle VCC → kartın 5V pini      Röle GND → kartın GND pini      Röle IN → kartın D0 pini
// Ampul devresi (düşük voltaj, 5–12 V): güç kaynağının (+) ucu → röle COM; röle NO → ampulün (+) ucu;
//   ampulün (−) ucu → güç kaynağının (−) ucu. NC ucu boş kalır.
const int PIN_ISITICI = D0;

// Deneyap Röle modülü (I2C'li, kare Deneyap kartı) kullanılıyorsa 1 yapın: röle diğer modüller gibi I2C zincirine
// kabloyla takılır, jumper kablo gerekmez; PIN_ISITICI ve ROLE_TETIK_DUSUK kullanılmaz.
// Kütüphane Yöneticisi: "Deneyap Role". Mavi, pinli (5 V) röle kartı kullanılıyorsa 0 yapın.
#define ROLE_I2C 1
const uint8_t ROLE_I2C_ADRES = 0x0C;   // modülün varsayılan adresi

// Bu röle kartlarının çoğu "düşük seviye tetiklemeli"dir: IN ucu GND'ye çekilince röle çeker.
// donanim_testi "A adımında" tık sesi geldiyse 1, "B adımında" geldiyse 0 yazın.
#define ROLE_TETIK_DUSUK 1

// Su pompası yok: -1. İleride ikinci bir röleyle pompa bağlanırsa pin adını yazın (ör. D1).
const int PIN_POMPA = -1;
const int POMPA_AZAMI_SN = 10;

// Acil kapatma: kartın üzerindeki düğme (GPKEY). Bir kez basınca ısıtıcı kapanır ve kilitlenir,
// bir kez daha basınca kilit açılır. Açılırken basılı TUTMAYIN (kart yükleme moduna girer).
const int PIN_ACIL_BUTON = GPKEY;

// ---------------------------------------------------------------- kimlik
// Panelde "Cihaz bağla" bölümüne yazılan adla aynı olmalı (harf, rakam, tire).
#define CIHAZ_ID "sera-01"

// ---------------------------------------------------------------- toprak nemi kalibrasyonu
// donanim_testi ya da ekrandaki "Toprak ham" satırından okuyun:
//   KURU : sensör havada, kupkuruyken görünen sayı       ISLAK: sensör suya / ıslak toprağa batıkken görünen sayı
// İkisi de 0 kaldıkça toprak nemi servise gönderilmez (yanlış "kuru" uyarısı gitmesin), ekranda ham değer görünür.
const long TOPRAK_KURU_HAM = 850;
const long TOPRAK_ISLAK_HAM = 465;

// ---------------------------------------------------------------- zamanlama
const uint32_t OLCUM_ARALIGI_MS = 2000UL;         // sensör okuma ve ekran yenileme
const uint32_t GONDERIM_ARALIGI_MS = 10000UL;     // servise gönderme ve komut alma
const uint32_t SERVIS_ZAMAN_ASIMI_MS = 120000UL;  // servisten bu kadar süre yanıt gelmezse YEREL TERMOSTATA geçilir
const uint32_t KAYIT_ARALIGI_MS = 60000UL;        // bağlantı yokken hafızaya yazma sıklığı
const uint32_t TARAMA_ARALIGI_MS = 90000UL;       // sunucu bulunamazsa ağ taramasını yineleme sıklığı
const uint8_t TARAMA_ICIN_HATA = 3;               // art arda bu kadar başarısız istekten sonra sunucu yeniden aranır

// ---------------------------------------------------------------- güvenlik
const float ISITICI_AZAMI_C = 45.0f;              // sera içi bu sıcaklığa ulaşırsa servis ne derse desin ısıtıcı kapanır
const uint8_t SENSOR_HATA_SINIRI = 5;             // art arda bu kadar bozuk okumadan sonra ısıtıcı kapanır

// ---------------------------------------------------------------- diğer
const uint16_t SUNUCU_PORT = 8000;
const long SAAT_DILIMI_SN = 10800L;               // Türkiye: UTC+3 (yaz saati yok)
