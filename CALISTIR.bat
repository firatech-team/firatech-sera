@echo off
chcp 65001 >nul
echo Firatech kurulum ve dogrulama basliyor. Pencereyi kapatmayin.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0kurulum\windows_calistir.ps1"
echo.
echo Bitti. Sonuclar: kurulum\sonuc
pause
