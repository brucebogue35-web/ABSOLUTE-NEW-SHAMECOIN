@echo off
title SHAME COIN - add checkpoints
cd /d "%~dp0.."
where py >nul 2>&1 && (py -3 shamecoin\add_checkpoint.py %*) || (python shamecoin\add_checkpoint.py %*)
echo.
pause
