@echo off
title SHAME COIN GPU Miner - SHAMEHASH 100%%
cd /d "%~dp0"
:loop
python shame.py gpu-mine --intensity 100
if errorlevel 1 (echo GPU mining refused - see the message above. & pause & exit /b 1)
echo Miner exited - restarting in 5 seconds...
timeout /t 5 >nul
goto loop
