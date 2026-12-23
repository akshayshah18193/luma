@echo off
setlocal
cd /d "%~dp0"
tasklist /fi "imagename eq Luma.exe" 2>nul | find /i "Luma.exe" >nul && (
    echo Close Luma before building. PyInstaller replaces release\Luma.
    exit /b 1
)
if not exist luma_eq.dll call CompileEQ.bat
if not exist luma_eq.dll exit /b 1
.venv\Scripts\python.exe -m PyInstaller --noconfirm --distpath release desktop.spec || exit /b 1
copy /Y README.txt release\Luma\README.txt >nul

rem Selftest the packaged app on a throwaway profile. It loads every screen and scans nothing.
set "LOCALAPPDATA=%TEMP%\luma-selftest-%RANDOM%%RANDOM%"
mkdir "%LOCALAPPDATA%"
start "" /wait release\Luma\Luma.exe --selftest "%LOCALAPPDATA%\report.json"
if errorlevel 1 (
    echo Packaged selftest FAILED. Report:
    type "%LOCALAPPDATA%\report.json"
    exit /b 1
)
echo Packaged selftest passed.
rmdir /s /q "%LOCALAPPDATA%"

rem Portable ZIP and checksums in release\. Pass --source to add a source zip made with git archive.
.venv\Scripts\python.exe scripts\package.py %* || exit /b 1
