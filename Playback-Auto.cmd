@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "LIBRARY_SORTER_GPU_AUTO=1"
call Start.cmd
exit /b %errorlevel%
