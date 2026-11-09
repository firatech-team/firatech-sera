# Fıratech: Sera Don ve Aşırı Sıcak Erken Uyarı Sistemi

**COP31 İklim Teknolojileri Creathonu** · Takım: Fıratech · Pilot bölge: Antalya (Kumluca)

---

## 1. Özet

Seracılara zirai don ve aşırı sıcak riskini, olay gerçekleşmeden saatler önce, bölge ve ürün bazında bildiren bir erken uyarı sistemi geliştiriyoruz. Sistem hazır hava tahmini verilerini ürünün kritik sıcaklığıyla birleştirip "ne zaman, nerede ve ne yapılmalı" sorularını yanıtlayan bir uyarı üretiyor. Final kapsamında tek ilçe, tek olay türü (don) ve iki ürün için uçtan uca çalışan bir sistem göstereceğiz.

## 2. Problem

Mevcut uyarılar çoğunlukla "yarın zirai don bekleniyor" biçiminde bölgesel ve genel. Bu bilgi, hangi seranın, hangi saatte, hangi ürün için riskli olduğunu söylemiyor. Sonuçta üretici ya riski kaçırıyor ya da her uyarıda gece boyunca sobaya odun atıp nöbet tutuyor. Bu hem iş gücü hem yakıt hem de emisyon demek.

Sorun yalnızca Antalya'ya özgü değil. Geçen yılki don olayı 81 ilin 65'inde 16 ürünü etkiledi. Antalya ise Türkiye'de sera yetiştiriciliğinin yoğun olduğu bölgelerden biri.

## 3. Çözüm ve kapsam

Sistem, tek bir çalıştırmada beş adımı izler:

1. **Veri (kod):** Seçilen koordinat için Open-Meteo üzerinden saatlik sıcaklık tahminini çeker ve kaydeder.
2. **Risk (kod):** Tahmini, ürünün kritik sıcaklık eşikleriyle karşılaştırır ve riskli saat aralıklarını hesaplar.
3. **Uyarı (dil modeli):** Risk sonucunu çiftçinin okuyacağı kısa bir metne dönüştürür. Bu adım yalnızca risk sonucundaki değerleri kullanır, yeni değer üretmez.
4. **Doğrulama (kod):** Uyarı metnindeki saat ve sıcaklık değerlerini risk sonucuyla karşılaştırır. Eşleşmeyen metin gönderilmez.
5. **Günlük (kayıt):** Hangi verinin alındığı, hangi eşiğin kullanıldığı ve hangi metnin üretildiği kayda geçer.

**Final kapsamı:** Tek ilçe, don olayı, iki ürün. Bu kapsamın dışında kalan özellikler (aşırı sıcak, rüzgâr ve yağış, mobil uygulama, SMS, sensör entegrasyonu, 81 il) yol haritasındadır.

## 4. Demo senaryosu ve geriye dönük test

Final sunumunun ana bölümü, geçmiş bir don gecesi üzerinden geriye dönük testtir. Sistem o gece çalıştırılacak ve şu sorunun yanıtı gösterilecek: **Sistem olaydan kaç saat önce uyarırdı, ve bu uyarı çiftçinin hangi kararını değiştirirdi?**

Canlı demo olarak, bugünkü tahmin için uyarı metninin doğrulama kapısından geçişi ve günlük kaydı gösterilecek. Bu, ajanın her adımının izlenebilir olduğunu kanıtlar.

## 5. İklim etkisi ve ölçüm

Proje öncelikle bir iklim uyum çözümüdür. Etkileri ölçülebilir göstergelerle tanımlıyoruz:

| Etki | Gösterge | Nasıl ölçülür |
|---|---|---|
| Önlenen ürün kaybı (uyum) | Dekar, ton, TL | Geçmiş don gecelerinde geriye dönük test ve pilot üretici anketi |
| Uyarı süresi | Olaydan kaç saat önce uyarı | Geçmiş tahmin arşiviyle test |
| Azalan gereksiz ısıtma (azaltım) | Yakılan yakıt, tahmini CO₂ | Uyarılı ve uyarısız gece karşılaştırması (saha görüşmesi) |

Azaltım etkisi şimdilik bir **hipotezdir**. Kesin sonuç olarak sunulmayacak; saha görüşmeleriyle doğrulanması gereken bir iddia olarak ele alınacaktır.

## 6. Yöntem ve sınırlılıklar

- **Dış hava ile sera içi sıcaklık farklıdır.** Sistem dış hava tahminini kullanır. Bu nedenle uyarı eşikleri temkinli tutulmuştur. Sera içi sıcaklık verisi, belediye sensörleriyle kalibrasyon için sonraki adımda kullanılacaktır.
- **Eşikler kaynaklı olmalıdır.** Ürün kritik sıcaklıkları ziraat literatüründen alınacak ve kaynağı sunumda belirtilecektir. Kaynak doğrulanmadan sistem gerçek uyarı üretmez.
- **Hatasız tahmin yoktur.** Yanlış alarm ve kaçırılan olaylar olabilir. Bu nedenle sistem evet/hayır yerine risk düzeyi ve güven bilgisi sunar.
- **Model başarısı iddiası yapılmıyor.** Akademik makaledeki sonuçlar, rastgele bir modele göre kazanç olarak yorumlanmalıdır.

## 7. Akademik temel

Eşik ve tahmin yaklaşımımız, ekip üyelerinin kabul edilmiş bir konferans makalesine dayanır: Demir, M. A. ve ark., "Multi-Criteria Extreme Weather Forecasting Using Dynamic Thresholding and Machine Learning", SCA'26 (kabul edildi). Final sunumunda hangi kısmın önceden hazırlandığı ve hangisinin 24 saat içinde geliştirildiği ayrıca belirtilecektir.

## 8. Teknoloji

Tüm yığın açık kaynak ve ücretsizdir: Python, Pandas, Open-Meteo API, FastAPI ve PostgreSQL/PostGIS (sonraki aşama). Final demo için Colab ve yerel çalıştırma yeterlidir. Veri kaynağı olarak Open-Meteo kullanılmakta olup uygulamada "Weather data by Open-Meteo.com" atfı yer almaktadır.

## 9. Mevcut çözümlerden farkımız

Hava durumu kurumlarının zirai don uyarıları ve belediyelerin sensör projeleri mevcuttur. Bizim farkımız, uyarıyı **önceden, konum ve ürün bazında, donanım gerektirmeden** üretmesi ve üreticiye ne yapacağını söylemesidir. Sensör verisini rakip değil, ileride kalibrasyon kaynağı olarak görüyoruz.

## 10. Yol haritası

- Telegram botu üzerinden canlı uyarı
- Harita paneli ve rol tabanlı erişim (üretici, kooperatif, belediye)
- Diğer iller ve ürünler (örneğin Malatya'da kayısı ilkbahar donu)
- Sensör verisiyle kalibrasyon
- Rüzgâr ve yağış değişkenleri

## 11. Ekip ve roller

| Rol | Sorumluluk | Kişi |
|---|---|---|
| Veri ve model | Veri çekme, eşik, risk hesabı, geriye dönük test | [isim] |
| Uyarı ve doğrulama | Uyarı metni, doğrulama kapısı, günlük | [isim] |
| Arayüz ve bildirim | Harita, Telegram botu (sonraki aşama) | [isim] |
| Sunum ve saha | Sunum, kurum görüşmeleri | [isim] |

Final programına en az iki üye fiziksel olarak katılacaktır. Sunumu yapacak üye bu kişilerden biridir.

## 12. Kaynaklar

- COP31 İklim Teknolojileri Creathonu Şartnamesi (T3 Vakfı, T3 Girişim Merkezi, Sıfır Atık Vakfı)
- Open-Meteo API dokümantasyonu (CC BY 4.0)
- [Ürün kritik sıcaklıkları için kaynak eklenecek]
- Hürriyet Daily News: Mixed outlook for Turkish farmers following last year's frost
- DergiPark: Antalya İli Seralarında Kullanılan Havalandırma ve Isıtma Sistemleri
- Demir, M. A. ve ark., SCA'26 (kabul edildi)
