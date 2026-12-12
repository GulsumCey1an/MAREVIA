@echo off
chcp 65001 >nul
cd /d "%~dp0"
"%~dp0.venv\Scripts\python.exe" "%~dp0scripts\marevia_launcher.py" durdur
ping -n 4 127.0.0.1 >nul
exit /b 0
