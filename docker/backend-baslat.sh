#!/bin/sh
# Backend başlatma: veri klasörünün sahibini düzeltip root yetkisini bırakır.
set -e
if [ "$(id -u)" = "0" ]; then
  mkdir -p /veri/modeller
  chown -R uygulama:uygulama /veri
  [ -f /veri/hesaplar.txt ] && chmod 600 /veri/hesaplar.txt
  exec setpriv --reuid=uygulama --regid=uygulama --init-groups --inh-caps=-all -- "$@"
fi
exec "$@"
