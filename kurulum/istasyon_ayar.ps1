# Fıratech — istasyon ölçümüyle uyarı ayarı taraması (#4). ISTASYON_AYAR.bat çift tıklanınca çalışır.
#   Script container içinde çalışır (internet ve Python paketleri orada); rapor backtest\istasyon_ayar_taramasi.md
#   Veri ilk çalıştırmada indirilip container'ın /veri klasörüne önbelleğe yazılır; sonraki çalıştırmalar hızlıdır.
$ErrorActionPreference = "Continue"
$Kok = Split-Path -Parent $PSScriptRoot
$Sonuc = Join-Path $PSScriptRoot "sonuc"
New-Item -ItemType Directory -Force -Path $Sonuc | Out-Null
$Log = Join-Path $Sonuc "istasyon_ayar_log.txt"
"" | Out-File $Log -Encoding utf8
function Yaz($m) { $s = "[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $m; Write-Host $s -ForegroundColor Cyan; Add-Content $Log $s -Encoding utf8 }
Set-Location $Kok
$OutputEncoding = New-Object System.Text.UTF8Encoding $false
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
Yaz "1/3 servis ayakta mı"
. (Join-Path $PSScriptRoot "sertifika.ps1")   # HTTPS araya giren yazılım varsa container için kök sertifikalar
& docker compose up -d --build 2>&1 | ForEach-Object { "$_" } | Add-Content $Log -Encoding utf8
Yaz "2/3 test dosyaları container'a kopyalanıyor"
& docker compose cp "backtest/." "backend:/tmp/backtest" 2>&1 | ForEach-Object { "$_" } | Add-Content $Log -Encoding utf8
Yaz "3/3 ayarlar taranıyor (ilk seferde veri indirilir, birkaç dakika sürer)"
$Rapor = Join-Path $Kok "backtest\istasyon_ayar_taramasi.md"
$cikti = & docker compose exec -T -e PYTHONIOENCODING=utf-8 backend python /tmp/backtest/istasyon_ayar_taramasi.py --rapor - 2>&1
$kod = $LASTEXITCODE
$hatalar = @($cikti | Where-Object { $_ -is [System.Management.Automation.ErrorRecord] } | ForEach-Object { $_.ToString() })
$metin = @($cikti | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] } | ForEach-Object { "$_" })
$hatalar | ForEach-Object { Add-Content $Log $_ -Encoding utf8 }
Yaz ("  çıkış kodu: {0}" -f $kod)
if ($kod -eq 0) {
    [System.IO.File]::WriteAllText($Rapor, ($metin -join "`n") + "`n", (New-Object System.Text.UTF8Encoding $false))
    Yaz "BITTI — rapor: backtest\istasyon_ayar_taramasi.md"
} else {
    Yaz "HATA: tarama tamamlanmadı, rapor yazılmadı. Son satırlar (tamamı: kurulum\sonuc\istasyon_ayar_log.txt):"
    $hatalar | Select-Object -Last 15 | ForEach-Object { Write-Host "  $_" -ForegroundColor Yellow }
}
