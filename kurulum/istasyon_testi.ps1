# Fıratech — istasyon ölçümüyle geriye dönük test (#4). ISTASYON_TESTI.bat çift tıklanınca çalışır.
#   Script container içinde çalışır (internet ve Python paketleri orada). İki rapor:
#   backtest\sonuc_antalya_istasyon.md (don, kışlar) ve backtest\sonuc_antalya_istasyon_sicak.md (aşırı sıcak, Mayıs–Ekim)
#   İndirilen veri container'ın /veri klasöründe önbelleğe alınır; sonraki çalıştırmalar internetsiz ve hızlıdır.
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
Yaz "1/3 servis güncel kodla ayağa kaldırılıyor"
. (Join-Path $PSScriptRoot "sertifika.ps1")   # HTTPS araya giren yazılım varsa container için kök sertifikalar
& docker compose up -d --build 2>&1 | ForEach-Object { "$_" } | Add-Content $Log -Encoding utf8
$py = Get-Content (Join-Path $Kok "backtest\istasyon_testi.py") -Raw -Encoding UTF8
$adim = 2
foreach ($t in @(@("don", "sonuc_antalya_istasyon.md", "don, 3 kış"), @("sicak", "sonuc_antalya_istasyon_sicak.md", "aşırı sıcak, 2024 ve 2025 Mayıs–Ekim"))) {
    $olay, $dosya, $ad = $t
    Yaz ("{0}/3 Antalya istasyonu (WMO 17300): {1} (ilk seferde veri indirilir, birkaç dakika sürer)" -f $adim, $ad)
    $adim++
    $Rapor = Join-Path $Kok ("backtest\" + $dosya)
    # stderr'i log dosyasına doğrudan (2>>) yönlendirmek Windows PowerShell 5.1'de UTF-16 yazıp log'u bozuyordu.
    # Bu yüzden çıktı yakalanır, hata satırları ayrılıp UTF-8 olarak yazılır; rapor yalnızca test başarılıysa yazılır.
    $cikti = $py | docker compose exec -T -u uygulama -e PYTHONIOENCODING=utf-8 backend python - --olay $olay --rapor - 2>&1
    $kod = $LASTEXITCODE
    $hatalar = @($cikti | Where-Object { $_ -is [System.Management.Automation.ErrorRecord] } | ForEach-Object { $_.ToString() })
    $metin = @($cikti | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] } | ForEach-Object { "$_" })
    $hatalar | ForEach-Object { Add-Content $Log $_ -Encoding utf8 }
    Yaz ("  çıkış kodu: {0}" -f $kod)
    if ($kod -eq 0) {
        [System.IO.File]::WriteAllText($Rapor, ($metin -join "`n") + "`n", (New-Object System.Text.UTF8Encoding $false))
        Yaz ("  BITTI — rapor: backtest\" + $dosya)
    } else {
        Yaz "  HATA: test tamamlanmadı, rapor yazılmadı. Son satırlar (tamamı: kurulum\sonuc\istasyon_testi_log.txt):"
        $hatalar | Select-Object -Last 15 | ForEach-Object { Write-Host "  $_" -ForegroundColor Yellow }
    }
}
