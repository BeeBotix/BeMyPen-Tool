@echo off
setlocal
cd /d "%~dp0"
set "VER=?"
if exist VERSION set /p VER=<VERSION
title BeMyPen V%VER% - install

echo.
echo  ==========================================
echo   BeMyPen V%VER%  -  made by Beebotix
echo   Local notes for online meetings and classes
echo  ==========================================
echo.

rem ---- 1. Python -------------------------------------------------------------
set "PY="
for %%V in (3.13 3.12 3.11 3.14) do (
  if not defined PY (
    py -%%V -c "import venv" >nul 2>nul && set "PY=py -%%V"
  )
)
if not defined PY python -c "import sys,venv; sys.exit(0 if 11 <= sys.version_info[1] <= 14 and sys.version_info[0] == 3 else 1)" >nul 2>nul && set "PY=python"
if defined PY goto :have_python

echo  Python 3.11 to 3.13 was not found on this PC.
where winget >nul 2>nul || goto :python_by_hand
choice /c YN /m "  Install Python 3.13 now (free, from the official source)"
if errorlevel 2 goto :python_by_hand
winget install -e --id Python.Python.3.13 --accept-source-agreements --accept-package-agreements
echo.
echo  Python was installed. Close this window and run install.bat again.
pause
exit /b 0

:python_by_hand
echo.
echo  1. Install Python 3.13 from https://www.python.org/downloads/windows/
echo     and tick "Add python.exe to PATH" in the installer.
echo  2. Then run install.bat again.
echo.
pause
exit /b 1

:have_python
echo  Using Python: %PY%

rem ---- 2. Program files (a private Python environment in this folder) --------
if not exist ".venv\Scripts\python.exe" (
  echo  Creating the private Python environment...
  %PY% -m venv .venv || goto :fail
)
echo  Installing BeMyPen's parts. This can take a few minutes...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :fail
echo  Installing the natural reading voice...
".venv\Scripts\python.exe" -m pip install -r requirements-voice.txt || echo   Note: the natural voice needs Python 3.11 to 3.13. Reading aloud will use the basic Windows voice.

rem ---- 3. Shortcuts ------------------------------------------------------------
if not exist data mkdir data
powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\shortcuts.ps1" -Action install || echo   Note: the shortcuts could not be created. Start BeMyPen with BeMyPen.bat instead.

rem ---- 4. Optional: graphics card ------------------------------------------------
where nvidia-smi >nul 2>nul || goto :ask_ai
echo.
echo  An NVIDIA graphics card was found. With it the speech-to-text is much faster.
choice /c YN /m "  Install graphics card support (about 1.1 GB download)"
if errorlevel 2 goto :ask_ai
call "scripts\install_gpu.bat" /nopause

:ask_ai
rem ---- 5. Optional: local AI --------------------------------------------------------
echo.
echo  Local AI for summaries and the tutor (runs on this PC, no account needed):
echo    S = small model, 2.5 GB   (fast, good for 4 GB graphics cards)
echo    L = large model, 7.3 GB   (smarter, shares graphics card and RAM, needs 16 GB RAM)
echo    N = not now               (you can install it later inside BeMyPen)
choice /c SLN /m "  Your choice"
if errorlevel 3 goto :finish
if errorlevel 2 (
  ".venv\Scripts\python.exe" -m bemypen.setup_ai --model large
) else (
  ".venv\Scripts\python.exe" -m bemypen.setup_ai --model small
)

:finish
echo installed>"data\.installed_by_script"
echo.
echo  ==========================================
echo   BeMyPen V%VER% is installed.
echo   Start it from the Desktop or the Start menu.
echo   Local AI page (while BeMyPen runs):  http://localhost:7777
echo   The user guide opens in your browser now.
echo  ==========================================
echo.
start "" "docs\guide.html"
start "" ".venv\Scripts\pythonw.exe" -m bemypen
pause
exit /b 0

:fail
echo.
echo  The installation did not finish. Check your internet connection and run install.bat again.
echo.
pause
exit /b 1
