@echo off
title SHAME COIN Node + Dashboard
cd /d "%~dp0"
echo Opening the SHAME COIN dashboard - use START / STOP there to mine.
echo You can minimise this window; the node and miner keep running.
python shame.py node --open
pause
