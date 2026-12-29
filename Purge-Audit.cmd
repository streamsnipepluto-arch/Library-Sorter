@echo off
setlocal
cd /d "%~dp0"
py -3 -I -c "import sys,tkinter; assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 (
  py -3 -I -B audit.py --windows-purge
  goto done
)
python -I -c "import sys,tkinter; assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 (
  python -I -B audit.py --windows-purge
  goto done
)
echo Install Python 3.10 or later with Tcl/Tk support.
pause
exit /b 1
:done
set "result=%errorlevel%"
pause
exit /b %result%
