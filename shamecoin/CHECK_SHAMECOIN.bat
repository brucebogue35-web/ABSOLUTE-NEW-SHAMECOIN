@echo off
setlocal EnableExtensions
title SHAME COIN - CHECK FILES
rem Compares every protected file with the fingerprints saved by LOCK_SHAMECOIN.bat.
pushd "%~dp0.." || (echo Cannot find the SHAMECOIN folder & pause & exit /b 1)
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0PROTECT_hashes.ps1" -Mode check -Root "%CD%"
popd
echo.
pause
