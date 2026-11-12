# Fıratech — demo yedeğini geri yükler (internet gerekmez): DEMO_GERI_YUKLE.bat
$ErrorActionPreference = "Continue"
$Kok = Split-Path -Parent $PSScriptRoot
Set-Location $Kok
$Yedek = Join-Path $PSScriptRoot "demo_yedek"
function Yaz($m) { Write-Host ("[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $m) -ForegroundColor Cyan }
if (-not (Test-Path (Join-Path $Yedek "firatech.dump"))) { Yaz "Yedek yok: önce DEMO_YEDEKLE.bat"; exit 1 }
Yaz ("Yedek zamanı: {0}" -f (Get-Content (Join-Path $Yedek "zaman.txt")))
Yaz "1/3 servisler başlatılıyor"
. (Join-Path $PSScriptRoot "sertifika.ps1")   # HTTPS araya giren yazılım varsa container için kök sertifikalar
docker compose up -d db
Start-Sleep 5
docker compose stop backend bot
Yaz "2/3 veritabanı geri yükleniyor"
docker compose cp (Join-Path $Yedek "firatech.dump") db:/tmp/firatech.dump
docker compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists /tmp/firatech.dump'
Yaz "3/3 önbellekler ve modeller geri yükleniyor"
docker compose cp (Join-Path $Yedek "veri\.") backend:/veri
docker compose up -d
Yaz "BITTI — panel: http://localhost:8000/panel/"
