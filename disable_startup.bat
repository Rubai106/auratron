@echo off
REM Auratron - stop starting automatically with Windows.
set "LINK=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Auratron.lnk"
if exist "%LINK%" (del "%LINK%" & echo Auratron removed from Windows Startup.) else (echo Auratron was not in Windows Startup.)
pause
