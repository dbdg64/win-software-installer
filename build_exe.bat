@echo off
REM Windows Remote Software Installer — Build Script
REM Run this on Windows to compile to standalone .exe

echo ========================================
echo Windows Remote Software Installer - Build
echo ========================================
echo.

REM Check Python
where python >nul 2>nul
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Python not found. Install Python from https://www.python.org/downloads/
    pause
    exit /b 1
)

REM Install dependencies
echo [1/3] Installing dependencies...
pip install pywinrm pyinstaller
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] pip install failed
    pause
    exit /b 1
)

REM Clean previous build
echo [2/3] Cleaning previous build...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist *.spec del /q *.spec

REM Build executable
echo [3/3] Building executable...
pyinstaller --onefile --windowed --name "WinRemoteInstaller" ^
  --add-data "app_library.py;." ^
  --add-data "app_store.py;." ^
  --add-data "silent_factory.py;." ^
  --add-data "library.json;." ^
  --hidden-import winrm ^
  --hidden-import winrm.protocol ^
  installer_app.py

if %ERRORLEVEL% EQU 0 (
    echo.
    echo ========================================
    echo ✅ BUILD SUCCESSFUL
    echo ========================================
    echo Output: dist\WinRemoteInstaller.exe
    echo Size:
    dir dist\WinRemoteInstaller.exe
) else (
    echo.
    echo [ERROR] Build failed
    pause
    exit /b 1
)

pause
