@echo off
setlocal
cd /d "%~dp0" || exit /b 1
call Playback-CUDA.cmd textures
exit /b %errorlevel%
