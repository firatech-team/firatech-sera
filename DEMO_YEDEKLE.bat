@echo off
chcp 65001 >nul
echo Firatech demo yedegi aliniyor.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0kurulum\demo_yedekle.ps1" %*
echo.
pause
