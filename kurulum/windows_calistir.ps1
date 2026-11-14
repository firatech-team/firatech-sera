# Fıratech — Windows'ta tek seferde kurulum ve doğrulama
#   Çalıştırma: CALISTIR.bat dosyasına çift tıklayın (ya da: powershell -ExecutionPolicy Bypass -File kurulum\windows_calistir.ps1)
#
# Yaptıkları (her adım kurulum\sonuc\ altına yazılır; bir adım hata verirse diğerleri yine çalışır):
#   1. Docker varsa: docker compose up -d --build, sağlık kontrolü, hattı çalıştırma, özet
#   2. Python sanal ortamı (backend\.venv) ve bağımlılıklar
#   3. Geriye dönük test: Şubat 2025 don dönemi (Previous Runs + ERA5) → sonuc\backtest.md
#   4. Eğitim verisi (2022–2026, Open-Meteo) ve model eğitimi (don, sıcak) → sonuc\model_*.txt
#      Modeller ETKİNLEŞTİRİLMEZ; metrikler incelendikten sonra karar verilir.

$ErrorActionPreference = "Continue"
$Kok = Split-Path -Parent $PSScriptRoot
$Sonuc = Join-Path $PSScriptRoot "sonuc"
New-Item -ItemType Directory -Force -Path $Sonuc | Out-Null
$Log = Join-Path $Sonuc "log.txt"
"" | Out-File $Log -Encoding utf8
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

function Yaz($m) { $s = "[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $m; Write-Host $s -ForegroundColor Cyan; Add-Content $Log $s -Encoding utf8 }
function Durum($ad, $deger) { Add-Content (Join-Path $Sonuc "durum.txt") "$ad=$deger" -Encoding utf8 }
"" | Out-File (Join-Path $Sonuc "durum.txt") -Encoding utf8
Set-Location $Kok
Yaz "Kök klasör: $Kok"

# ------------------------------------------------------------------ 1. Docker
Yaz "1/4 Docker kontrol ediliyor"
$dockerVar = $false
try { docker info --format "{{.ServerVersion}}" 2>&1 | Tee-Object -Append $Log | Out-Null; if ($LASTEXITCODE -eq 0) { $dockerVar = $true } } catch {}
if ($dockerVar) {
    Durum "docker" "var"
    if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env" }
    . (Join-Path $PSScriptRoot "anahtarlar.ps1")  # boş/varsayılan OTURUM_ANAHTARI ve BOT_API_ANAHTARI için rastgele değer
    . (Join-Path $PSScriptRoot "sertifika.ps1")   # HTTPS araya giren yazılım varsa container için kök sertifikalar
    Yaz "docker compose up -d --build (ilk seferde birkaç dakika sürer)"
    docker compose up -d --build 2>&1 | Tee-Object -Append $Log | Out-Null
    Durum "compose_up" $LASTEXITCODE
    $saglikli = $false
    for ($i = 0; $i -lt 60; $i++) {
        try { $r = Invoke-RestMethod "http://localhost:8000/api/saglik" -TimeoutSec 5; $saglikli = $true; break } catch { Start-Sleep 5 }
    }
    Durum "api_saglik" $saglikli
    if ($saglikli) {
        Yaz "Servis ayakta; hat çalıştırılıyor"
        $py = 'import json; from app import hesaplama; print(json.dumps(hesaplama.calistir(bildir=False), ensure_ascii=False, default=str))'
        $py | docker compose exec -T -u uygulama backend python - 2>&1 | Out-File (Join-Path $Sonuc "hesapla.json") -Encoding utf8
        docker compose ps 2>&1 | Out-File (Join-Path $Sonuc "compose_ps.txt") -Encoding utf8
        docker compose logs --tail 80 backend 2>&1 | Out-File (Join-Path $Sonuc "backend_log.txt") -Encoding utf8
        docker compose logs --tail 30 bot 2>&1 | Out-File (Join-Path $Sonuc "bot_log.txt") -Encoding utf8
        Yaz "Panel: http://localhost:8000/panel/"
        # İlk açılışta oluşan hesaplar (şifreler .env'de verilmediyse rastgele): ekrana ve sonuc klasörüne
        $hesaplar = docker compose exec -T backend sh -c "cat /veri/hesaplar.txt 2>/dev/null" 2>$null
        if ($hesaplar) {
            $hesaplar | Out-File (Join-Path $Sonuc "hesaplar.txt") -Encoding utf8
            Yaz "Giriş bilgileri (kurulum\sonuc\hesaplar.txt dosyasında da var):"
            $hesaplar | ForEach-Object { Write-Host "    $_" -ForegroundColor Yellow }
        }
    } else {
        docker compose logs --tail 120 2>&1 | Out-File (Join-Path $Sonuc "compose_log.txt") -Encoding utf8
        Yaz "Servis 5 dakikada ayağa kalkmadı; compose_log.txt'ye bakın"
    }
} else {
    Durum "docker" "yok"
    Yaz "Docker Desktop bulunamadı ya da çalışmıyor; Docker adımı atlandı"
}

# ------------------------------------------------------------------ 2. Python ortamı
Yaz "2/4 Python ortamı"
function PyCalistir($aday) {
    # "py -3.11" → komut "py", ilk argüman "-3.11"; "python" → yalnızca komut
    $parca = $aday.Split(" ")
    $ilk = @(); if ($parca.Length -gt 1) { $ilk = $parca[1..($parca.Length-1)] }
    return ,@($parca[0], $ilk)
}
$py = $null
foreach ($aday in @("py -3.11", "py -3.12", "py -3.10", "python")) {
    $k = PyCalistir $aday
    try {
        $v = & $k[0] @($k[1]) --version 2>&1
        if ($LASTEXITCODE -eq 0 -and "$v" -match "Python 3\.(1[0-3])") { $py = $aday; break }
    } catch {}
}
if (-not $py) { Yaz "Python 3.10+ bulunamadı; kalan adımlar atlandı"; Durum "python" "yok"; Yaz "BITTI"; exit 1 }
Durum "python" $py
$venv = Join-Path $Kok "backend\.venv"
if (-not (Test-Path "$venv\Scripts\python.exe")) {
    $k = PyCalistir $py
    & $k[0] @($k[1]) -m venv $venv 2>&1 | Tee-Object -Append $Log | Out-Null
}
$P = "$venv\Scripts\python.exe"
& $P -m pip install --upgrade pip -q 2>&1 | Out-Null
Yaz "Bağımlılıklar kuruluyor (birkaç dakika)"
& $P -m pip install -q -r backend\requirements.txt 2>&1 | Tee-Object -Append $Log | Out-Null
Durum "pip" $LASTEXITCODE
Push-Location backend
& $P -m pytest -q 2>&1 | Select-Object -Last 3 | Out-File (Join-Path $Sonuc "pytest.txt") -Encoding utf8
Pop-Location

# ------------------------------------------------------------------ 3. Geriye dönük test
Yaz "3/4 Geriye dönük test: Şubat 2025 (Previous Runs + ERA5)"
New-Item -ItemType Directory -Force -Path "backtest\veri" | Out-Null
$bt = "backtest\veri\kumluca_2025_subat.csv"
& $P backtest\indir.py --baslangic 2025-02-10 --bitis 2025-03-05 --cikti $bt 2>&1 | Tee-Object -Append $Log | Out-Null
Durum "backtest_veri" (Test-Path $bt)
if (Test-Path $bt) {
    $rapor = Join-Path $Sonuc "backtest.md"
    "# Geriye dönük test — Kumluca, Şubat 2025`n" | Out-File $rapor -Encoding utf8
    foreach ($esik in @("2", "0")) {
        "`n## Eşik $esik °C — dönem`n" | Add-Content $rapor -Encoding utf8
        foreach ($g in 1, 2, 3) {
            & $P backtest\calistir.py --veri $bt --donem --gun-once $g --esik $esik 2>&1 | Add-Content $rapor -Encoding utf8
            "" | Add-Content $rapor -Encoding utf8
        }
    }
    "`n## Gece gece (eşik 2 °C)`n" | Add-Content $rapor -Encoding utf8
    foreach ($gece in @("2025-02-20","2025-02-21","2025-02-22","2025-02-23","2025-02-24","2025-02-25","2025-02-26")) {
        & $P backtest\calistir.py --veri $bt --gece $gece --esik 2 2>&1 | Add-Content $rapor -Encoding utf8
        "" | Add-Content $rapor -Encoding utf8
    }
    Yaz "Rapor: $rapor"
}

# ------------------------------------------------------------------ 4. Model
Yaz "4/4 Eğitim verisi indiriliyor (2022-01 – 2026-10, birkaç dakika)"
New-Item -ItemType Directory -Force -Path "backend\veri" | Out-Null
Push-Location backend
& $P -m app.model.veri_hazirla --baslangic 2022-01-01 --bitis 2026-10-31 --cikti veri\kumluca.csv 2>&1 | Tee-Object -Append $Log | Out-Null
Durum "egitim_veri" (Test-Path "veri\kumluca.csv")
if (Test-Path "veri\kumluca.csv") {
    foreach ($olay in "don", "sicak") {
        Yaz "Model eğitimi: $olay"
        & $P -m app.model.egitim --veri veri\kumluca.csv --olay $olay --algoritma hepsi --dizin modeller_aday 2>&1 |
            Out-File (Join-Path $Sonuc "model_$olay.txt") -Encoding utf8
    }
}
Pop-Location

Yaz "BITTI — sonuçlar: $Sonuc"
Durum "bitti" (Get-Date -Format "s")
