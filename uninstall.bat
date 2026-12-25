@echo off
setlocal
cd /d "%~dp0"
title BeMyPen - uninstall

echo.
echo  This removes BeMyPen from this PC:
echo    - the shortcuts (Desktop, Start menu, autostart)
echo    - the program environment (.venv folder)
echo  Your notes, classes, settings and downloaded models are kept unless you say otherwise.
echo.
choice /c YN /m "  Uninstall BeMyPen"
if errorlevel 2 exit /b 0

echo.
echo  If BeMyPen is running, close it first: tray icon near the clock, then Quit.
pause

powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\shortcuts.ps1" -Action remove
if exist ".venv" rmdir /s /q ".venv"
if exist ".venv" (
  echo.
  echo  Some program files are still in use. Close BeMyPen and run uninstall.bat again.
  pause
  exit /b 1
)

echo.
echo  The downloaded AI models take several gigabytes (models folder).
choice /c YN /m "  Delete the downloaded models"
if errorlevel 2 goto :ask_personal
for /d %%D in ("models\*") do rmdir /s /q "%%D"

:ask_personal
echo.
echo  Your own things: notes and recordings, classroom material, pictures, settings and saved chats.
choice /c YN /m "  Delete them too (this cannot be undone)"
if errorlevel 2 goto :done
for /d %%D in ("notes\*" "classroom\*" "visuals\*") do rmdir /s /q "%%D"
for %%F in ("notes\*" "classroom\*" "visuals\*") do if /i not "%%~nxF"=="README.txt" del /q "%%F"
if exist "data" rmdir /s /q "data"

:done
echo.
echo  BeMyPen was removed. You can now delete this folder.
echo.
pause
exit /b 0
