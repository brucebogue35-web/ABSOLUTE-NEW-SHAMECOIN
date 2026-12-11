@echo off
rem SHAME COIN - launch everything needed to mine: GPU support, wallet, node + dashboard, pool miner
title SHAME COIN - Launch all
cd /d "%~dp0"
rem Official node and pool. Used directly, so this works even when the website is down.
set "OFFICIAL_NODE=http://118.82.186.227:19420"
set "OFFICIAL_POOL=stratum+tcp://118.82.186.227:3333"
echo.
echo  ===== SHAME COIN - LAUNCH ALL =====
echo.

rem 1. Python
python --version >nul 2>&1
if errorlevel 1 (
  echo  Python is not installed or not on PATH.
  echo  Install Python 3.10+ from python.org and tick "Add python.exe to PATH".
  pause & exit /b 1
)
echo  [1/5] Python found.

rem 2. GPU support (pyopencl + numpy), installed once
python -c "import pyopencl, numpy" >nul 2>&1
if errorlevel 1 (
  echo  [2/5] Installing GPU support - first time only...
  python -m pip install --upgrade -r requirements.txt
  python -c "import pyopencl, numpy" >nul 2>&1
  if errorlevel 1 (echo  GPU support could not be installed - see above. & pause & exit /b 1)
) else (
  echo  [2/5] GPU support installed.
)

rem 3. Wallet
set "MYADDR="
for /f "usebackq delims=" %%A in (`python shame.py wallet address 2^>nul`) do set "MYADDR=%%A"
if defined MYADDR if not "%MYADDR:~0,1%"=="S" set "MYADDR="
if not defined MYADDR (
  echo  [3/5] No wallet yet. The Wallet Manager is opening: create or load a wallet, then close it.
  python shame.py wallet-manager
  for /f "usebackq delims=" %%A in (`python shame.py wallet address 2^>nul`) do set "MYADDR=%%A"
)
if defined MYADDR if not "%MYADDR:~0,1%"=="S" set "MYADDR="
if not defined MYADDR (echo  No wallet loaded - run 1_WALLET_MANAGER.bat, then try again. & pause & exit /b 1)
echo  [3/5] Wallet: %MYADDR%

rem 4. Node + dashboard (skipped if a node is already running on this PC)
curl -s -o nul -m 3 http://127.0.0.1:19420/info >nul 2>&1
if not errorlevel 1 (echo  [4/5] Node already running. & goto nodeup)
echo  [4/5] Starting the node in its own window...
start "SHAME COIN NODE" cmd /k python shame.py node --open --peer %OFFICIAL_NODE%
set /a TRIES=0
:waitnode
timeout /t 2 >nul
curl -s -o nul -m 3 http://127.0.0.1:19420/info >nul 2>&1
if not errorlevel 1 goto nodeup
set /a TRIES+=1
if %TRIES% lss 60 goto waitnode
echo  The node did not answer within 2 minutes - check the SHAME COIN NODE window.
pause & exit /b 1
:nodeup
echo  [4/5] Node is up: dashboard at http://127.0.0.1:19420

rem 5. GPU mining on the official pool, in its own window
echo  [5/5] Starting GPU mining on the official pool in its own window...
start "SHAME COIN POOL MINER" cmd /k python shame.py pool-mine --intensity 100 --pool %OFFICIAL_POOL%

echo.
echo  All started. Leave the SHAME COIN NODE and POOL MINER windows open.
echo  To stop mining, close the POOL MINER window. Close the NODE window to stop the node.
echo.
pause
