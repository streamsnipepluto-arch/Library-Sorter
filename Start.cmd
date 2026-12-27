@echo off
setlocal
cd /d "%~dp0"
py -3 -I -c "import sys,tkinter; assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 (
  py -3 -I sorter.py
  goto end
)
python -I -c "import sys,tkinter; assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 (
  python -I sorter.py
  goto end
)
echo Install Python 3.10 or newer with Tcl/Tk and the Python launcher from python.org, then try again.
pause
exit /b 1
:end
if errorlevel 1 pause
