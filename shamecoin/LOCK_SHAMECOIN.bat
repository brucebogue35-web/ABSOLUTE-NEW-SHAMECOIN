@echo off
setlocal EnableExtensions EnableDelayedExpansion
title SHAME COIN - LOCK ALL CODE
rem Locks the SHAME COIN program files so nothing (a program, a mistake, another AI) can change them.
rem Does NOT lock the chain data, wallets or pool data - the node must keep writing those.
rem Put this file in the SHAMECOIN\shamecoin folder. Undo with UNLOCK_SHAMECOIN.bat.
pushd "%~dp0.." || (echo Cannot find the SHAMECOIN folder & pause & exit /b 1)
set "ROOT=%CD%"
set "HASHPS=%~dp0PROTECT_hashes.ps1"

echo.
echo  SHAME COIN - lock all program files
echo  Folder: %ROOT%
echo.

if exist "%ROOT%\LOCKED_FILES_SHA256.txt" (
  echo  Checking the files against the last lock...
  powershell -NoProfile -ExecutionPolicy Bypass -File "%HASHPS%" -Mode check -Root "%ROOT%"
  if errorlevel 1 (
    echo.
    echo  Some files differ from the last lock ^(listed above^). That is normal after an update or
    echo  after ADD_CHECKPOINT.bat. If YOU did not change them, press N and look into it.
    choice /c YN /m "  Lock the files as they are now"
    if errorlevel 2 ( echo  Nothing changed. & popd & pause & exit /b 1 )
  )
)

echo.
echo  [1/3] Saving a copy of the chain...
if not exist "%ROOT%\..\CHAIN_BACKUPS" mkdir "%ROOT%\..\CHAIN_BACKUPS"
for /f %%T in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set "STAMP=%%T"
if exist "%ROOT%\data\mainnet\blocks.jsonl" (
  copy /y "%ROOT%\data\mainnet\blocks.jsonl" "%ROOT%\..\CHAIN_BACKUPS\blocks_%STAMP%.jsonl" >nul && echo        saved CHAIN_BACKUPS\blocks_%STAMP%.jsonl
) else (
  echo        no chain file found - skipped
)

echo  [2/3] Fingerprinting the files ^(unlocking first so the list can be written^)...
if exist "%ROOT%\LOCKED_FILES_SHA256.txt" (
  attrib -R "%ROOT%\LOCKED_FILES_SHA256.txt" >nul 2>&1
  icacls "%ROOT%\LOCKED_FILES_SHA256.txt" /remove:d "%USERNAME%" >nul 2>&1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%HASHPS%" -Mode make -Root "%ROOT%"
if errorlevel 1 ( echo  Could not fingerprint the files - nothing was locked. & popd & pause & exit /b 1 )

echo  [3/3] Locking the files...
set /a N=0
for %%F in (shame.py shamecoin\*.py shamecoin\*.cl shamecoin\*.html RELEASE_SIGNATURE.json CHECKSUMS.txt LOCKED_FILES_SHA256.txt ..\SHAMECOIN_WEBSITE\*.py ..\SHAMECOIN_WEBSITE\site\*.html) do (
  if exist "%%~fF" (
    attrib +R "%%~fF"
    icacls "%%~fF" /deny "%USERNAME%:(WD,AD,WEA,WA,D)" >nul
    set /a N+=1
  )
)
echo        locked !N! files.
echo.
echo  DONE. The program files are now read-only and write/delete is denied.
echo  Chain data, wallets and pool data stay writable so the node keeps working.
echo  Check any time with CHECK_SHAMECOIN.bat. To update the code: UNLOCK_SHAMECOIN.bat first.
popd
pause
