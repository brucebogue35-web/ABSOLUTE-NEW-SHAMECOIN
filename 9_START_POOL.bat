@echo off
rem Run your own SHAME COIN mining pool next to your node (stratum port 3333)
title SHAME COIN POOL
cd /d "%~dp0"
echo.
echo  SHAME COIN POOL - needs your node running (2_START_NODE.bat) on this PC.
echo  Use a separate wallet for the pool: it pays your miners.
echo  Forward TCP port 3333 on your router so miners can reach the pool.
echo.
set "HOST="
set /p HOST= Your public IP or host name (shown to miners): 
if defined HOST (python shame.py pool --public-host %HOST%) else (python shame.py pool)
pause
