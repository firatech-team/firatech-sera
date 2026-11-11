@echo off
chcp 65001 >nul
echo Firatech: istasyon olcumuyle uyari ayari taramasi. Pencereyi kapatmayin.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0kurulum\istasyon_ayar.ps1"
echo.
echo Bitti. Sonuc yukarida; ayrintilar: kurulum\sonuc\istasyon_ayar_log.txt
pause
