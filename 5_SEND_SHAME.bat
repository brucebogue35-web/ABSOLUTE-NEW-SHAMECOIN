@echo off
title SHAME COIN - Send
cd /d "%~dp0"
set /p TO=Recipient address: 
set /p AMT=Amount of SHAME: 
python shame.py wallet send --to %TO% --amount %AMT%
pause
