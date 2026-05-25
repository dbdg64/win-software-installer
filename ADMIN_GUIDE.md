# Windows Remote Software Installer — Full Admin Guide

## Overview

Works from **both Linux and Windows** as the admin machine.
Installs software silently on **remote Windows 10/11** machines via WinRM.

```
┌──────────────────────┐         WinRM (HTTPS/HTTP)        ┌──────────────────────┐
│  Admin Machine       │  ──────────────────────────────→  │  Remote Windows      │
│  (Linux or Windows)  │  ←──────────────────────────────  │  10/11 Machine       │
│                      │     Status / Logs                 │                      │
│  - App GUI           │                                   │  - Software gets     │
│  - Silent Factory    │                                   │    installed silently│
│  - App Library       │                                   │  - No popups         │
└──────────────────────┘                                   └──────────────────────┘
```

---

## 📦 Files

| File | Purpose |
|------|---------|
| `installer_app.py` | Main GUI app (4 tabs: Library, Install, Store, Factory) |
| `app_library.py` | App definitions manager (37 pre-loaded apps) |
| `app_store.py` | Marketplace import/export dialog |
| `silent_factory.py` | Repack GUI installers into silent ones |
| `library.json` | Default app library (37 apps, 7 categories) |
| `run.sh` | Quick launch script |
| `run.bat` | Quick launch script for Windows |

---

## 🖥️ For Linux Admins

### Requirements
- Python 3.8+ (usually pre-installed)
- `pywinrm` for remote connections

### Setup (One-Time)

```bash
# 1. Create virtual environment & install dependencies
uv venv ~/.venvs/win-installer
uv pip install --python ~/.venvs/win-installer/bin/python pywinrm

# 2. (Optional, for SFX repack) Install 7-Zip
sudo pacman -S p7zip        # Arch / CachyOS
sudo apt install p7zip-full # Ubuntu / Debian
sudo dnf install p7zip      # Fedora

# 3. Launch the app
cd ~/projects/windows-software-installer
~/.venvs/win-installer/bin/python3 installer_app.py

# Or use the shortcut
./run.sh
```

### Quick Launch (After Setup)
```bash
~/projects/windows-software-installer/run.sh
```

---

## 🪟 For Windows Admins

### Requirements
- Python 3.8+ (install from python.org)
- WinRM already available natively (no extra pip install needed)

### Setup (One-Time)

```powershell
# 1. Open PowerShell as Administrator

# 2. Install Python if not already installed
#    Download from: https://www.python.org/downloads/
#    ✅ Check "Add Python to PATH" during installation

# 3. Install pywinrm (for connecting to OTHER remote machines)
pip install pywinrm

# 4. Navigate to the app folder
cd C:\path\to\windows-software-installer

# 5. Launch the app
python installer_app.py
```

### Launch with Run Box
```powershell
Win + R → type: python C:\path\to\installer_app.py → Enter
```

---

## 🔧 Remote Windows Setup (Both Linux & Windows Admins)

**Do this ONCE on every target Windows machine** that you want to install software on remotely.

Open **PowerShell as Administrator** on the target machine and run:

```powershell
# ====================================================
# FULL SETUP SCRIPT — Run this on the REMOTE Windows machine
# ====================================================

# 1. Enable WinRM (Windows Remote Management)
Write-Host "[1/5] Enabling WinRM..." -ForegroundColor Cyan
Enable-PSRemoting -Force

# 2. Allow Basic authentication (needed for Linux→Windows, optional for Windows→Windows)
Write-Host "[2/5] Allowing Basic auth..." -ForegroundColor Cyan
Set-Item WSMan:\localhost\Service\Auth\Basic -Value $true
Set-Item WSMan:\localhost\Client\TrustedHosts -Value "*" -Force

# 3. Allow unencrypted traffic (simpler setup, or use HTTPS with certs)
Write-Host "[3/5] Allowing unencrypted traffic..." -ForegroundColor Cyan
Set-Item WSMan:\localhost\Service\AllowUnencrypted -Value $true

# 4. Create a dedicated admin user (recommended)
Write-Host "[4/5] Creating remote admin user..." -ForegroundColor Cyan
$adminUser = "remoteadmin"
$adminPass = "P@ssw0rd123!"
net user $adminUser $adminPass /add
net localgroup Administrators $adminUser /add
Write-Host "    Username: $adminUser" -ForegroundColor Yellow
Write-Host "    Password: $adminPass" -ForegroundColor Yellow

# 5. Find the machine's IP address (write this down)
Write-Host "[5/5] Network info:" -ForegroundColor Cyan
$ip = (Get-NetIPAddress | Where-Object {$_.AddressFamily -eq "IPv4" -and $_.InterfaceAlias -notlike "*Loopback*"}).IPAddress
Write-Host "    Computer IP: $ip" -ForegroundColor Green
Write-Host "    Computer Name: $env:COMPUTERNAME" -ForegroundColor Green
Write-Host ""
Write-Host "✅ SETUP COMPLETE" -ForegroundColor Green
Write-Host "In the app, use:" -ForegroundColor White
Write-Host "  Computer: $ip" -ForegroundColor Yellow
Write-Host "  Username: $adminUser" -ForegroundColor Yellow
Write-Host "  Password: $adminPass" -ForegroundColor Yellow
```

### What Each Command Does

| Command | What It Enables |
|---------|----------------|
| `Enable-PSRemoting -Force` | Turns on WinRM service, opens firewall ports (5985/5986) |
| `set AllowUnencrypted $true` | Lets Linux machines connect without HTTPS certificates |
| `set TrustedHosts *` | Allows connections from any machine (security: restrict later) |
| `set Basic $true` | Allows username/password auth (vs Windows-only Kerberos) |
| `net user remoteadmin ... /add` | Creates a dedicated local admin account for remote use |

### Verify WinRM is Working

```powershell
# On the target Windows machine, check:
winrm get winrm/config/service
winrm enumerate winrm/config/listener

# Test locally first:
Test-WSMan -ComputerName localhost

# Test from another machine (run this on your admin machine):
# Windows:
Test-WSMan -ComputerName 192.168.1.XX -Credential (Get-Credential)
# Linux:
$ python3 -c "import winrm; s = winrm.Session('192.168.1.XX', auth=('remoteadmin','P@ssw0rd123!')); r = s.run_ps('hostname'); print(r.std_out.decode())"
```

---

## 🔥 Quick Test

Once the remote Windows machine is set up:

1. Launch the app
2. Go to **📦 Install** tab
3. Fill in:
   - **Computer:** `192.168.1.XX` (target machine's IP)
   - **Username:** `remoteadmin`
   - **Password:** `P@ssw0rd123!`
4. Click **Tools → Test Connection** in the menu
5. ✅ If connected → check one app → click **▶ INSTALL**

---

## 🧪 Silent Flags Reference (if an installer fails)

| Installer Type | Silent Flag |
|---------------|-------------|
| Inno Setup | `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART` |
| NSIS (Nullsoft) | `/S` |
| MSI | `/quiet /qn /norestart` |
| InstallShield | `-s -sms` |
| Chrome | `/silent /install` |
| 7-Zip | `/S` |
| Python | `/quiet InstallAllUsers=1 PrependPath=1` |

---

## 🛠️ Troubleshooting

| Problem | Fix |
|---------|-----|
| `Connection refused` | WinRM not enabled on target → run setup script |
| `Credentials rejected` | Using PIN instead of password → set a real password with `net user` |
| `Access denied` | User not in Administrators group → `net localgroup Administrators remoteadmin /add` |
| `Firewall blocking` | Port 5985 must be open → `New-NetFirewallRule -DisplayName "WinRM HTTP" -Direction Inbound -Protocol TCP -LocalPort 5985 -Action Allow` |
| `Python module not found` | Run `uv pip install --python ~/.venvs/win-installer/bin/python pywinrm` (Linux) or `pip install pywinrm` (Windows) |
