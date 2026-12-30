@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "studio=.venv\studio-6.10.3\Scripts\python.exe"
if not exist "%studio%" (
  echo Run Start.cmd first to set up the Library Sorter desktop.
  pause
  exit /b 2
)
"%studio%" -I -B -u video_benchmark.py
set "result=%errorlevel%"
pause
exit /b %result%
