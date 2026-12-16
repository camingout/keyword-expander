@echo off
setlocal
cd /d "%~dp0"

echo Starting Keyword Expander...

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: Virtual environment was not found.
    echo Run the setup instructions in README.md first.
    pause
    exit /b 1
)

.venv\Scripts\python.exe -m streamlit run app.py

if errorlevel 1 (
    echo.
    echo Keyword Expander stopped because of an error.
    pause
)
