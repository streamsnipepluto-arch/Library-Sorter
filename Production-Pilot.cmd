@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "studio=.venv\studio-6.10.3\Scripts\python.exe"
if not exist "%studio%" (
  echo Run Start.cmd first to set up the Library Sorter desktop.
  pause
  exit /b 2
)
"%studio%" -I -B -u production_pilot.py
set "result=%errorlevel%"
if not "%result%"=="0" pause
exit /b %result%
