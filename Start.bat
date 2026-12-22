@echo off
cd /d "%~dp0"
if exist "release\Luma\Luma.exe" (
    start "" "release\Luma\Luma.exe"
    exit /b
)
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" desktop.py
    exit /b
)
echo Build Luma using README.txt or extract the complete Windows package.

pause
