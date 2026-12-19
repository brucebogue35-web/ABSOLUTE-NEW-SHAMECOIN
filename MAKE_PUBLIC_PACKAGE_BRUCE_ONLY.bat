@echo off
title SHAME COIN - Make public packages (Bruce Bogue only)
cd /d "%~dp0"
echo Builds BOTH public editions and signs them with Sf8wfXeRfLgB6yEXnAEFP94QDDgi22WFuS:
echo   - the public ZIP for sharing
echo   - the GitHub public edition (ready to upload as your public GitHub repository)
echo Enter the wallet FILE path, or the address, or press Enter to pick the file in a window.
set "WAL="
set /p WAL=Wallet: 
if defined WAL set "WAL=%WAL:"=%"
if defined WAL (python shame.py release package --file "%WAL%") else (python shame.py release package --sign)
echo.
echo The finished ZIPs are in the "dist" folder.
pause
