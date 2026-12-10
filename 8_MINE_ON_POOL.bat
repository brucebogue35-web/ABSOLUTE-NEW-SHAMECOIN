@echo off
rem Mine SHAME COIN on a pool with your GPU (default: the official pool)
title SHAME COIN Pool Miner - SHAMEHASH
cd /d "%~dp0"
rem To use another pool, put its address after the = sign, e.g. stratum+tcp://203.0.113.5:3333
set "POOL="
set "ARGS=--intensity 100"
if defined POOL set "ARGS=%ARGS% --pool %POOL%"
echo.
echo  SHAME COIN - mining on the pool. Paid to your active wallet address.
set "MYADDR="
for /f "usebackq delims=" %%A in (`python shame.py wallet address 2^>nul`) do set "MYADDR=%%A"
if defined MYADDR if not "%MYADDR:~0,1%"=="S" set "MYADDR="
if defined MYADDR (
  echo  Your stats ^(fill in by themselves^): https://bdude.tail08d105.ts.net/pool?address=%MYADDR%
  start "" "https://bdude.tail08d105.ts.net/pool?address=%MYADDR%"
) else (
  echo  Your stats: https://bdude.tail08d105.ts.net/pool  ^(paste your address under My stats^)
)
echo.
:loop
python shame.py pool-mine %ARGS%
if errorlevel 1 (echo Pool mining stopped - see the message above. & pause & exit /b 1)
echo Miner exited - restarting in 5 seconds...
timeout /t 5 >nul
goto loop
