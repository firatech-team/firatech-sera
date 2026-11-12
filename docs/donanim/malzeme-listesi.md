# Donanım ve malzeme listesi

Isıtma ve sulamayı otomatikleştirmek için eldeki Deneyap setleri yeterli değil: Setlerde sensörler, ekran ve kart var ama ısıtıcıyı ya da pompayı açıp kapatacak bir sürücü (röle/MOSFET), ısıtıcının kendisi ve pompa yok. Aşağıda eldekiler ve alınması gerekenler ayrı ayrı listelendi.

## Final prototipinde kullanılan (13 Kasım 2026)

Isıtıcı olarak düşük voltajlı küçük ampuller, sürücü olarak tek kanallı 5 V röle kartı kullanılıyor; pompa yok, sulama çiftçiye bırakıldı (toprak kuruyunca uyarı gider). Bağlantı şeması, kurulum adımları ve jüri demosu için maket modu: [firmware/README.md](../../firmware/README.md). Aşağıdaki "alınması gerekenler" listesi ilk plandır; MOSFET, PTC ısıtıcı ve pompa bu prototipte yok.

## Elimizde olanlar

![Eldeki Deneyap setleri](gorseller/eldeki_deneyap_setleri.jpg)

| Parça | Kullanılacak mı | Görevi |
| --- | --- | --- |
| Deneyap Kart 1Av2 | Evet | Ana kart, Wi-Fi ile servise bağlanır |
| Sıcaklık, nem ve barometre ölçer | Evet | Sera içi sıcaklık, kalibrasyon kaynağı |
| Toprak nemi ölçer | Evet | Sulama kararı |
| 0.96" OLED ekran | Evet | Risk düzeyi, saat aralığı, ısıtıcı/pompa durumu |
| Gerçek zamanlı saat | Evet | Bağlantı koparsa zaman damgası |
| Kızılötesi alıcı ve verici | İsteğe bağlı | Kızılötesi kumandalı bir ısıtıcıyı ya da klimayı açma gösterimi |
| Deneyap Mini v2 | Yedek | Ana kart bozulursa |
| Deneyap Kart G | Yedek | |
| Mesafe ve ışık, UV ve ışık, kumanda kolu | Hayır | Problemle ilgisi yok; kapsamı dağıtır |
| I2C bağlantı kabloları | Evet | Sensör, OLED ve saat modülünü zincirleme bağlamak için |

## Alınması gerekenler

| Parça | Önerilen | Adet | Neden |
| --- | --- | --- | --- |
| MOSFET sürücü modülü (3,3 V ile tetiklenebilen) | IRLZ44N ya da benzeri lojik seviye MOSFET modülü | 2 | Isıtıcı ve pompayı karttan güvenle açıp kapatmak için. Deneyap Kart 3,3 V çalışır; 5 V tetiklemeli röle modülleri her zaman çalışmayabilir. Röle tercih edilirse 3,3 V uyumlu, optokuplörlü bir modül seçin. |
| Isıtıcı | 12 V PTC seramik ısıtıcı (20–40 W) ya da 12 V silikon ısıtıcı ped | 1 | PTC ısıtıcılar belli bir sıcaklıkta kendini sınırlar, maket için daha güvenli |
| Küçük fan | 12 V, 40–60 mm | 1 | Isıyı seranın içine dağıtmak için ısıtıcıyla birlikte çalışır |
| Mini su pompası | 3–6 V DC dalgıç pompa | 1 | Sulama |
| Silikon hortum | 5–8 mm iç çap | 1 m | Pompadan saksılara |
| Su haznesi | Küçük plastik kap ya da pet şişe | 1 | Tabanın arkasına |
| Güç kaynağı | 12 V, en az 3 A adaptör | 1 | Isıtıcı ve fan için. Kart ve sensörler powerbank'ten ya da USB'den beslenir |
| Ayarlı voltaj düşürücü (buck) modül | 12 V → 5 V | 1 | Pompayı aynı adaptörden beslemek için |
| Buton | Basit buton | 1 | Elle acil kapatma |
| Buz aküsü | Küçük | 1–2 | Jüri önünde soğuma demosu |

## Bağlantı özeti

```
Deneyap Kart 1Av2
 ├─ I2C ─ Sıcaklık/nem sensörü ─ OLED ─ Gerçek zamanlı saat   (zincirleme)
 ├─ Analog/I2C ─ Toprak nemi ölçer
 ├─ GPIO ─ MOSFET 1 ─ 12 V ─ Isıtıcı + fan
 ├─ GPIO ─ MOSFET 2 ─ 5 V (buck) ─ Pompa
 ├─ GPIO ─ Acil kapatma butonu
 └─ USB ─ Powerbank

12 V adaptör ─┬─ MOSFET 1
              └─ Buck modül (5 V) ─ MOSFET 2
Ortak toprak (GND): kart, MOSFET'ler ve adaptör aynı GND'ye bağlanır.
```

Hangi GPIO pinlerinin kullanılacağı, kartın pin şemasına göre `firmware/sera_cihazi/ayarlar.h` dosyasında belirlenecek.

## Güvenlik

- Isıtıcıyı asla doğrudan kart pininden beslemeyin; her zaman MOSFET ya da röle üzerinden.
- Isıtıcıyı tabana sabitleyin ve naylon örtüden en az 8–10 cm uzakta tutun. Altına metal bir plaka koyun.
- Su haznesini ve hortumu elektronikten uzak, tabanın arka tarafına yerleştirin. Kart ve MOSFET'ler tabanın altında, kapalı bir kutuda dursun.
- Yazılımdaki azami çalışma süresi ve sensör kopunca kapatma kuralları ([mimari](../mimari/mimari.md#otomatik-aksiyon-kuralları)) donanımda da bir buton ile desteklensin.

## Maket ölçüleri

Tünel sera, 40 × 30 cm MDF taban (8 mm), 25 cm yükseklik, 4 kemer (her biri yaklaşık 70 cm, 2–3 mm galvaniz tel ya da 16 mm esnek PVC boru), 40 cm sırt çubuğu, şeffaf naylon örtü (yaklaşık 1 × 1 m), 2 cm ayaklar. Ön yüzde cırt bantlı açılır kapak.

| | |
| --- | --- |
| ![Genel görünüm](gorseller/1_genel_gorunum.png) | ![Örtü kaldırılmış](gorseller/2_ortu_kaldirilmis.png) |
| ![Önden](gorseller/3_onden.png) | ![Alttan](gorseller/4_alttan.png) |

Not: 3D görseller ısıtıcı, fan ve pompa eklenmeden önceki yerleşimi gösteriyor.
