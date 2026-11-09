@echo off
chcp 65001 >nul
echo Firatech 1D-CNN denemesi. Pencereyi kapatmayin.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0kurulum\cnn_dene.ps1"
echo.
pause
