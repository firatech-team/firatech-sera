@echo off
chcp 65001 >nul
echo Firatech guncelleme: duzeltme ve modeller container icinde egitiliyor. Pencereyi kapatmayin.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0kurulum\guncelle.ps1"
echo.
echo Bitti. Panel: http://localhost:8000/panel/
pause
