@echo off
setlocal
cd /d "%~dp0" || exit /b 1
py -3 -I -c "import sys,tkinter; assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 (
  py -3 -I -B launcher.py
  goto end
)
python -I -B launcher.py
:end
set "result=%errorlevel%"
if not "%result%"=="0" (
  echo Check Python 3.10+ with Tcl/Tk and Git. You can also use Classic.cmd.
  pause
)
exit /b %result%
