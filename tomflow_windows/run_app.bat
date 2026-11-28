@echo off
setlocal
cd /d "%~dp0"

echo [TomFlow] Checking Python virtual environment...
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 (
        echo Python 3.10+ is required. Install from https://www.python.org/downloads/
        pause
        exit /b 1
    )
)

call ".venv\Scripts\activate.bat"
echo [TomFlow] Installing / verifying dependencies...
python -m pip install --upgrade pip >nul
pip install -r requirements.txt
if errorlevel 1 (
    echo Failed to install dependencies.
    pause
    exit /b 1
)

echo [TomFlow] Starting TomFlow...
start "" ".venv\Scripts\pythonw.exe" main.py
