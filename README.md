# Windows Remote Software Installer — by Echo

A Python GUI application for IT administrators to remotely install software on Windows 10/11 machines in a specific order with configurable time delays.

![Dark Theme GUI](screenshot.png)

## Features

- **Software List Management** — Add, remove, and reorder software items with checkbox enable/disable
- **Remote Execution** — Automatically detects and uses WinRM, PsExec, or schtasks for remote installation
- **Silent Installation** — Pre-configured silent install flags for common software
- **Timing Controls** — Configurable delay between installs and retry count on failure
- **Profile System** — Save/load installation profiles as JSON files with recent profile quick-select
- **Dark Theme** — Professional dark theme designed for IT administration
- **Progress Tracking** — Overall progress bar with per-item color-coded status indicators
- **Live Logging** — Scrollable log panel with timestamped, color-coded output
- **Wake-on-LAN** — Send WOL magic packet before installation
- **Export Reports** — Export installation status as HTML or CSV
- **Headless CLI Mode** — Run from command line with `--profile profile.json`

## Prerequisites

- **Python 3.8+** (with tkinter — included by default on Windows)
- **Optional**: `pywinrm` package for WinRM support (`pip install pywinrm`)
- **Optional**: [PsExec](https://learn.microsoft.com/en-us/sysinternals/downloads/psexec) from Sysinternals (place `psexec.exe` in PATH)
- **No external packages required** for basic functionality (tkinter only)

## Quick Start

```batch
python installer_app.py
```

### Using WinRM (Recommended)

```batch
pip install pywinrm
python installer_app.py
```

### Compile to EXE

```batch
build_exe.bat
```

Or manually:

```batch
pip install pyinstaller
pyinstaller --onefile --windowed --name "WindowsSoftwareInstaller" installer_app.py
```

The executable will be created in the `dist` folder.

## GUI Overview

```
+----------------------------------------------------------------------------------+
| File  Tools  Help                                                                |
+-----------------------------------+----------------------------------------------+
| Software List                     | Remote Connection                            |
| [☑] Google Chrome       ● Done   | Computer:      [192.168.1.100            ]   |
| [☑] 7-Zip               ○ Pending| Username:      [administrator             ]   |
| [☑] VLC Media Player    ○ Pending| Password:      [••••••••                  ]   |
| [☑] Adobe Acrobat...    ◌ Installing|                                          |
| [☐] Microsoft Teams     ✕ Failed | Installation Timing                        |
| [☑] Notepad++           ● Done   | Delay: [0]min [30]sec  Retry: [2]          |
| [☑] Python 3.x          ○ Pending|                                              |
| [☑] Git for Windows     ○ Pending| Options:                                    |
| [☑] VS Code             ○ Pending| [☑] Skip if already installed               |
| [☑] Zoom                ○ Pending| [☐] Send Wake-on-LAN                        |
|                                    |                                              |
| [▲ Up] [▼ Down] [+ Add] [− Remove]|  [======== INSTALL ========]  [■ STOP]     |
| [↻ Reset]                         |                                              |
|                                    | Progress: [████████░░░░░░░░] 45%             |
|                                    | Installing: Google Chrome                   |
+-----------------------------------+----------------------------------------------+
| [10:30:15] [INFO] Connected to 192.168.1.100 via WinRM                         |
| [10:30:15] [INFO] Installing Google Chrome...                                  |
| [10:30:45] [SUCCESS] ✓ Google Chrome installed successfully                    |
+----------------------------------------------------------------------------------+
```

## Usage Guide

### 1. Configure Remote Connection

Enter the target computer's IP address or hostname along with administrator credentials. The app will automatically detect and use the best available remote execution method:

| Method | Requirements | Speed | Reliability |
|--------|-------------|-------|-------------|
| WinRM | `pywinrm` package, WinRM enabled on target | Fast | High |
| PsExec | `psexec.exe` in PATH, Admin shares accessible | Fast | High |
| schtasks | Built-in, admin credentials | Slow | Medium |

### 2. Build Your Software List

- **Pre-loaded** with 10 common applications
- **Add** custom software with installer URL/path and silent flags
- **Reorder** with Up/Down buttons
- **Toggle** individual items with checkbox clicks
- **Remove** selected items with Remove button

### 3. Configure Timing

- **Delay**: Set pause between installs (minutes:seconds)
- **Retry**: Number of retry attempts on failure (with 5-second gap between retries)
- **Skip if installed**: Checks target machine before installing

### 4. Install

Click the green **INSTALL** button to begin. Monitor progress in the log panel, progress bar, and per-item status indicators.

### 5. Save/Load Profiles

Profiles store the complete configuration: software list, connection details, timing settings. Recent profiles appear in the File menu for quick access.

## Profile Format

Profiles are JSON files with the following structure:

```json
{
    "version": "1.0.0",
    "computer": "192.168.1.100",
    "username": "administrator",
    "password": "",
    "delay_seconds": 30,
    "retry_count": 2,
    "software": [
        {
            "name": "Google Chrome",
            "enabled": true,
            "installer_url": "https://dl.google.com/chrome/install/ChromeSetup.exe",
            "silent_flags": "/silent /install"
        }
    ]
}
```

## Headless / CLI Mode

Run installations without the GUI for automation:

```batch
python installer_app.py --profile my_profile.json
```

This loads the profile, runs the full installation sequence, and exits. Exit code 0 means all succeeded, non-zero means at least one failure.

## Silent Install Flags Reference

The app pre-configures these silent install flags for common software:

| Software | Silent Flag |
|----------|-------------|
| Google Chrome | `/silent /install` |
| 7-Zip | `/S` |
| VLC Media Player | `/S` |
| Adobe Acrobat Reader | `/sPB /rs /l` |
| Microsoft Teams | `/quiet` |
| Notepad++ | `/S` |
| Python 3.x | `/quiet InstallAllUsers=1 PrependPath=1` |
| Git for Windows | `/VERYSILENT /NORESTART` |
| VS Code | `/verysilent /suppressmsgboxes /mergetasks=!runcode` |
| Zoom | `/quiet` |

## Notes

- **Password Security**: Passwords are stored in plain text in profile JSON files. Use with caution in shared environments.
- **Firewall**: WinRM requires TCP port 5985 (HTTP) or 5986 (HTTPS) to be open. PsExec requires ADMIN$ share access (TCP 445).
- **UAC**: Some installations may require UAC elevation. PsExec with the `-s` flag runs as System.
- **Installer URLs**: Pre-configured URLs may become outdated. Verify and update as needed via the Edit dialog (double-click an item).

## Files

| File | Description |
|------|-------------|
| `installer_app.py` | Main application |
| `requirements.txt` | Optional Python dependencies |
| `README.md` | This file |
| `build_exe.bat` | PyInstaller build script |
| `SPEC.md` | Original specification |


## Upgraded Version (v2.0)

### New Features
- **📚 Library Tab** — Browse 37 pre-loaded apps across 7 categories, search, filter, add to install
- **🛍️ Store Tab** — Import/export app definitions via URL, community marketplace
- **🔧 Factory Tab** — Silent installer repackaging (SFX, MSI, AutoIt script generation)
- **☑ Checklist** — Toggle checkboxes (click or Spacebar) to enable/disable items
- **Responsive Layout** — Tabbed interface adapts to different screen sizes

### Files (v2.0)
| File | Description |
|------|-------------|
| `installer_app.py` | Main app (4 tabs: Library, Install, Store, Factory) |
| `app_library.py` | Library manager (37 apps, save/load/search) |
| `app_store.py` | Marketplace dialog (import/export JSON) |
| `silent_factory.py` | Silent installer repack engine |
| `library.json` | Default app library data |
| `ADMIN_GUIDE.md` | Full setup guide for Linux & Windows admins |

### Windows Setup
```powershell
pip install pywinrm
python installer_app.py
```

### Linux Setup
```bash
uv venv ~/.venvs/win-installer
uv pip install --python ~/.venvs/win-installer/bin/python pywinrm
~/.venvs/win-installer/bin/python3 installer_app.py
```

### Full Admin Guide
See `ADMIN_GUIDE.md` for complete remote Windows setup instructions.
