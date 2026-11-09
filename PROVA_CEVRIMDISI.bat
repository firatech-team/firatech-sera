@echo off
chcp 65001 >nul
echo Firatech internetsiz prova.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0kurulum\prova.ps1" %*
echo.
pause
