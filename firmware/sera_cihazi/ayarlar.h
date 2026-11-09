#pragma once
// Pin numaraları Deneyap Kart 1Av2 pin şemasına göre kesinleştirilecek.
// TODO: Kartın pin diyagramından boş GPIO pinlerini seçip aşağıya yazın.
#define PIN_ISITICI      -1   // MOSFET 1 (ısıtıcı + fan)
#define PIN_POMPA        -1   // MOSFET 2 (pompa)
#define PIN_ACIL_BUTON   -1   // buton, diğer ucu GND

#define CIHAZ_ID "sera-01"
#define GONDERIM_ARALIGI_MS     60000UL    // 60 sn
#define SERVIS_ZAMAN_ASIMI_MS   300000UL   // 5 dk
#define POMPA_AZAMI_SN          10

#if PIN_ISITICI < 0 || PIN_POMPA < 0 || PIN_ACIL_BUTON < 0
#error "ayarlar.h icindeki pin numaralarini doldurun"
#endif
