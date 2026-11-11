# Fıratech — istasyon ölçümüyle geriye dönük test (#4). ISTASYON_TESTI.bat çift tıklanınca çalışır.
#   Script container içinde çalışır (internet ve Python paketleri orada); rapor backtest\sonuc_antalya_istasyon.md
$ErrorActionPreference = "Continue"
$Kok = Split-Path -Parent $PSScriptRoot
$Sonuc = Join-Path $PSScriptRoot "sonuc"
New-Item -ItemType Directory -Force -Path $Sonuc | Out-Null
$Log = Join-Path $Sonuc "istasyon_testi_log.txt"
"" | Out-File $Log -Encoding utf8
function Yaz($m) { $s = "[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $m; Write-Host $s -ForegroundColor Cyan; Add-Content $Log $s -Encoding utf8 }
Set-Location $Kok
# Türkçe karakterler bozulmasın: docker'a giden ve gelen metin UTF-8
$OutputEncoding = New-Object System.Text.UTF8Encoding $false
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
Yaz "1/2 servis ayakta mı"
& docker compose up -d 2>&1 | ForEach-Object { "$_" } | Add-Content $Log -Encoding utf8
Yaz "2/2 Antalya istasyonu (WMO 17300) ile 3 kış test ediliyor (birkaç dakika sürer)"
$Rapor = Join-Path $Kok "backtest\sonuc_antalya_istasyon.md"
$cikti = Get-Content (Join-Path $Kok "backtest\istasyon_testi.py") -Raw -Encoding UTF8 |
    docker compose exec -T -e PYTHONIOENCODING=utf-8 backend python - --rapor - 2>> $Log
[System.IO.File]::WriteAllText($Rapor, ($cikti -join "`n") + "`n", (New-Object System.Text.UTF8Encoding $false))
Yaz ("  çıkış kodu: {0}" -f $LASTEXITCODE)
Yaz "BITTI — rapor: backtest\sonuc_antalya_istasyon.md"
