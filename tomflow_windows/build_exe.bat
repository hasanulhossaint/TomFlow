@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo   TomFlow Windows EXE Builder (PyInstaller)
echo ============================================

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Creating Python virtual environment...
    python -m venv .venv
    if errorlevel 1 (
        echo ERROR: Python 3.10+ was not found in PATH.
        echo Download Python from https://www.python.org/downloads/ and check "Add Python to PATH".
        pause
        exit /b 1
    )
)

call ".venv\Scripts\activate.bat"

echo [2/4] Installing required packages...
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 (
    echo ERROR: Dependency installation failed.
    pause
    exit /b 1
)

echo [3/4] Generating TomFlow.ico...
python make_icon.py

echo [4/4] Building standalone TomFlow.exe...
pyinstaller --noconfirm --onefile --windowed --name "TomFlow" --icon "tomflow.ico" --collect-all google.genai --collect-all certifi --hidden-import=httpx --hidden-import=lameenc main.py
if errorlevel 1 (
    echo ERROR: PyInstaller build failed.
    pause
    exit /b 1
)

echo.
echo ============================================
echo   SUCCESS! Build complete: dist\TomFlow.exe
echo ============================================
explorer dist
pause
