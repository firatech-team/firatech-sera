# Fıratech — güncelleme: imajı yeniden derler; geçmiş veriyi bugüne uzatır, tahmin düzeltmeyi ve modelleri container İÇİNDE yeniler.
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

if (Test-Path ".env") { . (Join-Path $PSScriptRoot "anahtarlar.ps1") }  # boş/varsayılan anahtarlar için rastgele değer
. (Join-Path $PSScriptRoot "sertifika.ps1")   # HTTPS araya giren yazılım varsa container için kök sertifikalar
Calistir "1/3 imaj derleniyor ve servis yeniden başlatılıyor" @("compose", "up", "-d", "--build")
for ($i = 0; $i -lt 60; $i++) { try { Invoke-RestMethod "http://localhost:8000/api/saglik" -TimeoutSec 5 | Out-Null; break } catch { Start-Sleep 3 } }
Calistir "2/3 geçmiş veri bugüne kadar uzatılıyor; tahmin düzeltme ve modeller yenileniyor" @("compose", "exec", "-T", "-u", "uygulama", "backend", "python", "-m", "app.model.guncelle")
Yaz "3/3 hat yeniden çalıştırılıyor (container içinden; panel girişi açık olsa da çalışır)"
$py = @'
import json
from app import hesaplama
from app.model import cikarim, guncelle
o = hesaplama.calistir(bildir=False)
print(json.dumps({"hesaplama": {k: o.get(k) for k in ("zaman", "sera_sayisi", "kayit_sayisi", "yuksek", "kalibre_sera", "tahmin_duzeltme", "veri_kaynaklari", "hatalar")},
                  "model": cikarim.durum(), "veri": guncelle.son_durum()}, ensure_ascii=False, default=str, indent=2))
'@
$py | docker compose exec -T -u uygulama backend python - 2>&1 | Out-File (Join-Path $Sonuc "guncelle_sonuc.json") -Encoding utf8
Yaz "BITTI — panel: http://localhost:8000/panel/"
