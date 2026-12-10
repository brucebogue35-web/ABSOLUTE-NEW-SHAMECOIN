@echo off
title SHAME COIN - Install GPU support
cd /d "%~dp0"
echo Installing pyopencl and numpy for GPU mining...
python -m pip install --upgrade -r requirements.txt
echo.
echo Checking your GPU and self-testing SHAMEHASH on it...
python shame.py gpu-detect --selftest
pause
