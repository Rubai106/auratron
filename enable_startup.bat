@echo off
REM Auratron - start automatically when Windows starts (she wakes with the PC).
cd /d %~dp0
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=New-Object -ComObject WScript.Shell; $sc=$s.CreateShortcut('%STARTUP%\Auratron.lnk'); $sc.TargetPath='%~dp0Auratron.bat'; $sc.WorkingDirectory='%~dp0'; $sc.WindowStyle=7; if (Test-Path '%~dp0auratron.ico') { $sc.IconLocation='%~dp0auratron.ico,0' }; $sc.Save()"
if errorlevel 1 (echo Could not add startup shortcut. & pause & exit /b 1)
echo Auratron will now start with Windows. Run disable_startup.bat to undo.
pause
