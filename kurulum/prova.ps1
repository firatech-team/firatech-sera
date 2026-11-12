# Fıratech — internetsiz prova: PROVA_CEVRIMDISI.bat (aç) / PROVA_CEVRIMDISI.bat bitir (kapat)
#   Servis çevrim dışıymış gibi çalışır: tahmin ve canlı hava diskteki son veriden, Telegram mesajları kuyrukta.
param([string]$islem = "basla")
$ErrorActionPreference = "Continue"
$Kok = Split-Path -Parent $PSScriptRoot
Set-Location $Kok
$Yedek = Join-Path $PSScriptRoot "demo_yedek"
function Yaz($m) { Write-Host ("[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $m) -ForegroundColor Cyan }
if ($islem -eq "bitir") { $env:CEVRIMDISI = "0"; Yaz "Çevrim dışı prova kapatılıyor" }
else { $env:CEVRIMDISI = "1"; Yaz "Çevrim dışı prova açılıyor (kapatmak için: PROVA_CEVRIMDISI.bat bitir)" }
. (Join-Path $PSScriptRoot "sertifika.ps1")   # HTTPS araya giren yazılım varsa container için kök sertifikalar
docker compose up -d backend
Yaz "BITTI — panel: http://localhost:8000/panel/"
