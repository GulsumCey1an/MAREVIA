@echo off
chcp 65001 >nul
cd /d "%~dp0"
"%~dp0.venv\Scripts\python.exe" "%~dp0scripts\marevia_launcher.py" yeniden %*
if errorlevel 1 ( echo Yeniden baslatma basarisiz. Gunluk: data\logs\baslatici.log & pause & exit /b 1 )
ping -n 6 127.0.0.1 >nul
exit /b 0
