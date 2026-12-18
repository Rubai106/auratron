# -*- mode: python ; coding: utf-8 -*-
# Auratron - PyInstaller spec: one windowed Auratron.exe, no console.
# Build with build_exe.bat. First build is slow (minutes) and the exe is
# large (~100-200 MB: PySide6 + numpy + pygame). Mic/HUD behaviour inside
# the packaged exe is untested in the sandbox - verify on the real PC.
# config.json + GROQ_API_KEY stay outside the exe (next to it / env var).

a = Analysis(
    ['auratron/__main__.py'],
    pathex=['.'],
    binaries=[],
    datas=[('config.example.json', '.'), ('auratron.ico', '.')],
    hiddenimports=[
        'edge_tts', 'pyttsx3.drivers', 'pyttsx3.drivers.sapi5',
        'pynput.keyboard._win32', 'pynput.mouse._win32',
        'sounddevice', 'mss', 'pyperclip',
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=['tkinter'],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Auratron',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,          # windowed: no console window, like real software
    disable_windowed_traceback=False,
    icon='auratron.ico',
)
