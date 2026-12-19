@echo off
title SHAME COIN - Sign release (Bruce Bogue only)
cd /d "%~dp0"
echo Signs this release with the developer wallet Sf8wfXeRfLgB6yEXnAEFP94QDDgi22WFuS.
echo Any other wallet is refused. Do not change any file after signing.
echo.
echo Enter ONE of these:
echo   - the wallet FILE path, e.g. C:\Users\bruce\OneDrive\Desktop\and\shame_wallet.json
echo   - the address Sf8wfXeRfLgB6yEXnAEFP94QDDgi22WFuS (its wallet file is then searched for)
echo   - nothing (just press Enter) to pick the file in a window
set "WAL="
set /p WAL=Wallet: 
if defined WAL set "WAL=%WAL:"=%"
if defined WAL (python shame.py release sign --file "%WAL%") else (python shame.py release sign)
pause
