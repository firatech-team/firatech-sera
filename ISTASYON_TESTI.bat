@echo off
chcp 65001 >nul
echo Firatech: istasyon olcumuyle geriye donuk test. Pencereyi kapatmayin.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0kurulum\istasyon_testi.ps1"
echo.
echo Bitti. Rapor: backtest\sonuc_antalya_istasyon.md
pause
