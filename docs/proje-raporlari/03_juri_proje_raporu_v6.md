# Fıratech: Sera Don ve Aşırı Sıcak Erken Uyarı Sistemi

**COP31 İklim Teknolojileri Creathonu · Proje Raporu**

| Alan | Bilgi |
|---|---|
| Takım | Fıratech |
| Üniversite | Fırat Üniversitesi, Yapay Zekâ ve Veri Mühendisliği (4 üye, 4. sınıf) |
| Tematik alan | İklime dayanıklı tarım ve gıda; ilgili alan: Afet riski ve iklim uyumu (erken uyarı sistemleri) |
| Pilot bölge ve ürünler | Antalya, Kumluca; domates ve biber |

---

## 1. Proje özeti

Projemiz, seracılara zirai don ve aşırı sıcak riskini **olaydan saatler önce** bildiren bir erken uyarı sistemidir. Uyarı yalnızca "yarın don bekleniyor" demez; **hangi seranın, hangi saat aralığında, hangi ürün için risk taşıdığını ve ne yapılması gerektiğini** söyler.

Örnek uyarı: *"Perşembe 02:00–06:00 arası Kumluca'daki domates seranızda don riski yüksek. Isıtmayı gece yarısından önce hazırlayın."*

Creathon'un final aşamasında jüriye, seçilen bir ilçe ve iki ürün için çalışan bir uyarı üretim hattı, geçmiş bir don gecesi üzerinde geriye dönük test, prototip ve iş modeli taslağını sunacağız.

## 2. Problem

Seracılık, gece sıcaklığının kısa sürede düşmesine karşı çok hassastır. Bir don gecesi birkaç saat içinde bir sezonluk üretimi etkileyebilir.

Üreticiler bugün iki sorunla karşı karşıyadır:

- **Uyarılar genel kalıyor.** Bölgesel ya da il düzeyindeki uyarılar, hangi seranın hangi saatte risk taşıdığını çoğunlukla belirtmiyor.
- **Sonuç nöbet ya da kayıp.** Üretici riski kendisi tahmin etmek zorunda kalıyor. Ya gece boyunca sobaya odun atarak nöbet tutuyor ya da riski kaçırıyor.

Bu durum hem ürün kaybına hem de gereksiz yakıt tüketimine ve emisyona yol açıyor.

## 3. Hedef kitle

- **Birincil:** Antalya ve Akdeniz kıyısındaki sera üreticileri.
- **İkincil:** Kışın don riski taşıyan diğer tarım bölgelerindeki üreticiler. Aynı yapı, farklı ürün eşikleriyle bu bölgelere uygulanabilir.
- **Kurumsal kullanıcılar:** Üyelerine ya da bölgesel olarak uyarı dağıtmak isteyen tarım kooperatifleri, üretici birlikleri ve belediyeler.

## 4. Çözüm tasarımı

Sistem beş adımda çalışır:

1. **Veri:** Seçilen koordinat için açık hava tahmin verisi (Open-Meteo API) saatlik olarak alınır. Open-Meteo verisi CC BY 4.0 lisanslıdır ve uygulamada "Weather data by Open-Meteo.com" atfı yapılır.
2. **Risk:** Saatlik tahmin, ürünün kritik sıcaklık eşikleriyle karşılaştırılır. Eşik aşılan ardışık saatler; başlangıç, bitiş, süre ve en uç değerle birlikte kaydedilir.
3. **Uyarı:** Riskli saat aralıklarını çiftçinin anlayacağı kısa bir metne dönüştüren bir dil modeli çalışır. Bu model yalnızca risk sonucundaki değerleri kullanır, yeni değer üretmez.
4. **Doğrulama:** Metindeki her saat ve sıcaklık değeri, risk hesabıyla kod tarafından karşılaştırılır. Eşleşmeyen metin gönderilmez.
5. **Kayıt:** Hangi verinin alındığı, hangi eşiğin kullanıldığı ve hangi metnin üretildiği günlüğe yazılır. Her uyarı izlenebilir.

**Bu yapının gerekçesi:** Dil modeli, okunması kolay bir metin üretmek için kullanılıyor. Uyarının güvenilirliği ise metnin kendisine değil, metindeki değerlerin kod tarafından kontrol edilmesine dayanıyor. Böylece yapay zekânın hata yapabileceği noktada, hatanın çiftçiye ulaşması engelleniyor.

**Yenilikçi yön:** Mevcut uyarıların çoğu bölgesel ve genel. Bizim sistemimiz, önceden, konum ve ürün bazında, donanım gerektirmeden ve eyleme dönük bir karar desteği sunuyor. Belediyelerin sensör projelerini rakip değil, ileride kalibrasyon kaynağı olarak görüyoruz.

**Donanım ve güvenlik:** Proje özel donanım ya da güvenlik tedbiri gerektirmemektedir. Çalışma, katılımcıların kendi bilgisayarlarında yürütülecektir.

## 5. Prototip ve kavram kanıtı

Şartname, finalde önerilen çözümün en az bir kritik işlevinin çalışan bir yazılım ya da etkileşimli demo ile gösterilmesini istemektedir. Projemizin kritik işlevi, hava tahmininden çiftçiye uyarıya uzanan uçtan uca zincirdir ve bu zincir bir prototip olarak geliştirilmektedir.

Prototip beş katmandan oluşur: açık hava tahmin verisinin alınması, ürün kritik sıcaklık eşikleriyle risk hesabı, çiftçinin okuyacağı uyarı metninin üretilmesi, metnin risk hesabıyla kod tarafından doğrulanması ve her kararın günlüğe kaydedilmesi. Final sunumunda bu zincir, seçilen bir ilçe ve iki ürün için canlı olarak gösterilecektir.

Sistemin doğruluğu, geçmiş bir don gecesi üzerinde geriye dönük testle sınanacaktır. Test, sistemin olaydan kaç saat önce uyarı verebileceğini ve bu uyarının üreticinin hangi kararını değiştirebileceğini ortaya koyacaktır. Test sonuçları, kullanılan veri kaynağı ve eşiklerle birlikte sunulacaktır.

Demo beklenmedik bir nedenle çalışmazsa, sistemin akış tasarımı, kod yapısı ve önceden kaydedilmiş bir çalışma çıktısı kavram kanıtı olarak gösterilecektir.

## 6. Geriye dönük test

Finalin ana bölümü, geçmiş bir don gecesi üzerinde yapılacak testtir. Test şu soruyu yanıtlayacaktır:

> Sistem, o gece don olayından kaç saat önce uyarı verirdi ve bu uyarı üreticinin hangi kararını değiştirirdi?

Test için Open-Meteo geçmiş tahmin verisi kullanılacaktır. Sonuçlar, tahmin kaynağı ve kullanılan eşiklerle birlikte raporlanacaktır.

## 7. İklim etkisi ve ölçüm

Proje öncelikle bir iklim uyum çözümüdür. Etkileri üç göstergeyle ölçüyoruz:

| Gösterge | Birim | Yöntem | Durum |
|---|---|---|---|
| Uyarı süresi | Olaydan kaç saat önce | Geçmiş don gecesi testi | Final sunumunda gösterilecek |
| Önlenen ürün kaybı | Dekar, ton, TL | Geriye dönük test ve pilot üretici anketi | Pilot ile ölçülecek |
| Azalan gereksiz ısıtma | Yakıt, tahmini CO₂ | Uyarılı ve uyarısız gece karşılaştırması | Hipotez; saha çalışmasıyla doğrulanacak |

Uyarı süresi sistemin doğrudan ve tekrarlanabilir göstergesidir. Önlenen ürün kaybı, geriye dönük test ve pilot üreticilerle doğrulanacaktır. Azalan ısıtma ise bir hipotezdir ve kesin sonuç olarak sunulmaz.

## 8. İş modeli taslağı

Bu bölüm bir taslaktır; fiyatlar ve müşteri istekliği saha görüşmelerinde test edilecektir.

**Değer önerisi:** Üreticiye, ürününe ve konumuna özel, zamanında ve eyleme dönük uyarı.

**Müşteri segmentleri ve gelir modeli:**

| Müşteri | Ne alır | Gelir modeli |
|---|---|---|
| Tarım kooperatifleri ve üretici birlikleri | Üyelerine toplu uyarı ve bölge paneli | Yıllık abonelik |
| Büyükşehir ve ilçe belediyeleri | Bölgesel risk haritası, çiftçilere dağıtım kanalı | Kurumsal lisans |
| Tarım sigortacılığı | Risk verisi ve hasar önleme | Veri ve API erişimi |
| Modern seralar ve büyük işletmeler | Ürüne özel ayrıntılı uyarı | Premium üyelik |
| Küçük üreticiler | Temel Telegram/SMS uyarısı | Ücretsiz; kurum öder |

**Büyüme yolu:** Önce Antalya'da sera, sonra farklı illerde farklı ürünler (örneğin ilkbahar donuna duyarlı meyve bahçeleri).

**Doğrulanacak varsayımlar:** Kooperatiflerin ve belediyelerin ödeme istekliği; uyarının üretici tarafından eyleme dönüşme oranı; ücretsiz temel uyarının bir kurum tarafından finanse edilip edilemeyeceği.

## 9. Saha görevi planı

Şartname 2.4'e göre takımlar, COP31 Yeşil Alan içerisinde en az üç farklı kurum veya firmayla çözümleri hakkında görüşecek, her görüşmeden alınan geri bildirimi kaydedecek ve en az birini ürün, iş modeli ya da uygulama planına yansıtacaktır.

Görüşmeler, Yeşil Alan'da yer alan kurum ve firmalarla yapılacaktır. Aşağıdaki kurum tipleri hedeflenmektedir; her biri Yeşil Alan katılımı teyit edildiğinde görüşmeye dâhil edilecektir:

1. Büyükşehir belediyesi tarımsal hizmet birimleri
2. İl tarım ve orman yetkilileri ya da bölgesel üretici birlikleri
3. Sera kooperatifi ya da sera üreticileri

Her görüşmede problemin doğrulanması, uyarı biçiminin üreticiye uygunluğu ve ödeme istekliği ele alınacaktır. Geri bildirimler kayda geçirilecek ve en az biri uyarı metni ya da iş modeline yansıtılacaktır. Görüşme sonuçları, gerçekleştiğinde bu rapora eklenecektir.

## 10. Özgünlük, kaynak ve yapay zekâ kullanımı

- Proje, takımın kendi geliştirdiği uyarı üretim hattı üzerine kuruludur. Kullanılan açık kaynak kütüphaneler ve veri kaynakları ilgili bölümlerde belirtilmiştir.
- Veri kaynağı Open-Meteo'dur; uygulamada "Weather data by Open-Meteo.com" atfı yer alacaktır.
- Ürün kritik sıcaklık eşikleri, ziraat literatüründen kaynaklı olarak alınacak ve kaynakları sunumda belirtilecektir.
- Uyarı metni üretiminde yapay zekâ destekli bir dil modeli kullanılmaktadır. Üretilen içeriğin doğruluğu, kod tabanlı doğrulama adımı ve takımın denetimiyle sağlanacaktır.
- Projenin fikri mülkiyet hakları takıma aittir ve takım, projenin özgün olduğunu ve üçüncü kişilerin haklarını ihlal etmediğini taahhüt eder.

## 11. Sınırlılıklar ve riskler

- **Dış hava ile sera içi sıcaklık farklıdır.** Sistem dış hava tahminini kullanır; eşikler bu nedenle temkinli tanımlanır. Sera içi ölçümler pilot aşamada kalibrasyon için kullanılacaktır.
- **Eşikler kaynaklı olmalıdır.** Kaynak doğrulanmadan sistem gerçek uyarı üretmez.
- **Hatasız tahmin yoktur.** Yanlış alarm ve kaçırılan olay olabilir. Sistem bu yüzden evet/hayır yerine risk düzeyi ve güven bilgisi sunar.
- **Dil modeli hata yapabilir.** Bu, doğrulama kapısıyla kontrol altına alınır.
- **Kapsam riski.** Kapsam bilinçli olarak dar tutulmuştur; genişleme yol haritasındadır.
- **Uzmanlık boşluğu.** Takımda ziraat alanında uzman üye bulunmamaktadır. Ürün eşikleri, bu alanda bir uzmanla doğrulanacaktır; doğrulama tamamlanmadan eşikler kullanılmayacaktır.

## 12. Ekip ve deneyim

Takım, dört 4. sınıf Yapay Zekâ ve Veri Mühendisliği öğrencisinden oluşmaktadır.

| Üye | Takımdaki rol | Uzmanlık ve deneyim |
|---|---|---|
| Alieren Kaya | Takım kaptanı; sunum ve saha | Yapay zekâ ajanları, doğal dil işleme, görüntü işleme. TEKNOFEST 2026'da iki yarışmada finalist (9. ve 14.). |
| Muhammed Abdullah Demir | Veri ve model: eşik, risk hesabı | Dinamik eşikleme ve makine öğrenmesiyle hava olayı tahmini; SCA'26 kabulü. Python, PyTorch, FastAPI, PostgreSQL/PostGIS. |
| Yusuf Şimşek | Uyarı metni ve doğrulama | Büyük dil modelleri, Türkçe doğal dil işleme. EMNLP 2026 sözlü sunumu; çeşitli çalıştaylarda yayınlar. |
| Mehmet Aydemir | Arayüz ve bildirim | Bilgisayarlı görü, derin öğrenme. Njord Challenge'da dünya 11.; TEKNOFEST İnsansız Deniz Aracı'nda finalist. |
