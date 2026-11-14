# Fıratech — 1D-CNN denemesi: PyTorch'lu imaj derlenir, CNN container içinde gerçek veriyle eğitilir (ETKİNLEŞTİRİLMEZ).
#   Çalıştırma: CNN_DENE.bat. İmaj ~1 GB büyür; ilk derleme 5-10 dakika sürebilir.
$ErrorActionPreference = "Continue"
$Kok = Split-Path -Parent $PSScriptRoot
$Sonuc = Join-Path $PSScriptRoot "sonuc"
New-Item -ItemType Directory -Force -Path $Sonuc | Out-Null
$Log = Join-Path $Sonuc "cnn_log.txt"
"" | Out-File $Log -Encoding utf8
function Yaz($m) { $s = "[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $m; Write-Host $s -ForegroundColor Cyan; Add-Content $Log $s -Encoding utf8 }
Set-Location $Kok
Yaz "1/3 PyTorch'lu imaj derleniyor"
docker compose build --build-arg ML_TORCH=1 backend 2>&1 | ForEach-Object { "$_" } | Add-Content $Log -Encoding utf8
Yaz ("  çıkış kodu: {0}" -f $LASTEXITCODE)
. (Join-Path $PSScriptRoot "sertifika.ps1")   # HTTPS araya giren yazılım varsa container için kök sertifikalar
docker compose up -d 2>&1 | ForEach-Object { "$_" } | Add-Content $Log -Encoding utf8
for ($i = 0; $i -lt 60; $i++) { try { Invoke-RestMethod "http://localhost:8000/api/saglik" -TimeoutSec 5 | Out-Null; break } catch { Start-Sleep 3 } }
foreach ($olay in "don", "sicak") {
    Yaz "2/3 1D-CNN eğitimi: $olay"
    docker compose exec -T -u uygulama backend python -m app.model.egitim --veri veri/kumluca.csv --olay $olay --algoritma cnn --dizin /veri/modeller_aday 2>&1 |
        ForEach-Object { "$_" } | Out-File (Join-Path $Sonuc "model_cnn_$olay.txt") -Encoding utf8
}
Yaz "3/3 BITTI — sonuçlar: kurulum\sonuc\model_cnn_*.txt"
