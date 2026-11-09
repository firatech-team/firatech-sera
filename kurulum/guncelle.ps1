# Fıratech — güncelleme: imajı yeniden derler, tahmin düzeltmeyi ve modelleri container İÇİNDE eğitip etkinleştirir.
#   Çalıştırma: GUNCELLE.bat dosyasına çift tıklayın. Önce CALISTIR.bat bir kez çalışmış olmalı (backend\veri\kumluca.csv).
$ErrorActionPreference = "Continue"
$Kok = Split-Path -Parent $PSScriptRoot
$Sonuc = Join-Path $PSScriptRoot "sonuc"
New-Item -ItemType Directory -Force -Path $Sonuc | Out-Null
$Log = Join-Path $Sonuc "guncelle_log.txt"
"" | Out-File $Log -Encoding utf8
function Yaz($m) { $s = "[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $m; Write-Host $s -ForegroundColor Cyan; Add-Content $Log $s -Encoding utf8 }
function Calistir($aciklama, [string[]]$komut) {
    Yaz $aciklama
    & docker @komut 2>&1 | ForEach-Object { "$_" } | Add-Content $Log -Encoding utf8
    Yaz ("  çıkış kodu: {0}" -f $LASTEXITCODE)
}
Set-Location $Kok
if (-not (Test-Path "backend\veri\kumluca.csv")) { Yaz "backend\veri\kumluca.csv yok: önce CALISTIR.bat"; exit 1 }

Calistir "1/5 imaj derleniyor ve servis yeniden başlatılıyor" @("compose", "up", "-d", "--build")
for ($i = 0; $i -lt 60; $i++) { try { Invoke-RestMethod "http://localhost:8000/api/saglik" -TimeoutSec 5 | Out-Null; break } catch { Start-Sleep 3 } }
Calistir "2/5 tahmin düzeltme öğreniliyor" @("compose", "exec", "-T", "backend", "python", "-m", "app.model.duzeltme", "--veri", "veri/kumluca.csv")
Calistir "3/5 don modeli (lojistik) eğitiliyor ve etkinleştiriliyor" @("compose", "exec", "-T", "backend", "python", "-m", "app.model.egitim", "--veri", "veri/kumluca.csv", "--olay", "don", "--algoritma", "lojistik", "--etkin")
Calistir "4/5 aşırı sıcak modeli (lojistik) eğitiliyor ve etkinleştiriliyor" @("compose", "exec", "-T", "backend", "python", "-m", "app.model.egitim", "--veri", "veri/kumluca.csv", "--olay", "sicak", "--algoritma", "lojistik", "--etkin")
Yaz "5/5 hat yeniden çalıştırılıyor"
try {
    Invoke-RestMethod -Method Post "http://localhost:8000/api/hesapla?bildir=false" -TimeoutSec 180 | ConvertTo-Json -Depth 6 | Out-File (Join-Path $Sonuc "guncelle_hesapla.json") -Encoding utf8
    Invoke-RestMethod "http://localhost:8000/api/model" | ConvertTo-Json -Depth 6 | Out-File (Join-Path $Sonuc "guncelle_model.json") -Encoding utf8
    Invoke-RestMethod "http://localhost:8000/api/ozet" | ConvertTo-Json -Depth 6 | Out-File (Join-Path $Sonuc "guncelle_ozet.json") -Encoding utf8
} catch { Yaz "API hatası: $_" }
Yaz "BITTI — panel: http://localhost:8000/panel/"
