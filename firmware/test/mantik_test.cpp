// mantik.h testleri (bilgisayarda):  g++ -std=c++17 -Wall -Wextra -o /tmp/mantik_test firmware/test/mantik_test.cpp && /tmp/mantik_test
#include "../sera_cihazi/mantik.h"

#include <cassert>
#include <cstdio>
#include <cstring>

int main() {
  // millis() taşması
  assert(sureDoldu(1000, 0, 1000) && !sureDoldu(999, 0, 1000));
  assert(sureDoldu(500, 0xFFFFFF00UL, 700) && !sureDoldu(100, 0xFFFFFF00UL, 700));

  // geçerlilik
  assert(sicaklikGecerli(23.4f) && sicaklikGecerli(-30.0f) && sicaklikGecerli(70.0f));
  assert(!sicaklikGecerli(NAN) && !sicaklikGecerli(-45.0f) && !sicaklikGecerli(130.0f) && !sicaklikGecerli(-127.0f));
  assert(nemGecerli(0) && nemGecerli(100) && !nemGecerli(101) && !nemGecerli(NAN));

  // toprak nemi: iki yön, sınır dışı, kalibrasyonsuz
  assert(toprakYuzde(600, 1000, 200) == 50 && toprakYuzde(1000, 1000, 200) == 0 && toprakYuzde(200, 1000, 200) == 100);
  assert(toprakYuzde(1200, 1000, 200) == 0 && toprakYuzde(50, 1000, 200) == 100);
  assert(toprakYuzde(600, 200, 1000) == 50 && toprakYuzde(100, 200, 1000) == 0 && toprakYuzde(2000, 200, 1000) == 100);
  assert(toprakYuzde(500, 0, 0) == -1 && toprakYuzde(500, 700, 700) == -1);

  // ekran satırı
  char s[EKRAN_SUTUN + 1];
  satirDoldur(s, "Ic 23.4C");
  assert(strlen(s) == 16 && strcmp(s, "Ic 23.4C        ") == 0);
  satirDoldur(s, "DON RISKI YUKSEK fazlasi kesilir");
  assert(strcmp(s, "DON RISKI YUKSEK") == 0);
  satirDoldur(s, "");
  assert(strcmp(s, "                ") == 0);
  satirDoldur(s, nullptr);
  assert(strlen(s) == 16);

  // zaman
  char z[21];
  epochIso(0, z);            assert(strcmp(z, "1970-01-01T00:00:00Z") == 0);
  epochIso(1794562200UL, z); assert(strcmp(z, "2026-11-13T09:30:00Z") == 0);
  epochIso(1709164799UL, z); assert(strcmp(z, "2024-02-28T23:59:59Z") == 0);
  epochIso(1709251199UL, z); assert(strcmp(z, "2024-02-29T23:59:59Z") == 0);   // artık yıl
  epochIso(1798761599UL, z); assert(strcmp(z, "2026-12-31T23:59:59Z") == 0);
  epochIso(1798761600UL, z); assert(strcmp(z, "2027-01-01T00:00:00Z") == 0);
  char hm[6];
  saatDakika(1794562200UL, 10800, hm); assert(strcmp(hm, "12:30") == 0);        // 09:30 UTC = 12:30 Türkiye
  saatDakika(1794610800UL, 10800, hm); assert(strcmp(hm, "02:00") == 0);        // 23:00 UTC → ertesi gün 02:00
  assert(saatGecerli(1794562200UL) && !saatGecerli(946684800UL) && !saatGecerli(0));

  // kuyruk: sıra, taşma, temizleme
  static OkumaKuyrugu k;
  assert(k.bos() && k.adet() == 0);
  k.cikar();                                   // boşken çıkarma zararsız
  for (int i = 0; i < 5; i++) k.ekle({(uint32_t)(1000 + i), (int16_t)(200 + i), 50, -1, 0});
  assert(k.adet() == 5 && k.ilk().epoch == 1000);
  k.cikar();
  assert(k.adet() == 4 && k.ilk().epoch == 1001 && k.ilk().sicaklikX10 == 201);
  for (int i = 0; i < KUYRUK_BOYU + 30; i++) k.ekle({(uint32_t)(5000 + i), 0, -1, -1, 1});
  assert(k.adet() == KUYRUK_BOYU && k.ilk().epoch == 5030);                     // en eski 30'u (ve öncekiler) silindi
  int n = 0; uint32_t onceki = 0;
  while (!k.bos()) { assert(k.ilk().epoch > onceki); onceki = k.ilk().epoch; k.cikar(); n++; }
  assert(n == KUYRUK_BOYU && onceki == 5000 + KUYRUK_BOYU + 29);
  k.ekle({1, 1, 1, 1, 1}); k.temizle(); assert(k.bos());

  // adres
  char a[40];
  adresDuzelt("http://192.168.43.120:8000/", a, sizeof a); assert(strcmp(a, "http://192.168.43.120:8000") == 0);
  adresDuzelt("http://10.0.0.5:8000", a, sizeof a);        assert(strcmp(a, "http://10.0.0.5:8000") == 0);
  adresDuzelt("", a, sizeof a);                            assert(a[0] == '\0');
  adresDuzelt(nullptr, a, sizeof a);                       assert(a[0] == '\0');
  adresDuzelt("http://cok-uzun-bir-adres-buraya-sigmayacak.example:8000", a, 10); assert(strlen(a) == 9);

  // yerel termostat (bağlantı koptuğunda): açılış 1 °C, kapanış 3 °C
  assert(!yerelTermostat(false, 5.0f, 1.0f, 3.0f, true));   // kapalı, ılık: kapalı kalır
  assert(yerelTermostat(false, 0.5f, 1.0f, 3.0f, true));    // kapalı, 1 °C altı: açılır
  assert(yerelTermostat(true, 2.0f, 1.0f, 3.0f, true));     // açık, henüz 3 °C'ye ulaşmadı: açık kalır
  assert(!yerelTermostat(true, 3.0f, 1.0f, 3.0f, true));    // açık, 3 °C'ye ulaştı: kapanır
  assert(!yerelTermostat(false, -5.0f, 1.0f, 3.0f, false)); // eşik yok (servisten alınmadı): açmaz
  assert(!yerelTermostat(false, NAN, 1.0f, 3.0f, true));    // sensör yok: açmaz

  puts("mantik.h: butun testler gecti");
  return 0;
}
