@echo off
title SHAME COIN Public Node
cd /d "%~dp0"
set /p MYIP=This PC LAN/public IP (e.g. 192.168.1.20): 
set /p PEER=Peer node URL (e.g. http://192.168.1.10:19420, blank for none): 
if "%PEER%"=="" (python shame.py node --public --public-url http://%MYIP%:19420) else (python shame.py node --public --public-url http://%MYIP%:19420 --peer %PEER%)
pause
