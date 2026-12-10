@echo off
title SHAME COIN - Balance
cd /d "%~dp0"
python shame.py wallet balance
pause
