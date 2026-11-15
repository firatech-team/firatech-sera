# Canlıya alma (üretim) — adım adım

Bu belge, Fıratech'i internete açık bir sunucuya (VPS) kurmanın adımlarıdır. Sistem tek bir sunucuda çalışır:
backend + PostGIS veritabanı + Telegram botu + Caddy (HTTPS). Herkes tek bir adresten (ör.
`https://alanadiniz.com`) girer; cihaz, web ve Telegram hepsi aynı veritabanına yazar.

Yerel geliştirme/demo için bu belgeyi KULLANMAYIN; onun için `docker-compose.yml` ve `README.md` yeterli.

## 0. Gerekenler
- Bir VPS (ör. Hetzner CX22: 2 vCPU / 4 GB RAM ~ aylık birkaç euro) — Ubuntu 22.04/24.04.
- Bir alan adı (ör. `alanadiniz.com`).
- BotFather'dan **üretim için ayrı** bir Telegram bot token'ı (demo botundan farklı).

## 1. Alan adını sunucuya yönlendir (DNS)
Sunucuyu kiralayınca bir genel IP alırsın. Alan adı sağlayıcısında bir **A kaydı** ekle:
`alanadiniz.com  →  <SUNUCU_IP>`. (İstersen `www` için de.) Yayılması birkaç dakika sürebilir.

## 2. Sunucuya bağlan ve Docker'ı kur
SSH ile gir (`ssh root@<SUNUCU_IP>`), sonra:
```
apt update && apt -y upgrade
curl -fsSL https://get.docker.com | sh
```
Docker Compose eklentisi Docker ile birlikte gelir. Kontrol: `docker compose version`.

## 3. Güvenlik duvarı (yalnızca 22/80/443 açık)
```
apt -y install ufw
ufw allow OpenSSH
ufw allow 80
ufw allow 443
ufw --force enable
```
Veritabanı ve backend portu dışarı açılmaz (compose host'a yalnızca Caddy'nin 80/443'ünü verir).

## 4. Projeyi getir
```
mkdir -p /opt/firatech && cd /opt/firatech
git clone https://github.com/firatech-team/firatech-sera.git .
```
(Depo özel ise bir GitHub erişim anahtarı/jetonu gerekir.)

## 5. Ortam dosyasını (.env) hazırla
```
cp .env.prod.example .env
# Güçlü anahtarları üret:
openssl rand -hex 32   # OTURUM_ANAHTARI için
openssl rand -hex 32   # BOT_API_ANAHTARI için
openssl rand -hex 32   # CIHAZ_API_ANAHTARI için
openssl rand -hex 16   # POSTGRES_PASSWORD için
nano .env
```
`.env`'de doldur:
- `SITE_DOMAIN` ve `SITE_ADRESI` → alan adın.
- `OTURUM_ANAHTARI`, `BOT_API_ANAHTARI`, `CIHAZ_API_ANAHTARI` → üretilen değerler.
- `POSTGRES_PASSWORD` → güçlü bir şifre.
- `TELEGRAM_BOT_TOKEN` → üretim botunun token'ı.
- `YONETICILER` → ekip (eposta|Ad Soyad|sifre, virgülle ayrık); `KOOPERATIF_SIFRESI`, `CIFTCI_SIFRESI`.
- Güvenlik için `DEMO_GERCEK_SERALAR=0` kalsın (gerçek çiftçilere demo mesajı gitmesin).

`$` ve `#` içeren şifre kullanma (docker compose bunları özel sayar).

## 6. Başlat
```
docker compose -f docker-compose.prod.yml up -d --build
```
İlk derleme birkaç dakika sürer. Caddy, alan adın için sertifikayı birkaç saniyede alır (DNS yayıldıysa).

Kontrol:
```
docker compose -f docker-compose.prod.yml ps          # hepsi running/healthy
docker compose -f docker-compose.prod.yml logs -f caddy   # sertifika alındı mı
curl -I https://alanadiniz.com/api/saglik             # 200 dönmeli
```
Tarayıcıda `https://alanadiniz.com/giris` → yönetici hesaplarınla gir.

## 7. Günlük yedek (cron)
```
crontab -e
# şu satırı ekle (her gece 03:30):
30 3 * * * cd /opt/firatech && ./deploy/yedek.sh >> /var/log/firatech-yedek.log 2>&1
```
Elle yedek: `./deploy/yedek.sh`. Geri yükleme komutu `deploy/yedek.sh` içinde yorumda.

## 8. Prototip kartını buluta yönlendir (donanım ekibi)
Kartın `gizli.h` dosyasında:
- `SUNUCU="https://alanadiniz.com"` (artık aynı Wi-Fi şartı yok; kart her internetli ağdan bağlanır).
- `CIHAZ_ANAHTARI` → `.env`'deki `CIHAZ_API_ANAHTARI` ile birebir aynı.
- Firmware HTTPS konuşabilmeli (adres `https://` ise `WiFiClientSecure`).

## Güncelleme (yeni sürüm çıkınca)
```
cd /opt/firatech
git pull
docker compose -f docker-compose.prod.yml up -d --build
```
Veriler kalıcı birimlerde; güncelleme veriyi silmez.

## Durdurma / kaldırma
- Durdur: `docker compose -f docker-compose.prod.yml down` (veriler kalır).
- Verilerle birlikte tamamen sil: `down -v` (DİKKAT: veritabanı silinir).

## Notlar
- Yalnızca Caddy dışarı açıktır; backend ve veritabanı yalnızca iç ağdadır.
- Çerezler HTTPS'e kilitli (`OTURUM_GUVENLI=1`), HSTS açık.
- Aynı Telegram token'ını başka bir yerde (yerel kopya) aynı anda çalıştırma — çakışır.
