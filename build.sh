#!/bin/bash
# Build standalone executables for Linux and (via cross-compile) Windows
# Linux: creates dist/WinRemoteInstaller (ELF binary)
# Windows: creates dist/WinRemoteInstaller.exe (requires wine + Windows Python)

set -e
cd "$(dirname "$0")"

echo "========================================"
echo "Windows Remote Software Installer - Build"
echo "========================================"

# Clean
rm -rf build dist *.spec 2>/dev/null

# Build for Linux
echo ""
echo "[1/1] Building Linux executable..."
~/.venvs/win-installer-system/bin/pyinstaller \
  --onefile \
  --windowed \
  --name "WinRemoteInstaller" \
  --add-data "app_library.py:." \
  --add-data "app_store.py:." \
  --add-data "silent_factory.py:." \
  --add-data "library.json:." \
  --hidden-import winrm \
  --hidden-import winrm.protocol \
  installer_app.py

echo ""
echo "========================================"
echo "✅ BUILD SUCCESSFUL"
echo "========================================"
echo "Linux: dist/WinRemoteInstaller ($(du -h dist/WinRemoteInstaller | cut -f1))"
echo ""
echo "For Windows: copy the project folder to Windows and run build_exe.bat"
