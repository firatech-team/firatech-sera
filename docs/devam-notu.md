# Devam notu

Bu not, Fıratech projesinde şimdiye kadar alınan kararları ve projenin son durumunu tek yerde toplar. Yeni bir Claude sohbetine ya da yeni bir takım arkadaşına bağlam vermek için yazıldı. Son güncelleme: 10 Kasım 2026.

## Yarışma

- **Etkinlik:** COP31 İklim Teknolojileri Creathonu (T3 Vakfı, T3 Girişim Merkezi, Sıfır Atık Vakfı).
- **Durum:** Finale kaldık. Başvuru numarası 5451960, başvuru 2 Kasım 23:41'de gönderildi.
- **Final:** 17–18 Kasım 2026, Antalya, COP31 Yeşil Alan. Online eğitim ve mentorluk 9–13 Kasım, bilgilendirme toplantısı 14 Kasım.
- **İletişim:** girisim@turkiyeteknolojitakimi.org
- **Şartnamenin finalde istedikleri** (`docs/yarisma/COP31_Creathon_Sartnamesi.pdf`):
  - En az bir kritik işlevi çalışan bir prototiple göstermek
  - Neyin önceden, neyin 24 saatte yapıldığını ayrıca belirtmek (repoda `final-24-saat` etiketiyle yapacağız)
  - Yeşil Alan'da en az 3 kurumla görüşmek, geri bildirimleri kaydetmek ve en az birini projeye yansıtmak
  - En az 2 üyenin fiziksel olarak katılması; ulaşım ve konaklama takıma ait; donanım desteği verilmiyor
  - Kaynakları belirtmek; yapay zekâ kullanılabilir ama içeriğin doğruluğundan takım sorumlu

## Takım

| Üye | Rol | GitHub | Öne çıkanlar |
| --- | --- | --- | --- |
| Alieren Kaya (kaptan) | Servis iskeleti, demo ekranı, saha görüşmeleri, sunum | ? | TEKNOFEST 2026'da iki final (Havayolu Optimizasyonu'nda kaptan, 9.; Dil Ajanları'nda 14.), TÜBİTAK 2209-A yürütücüsü, 2247-C STAR bursiyeri (sürdürülebilir finans) |
| Muhammed Abdullah Demir | Veri ve risk adımları, eşikler, kalibrasyon, geriye dönük test | `muhammedabdullahdenir` (organizasyon sahibi) | Aşırı hava tahmini makalesi SCA'26'da kabul aldı; Havayolu Optimizasyonu finalisti |
| Yusuf Şimşek | Uyarı ve doğrulama adımları, dil modeli istemleri | ? | EMNLP 2026 sözlü sunum, dil modellerinde kaynağa duyarlı akıl yürütme üzerine yayınlar, Dil Ajanları finalisti |
| Mehmet Aydemir | Deneyap Kart kodu, sera maketi, ısıtma ve sulama düzeneği | `maydemir23` | Bilgisayarlı görü; Njord Challenge dünya 11.; TEKNOFEST İDA ve Türkçe NLP finalisti; Go Path ön kuluçka |

Hepsi Fırat Üniversitesi Yapay Zekâ ve Veri Mühendisliği 4. sınıf. Danışman yok; organizasyona danışman eklenip eklenemeyeceği e-postayla soruldu, cevap bekleniyor.

## Proje

**Tek cümle:** Fıratech, seracılara zirai don riskini olaydan saatler önce, bölge ve ürün bazında bildiren, uyarı metnini bir dil modelinin yazdığı ama her saat ve sıcaklık değerinin kodla doğrulanmadan gönderilmediği, sera içi sensörle kendini kalibre eden ve güven yüksekse ısıtmayı otomatik başlatabilen bir erken uyarı sistemidir.

**Başvuruda ve sunumda söylediğimiz final kapsamı:** Kumluca, don olayı, domates ve biber. Aşırı sıcak, rüzgâr, yağış, dinamik eşik ve diğer iller yol haritasında.

**Çekirdek ve katmanlar:** Sistem donanımsız çalışır (çekirdek). Sensör kalibrasyonu ve otomatik ısıtma/sulama çekirdeğin üstüne eklenen katmanlardır. Jüriye bu sırayla anlatılacak: tahmin → doğrulanmış uyarı → sensörle kalibrasyon → otomatik önlem.

**İddia etmediklerimiz (jüri karşısında dikkat):**
- "Hangi sera" değil, "bölge ve ürün bazında" uyarı. Open-Meteo kilometre ölçeğinde; yan yana iki serayı ayırt edemez.
- Model başarısı iddiası yok. Makaledeki PR-AUC sonuçları rastgele modele göre kazanç olarak yorumlanır.
- "Her şeyi otomatik yapıyoruz" değil, "güven yüksekse otomatik başlatabiliyor; çiftçi kapatabilir".
- İklim bağlantısı: "iklim değişikliği donu artırıyor" gibi kesin iddia yok; "ekstrem olayların zamanlaması ve şiddeti daha az öngörülebilir, uyum araçlarına ihtiyaç artıyor".

## Mimari ve kurallar

Ayrıntılar: [mimari/mimari.md](mimari/mimari.md)

- **Adımlar:** veri (kod) → risk (kod) → uyarı (dil modeli) → doğrulama (kod) → bildirim ve aksiyon (kod) → günlük. Ajan çerçevesi kullanılmıyor; düz Python fonksiyonları.
- **Terim:** Sunumda ve raporda bileşenlere "adım" deniyor; dil modeli yalnızca uyarı adımında. "Ajan" kelimesi yalnızca takımın Dil Ajanları geçmişini anlatırken geçiyor ("orada metni veriye çevirmiştik, burada tersini yapıyoruz").
- **Doğrulama:** Mesajdaki her saat ve sıcaklık risk çıktısıyla birebir tutmalı. Tutmazsa en fazla 3 denemeyle yeniden üretilir, sonra sabit şablon. Modeller ayrışırsa ya da veri eksikse uyarı silinmez, "güven: düşük" etiketiyle gider. Uyarı asla kaybolmaz.
- **Güven:** 3 modelden (ECMWF, GFS, ICON) kaçı riski gösteriyor: 3/3 yüksek, 2/3 orta, 1/3 düşük. Model karşılaştırmasıyla güven hesabı final öncesi uygulanacak.
- **Risk penceresi:** "02:00–06:00" = 02, 03, 04, 05 riskli, 06:00'da eşiğin üstü. Eşik + 1°C temkin payı, 1 saatlik boşluklar birleşir, hazırlık saati başlangıçtan 2 saat önce.
- **Eşik kuralı:** Kaynak ve uzman teyidi olmayan eşikle gerçek uyarı üretilmez. `backend/config/esikler.yaml` boşken sistem temsili eşikle çalışır ve bunu çıktıda işaretler. Takımda ziraat uzmanı yok; eşikler bir uzmana teyit ettirilecek.
- **Otomatik aksiyon:** Isıtıcı yalnızca risk penceresi + güven yüksek + otomatik mod açık iken ya da iç sıcaklık eşiğin altındayken açılır; histerezis 2°C, azami 3 saat, sensör 5 dk sessizse kapanır, elle kapatma her zaman var. Sulama: toprak nemi düşükse en fazla 10 sn, don penceresinde ve gece yok.

## Geriye dönük test

- Sisteme yalnızca o gün elinde olacak tahmin verilir; gerçekleşen değerler sadece kontrol için.
- Tahmin: Open-Meteo **Previous Runs** API (olaydan 1–3 gün önceki tahminler). Historical Forecast API en taze tahmini birleştirdiği için sistemi olduğundan iyi gösterir.
- Gerçekleşen: ERA5 (gece minimumlarını yumuşatır) + mümkünse istasyon kaydı ya da haber ile doğrulama.
- Henüz don gecesi seçilmedi.

## Donanım

Ayrıntılar: [donanim/malzeme-listesi.md](donanim/malzeme-listesi.md)

- **Eldekiler:** Deneyap Kart 1Av2, Kart G, Mini v2; sıcaklık-nem-barometre, toprak nemi, OLED, gerçek zamanlı saat, kızılötesi alıcı-verici, mesafe/ışık, UV, kumanda kolu, I2C kabloları.
- **Alınması gerekenler:** 2 MOSFET sürücü (3,3 V tetiklenebilir), 12 V PTC ısıtıcı + fan, 3–6 V pompa + hortum + hazne, 12 V adaptör, buck modül, acil kapatma butonu, buz aküsü (demo).
- **Maket:** Tünel sera, 40 × 30 cm taban, 25 cm yükseklik, 4 kemer, şeffaf örtü, önde cırt bantlı kapak, OLED ön yüzde, elektronik tabanın altında. 3D görseller `donanim/gorseller/`.

## Repo durumu

- `firatech-team/firatech-sera` (gizli). `main`: belgeler, backend iskeleti (FastAPI, risk, doğrulama, aksiyon, günlük, SQLite), Deneyap Kart iskeleti, GitHub şablonları ve testler (GitHub Actions).
- **Açık PR #1 (Mehmet, `feature/mvp-development`):** Docker + PostGIS, 0–1 risk skoru, aşırı sıcak, salatalık, dinamik eşik (1./99. yüzdelik), Telegram botu, Leaflet paneli. Testler geçiyor, çakışma yok. Birleştirmeden önce takımın karar vermesi gerekenler:
  1. Kapsam: aşırı sıcak, salatalık ve dinamik eşik başvuru/sunumdaki final kapsamının dışında.
  2. Telegram mesajları doğrulama adımından geçmiyor gibi görünüyor; "her uyarı doğrulamadan geçer" iddiasıyla uyumlu olmalı.
  3. Final için SQLite kararı vardı; Docker kurulumu gerçek Docker'da denenmedi, salonda SQLite'a dönüş yolu olmalı.
  4. En az bir kişinin incelemesi.
- **Bilerek boş bırakılanlar:** ürün eşikleri, dil modeli bağlantısı (`uyari.llm_cagir`), Deneyap sensör kütüphane çağrıları (`TODO(kutuphane)`), kart pinleri, kalibrasyon hesabı, geriye dönük test kodu.
- **Denenmemiş:** canlı Open-Meteo bağlantısı, kart kodunun derlenmesi.

## Teslim edilenler

| Belge | Yer |
| --- | --- |
| Takım tanıtım dosyası (2 sayfa) | `docs/basvuru/Firatech_Takim_Tanitim_Dosyasi.pdf` |
| Proje sunumu (12 slayt, sade kâğıt teması) | `docs/basvuru/Firatech_Proje_Sunumu.pdf` |
| Proje raporu sürümleri | `docs/proje-raporlari/` |
| Logo (açık/koyu PNG, simge SVG/PNG) | `assets/logo/` |

Sunumdan doğrulanamayan kaynaklar (Hürriyet "65 il", Birgün "odun nöbeti", DHA belediye sensörü haberi) çıkarıldı; v6 raporunda hâlâ "sobaya odun atarak nöbet" ifadesi var, düzeltilmeli.

## Jüri karşısındaki zayıf noktalar ve muhtemel sorular

1. Open-Meteo çözünürlüğü sera düzeyine yetiyor mu? → Bölge ve ürün bazında uyarı veriyoruz.
2. Isıtmalı ve ısıtmasız sera için aynı uyarı mı? → Temkin payı ve sensörle kalibrasyon; sera tipine göre eşik yol haritasında.
3. Şablon yetiyorsa neden dil modeli? → Mesajı ürüne ve önleme göre uyarlıyor; şablon güvenlik yedeği.
4. Meteoroloji ücretsizken kim öder? → Kooperatif, belediye, tarım sigortası; ödeme istekliliği saha görüşmelerinde test edilecek.
5. Geriye dönük testte kaç yanlış alarm? → Test sonuçlarıyla birlikte dürüstçe.

## Açık konular

- [ ] Don gecesi seçimi
- [ ] Domates ve biber eşikleri, kaynakları ve uzman teyidi
- [ ] Bulut dil modeli ve yerel yedek seçimi
- [ ] PR #1 için kapsam kararı
- [ ] Sulama finale dahil mi?
- [ ] Danışman eklenebiliyor mu?
- [ ] Finale kim gidecek, sunumu kim yapacak?
- [ ] Alieren ve Yusuf'un GitHub kullanıcı adları; issue'ların açılıp kişilere atanması
- [ ] Final sunumunun 5 dakikaya indirilmesi ("Final öncesi (6–14 Kasım)" ifadesi "6–16 Kasım" olacak)

## Çalışma ve yazım tercihleri

- Metinler insan yazmış gibi olmalı: sade Türkçe, abartı ve yapay zekâ klişeleri yok, uydurma kaynak ya da sayı yok.
- Temsili değerler her yerde açıkça "temsili" ya da "örnek" diye etiketlenir.
- Tasarım: beyaz/kâğıt tonlu, sade, özgün. Koyu zemin, neon, ışıltı, gradyan gibi "yapay zekâ sunumu" görünümünden kaçınılır.
- Kararlar repoda yazılı tutulur; bir şema ya da kural değişirse takıma haber verilir.

## Bağlantılar

- Repo: https://github.com/firatech-team/firatech-sera
- Final planı (genel tablo, Claude dokümanı): https://claude.ai/artifact/EsH11bWG1BXwkM1EsMkMgy
- İlk proje raporu (Claude dokümanı, eski sürüm): https://claude.ai/artifact/RNQNCmX4KYsfR2fqjmhuVi

Claude doküman bağlantıları Muhammed Abdullah'ın hesabına özeldir; diğer üyeler paylaşılmadıkça açamaz.
