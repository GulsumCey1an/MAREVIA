@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONIOENCODING=utf-8"
rem Kullanim: MAREVIA_FINAL_TESLIM.bat [final_senaryo_klasoru]   (klasoru bu dosyanin uzerine surukleyip birakabilirsiniz)
pushd "%~dp0backend"
if "%~1"=="" (
  "%~dp0.venv\Scripts\python.exe" tools\teslim.py
) else (
  "%~dp0.venv\Scripts\python.exe" tools\teslim.py --senaryolar "%~1"
)
set RC=%ERRORLEVEL%
popd
echo.
echo Cikti: data\derived\teslim\MAREVIA.zip  (ayrinti: data\derived\teslim\MAREVIA\cikti\rapor)
pause
exit /b %RC%
