@echo off
REM babygirl Jarvis shell - run (no console window clutter: use pythonw via start)
cd /d %~dp0
call .venv\Scripts\activate.bat
python -m auratron
pause
