# .env'deki gizli anahtarlar boşsa ya da varsayılan değerdeyse rastgele, güçlü bir değer yazar.
#   OTURUM_ANAHTARI   : oturum çerezlerini imzalar; sabit olunca yeniden başlatmada kimsenin oturumu düşmez
#   BOT_API_ANAHTARI  : bot ile backend arasındaki anahtar; varsayılan "degistir-beni" herkesçe bilinir
#   CIHAZ_API_ANAHTARI: sera cihazının okuma gönderirken kullandığı anahtar; boşken ağdaki herkes sahte okuma
#                       gönderebilir. SENSOR_GONDER.bat bunu .env'den okur; firmware'de gizli.h'ye aynısı yazılır.
# Dolu ve değiştirilmiş anahtarlara dokunmaz. windows_calistir.ps1 içinden çağrılır (Yaz fonksiyonu oradan gelir).

function Anahtar-Uret {
    $b = New-Object byte[] 24
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b)
    return (($b | ForEach-Object { $_.ToString("x2") }) -join "")
}

function Anahtar-Yaz([string]$Ad, [string]$Varsayilan) {
    $yol = (Resolve-Path ".env").Path
    $satirlar = [System.Collections.Generic.List[string]]([System.IO.File]::ReadAllLines($yol, [System.Text.Encoding]::UTF8))
    $sira = -1
    for ($j = 0; $j -lt $satirlar.Count; $j++) {
        if ($satirlar[$j] -match "^\s*$Ad\s*=") { $sira = $j }
    }
    if ($sira -ge 0) {
        $deger = ($satirlar[$sira] -replace "^\s*$Ad\s*=", "") -replace "\s+#.*$", ""
        $deger = $deger.Trim()
        if ($deger -ne "" -and $deger -ne $Varsayilan) { return }
        $satirlar[$sira] = "$Ad=$(Anahtar-Uret)"
    } else {
        $satirlar.Add("$Ad=$(Anahtar-Uret)")
    }
    [System.IO.File]::WriteAllLines($yol, $satirlar.ToArray(), (New-Object System.Text.UTF8Encoding $false))
    Yaz "$Ad .env dosyasına rastgele üretildi"
}

Anahtar-Yaz "OTURUM_ANAHTARI" ""
Anahtar-Yaz "BOT_API_ANAHTARI" "degistir-beni"
Anahtar-Yaz "CIHAZ_API_ANAHTARI" ""
