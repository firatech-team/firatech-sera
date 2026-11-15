#!/bin/sh
# Fıratech veritabanı yedeği (üretim). Proje kökünden ya da cron'dan çalıştırılır.
# Kullanım:   ./deploy/yedek.sh [hedef_klasor]
# Cron (her gece 03:30):  30 3 * * * cd /opt/firatech && ./deploy/yedek.sh >> /var/log/firatech-yedek.log 2>&1
set -eu

KLASOR="${1:-/opt/firatech/yedekler}"
PROJE="$(cd "$(dirname "$0")/.." && pwd)"
TARIH="$(date +%Y%m%d-%H%M)"
DOSYA="$KLASOR/firatech-$TARIH.sql.gz"

mkdir -p "$KLASOR"
cd "$PROJE"

# pg_dump container içinde çalışır; kullanıcı/veritabanı adı container'ın kendi ortamından (.env) gelir.
docker compose -f docker-compose.prod.yml exec -T db \
  sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > "$DOSYA"

# Boş/bozuk yedek bırakma
if [ ! -s "$DOSYA" ]; then
  echo "HATA: yedek boş, siliniyor: $DOSYA" >&2
  rm -f "$DOSYA"
  exit 1
fi

# 14 günden eski yedekleri temizle
find "$KLASOR" -name 'firatech-*.sql.gz' -mtime +14 -delete 2>/dev/null || true
echo "$(date '+%Y-%m-%d %H:%M') yedek alındı: $DOSYA ($(du -h "$DOSYA" | cut -f1))"

# Geri yükleme (gerekirse):
#   gunzip -c YEDEK.sql.gz | docker compose -f docker-compose.prod.yml exec -T db \
#     sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
