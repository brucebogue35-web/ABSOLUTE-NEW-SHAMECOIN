@echo off
title SHAME COIN - GPU check
cd /d "%~dp0"
python shame.py gpu-detect --selftest
pause
