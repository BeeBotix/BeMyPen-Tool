@echo off
rem Updates BeMyPen from a new BeMyPen zip. Notes, models, classes and settings are not touched.
rem Use: put the new BeMyPen.zip in Downloads (or drag it onto this file) and double-click.
setlocal
cd /d "%~dp0"
title BeMyPen update

if not exist ".venv\Scripts\python.exe" (
  echo BeMyPen is not installed in this folder yet. Run install.bat first.
  pause
  exit /b 1
)
if not exist "bemypen\update.py" (
  echo The file bemypen\update.py is missing. Copy update.py into the bemypen folder first.
  pause
  exit /b 1
)

echo Closing BeMyPen if it is running...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -match '-m bemypen(?![.\w])' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; $here = (Get-Location).Path; Get-Process llama-server -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($here, [System.StringComparison]::OrdinalIgnoreCase) } | Stop-Process -Force -ErrorAction SilentlyContinue"
timeout /t 2 /nobreak >nul

echo.
rem One block: Windows reads it completely before running it, so the updater may replace this file.
(
  ".venv\Scripts\python.exe" -m bemypen.update "%~1"
  if errorlevel 1 (
    echo.
    echo BeMyPen was not updated.
    pause
    exit /b 1
  )
  echo.
  echo Starting BeMyPen...
  start "" ".venv\Scripts\pythonw.exe" -m bemypen
  echo Done. You can close this window.
  timeout /t 8 >nul
  exit /b 0
)
