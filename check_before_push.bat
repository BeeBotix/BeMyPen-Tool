@echo off
rem Checks that Git would upload nothing personal: no notes, classes, study files, chats,
rem pictures, models, settings or keys. Also switches on the same check before every push.
setlocal
cd /d "%~dp0"
title BeMyPen - check before push
where git >nul 2>nul
if errorlevel 1 (
  echo Git is not installed on this PC, so nothing can be pushed from here.
  pause
  exit /b 0
)
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" scripts\check_before_push.py --install-hook
) else (
  python scripts\check_before_push.py --install-hook
)
echo.
pause
endlocal
