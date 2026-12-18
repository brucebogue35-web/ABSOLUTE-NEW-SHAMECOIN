@echo off
setlocal EnableExtensions
title SHAME COIN - UNLOCK
rem Undoes LOCK_SHAMECOIN.bat so the files can be edited (ADD_CHECKPOINT.bat, updates). Lock again afterwards.
pushd "%~dp0.." || (echo Cannot find the SHAMECOIN folder & pause & exit /b 1)
echo.
echo  This lets the SHAME COIN program files be changed again.
choice /c YN /m "  Unlock"
if errorlevel 2 ( popd & exit /b 1 )
for %%F in (shame.py shamecoin\*.py shamecoin\*.cl shamecoin\*.html RELEASE_SIGNATURE.json CHECKSUMS.txt LOCKED_FILES_SHA256.txt ..\SHAMECOIN_WEBSITE\*.py ..\SHAMECOIN_WEBSITE\site\*.html) do (
  if exist "%%~fF" (
    icacls "%%~fF" /remove:d "%USERNAME%" >nul 2>&1
    attrib -R "%%~fF"
  )
)
echo.
echo  Unlocked. Run LOCK_SHAMECOIN.bat again when you have finished.
popd
pause
