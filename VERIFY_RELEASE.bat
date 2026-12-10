@echo off
title SHAME COIN - Verify official release
cd /d "%~dp0"
python shame.py release verify
pause
