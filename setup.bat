.@echo off
setlocal enabledelayedexpansion

REM GimbalAnalyze setup for Windows
REM Usage: setup.bat [--minimal|--full]

set MODE=minimal
if not "%~1"=="" set MODE=%~1

set ROOT_DIR=%~dp0
cd /d "%ROOT_DIR%"

if not exist ".venv" (
    echo [INFO] Creating virtual environment...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment.
        exit /b 1
    )
)

echo [INFO] Activating virtual environment...
call ".venv\Scripts\activate.bat"
if errorlevel 1 (
    echo [ERROR] Failed to activate virtual environment.
    exit /b 1
)

python -m pip install --upgrade pip setuptools wheel
if errorlevel 1 (
    echo [ERROR] Failed to upgrade pip tools.
    exit /b 1
)

if /I "%MODE%"=="--full" (
    echo [INFO] Installing full dependency set...
    if exist requirements.txt (
        pip install -r requirements.txt
    ) else (
        echo [WARN] requirements.txt not found, installing common packages.
        pip install PyQt5 pyqtgraph numpy scipy pandas pyyaml matplotlib
    )
) else (
    echo [INFO] Installing minimal dependency set...
    if exist requirements-minimal.txt (
        pip install -r requirements-minimal.txt
    ) else (
        echo [WARN] requirements-minimal.txt not found, installing minimal packages.
        pip install PyQt5 pyqtgraph numpy scipy
    )
)

if errorlevel 1 (
    echo [ERROR] Dependency installation failed.
    exit /b 1
)

echo [INFO] Installation completed successfully.
echo [INFO] To run the application:
    .venv\Scripts\python.exe main.py

echo [INFO] To package the project, run:
    package_project.sh

endlocal