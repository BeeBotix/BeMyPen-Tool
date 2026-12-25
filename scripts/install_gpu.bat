@echo off
setlocal
cd /d "%~dp0.."
title BeMyPen - graphics card support

if not exist ".venv\Scripts\python.exe" (
  echo BeMyPen is not installed yet. Run install.bat first.
  pause
  exit /b 1
)
echo.
echo  Downloading two NVIDIA libraries, about 1.1 GB. They let the speech-to-text
echo  run on your NVIDIA graphics card.
echo.
".venv\Scripts\python.exe" -m pip install ctranslate2==4.9.4 nvidia-cublas-cu12==12.4.5.8 nvidia-cudnn-cu12==9.10.2.21 || goto :fail
".venv\Scripts\python.exe" -m bemypen --check-gpu
echo.
echo  If it says GRAPHICS CARD you are done. If it says PROCESSOR, update your
echo  NVIDIA driver and run scripts\install_gpu.bat again.
echo.
if /i not "%~1"=="/nopause" pause
exit /b 0

:fail
echo.
echo  The download did not finish. Check your internet connection and try again.
echo.
if /i not "%~1"=="/nopause" pause
exit /b 1
