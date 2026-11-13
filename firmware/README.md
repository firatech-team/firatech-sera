# Sera cihazı (Deneyap Kart 1A v2)

Kart sera içi sıcaklığı, nemi ve toprak nemini ölçer, ekrana yazar, 15 saniyede bir servise gönderir ve servisten gelen karara göre ısıtıcıyı (ampulleri) röleyle açıp kapatır. Sulama yoktur; toprak kuruyunca çiftçiye uyarı gider.

| Klasör | Ne |
| --- | --- |
| `donanim_testi/` | İlk yüklenecek program: parçaları, röleyi ve toprak sensörünü dener. Wi-Fi gerektirmez. |
| `sera_cihazi/` | Asıl program. `ayarlar.h`: pinler ve ayarlar. `gizli.h`: Wi-Fi ve anahtar. `mantik.h`: bilgisayarda da test edilen hesaplar. |
| `test/` | `mantik.h` testleri (kart gerekmez). |

## Bağlantılar

Sensörler, ekran ve saat modülü I2C kablolarıyla **zincirleme** takılır (karttan birine, ondan ötekine). Sıra fark etmez.

```
Deneyap Kart 1A v2
 ├─ I2C soketi ─ Sıcaklık-nem ölçer ─ Toprak nemi ölçer ─ OLED ekran ─ Gerçek zamanlı saat
 ├─ 5V  ───────── Röle VCC
 ├─ GND ───────── Röle GND
 ├─ D0  ───────── Röle IN
 └─ USB ───────── Bilgisayar ya da powerbank

Ampul devresi (yalnızca pil ya da adaptör, 12 V'u geçmesin):
 Pil/adaptör (+) ── Röle COM
 Röle NO ────────── Ampul (+)
 Ampul (−) ──────── Pil/adaptör (−)          (Röle NC ucu boş kalır)
```

- Röleye **220 V bağlamayın**. Kod ve bu şema düşük voltaj içindir.
- Sıcaklık sensörünü ampule değdirmeyin; ampulden en az 8–10 cm uzağa, mümkünse karşı köşeye koyun. Yoksa sensör seranın değil ampulün sıcaklığını ölçer ve ampul hemen söner.
- Toprak nemi ölçeri toprağa üzerindeki çizgiye kadar batırın; elektronik kısmı ıslanmasın.

## Kurulum (bir kez)

1. **Arduino IDE** kurun. `Dosya > Tercihler > Ek Kart Yöneticisi URL'leri` kutusuna şunu yapıştırın:
   `https://raw.githubusercontent.com/deneyapkart/deneyapkart-arduino-core/master/package_deneyapkart_index.json`
2. `Araçlar > Kart > Kart Yöneticisi`: "Deneyap" arayıp **Deneyap Geliştirme Kartları** paketini kurun. Sonra `Araçlar > Kart` menüsünden **Deneyap Kart 1A v2**'yi seçin.
3. `Taslak > Kütüphane Ekle > Kütüphaneleri Yönet` ile şu beş kütüphaneyi kurun:
   - `ArduinoJson` (Benoit Blanchon, sürüm 7)
   - `Deneyap Sicaklik Nem Basinc Olcer`
   - `Deneyap Toprak Nemi Olcer`
   - `Deneyap OLED Ekran`
   - `Deneyap Gercek Zamanli Saat`
4. Kartı USB ile bağlayın, `Araçlar > Port` menüsünden kartın portunu seçin.

## 1. adım: donanım testi

1. `donanim_testi/donanim_testi.ino` dosyasını açıp karta yükleyin (sağ ok düğmesi).
2. `Araçlar > Seri Port Ekranı`nı açın, sağ alttan **115200 baud** seçin.
3. "Ozet" satırında dört parça da **VAR** yazmalı. YOK yazanın kablosunu çıkarıp takın.
4. Röle testi: tık sesi (ve ampul) **A adımında** geldiyse bir şey değiştirmeyin. **B adımında** geldiyse `sera_cihazi/ayarlar.h` içinde `ROLE_TETIK_DUSUK` değerini `0` yapın. Karttaki düğmeye basınca test yinelenir.
5. Toprak kalibrasyonu: "Toprak ham" sayısını sensör havadayken ve bir bardak suya batıkken not edin; `ayarlar.h` içindeki `TOPRAK_KURU_HAM` ve `TOPRAK_ISLAK_HAM` satırlarına yazın. (Yazmazsanız sistem çalışır, yalnızca toprak nemi gönderilmez.)

## 2. adım: asıl program

1. `sera_cihazi/gizli.h.ornek` dosyasını aynı klasöre **`gizli.h`** adıyla kopyalayın ve doldurun:
   - `WIFI_ADI`, `WIFI_SIFRE`: telefonun hotspot'u. Bilgisayar da **aynı hotspot'a** bağlı olmalı. Hotspot 2,4 GHz olmalı (iPhone'da "Uyumluluğu En Üst Düzeye Çıkar" açık).
   - `CIHAZ_ANAHTARI`: bilgisayardaki `.env` dosyasında `CIHAZ_API_ANAHTARI=` satırındaki değer (`CALISTIR.bat` üretir).
   - `SUNUCU`: boş bırakın; kart servisi aynı Wi-Fi'da kendisi bulur.
2. Bilgisayarda sistemi başlatın (`CALISTIR.bat`). Windows "Docker'ın ağa erişmesine izin verilsin mi?" diye sorarsa **izin verin** (özel ve ortak ağlar).
3. `sera_cihazi/sera_cihazi.ino` dosyasını karta yükleyin. Ekranda sırayla "Wi-Fi'a baglaniyor", "Sunucu araniyor" (en çok yarım dakika) ve sonunda **"Seraya bagla!"** görünür.
4. Panele yönetici hesabıyla girin. Sayfanın altındaki **Sera cihazı (maket)** bölümünde cihaz adı `sera-01`, sera olarak maketi temsil edecek serayı seçip **Bağla**'ya basın. Kartın ekranında "Bagli" yazar; panelde cihazın sıcaklığı görünür.

## Jüri demosu: maket modu

Masadaki maket oda sıcaklığındadır; gerçek don eşiğine (0 °C) hiç inmez, ampul de hiç yanmaz. Bu yüzden panelde **Maket modu** vardır: ampul, yazdığınız sıcaklığın altında yanar, 1 °C üstüne çıkınca söner.

1. Kart ekranındaki sera içi sıcaklığa bakın (ör. 23 °C).
2. Panelde Maket modunu açın, eşiği o sıcaklığın **1–2 °C altına** yazın (ör. 21,5) ve Uygula'ya basın. Ampul sönük kalır.
3. Sensörü soğutun (buz aküsü yaklaştırın ya da soğuk bir bardak). Sıcaklık eşiğin altına inince en geç 15 saniyede ampul yanar, Telegram'a "MAKET DEMOSU" işaretli uyarı gider.
4. Soğutmayı bırakın; ampul serayı ısıtır, sıcaklık eşiğin 1 °C üstüne çıkınca söner.

### Yerel termostat denemesi (bağlantı koptuğunda)

Jüriye "internet giderse ne olur?" sorusuna karşı: maket modunda ampul yanarken bilgisayarın Wi-Fi'ını (ya da Docker'ı) kapatın. Kart en çok 2 dakika sonra ekranda "Baglanti yok / Yerel termostat" yazar ve ampulü aynı eşiklerle açıp kapatmaya devam eder. Bağlantıyı geri açınca normale döner ve biriken okumaları gönderir.

Daha hızlı gösterim: eşiği o anki sıcaklığın **üstüne** yazarsanız (ör. 25) ampul hemen yanar. Maket modu yalnızca gerçek cihaza uygulanır; diğer seralar gerçek eşiklerle değerlendirilir. Demo bitince kapatın.

## Ekran

```
FIRATECH   14:32     saat (Türkiye)
Ic  23.4C  %48       sera içi sıcaklık ve nem
Toprak    %41        toprak nemi (kalibrasyon yoksa ham değer)
Isitici  ACIK        röle durumu ("ACIL KAPATMA!" = düğmeyle kilitli)
Bagli                bağlantı: Wi-Fi yok / Sunucu araniyor / Sunucu yok / Anahtar hatali! / Seraya bagla! / Bagli
DON RISKI YUKSEK     servisten: risk
Cmt 03:00-07:00      servisten: saat aralığı
MAKET ESIK 24C       servisten: maket modu açıksa
```

## Kartın kendi güvenlik kuralları

Servis ne derse desin kart şunları uygular:

- Servisten 2 dakika yanıt gelmezse kart **yerel termostata** geçer: servisin en son gönderdiği açılış/kapanış sıcaklıklarıyla ısıtıcıyı kendisi açıp kapatır (don gecesi Wi-Fi ya da bilgisayar giderse koruma sürer). Ekranda "Yerel termostat" ve eşikler görünür. Servis hiç eşik göndermediyse ya da panelde "Elle kapatma" açıksa ısıtıcı kapalı kalır. Eşikler karttta saklanır, bağlantı kesikken yeniden başlasa da korunur.
- Sıcaklık sensörü okunamıyorsa ısıtıcı kapanır.
- Sera içi 45 °C'ye ulaşırsa ısıtıcı kapanır.
- Karttaki düğmeye (GPKEY) basınca ısıtıcı kapanır ve yeniden basılana kadar kilitli kalır. Düğmeyi kart açılırken basılı tutmayın.
- Kart açılırken röle kapalıdır.

Servis tarafında da: ısıtıcı en çok 3 saat açık kalır, panelden "Elle kapatma" her şeyi kapatır, 5 dakikadan eski okumayla ısıtıcı açılmaz.

Bağlantı koparsa kart dakikada bir okumayı saat damgasıyla hafızasında biriktirir (en çok 2 saat) ve bağlantı gelince gönderir; bu eski okumalar uyarı üretmez.

## Sorun giderme

| Ekranda / Seri Port'ta | Çözüm |
| --- | --- |
| `Wi-Fi yok` | `gizli.h`'deki ad ve şifre doğru mu, hotspot açık ve 2,4 GHz mi? |
| `Sunucu araniyor` / `Sunucu yok` | Bilgisayar aynı hotspot'ta mı, Docker çalışıyor mu? Windows Güvenlik Duvarı 8000 numaralı kapıya izin veriyor mu? Olmazsa bilgisayarda `ipconfig` ile IPv4 adresine bakıp `gizli.h`'de `SUNUCU "http://ADRES:8000"` yazın. |
| `Anahtar hatali!` | `gizli.h`'deki `CIHAZ_ANAHTARI`, `.env`'deki `CIHAZ_API_ANAHTARI` ile birebir aynı olmalı. |
| `Seraya bagla!` | Panelde Sera cihazı bölümünden bağlayın. |
| `Ic sensoru YOK!` | Sıcaklık-nem ölçerin I2C kablosu. Isıtıcı bu durumda açılmaz. |
| `Baglanti yok / Yerel termostat` | Normal: servise ulaşılamıyor, kart kendi eşikleriyle koruyor. Bağlantı gelince geçer. |
| `Esik bekleniyor` | Kart servise hiç bağlanamadı, eşik alamadı. Bir kez bağlanınca eşikleri alıp saklar. |
| Ampul hiç yanmıyor | Donanım testindeki röle adımını yineleyin; pil dolu mu; `ROLE_TETIK_DUSUK` doğru mu; panelde "Elle kapatma" kapalı mı; ekranda "ACIL KAPATMA!" yazıyor mu? |
| Ampul sürekli yanıp sönüyor | Sensör ampule çok yakın; uzaklaştırın. |
| Yükleme başlamıyor | Karttaki düğmeyi basılı tutup USB'yi takın, yükleme başlayınca bırakın. |

## Testler (kart gerekmez)

```bash
g++ -std=c++17 -Wall -Wextra -o /tmp/mantik_test firmware/test/mantik_test.cpp && /tmp/mantik_test
```
