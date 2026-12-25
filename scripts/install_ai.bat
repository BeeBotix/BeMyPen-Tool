@echo off
setlocal
cd /d "%~dp0.."
title BeMyPen - local AI

if not exist ".venv\Scripts\python.exe" (
  echo BeMyPen is not installed yet. Run install.bat first.
  pause
  exit /b 1
)
echo.
echo  Local AI for summaries and the tutor. It runs on this PC and uses your
echo  graphics card and your normal memory (RAM) together.
echo    S = small model, 2.5 GB   (fast, good for 4 GB graphics cards)
echo    L = large model, 7.3 GB   (smarter, needs 16 GB RAM, slower)
echo.
choice /c SL /m "  Which model"
if errorlevel 2 (
  ".venv\Scripts\python.exe" -m bemypen.setup_ai --model large
) else (
  ".venv\Scripts\python.exe" -m bemypen.setup_ai --model small
)
echo.
pause
