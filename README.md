<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo/firatech_logo_dark.png">
    <source media="(prefers-color-scheme: light)" srcset="assets/logo/firatech_logo.png">
    <img src="assets/logo/firatech_logo.png" alt="Fıratech" height="72">
  </picture>
</p>

# Fıratech: Sera Don Erken Uyarı ve Otomasyon Sistemi

COP31 İklim Teknolojileri Creathonu finalist projesi. Final: 17–18 Kasım 2026, Antalya.

Fıratech, seracılara zirai don riskini olaydan saatler önce, bölge ve ürün bazında haber veren bir erken uyarı sistemi. Uyarı metnini bir dil modeli yazıyor, ama metindeki her saat ve sıcaklık değeri kodla doğrulanmadan çiftçiye gitmiyor. Sera içine koyduğumuz sensörle sistem kendini kalibre ediyor; sera içi ölçüm eşiğe yaklaşınca ısıtmayı, toprak kuruyunca sulamayı açık kurallarla otomatik başlatabiliyor (tahmin tek başına ısıtıcı açmaz).

Sistemin çekirdeği donanımsız çalışır. Sensörler ve otomasyon, çekirdeğin üstüne eklenen katmanlardır.

## Nasıl çalışıyor

```
Open-Meteo tahmini ──► Veri ──► Risk ──► Uyarı (dil modeli) ──► Doğrulama ──► Bildirim ve aksiyon
                                  ▲                               │  tutmazsa       │
               sera içi sıcaklık  │                               └─ en fazla 3 ────┤
                                  │                                  deneme, sonra  ▼
                          Sera cihazı (Deneyap Kart) ◄──── OLED mesajı, ısıtıcı / pompa komutu
                                       
Her adımın girdisi ve çıktısı günlüğe yazılır.
```

| Adım | Türü | Görevi |
| --- | --- | --- |
| Veri | Kod | Üç hava modelinden (ECMWF, GFS, ICON) saatlik tahmini çeker, eksik ve tutarsız değerleri işaretler |
| Risk | Kod | Ürün eşiği ve sensör kalibrasyonuyla risk saat aralıklarını ve güven düzeyini hesaplar |
| Uyarı | Dil modeli | Risk sonucunu çiftçinin anlayacağı kısa bir mesaja çevirir, yeni sayı üretmez |
| Doğrulama | Kod | Mesajdaki her saat ve sıcaklığı risk sonucuyla karşılaştırır; tutmazsa yeniden üretir, olmazsa sabit şablon kullanır |
| Bildirim ve aksiyon | Kod | OLED ve Telegram'a uyarı gönderir; açık kurallarla ısıtıcıyı ve sulamayı yönetir |
| Günlük | Kayıt | Her kararın izlenebilir olması için tüm adımları kaydeder |

Ayrıntılar: [docs/mimari/mimari.md](docs/mimari/mimari.md)

## Repo yapısı

| Klasör | İçerik |
| --- | --- |
| [`backend/`](backend) | Python servisi: veri, dinamik eşik, risk skoru, uyarı, doğrulama, aksiyon, PostGIS, REST API, zamanlayıcı |
| [`bot/`](bot) | Telegram botu: çiftçi eşleştirme (`/start KOD`) ve `/durum` sorgusu |
| [`frontend/`](frontend) | Kurumlar için tek sayfalık risk paneli (Leaflet + Chart.js), backend `/panel/` altında sunar |
| [`docker/`](docker) | Backend ve bot imajları; kökte `docker-compose.yml` |
| [`firmware/`](firmware) | Deneyap Kart (Arduino IDE) kodu: sensörler, ekran, röleyle ısıtıcı (ampul) kontrolü; donanım testi ve kurulum kılavuzu |
| [`backtest/`](backtest) | Geçmiş bir don gecesinde kaç saat önce uyarılırdı; dönem boyunca isabet ve yanlış alarm |
| [`docs/yarisma/`](docs/yarisma) | Şartname, afiş, tanıtım dosyası kuralları |
| [`docs/basvuru/`](docs/basvuru) | Gönderdiğimiz takım tanıtım dosyası ve proje sunumu |
| [`docs/proje-raporlari/`](docs/proje-raporlari) | Proje raporunun sürümleri |
| [`docs/mimari/`](docs/mimari) | Sistem mimarisi ve final planı |
| [`docs/donanim/`](docs/donanim) | Malzeme listesi, maket ölçüleri, bağlantı şeması, 3D görseller |
| [`assets/`](assets) | Logo dosyaları |

## Windows'ta tek tıkla

1. Docker Desktop'ı açın.
2. `CALISTIR.bat`: sistemi Docker'da başlatır, gerçek veriyi indirir, geriye dönük testi ve model eğitimini yapar (çıktılar `kurulum\sonuc\`).
3. `GUNCELLE.bat`: geçmiş veriyi bugüne uzatır, tahmin düzeltme tablosunu ve modelleri container içinde yeniler, hattı yeniden çalıştırır. Tahmin düzeltme canlıda kapalı kalır (bkz. [Tahmin düzeltme](#tahmin-düzeltme)).

## Hızlı başlangıç (Docker, önerilen)

```bash
cp .env.example .env          # TELEGRAM_BOT_TOKEN'ı buraya yazın (DUMMY kalırsa mesajlar yalnızca kaydedilir)
docker compose up --build
```

| Adres | Ne |
| --- | --- |
| http://localhost:8000/ | Karşılama sayfası (herkese açık): sistemin ne yaptığı, sağ üstte Giriş yap / Kayıt ol |
| http://localhost:8000/giris | Giriş ve kayıt (Docker'da giriş zorunlu; demo hesapları `CALISTIR.bat` sonunda yazılır) |
| http://localhost:8000/panel/ | Kurum paneli: harita, dikkat gereken seralar, sera tablosu ve detay, demo senaryoları (yönetici) |
| http://localhost:8000/docs | API dokümantasyonu (giriş açıkken yalnızca yönetici) |

Açılışta PostGIS şeması kurulur, Kumluca'ya 8 temsili sera yüklenir ve hat hemen bir kez, sonra saat başı çalışır.
Final demosu için panelde yönetici hesabıyla **Demo senaryosu → Don senaryosu** canlı tahmine yapay bir don gecesi ekler; kayıtlar ve mesajlar "DEMO" olarak işaretlenir. Aynı menüdeki "Gerçek tahminle yeniden hesapla" demoyu bitirir.
Senaryo varsayılan olarak yalnızca örnek seralara uygulanır (`DEMO_GERCEK_SERALAR=0`). `DEMO_GERCEK_SERALAR=1` olursa gerçek seralara da uygulanır ve bağlı çiftçilere "DEMO" etiketli Telegram mesajı gider; panelde "Demo kapsamı: gerçek seralar dahil" çipi görünür. Yalnızca sunum içindir, gerçek çiftçilerin olduğu kurulumda kapatın. Isıtıcı kararı ölçüme bağlı olduğundan sahte risk ısıtıcıyı açmaz; ancak bağlı cihazda demo don penceresi boyunca pompa sulama yapmaz ve OLED'de don uyarısı görünür.

Temel akış: Open-Meteo (ECMWF, GFS, ICON) → sensör kalibrasyonu (tahmin düzeltme canlıda kapalı) → ürün eşiği (+ temkin payı) ile risk penceresi, ürün eşiği ve dinamik eşikle 0–1 risk skoru (ML modeli eğitilir ama `skor.model_agirligi: 0` iken skora girmez) → PostGIS → her risk penceresi güven etiketiyle Telegram'a, iki kademeli: en az iki model eşiği 0,5 °C temkin payıyla aşıyorsa "önlem alın" uyarısı, değilse "takip edin" notu (aynı gece için tekrar yok; takipten önleme geçerse ya da güven artarsa güncelleme; `esikler.yaml → bildirim`) → skor ≥ 0,6 haritada kırmızı.

Panelden **Sera ekle** ile çiftçi ve sera kaydedilir (konum haritadan seçilir); verilen kodla çiftçi Telegram'a bağlanır, sitede kaydolurken de bu kodu yazarsa seraları hesabına gelir. Çiftçi kendi serasını telefondan da ekleyebilir. Yeni seranın riski kayıt anında hesaplanır. Pilot bölge dışındaki seralarda (`esikler.yaml → konum.yaricap_km` dışı, ör. Telegram'dan Erzurum'da açılan sera) panel, bot ve mesajlardaki yer adı koordinattan bulunur; panel başlığı yalnızca bütün seralar pilot bölgedeyse "Kumluca", değilse "Tüm seralar" yazar.

### Telegram botu

| Komut | Ne yapar |
| --- | --- |
| `/kayit` | Ad → ürün (düğme) → 📍 konum paylaş; kayıt Telegram'dan tamamlanır |
| `/seraekle` | Kayıtlı çiftçiye yeni sera |
| `/start KOD` | Kurumun panelden yaptığı kaydı sohbete bağlar |
| `/durum` | Seraların güncel don ve aşırı sıcak riski; "Şu an" satırı `GET /api/telegram/durum` yanıtındaki `anlik` alanından gelir: taze sensör okuması (simülasyonsa "simülasyon" yazar) ve şu anki saatin dış hava tahmini ("tahmin", ölçüm değil) |

`.env` içine BotFather token'ını yazıp `docker compose up -d` yeterli; token `DUMMY` iken bot bekler, backend mesajları yalnızca kaydeder.

### Model katmanı (isteğe bağlı)

Eğitilmiş model yoksa sistem ürün eşiği + dinamik eşikle çalışır. Model eklemek için:

```bash
cd backend
python -m app.model.veri_hazirla --baslangic 2022-01-01 --bitis 2026-10-31 --cikti veri/kumluca.csv   # Open-Meteo, internet gerekir
python -m app.model.egitim --veri veri/kumluca.csv --olay don   --algoritma hepsi --etkin
python -m app.model.egitim --veri veri/kumluca.csv --olay sicak --algoritma hepsi --etkin
```

Algoritmalar: lojistik regresyon (scikit-learn), LightGBM (fiziksel tekdüzelik kısıtlı), 1D-CNN (PyTorch, `requirements-ml.txt`). Bölme zamana göre; metrik PR-AUC ve rastgele modele göre kazanç. `--etkin` en iyi PR-AUC'luyu servise verir; servis dosya değişince yeniden başlamadan yükler. Docker'da modeller `uygulama_veri` biriminde (`/veri/modeller`) durur. `--sentetik` yalnızca boru hattı denemesidir, o modeli etkinleştirmeyin.

**Gerçek veriyle karşılaştırma** (Kumluca 2022–2026, zamana göre bölme, 10 Kasım 2026):

| Olay | Lojistik | LightGBM | 1D-CNN | Pozitif oran |
|---|---|---|---|---|
| Don (PR-AUC) | **0.555** | 0.335 | 0.395 | 0.045 |
| Aşırı sıcak (PR-AUC) | 0.743 | **0.779** | 0.775 | 0.025 |

1D-CNN hiçbir olayda en iyi değil: donda lojistik açık ara önde, sıcakta LightGBM ile farkı 0.004 (gürültü düzeyinde). Bu yüzden servis imajı PyTorch'suz kalır (imaj küçük, açılış hızlı); CNN kodu araştırma için durur (`CNN_DENE.bat`).

### Ürün eşikleri (resmi kaynak, uzman onaylı)

| Ürün | Don | Aşırı sıcak | Kaynak (T.C. Tarım ve Orman Bakanlığı) |
| --- | --- | --- | --- |
| Domates | −2 °C (bitki tamamen zarar görür) | 35 °C (meyve tutumu düzensizleşir) | Alata Bahçe Kültürleri Araştırma Enstitüsü, Örtüaltı Domates Yetiştiriciliği |
| Biber | 0 °C (çok kısa süre atlatılır; −2/−3 °C'de tamamen zararlanır) | 35 °C (büyüme çok yavaşlar) | Alata BKAE, Biber Yetiştiriciliği (2022) |
| Salatalık | 0 °C (sıfırın altında hemen etkilenir) | 30 °C (geçici solgunluk; 40 °C'de yanık) | Isparta İl Tarım ve Orman Müdürlüğü; Alata BKAE, Örtüaltı Hıyar Yetiştiriciliği (2022) |

Tam alıntılar ve bağlantılar `backend/config/esikler.yaml` içinde. Üç ürünün eşikleri 11.11.2026'da bir ziraat mühendisi tarafından onaylandı (`uzman_teyidi`); bu yüzden uyarılarda artık "teyit bekliyor" notu yok. Eşik değişirse teyit de yenilenmeli.

### Sera içi sensörler ve canlı hava

Sera cihazı (Deneyap Kart) sera içi sıcaklık/nem ve toprak nemini dakikada bir gönderir (`POST /okumalar` ya da `POST /api/sensor/okuma`). Cihaz bir kez seraya bağlanır: `POST /api/cihazlar {"cihaz_id": "sera-01", "sera_id": 1}`.

- Her okumaya o anki **canlı dış hava** (Open-Meteo current) eklenir.
- **Kalibrasyon:** son 14 günün okumalarından günün 3 saatlik dilimlerine göre (iç − dış) farkı öğrenilir; risk dış hava yerine **sera içi tahminle** hesaplanır, mesajlarda "sera içi … sensörle kalibre" yazar. Isıtıcı açıkken alınan okumalar öğrenmeye katılmaz.
- **Anlık uyarılar:** iç sıcaklık don eşiğine yaklaşırsa, sıcak eşiğini aşarsa ya da toprak nemi %30'un altına inerse tahmin beklenmeden Telegram mesajı (6 saatte bir).
- **Panel:** sera detayında "Şu an" kartları (canlı dış hava, sera içi, toprak nemi, kalibrasyon); grafikte sera içi ölçüm, sera içi tahmin ve dış tahmin çizgileri.
- **Karttan bağımsız gönderim:** `araclar/sensor_gonder.py` (yalnızca Python) herhangi bir kaynaktan veri yollar: tek okuma (`tek --sicaklik 4.2 --nem 81 --toprak 37`), veri kaydedici/Excel CSV'si (`csv --dosya olcumler.csv`), USB seri port (`seri --port COM3`; kart satır başına `sicaklik,nem,toprak` ya da JSON basar). Önce bir kez `bagla --cihaz sera-01 --sera 1 --kullanici admin --sifre …`. Windows'ta `SENSOR_GONDER.bat` aynısını sorarak yapar.
- **Simülasyon:** donanım hazır olana kadar `SENSOR_SIMULASYON=1` temsili seralara gerçekçi okumalar üretir (7 günlük geçmişle); her yerde "simülasyon" yazar. Gerçek cihaz bağlanan seraya simülasyon yazılmaz. Gerçek kurulumda `.env`'de `SENSOR_SIMULASYON=0`.

### Veri güncelliği

Tahmin: son 2 gün + önümüzdeki 7 gün, saatlik, 3 model, saat başı yenilenir. Geçmiş veri: servis her Pazartesi 03:17'de eğitim verisini bugüne kadar uzatır (arşiv verisi ~6 gün geriden gelir), tahmin düzeltmeyi ve modelleri yeniden eğitir; elle `POST /api/veri-guncelle` ya da `GUNCELLE.bat`. Dinamik eşikler her yıl son 10 yıldan yeniden hesaplanır.

### Tema

Panel açık ve koyu temayı destekler: varsayılan işletim sistemi tercihi, sağ üstteki düğmeyle değiştirilir ve hatırlanır; `?tema=koyu` bağlantısı sunum için.

### Web hesapları (kayıt ve giriş)

Docker kurulumunda sitede hesap sistemi varsayılan olarak açıktır (`GIRIS_ZORUNLU=1`, kapatmak için `0`; kod: `backend/app/hesap.py`, `backend/app/yetki.py`). Sayfalar: `/giris`, `/kayit`, `/sifre` (Telegram koduyla şifre), `/panel/` (yönetim paneli), `/panel/ciftci.html` (çiftçi ekranları, telefona göre), `/panel-eski` (önceki panel, yedek). `CALISTIR.bat` sonunda giriş bilgilerini ekrana yazar. Üç rol var:

- **Çiftçi:** telefonla kaydolur ve hesabı hemen açılır. Yalnızca kendi seralarını görür; sera ekler, ürününü değiştirir, siler. Hesabını kendisi silebilir; silince kaydı ve bütün verileri gider (KVKK). Kooperatifin verdiği kayıt koduyla kaydolursa mevcut kaydına bağlanır.
- **Kooperatif:** e-postayla kaydolur, yönetici onaylayınca giriş yapar. Yalnızca kendi kooperatifine bağlı çiftçileri ve seraları görür, yeni çiftçi ve sera kaydeder.
- **Yönetici:** sitede kayıtla açılamaz, silinemez. `.env` `YONETICILER` ile birden çok yönetici tanımlanabilir (ekipten her kişiye ayrı hesap); tanımlı değilse tek yönetici `yonetici@firatech.local`. Her şeyi görür ve yapar; kooperatif başvurularını onaylar, geçici şifre verir. Demo senaryoları ve cihaz ayarları yalnızca yöneticidedir. Paneldeki Hesaplar tablosunda Telegram'dan kaydolmuş ama web hesabı olmayan çiftçiler de listelenir (`GET /api/hesaplar/telegram`, yalnızca yönetici); bunlar bota `/web` yazarak web hesabı açar.

Telegram'dan kaydolmuş çiftçi bota `/web` yazar. Telegram'a 8 haneli tek kullanımlık bir kod gelir; çiftçi sitede bu kodu, telefonunu ve yeni şifresini girer. "Şifremi unuttum" da aynı yoldan çalışır: sitede telefon yazılınca kod Telegram'a gider. Kod 15 dakika geçerlidir, yanıtlarda hiç görünmez, veritabanında yalnızca özeti tutulur.

Hesaplar açılışta hazırlanır: yöneticiler (`.env` `YONETICILER`; tanımlı değilse tek yönetici `yonetici@firatech.local`), `ORNEK_VERI=1` ise örnek kooperatif `kooperatif@ornek.test` ve örnek çiftçi `0500 000 00 01` (Örnek Çiftçi A). Şifreler `.env`'deki `YONETICI_SIFRESI`, `KOOPERATIF_SIFRESI`, `CIFTCI_SIFRESI`'nden gelir (son ikisi boşsa `DEMO_SIFRESI`). Doluysa her açılışta hesaba yazılır ve sitede değiştirilemez; şifreyi değiştirmek için `.env`'i düzenleyip servisi yeniden başlatın. Boşsa ilk açılışta rastgele üretilir ve `docker compose exec backend cat /veri/hesaplar.txt` ile görülür. Diğer hesaplar için: `docker compose exec backend python -m app.hesap sifre <telefon|e-posta>`. Önceki sürümden geçerken `kurum` rolü `kooperatif` olur, `kurum@ornek.test` hesabı `kooperatif@ornek.test` adını alır, tanımlı listede olmayan yönetici hesapları ve örnek çiftçi (0500 000 00 02/03) web hesapları kaldırılır; çiftçi kayıtları ve seralar yerinde kalır. Hatalı giriş, kod ve kayıt kodu denemeleri aynı hesap için 15 dakikada 10 ile sınırlıdır (bir hesabın kilitlenmesi diğerlerini etkilemez); ayrıca tür başına genel bir üst sınır vardır.

### Güvenlik

- Şifreler PBKDF2-SHA256 (200.000 tur, tuzlu) ile saklanır. Çok bilinen ve tahmin edilebilir şifreler kabul edilmez. Giriş yanıt süresi hesabın var olup olmadığını ele vermez.
- Oturum: HMAC imzalı, HttpOnly, SameSite=Lax çerez, 12 saat. Şifre değişince diğer cihazlardaki oturumlar düşer. HTTPS arkasında `OTURUM_GUVENLI=1` ile çerez yalnızca HTTPS'te gider ve HSTS başlığı eklenir.
- Her yanıtta güvenlik başlıkları var: Content-Security-Policy (dış kaynaktan betik yok, çerçeveye gömülemez), X-Frame-Options, nosniff, Referrer-Policy; hesap ve sera verisi önbelleğe alınmaz.
- Başka bir siteden gelen yazma istekleri (CSRF) Origin başlığına bakılarak reddedilir; 256 KB'tan büyük istek gövdeleri kabul edilmez.
- Giriş zorunluyken cihaz ve bot uçları anahtarsız çalışmaz: `CIHAZ_API_ANAHTARI` ya da `BOT_API_ANAHTARI` boşsa (veya eski varsayılan "degistir-beni" ise) bu uçlar kapalıdır. `CALISTIR.bat` ve `GUNCELLE.bat` boş anahtarları rastgele üretir.
- API dokümantasyonu (`/docs`) giriş zorunluyken yalnızca yönetici oturumuyla açılır.
- Container'lar root olarak çalışmaz (`uygulama` kullanıcısı, `no-new-privileges`); bot container'ının dosya sistemi salt okunurdur. Veritabanı kapısı yalnızca bu bilgisayara açıktır.

### Çevrim dışı çalışma ve demo yedeği

İnternet kesilirse servis bunu 2 sn içinde fark eder: tahmin, canlı hava ve iklim eşikleri diskteki son veriden gelir, sensörler ve risk hesabı çalışmaya devam eder, Telegram mesajları kuyruğa alınıp bağlantı gelince gönderilir; panelde "Çevrim dışı mod" bandı çıkar, harita altlığı yüklenmezse seralar sade zeminde görünür.

| Betik | Ne yapar |
| --- | --- |
| `DEMO_YEDEKLE.bat` | Veritabanı + önbellekler + modeller → `kurulum/demo_yedek/` (final öncesi, internet varken) |
| `DEMO_GERI_YUKLE.bat` | Yedeği geri yükler (internet gerekmez) |
| `PROVA_CEVRIMDISI.bat` / `PROVA_CEVRIMDISI.bat bitir` | Servisi çevrim dışıymış gibi çalıştırır (prova) |

### Uyarı metni: yerel dil modeli

`LLM_SAGLAYICI=ollama` ile uyarı cümlelerini bilgisayardaki Ollama modeli yazar (varsayılan `gemma3:4b`, internet gerekmez). Metindeki her saat, sıcaklık, ilçe ve ürün `dogrulama.py` ile risk çıktısına karşı kontrol edilir; 3 denemede tutmazsa ya da Ollama yoksa sabit şablon gider. Sera adı, risk skoru, demo ve (teyitsiz eşikte) "teyit bekliyor" notlarını kod ekler. Aynı ilçe/ürün/pencere için tek çağrı yapılır. **Uyarı modeli beklemez:** metin arka planda üretilir; `LLM_BEKLEME_SN` (4 sn) içinde yetişmezse uyarı şablonla hemen gider, metin sonraki mesajlarda kullanılır. Açılışta model belleğe yüklenir ve 24 saat tutulur (soğuk açılış ~40 sn yalnızca bir kez).

### Tahmin düzeltme

`python -m app.model.duzeltme --veri veri/kumluca.csv` her model için ay × saat sapmasını öğrenir. **Canlıda şu an kapalı** (`esikler.yaml` → `veri.tahmin_duzeltme: false`; `TAHMIN_DUZELTME=1` ile açılır). Sebep (#4): referans alınan "gerçekleşen" sıcaklık ölçüm değil, Open-Meteo arşivinin Kumluca'da döndürdüğü ECMWF IFS 9 km analizi; ızgara noktası kasabanın kuzeyindeki soğuk tarafa düşüyor. Görülen "ECMWF gece +4 °C fazla sıcak" sapması büyük ölçüde bu iki ızgara hücresi arasındaki fark olabilir ve düzeltme kıyıdaki seralarda fazla don uyarısı üretebilir. İstasyon ölçümüyle (Antalya, WMO 17300) yeniden test edilip doğrulanınca açılacak. Sera sensörü bağlı seralarda kalibrasyon bu sorunu yerel ölçümle zaten giderir.

### Geriye dönük test

"Sistem geçmiş bir don gecesinde kaç saat önce uyarırdı?" → [backtest/README.md](backtest/README.md)

Çiftçi kaydı ve Telegram eşleştirme:

```bash
curl -X POST localhost:8000/api/register-farmer -H 'content-type: application/json' -d '{
  "ad": "Ahmet Yılmaz", "telefon": "05xx",
  "seralar": [{"ad": "Sera 1", "urun": "domates", "enlem": 36.356, "boylam": 30.281}]
}'
# → {"kayit_kodu": "A1B2C3", ...}   Çiftçi Telegram'da botu açıp: /start A1B2C3
```

## Hızlı başlangıç (yalnızca backend, veritabanısız)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest                       # risk hesabının testleri
uvicorn app.main:app --reload
```

Servis açıldıktan sonra `http://localhost:8000/docs` adresinde API dokümantasyonu görünür (burada giriş kapalı; `GIRIS_ZORUNLU=1` iken `/docs` yalnızca yönetici oturumuyla açılır).

## Ekip

| Üye | Rol |
| --- | --- |
| Alieren Kaya | Takım kaptanı · servis iskeleti, demo ekranı, saha görüşmeleri, sunum |
| Muhammed Abdullah Demir | Veri ve risk adımları, eşikler, kalibrasyon, geriye dönük test |
| Yusuf Şimşek | Uyarı ve doğrulama adımları, dil modeli istemleri |
| Mehmet Aydemir | Deneyap Kart kodu, sera maketi, ısıtma ve sulama düzeneği |

Fırat Üniversitesi, Yapay Zekâ ve Veri Mühendisliği.

## Akademik temel

Demir, M. A. ve ark., "Multi-Criteria Extreme Weather Forecasting Using Dynamic Thresholding and Machine Learning", The International Conference on Smart Cities & Applications (SCA'26), kabul edildi.

## Veri kaynağı

Hava durumu verisi: [Open-Meteo](https://open-meteo.com/) (CC BY 4.0). Weather data by Open-Meteo.com

## Final öncesi ve final sırasında yapılanlar

Şartname gereği finalde hangi kısmın önceden hazırlandığını, hangisinin 24 saat içinde geliştirildiğini ayrıca göstereceğiz. Bunu commit geçmişi ve `final-24-saat` etiketinden sonraki değişiklikler üzerinden yapacağız.
