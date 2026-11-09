# Fıratech — demo yedeği: veritabanı (pg_dump) + /veri birimi (tahmin, canlı hava ve iklim önbellekleri, modeller)
#   Final öncesi, internet varken ve panel istediğiniz durumdayken çalıştırın: DEMO_YEDEKLE.bat
$ErrorActionPreference = "Continue"
$Kok = Split-Path -Parent $PSScriptRoot
Set-Location $Kok
$Yedek = Join-Path $PSScriptRoot "demo_yedek"
function Yaz($m) { Write-Host ("[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $m) -ForegroundColor Cyan }
New-Item -ItemType Directory -Force -Path $Yedek | Out-Null
Yaz "1/2 veritabanı yedekleniyor"
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB" > /tmp/firatech.dump'
docker compose cp db:/tmp/firatech.dump (Join-Path $Yedek "firatech.dump")
Yaz "2/2 önbellekler ve modeller yedekleniyor"
$veri = Join-Path $Yedek "veri"
if (Test-Path $veri) { Remove-Item -Recurse -Force $veri }
docker compose cp backend:/veri $veri
Get-Date -Format "s" | Out-File (Join-Path $Yedek "zaman.txt") -Encoding utf8
Yaz ("BITTI — yedek: {0} ({1:N1} MB)" -f $Yedek, ((Get-ChildItem $Yedek -Recurse | Measure-Object Length -Sum).Sum / 1MB))
