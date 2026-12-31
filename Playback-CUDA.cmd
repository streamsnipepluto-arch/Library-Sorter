@echo off
setlocal
cd /d "%~dp0"
set "VENV=.venv\studio-6.10.3"
set "PY=%VENV%\Scripts\python.exe"
if not exist "%PY%" (
    echo Run Start.cmd once to set up Library Sorter first.
    goto failed
)
if not exist "%VENV%\playback-cuda\av\__init__.py" (
    echo Optional NVIDIA preview requires a compatible GPU, driver and CUDA 12 Toolkit.
    echo This installs separate PyAV and CuPy packages for preview only.
    choice /c YN /m "Install the optional playback packages from PyPI"
    if errorlevel 2 exit /b 1
    if errorlevel 1 goto install
    exit /b 1
)
goto probe
:install
"%PY%" -I -m pip install --disable-pip-version-check --only-binary=:all: --target "%VENV%\playback-cuda" av==19.1.0 cupy-cuda12x==14.3.0
if errorlevel 1 goto failed
:probe
if /i "%~1"=="textures" goto textures
"%PY%" -I -B playback_probe.py
if errorlevel 1 goto failed
set "LIBRARY_SORTER_TRANSFER=cuda"
goto launch
:textures
"%PY%" -I -B texture_probe.py
if errorlevel 1 goto failed
set "LIBRARY_SORTER_TRANSFER=texture"
:launch
set "LIBRARY_SORTER_DECODE=cuda"
call Start.cmd
exit /b %errorlevel%
:failed
echo Use Start.cmd for standard playback.
pause
exit /b 1
