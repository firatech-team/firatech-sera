# Çalışma kuralları

Dört kişi aynı anda, birbirimizi beklemeden çalışabilmek için birkaç basit kural.

## Dallar

- `main` her zaman çalışan haldedir. Doğrudan `main`'e commit atmıyoruz.
- Her iş için ayrı bir dal açın: `ozellik/risk-kalibrasyonu`, `duzeltme/oled-turkce-karakter`, `donanim/pompa-rolesi` gibi.
- İş bitince pull request açın. En az bir arkadaş baktıktan sonra birleştirin.

## Commit mesajları

Kısa ve Türkçe, ne yapıldığını söylesin:

```
risk: temkin payı ayar dosyasına taşındı
firmware: OLED'de Türkçe karakter sorunu düzeltildi
docs: malzeme listesine röle modülü eklendi
```

Başına hangi bölümü etkilediğini yazın: `backend`, `risk`, `uyari`, `dogrulama`, `firmware`, `donanim`, `backtest`, `docs`.

## Görevler

- Her iş bir issue olarak açılır ve bir kişiye atanır. Şablonlar `.github/ISSUE_TEMPLATE/` içinde.
- Proje panosunda (GitHub Projects) sütunlar: Yapılacak, Yapılıyor, İncelemede, Bitti.

## Adımlar arası veri formatları

Adımlar birbirine JSON ile veri verir. Bir şemayı değiştirecekseniz önce takıma haber verin, çünkü başka birinin adımını bozabilir. Şemalar: [docs/mimari/mimari.md](docs/mimari/mimari.md#veri-formatları)

## Gizli bilgiler

API anahtarlarını, Wi-Fi şifrelerini ve Telegram bot token'ını asla commit etmeyin. Backend için `.env`, kart için `firmware/sera_cihazi/gizli.h` kullanın. İkisi de `.gitignore`'da.

## Final günü

Finalde 24 saatlik geliştirme başlamadan önce `main` dalına `final-24-saat` etiketi atılacak. Bu etiketten sonraki her şey, final sırasında yapılan iş olarak gösterilecek.
