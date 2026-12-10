@echo off
title SHAME COIN Node + GPU Miner (100%%)
cd /d "%~dp0"
echo Checks the GPU is detected and self-tests it, then mines at 100%% intensity.
echo You can minimise this window; mining keeps going. Stop it from the dashboard.
python shame.py node --open --gpu --intensity 100
pause
