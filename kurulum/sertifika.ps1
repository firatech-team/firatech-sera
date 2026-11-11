# Fıratech — bilgisayarın güvendiği kök sertifikaları container'a aktarır.
#   Antivirüs ya da kurum proxy'si HTTPS'i araya girip kendi sertifikasıyla imzalıyorsa, Windows buna güvenir ama
#   container güvenmez: Open-Meteo, NOAA ve Telegram'a "unable to get local issuer certificate" hatasıyla bağlanamaz
#   ve panel eski (önbellekteki) tahmini gösterir. Bu betik sertifikaları kurulum\sertifika\windows_kokler.pem'e
#   yazar; docker-compose bu klasörü container'a bağlar (backend/app/sertifika.py). Diğer betikler bunu çağırır.
try {
    $SertifikaDizini = Join-Path $PSScriptRoot "sertifika"
    New-Item -ItemType Directory -Force -Path $SertifikaDizini | Out-Null
    $sb = New-Object System.Text.StringBuilder
    $gorulen = @{}
    foreach ($magaza in "Cert:\LocalMachine\Root", "Cert:\CurrentUser\Root", "Cert:\LocalMachine\CA", "Cert:\CurrentUser\CA") {
        Get-ChildItem $magaza -ErrorAction SilentlyContinue | Where-Object { $_.NotAfter -gt (Get-Date) -and -not $gorulen.ContainsKey($_.Thumbprint) } | ForEach-Object {
            $gorulen[$_.Thumbprint] = $true
            [void]$sb.AppendLine("-----BEGIN CERTIFICATE-----")
            [void]$sb.AppendLine([Convert]::ToBase64String($_.RawData, "InsertLineBreaks"))
            [void]$sb.AppendLine("-----END CERTIFICATE-----")
        }
    }
    [System.IO.File]::WriteAllText((Join-Path $SertifikaDizini "windows_kokler.pem"), $sb.ToString(), (New-Object System.Text.UTF8Encoding $false))
    Write-Host ("[sertifika] {0} kök sertifika container için hazırlandı" -f $gorulen.Count) -ForegroundColor DarkGray
} catch {
    Write-Host "[sertifika] aktarılamadı: $_ (container yine de çalışır)" -ForegroundColor Yellow
}
