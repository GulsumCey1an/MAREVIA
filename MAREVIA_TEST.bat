@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Birim testleri + tip denetimi + arayuz derlemesi ===
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\test.ps1"
set RC=%ERRORLEVEL%
echo === Tarayici E2E (sunucu baslatilir) ===
"%~dp0.venv\Scripts\python.exe" "%~dp0scripts\marevia_launcher.py" baslat --tarayici-yok
for /f "usebackq delims=" %%a in ("%~dp0data\run\adres.txt") do set "MAREVIA_URL=%%a"
pushd "%~dp0backend"
"%~dp0.venv\Scripts\python.exe" tools\e2e_ui.py ..\data\derived\e2e
if errorlevel 1 set RC=1
popd
if "%RC%"=="0" ( echo TUM TESTLER GECTI ) else ( echo BAZI TESTLER BASARISIZ - yukaridaki ciktiya bakin )
pause
exit /b %RC%
