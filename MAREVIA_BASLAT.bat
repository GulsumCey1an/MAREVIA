@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title MAREVIA - Baslatiliyor
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo HATA: .venv bulunamadi. Bir kez scripts\setup.ps1 calistirin.
  pause
  exit /b 1
)
"%PY%" "%~dp0scripts\marevia_launcher.py" baslat %*
if errorlevel 1 (
  echo.
  echo MAREVIA baslatilamadi. Gunluk: data\logs\baslatici.log
  pause
  exit /b 1
)
echo MAREVIA calisiyor. Bu pencereyi kapatabilirsiniz; sunucu arka planda calismaya devam eder.
ping -n 6 127.0.0.1 >nul
exit /b 0
