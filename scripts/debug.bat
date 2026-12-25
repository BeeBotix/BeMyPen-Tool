@echo off
rem Starts BeMyPen with a visible console, so error messages can be read.
rem Extra options are passed on, for example:  scripts\debug.bat --file "C:\path\lecture.mp4"
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo BeMyPen is not installed yet. Run install.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m bemypen %*
echo.
echo BeMyPen has closed. More details are in data\logs\bemypen.log
pause
