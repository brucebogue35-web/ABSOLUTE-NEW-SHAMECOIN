@echo off
title SHAME COIN Wallet Manager
cd /d "%~dp0"
python shame.py wallet-manager
if errorlevel 1 pause
