@echo off
REM babygirl Jarvis shell - one-time install (Windows, Python 3.11+)
cd /d %~dp0
py -3 -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if not exist config.json copy config.example.json config.json
echo.
echo Install done.
echo Next: set your free Groq key (see README), then run run.bat
echo   setx GROQ_API_KEY "your-key-here"
pause
