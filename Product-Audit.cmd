@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "studio=.venv\studio-6.10.3\Scripts\python.exe"
if not exist "%studio%" (
  echo Run Start.cmd first to set up the Library Sorter desktop.
  pause
  exit /b 2
)
echo Berserk Studios / Library Sorter / Product audit
echo Close the app first. The three automated suites use disposable fixtures.
echo Each suite saves a report. Setup or skipped tests can leave a suite incomplete.
echo [1/3] Storage and organization
"%studio%" -I -B audit.py
set "storage=%errorlevel%"
echo [2/3] Qt desktop and playback
"%studio%" -I -B audit.py --desktop
set "desktop=%errorlevel%"
echo [3/3] Production and recovery
"%studio%" -I -B audit.py --production
set "production=%errorlevel%"
echo Exit codes - zero means passed. Check reports for all other results.
echo Storage %storage% / Desktop %desktop% / Production %production%
if not "%storage%-%desktop%-%production%"=="0-0-0" (
  echo Audit incomplete or failed. Review the reports before testing real clips.
  pause
  exit /b 1
)
echo Automated suites passed. Real footage has not been tested yet.
choice /C YN /N /M "Run a disposable production pilot with selected clips? [Y/N] "
if not "%errorlevel%"=="1" exit /b 0
call Production-Pilot.cmd
exit /b %errorlevel%
