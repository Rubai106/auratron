@echo off
REM Auratron - one-time install (Windows, Python 3.11+)
cd /d %~dp0
where py >nul 2>nul || (echo Python launcher not found. Install Python 3.11+ from python.org, tick "Add to PATH". & pause & exit /b 1)
py -3 -m venv .venv || (echo venv creation failed. & pause & exit /b 1)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt || (echo Dependency install failed - check your connection and retry. & pause & exit /b 1)
if not exist config.json copy config.example.json config.json
echo.
echo Install done.
echo Next: set your free Groq key, CLOSE this window, open a NEW terminal, then run run.bat
echo   setx GROQ_API_KEY "your-key-here"
pause
