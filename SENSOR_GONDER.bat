@echo off
chcp 65001 >nul
set PY=python
where py >nul 2>nul && set PY=py -3
echo Firatech sensor verisi gonderme
echo.
set /p CIHAZ=Cihaz adi (bos: sera-01): 
if "%CIHAZ%"=="" set CIHAZ=sera-01
set /p BAG=Bu cihaz seraya baglansin mi? (e/h): 
if /i not "%BAG%"=="e" goto oku
set /p SERA=Sera numarasi: 
set /p KUL=Panel kullanici adi: 
set /p SIF=Panel sifresi: 
%PY% "%~dp0araclar\sensor_gonder.py" bagla --cihaz %CIHAZ% --sera %SERA% --kullanici %KUL% --sifre %SIF%
:oku
for /f "tokens=1,* delims==" %%a in ('findstr /b "CIHAZ_API_ANAHTARI=" "%~dp0.env" 2^>nul') do set CIHAZ_API_ANAHTARI=%%b
echo.
set /p SIC=Sera ici sicaklik (C): 
set /p NEM=Sera ici nem (%%, bos birakilabilir): 
set /p TOP=Toprak nemi (%%, bos birakilabilir): 
set ARG=--sicaklik %SIC%
if not "%NEM%"=="" set ARG=%ARG% --nem %NEM%
if not "%TOP%"=="" set ARG=%ARG% --toprak %TOP%
%PY% "%~dp0araclar\sensor_gonder.py" tek --cihaz %CIHAZ% %ARG%
echo.
pause
