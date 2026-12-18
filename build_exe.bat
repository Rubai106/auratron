@echo off
REM Auratron - OPTIONAL: package a single dist\Auratron.exe (PyInstaller).
REM First build takes minutes and the exe is large (~100-200 MB).
REM You do NOT need this - the Desktop shortcut already works like software.
cd /d %~dp0
if not exist ".venv\Scripts\python.exe" (echo Run install.bat first. & pause & exit /b 1)
call .venv\Scripts\activate.bat
python -m pip install pyinstaller || (echo PyInstaller install failed. & pause & exit /b 1)
python -m PyInstaller --clean --noconfirm auratron.spec || (echo Build failed - see output above. & pause & exit /b 1)
echo.
echo Built: dist\Auratron.exe
echo Copy config.json next to the exe if you move it. GROQ_API_KEY still
echo comes from your environment (setx), never from inside the exe.
pause
