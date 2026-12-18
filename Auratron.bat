@echo off
REM Auratron - launch like software: no console window stays open.
REM Double-click this (or the Desktop shortcut) and she runs in the tray.
cd /d %~dp0

if not exist ".venv\Scripts\pythonw.exe" (
  powershell -NoProfile -Command "Add-Type -AssemblyName PresentationFramework; [System.Windows.MessageBox]::Show('Auratron is not installed yet. Double-click install.bat in this folder first, then try again.','Auratron')" >nul 2>nul
  if errorlevel 1 (echo Auratron is not installed yet - run install.bat first. & pause)
  exit /b 1
)

if "%GROQ_API_KEY%"=="" (
  powershell -NoProfile -Command "Add-Type -AssemblyName PresentationFramework; [System.Windows.MessageBox]::Show('No Groq API key found. Set it once: open a terminal, run:  setx GROQ_API_KEY \"your-key\"  then close that terminal and double-click Auratron again. Free key at console.groq.com - never paste it in chat.','Auratron')" >nul 2>nul
  if errorlevel 1 (echo No GROQ_API_KEY set. Run: setx GROQ_API_KEY "your-key" then reopen. & pause)
  exit /b 1
)

REM pythonw = Python with no console window. start /b so this .bat exits instantly.
start "" /b ".venv\Scripts\pythonw.exe" -m auratron
exit /b 0
