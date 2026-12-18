@echo off
REM Auratron - run
cd /d %~dp0
if not exist .venv\Scripts\activate.bat (echo Not installed yet - run install.bat first. & pause & exit /b 1)
call .venv\Scripts\activate.bat
python -m auratron
pause
