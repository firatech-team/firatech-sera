@echo off
chcp 65001 >nul
echo Firatech demo yedegi geri yukleniyor.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0kurulum\demo_geri_yukle.ps1" %*
echo.
pause
