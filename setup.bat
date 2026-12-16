@echo off
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
    echo Python launcher was not found.
    echo Install Python 3.11 from https://www.python.org/downloads/
    echo Enable "Add python.exe to PATH" during installation.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    py -3.11 -m venv .venv
    if errorlevel 1 (
        echo Could not create the virtual environment. Check that Python 3.11 is installed.
        pause
        exit /b 1
    )
)

echo Installing Python dependencies...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed

if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo Created .env from .env.example.
)

echo Installing Google Keyword Planner engine...
powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\install_keyword_planner.ps1"
if errorlevel 1 goto failed

echo.
echo Setup complete. Fill in .env and run run.bat.
pause
exit /b 0

:failed
echo.
echo Setup failed. Check the error above and try again.
pause
exit /b 1
