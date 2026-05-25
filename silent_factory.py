"""
Silent Installer Factory — Repackaging engine for the Windows Software Installer.

Takes any GUI installer (.exe/.msi) and converts it to a silent installer
using four methods:
  1. SFX Extraction Bypass (7-Zip repack)
  2. MSI Wrapper (wrap .exe into silent .msi)
  3. AutoIt Script Generator (UI automation clicker)
  4. Silent Flag Detector (find flags by installer type)

Works on both Linux (building) and Windows (deploying).
"""

import os
import sys
import json
import subprocess
import tempfile
import shutil
import struct
import hashlib
from pathlib import Path
from datetime import datetime

# ──────────────────────────────────────────────
# INSTALLER TYPE DETECTION
# ──────────────────────────────────────────────

INSTALLER_SIGNATURES = {
    "Inno Setup": [
        b"Inno Setup", b"Setup Data", b"isspace",
    ],
    "Nullsoft (NSIS)": [
        b"Nullsoft Install System", b"NSIS",
    ],
    "Wise Installer": [
        b"Wise Installation", b"Wise Installer",
    ],
    "InstallShield": [
        b"InstallShield", b"ISHIELD",
    ],
    "MSI": [
        b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1",  # OLE2 compound doc
    ],
    "SFX Archive": [
        b"7zX", b"Rar!", b"PK\x03\x04",  # ZIP
    ],
}

# Pre-configured silent flags by installer type
SILENT_FLAGS = {
    "Inno Setup": "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-",
    "Nullsoft (NSIS)": "/S",
    "Wise Installer": "/s /x /r /w",
    "InstallShield": "-s -sms -f1setup.iss",
    "MSI": "/quiet /qn /norestart",
    "SFX Archive": "-o" + chr(0x5c) + "extracted -y",  # Extract only
    "Unknown": "/S /quiet /silent /q",
}

# Standard silent flags per application
APP_SILENT_FLAGS = {
    "Google Chrome": "/silent /install",
    "Chrome": "/silent /install",
    "7-Zip": "/S",
    "7zip": "/S",
    "VLC": "/S",
    "Adobe Reader": "/sAll /rs /q /b",
    "Adobe Acrobat": "/sAll /rs /q /b",
    "Notepad++": "/S",
    "VS Code": "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART",
    "VSCode": "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART",
    "Git": "/VERYSILENT /NORESTART",
    "Python": "/quiet InstallAllUsers=1 PrependPath=1",
    "Zoom": "/silent /suppressmsgboxes",
    "Teams": "-s -vendor=1",
    "Firefox": "-ms /S /silent",
    "LibreOffice": "/msi /qn",
    "WinRAR": "/S",
    "Java": "/s /v/qn",
    "Flash": "/s",
}


def detect_installer_type(filepath):
    """Read first 2KB of installer and detect its type by signature."""
    try:
        with open(filepath, "rb") as f:
            header = f.read(2048)

        for installer_type, signatures in INSTALLER_SIGNATURES.items():
            for sig in signatures:
                if sig in header:
                    return installer_type

        # Check MZ header (PE executable)
        if header[:2] == b"MZ":
            return "Windows Executable (PE)"

        return "Unknown"
    except Exception:
        return "Unknown"


def suggest_silent_flags(filepath, app_name=""):
    """Return best-guess silent flags for a given installer."""
    app_lower = app_name.lower().replace("-", "").replace("_", "")

    # Check by app name first
    for key, flags in APP_SILENT_FLAGS.items():
        if key.lower() in app_lower or app_lower in key.lower():
            return flags

    # Check by installer type
    installer_type = detect_installer_type(filepath)
    return SILENT_FLAGS.get(installer_type, "/S")


# ──────────────────────────────────────────────
# METHOD 1: SFX EXTRACTION BYPASS
# ──────────────────────────────────────────────

def repack_as_sfx(input_exe, output_path=None, work_dir=None):
    """
    Extract installer contents and repackage as a silent SFX archive.
    Works on both Linux (with p7zip) and Windows (with 7-Zip).
    """
    if work_dir is None:
        work_dir = tempfile.mkdtemp(prefix="sfx_repack_")

    extract_dir = os.path.join(work_dir, "extracted")
    os.makedirs(extract_dir, exist_ok=True)

    if output_path is None:
        base = os.path.splitext(os.path.basename(input_exe))[0]
        output_path = os.path.join(os.path.dirname(input_exe), f"{base}_Silent.exe")

    # Step 1: Extract the installer
    extract_ok = _extract_with_7z(input_exe, extract_dir)
    if not extract_ok:
        # Fallback: just wrap the original exe
        extract_dir_single = os.path.join(work_dir, "single")
        os.makedirs(extract_dir_single, exist_ok=True)
        shutil.copy2(input_exe, os.path.join(extract_dir_single, "setup.exe"))
        extract_dir = extract_dir_single
        setup_name = "setup.exe"
    else:
        # Try to find the actual setup executable
        setup_name = _find_setup_exe(extract_dir)

    # Step 2: Create SFX config for silent extraction + run
    config_content = f""";!@Install@!UTF-8!
Title="Silent Installer — {os.path.basename(input_exe)}"
BeginPrompt=""
CancelPrompt=""
ExtractDialogText="Installing, please wait..."
ExtractPath="%TEMP%\\\\SilentInstall"
RunProgram="{setup_name} {suggest_silent_flags(input_exe)}"
RunProgram=""
Directory=""
;;!@InstallEnd@!
"""
    config_path = os.path.join(work_dir, "config.txt")
    with open(config_path, "w") as f:
        f.write(config_content)

    # Step 3: Create 7z archive of extracted files
    archive_path = os.path.join(work_dir, "archive.7z")
    _create_7z_archive(extract_dir, archive_path)

    # Step 4: Combine SFX module + config + archive
    sfx_module = _find_sfx_module()
    if sfx_module:
        with open(output_path, "wb") as out:
            with open(sfx_module, "rb") as sfx:
                out.write(sfx.read())
            with open(config_path, "rb") as cfg:
                out.write(cfg.read())
            if os.path.exists(archive_path):
                with open(archive_path, "rb") as arc:
                    out.write(arc.read())
            elif os.path.exists(input_exe):
                with open(input_exe, "rb") as orig:
                    out.write(orig.read())

        os.chmod(output_path, 0o755)
        return output_path

    return None


def _extract_with_7z(archive, output_dir):
    """Extract using 7z CLI."""
    try:
        # Try 7z first
        for cmd in ["7z", "7za", "7zr"]:
            try:
                result = subprocess.run(
                    [cmd, "x", archive, f"-o{output_dir}", "-y"],
                    capture_output=True, timeout=60
                )
                if result.returncode == 0:
                    return True
            except (FileNotFoundError, subprocess.TimeoutExpired):
                continue
        return False
    except Exception:
        return False


def _find_setup_exe(directory):
    """Find the most likely setup executable in extracted files."""
    candidates = []
    for root, dirs, files in os.walk(directory):
        for f in files:
            lower = f.lower()
            if lower in ("setup.exe", "install.exe", "setup.msi"):
                return os.path.relpath(os.path.join(root, f), directory)
            if lower.endswith(".exe") and ("setup" in lower or "install" in lower):
                candidates.append(os.path.relpath(os.path.join(root, f), directory))

    # Fallback: first .exe found
    for root, dirs, files in os.walk(directory):
        for f in files:
            if f.lower().endswith(".exe"):
                return os.path.relpath(os.path.join(root, f), directory)

    return "setup.exe"


def _create_7z_archive(source_dir, output_path):
    """Create a 7z archive from directory contents."""
    for cmd in ["7z", "7za", "7zr"]:
        try:
            result = subprocess.run(
                [cmd, "a", output_path, f"{source_dir}{os.sep}*", "-mx=5"],
                capture_output=True, timeout=120
            )
            if result.returncode == 0 and os.path.exists(output_path):
                return True
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue
    return False


def _find_sfx_module():
    """Find the 7-Zip SFX module (7zS.sfx or 7z.sfx)."""
    search_paths = [
        "/usr/lib/p7zip/7zCon.sfx",
        "/usr/share/doc/p7zip/7zCon.sfx",
        "/usr/lib/7z/7z.sfx",
        "/usr/local/lib/7z/7z.sfx",
        os.path.expanduser("~/.7z/7z.sfx"),
        os.path.expanduser("~/.local/lib/7z/7z.sfx"),
        # Windows paths
        "C:\\Program Files\\7-Zip\\7z.sfx",
        "C:\\Program Files (x86)\\7-Zip\\7z.sfx",
    ]

    # Also check in common 7z installation dirs
    for cmd in ["7z", "7za"]:
        try:
            result = subprocess.run(["7z", "i"], capture_output=True, text=True, timeout=10)
            for line in result.stdout.split("\n"):
                if "sfx" in line.lower() and line.strip():
                    parts = line.split(":")
                    if len(parts) > 1:
                        path = parts[-1].strip()
                        if os.path.exists(path):
                            return path
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue

    for path in search_paths:
        if os.path.exists(path):
            return path

    return None


# ──────────────────────────────────────────────
# METHOD 2: MSI WRAPPER
# ──────────────────────────────────────────────

def wrap_as_msi(input_exe, output_path=None):
    """
    Wrap a GUI installer .exe into a silent .msi using Windows-native tools.
    On Linux, generates a WiX-compatible source file instead.
    """
    if sys.platform == "win32":
        return _wrap_msi_windows(input_exe, output_path)
    else:
        return _wrap_msi_wix_source(input_exe, output_path)


def _wrap_msi_windows(input_exe, output_path=None):
    """Windows-native MSI wrapping using msiwrap or equivalent."""
    if output_path is None:
        base = os.path.splitext(os.path.basename(input_exe))[0]
        output_path = os.path.join(os.path.dirname(input_exe), f"{base}.msi")

    # Try msiwrap first
    msiwrap_paths = [
        "msiwrap.exe",
        os.path.join(os.environ.get("ProgramFiles", "C:\\Program Files"), "MSI Wrapper", "msiwrap.exe"),
        os.path.join(os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)"), "MSI Wrapper", "msiwrap.exe"),
    ]

    for msiwrap in msiwrap_paths:
        try:
            result = subprocess.run(
                [msiwrap, input_exe, output_path],
                capture_output=True, timeout=60
            )
            if result.returncode == 0:
                return output_path
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue

    return None


def _wrap_msi_wix_source(input_exe, output_path=None):
    """
    On Linux, generate a WiX .wxs source file and place the installer next to it.
    The admin can then compile the .wxs on Windows with candle.exe + light.exe.
    """
    base = os.path.splitext(os.path.basename(input_exe))[0]
    dir_path = os.path.dirname(input_exe) or "."

    if output_path is None:
        output_path = os.path.join(dir_path, f"{base}.wxs")

    wxs_content = f'''<?xml version="1.0" encoding="UTF-8"?>
<Wix xmlns="http://schemas.microsoft.com/wix/2006/wi">
    <Product Id="*" Name="{base}" Language="1033" Version="1.0.0"
             Manufacturer="IT Admin" UpgradeCode="PUT-GUID-HERE">
        <Package InstallerVersion="200" Compressed="yes" InstallScope="perMachine" />
        <Media Id="1" Cabinet="setup.cab" EmbedCab="yes" />

        <Directory Id="TARGETDIR" Name="SourceDir">
            <Directory Id="ProgramFilesFolder">
                <Directory Id="INSTALLDIR" Name="{base}" />
            </Directory>
        </Directory>

        <DirectoryRef Id="INSTALLDIR">
            <Component Id="InstallerComponent" Guid="PUT-COMPONENT-GUID">
                <File Id="SetupExe" Name="{os.path.basename(input_exe)}"
                      Source="{os.path.abspath(input_exe)}" KeyPath="yes" />
            </Component>
        </DirectoryRef>

        <Feature Id="Complete" Level="1">
            <ComponentRef Id="InstallerComponent" />
        </Feature>

        <CustomAction Id="RunSetup" FileKey="SetupExe"
                      ExeCommand="{suggest_silent_flags(input_exe)}"
                      Execute="deferred" Return="check" HideTarget="yes"
                      Impersonate="no" />
        <InstallExecuteSequence>
            <Custom Action="RunSetup" After="InstallFiles" />
        </InstallExecuteSequence>
    </Product>
</Wix>
'''
    with open(output_path, "w") as f:
        f.write(wxs_content)

    return output_path


# ──────────────────────────────────────────────
# METHOD 3: AUTOIT SCRIPT GENERATOR
# ──────────────────────────────────────────────

AUTOIT_TEMPLATE = """; AutoIt Silent Installer Script
; Generated by Silent Installer Factory — {date}
; For: {app_name}

; Set to 1 to debug (shows windows), 0 for production silent
Global $DEBUG = 0

Opt("WinTitleMatchMode", 2)
Opt("SendKeyDelay", 100)

; Run the installer
If $DEBUG Then
    Run("{installer_path}")
Else
    Run(@ComSpec & " /c start /wait \"\" \"{installer_path}\" {silent_flags}", "", @SW_HIDE)
EndIf

; Wait for main setup window
WinWait("{title_match}", "", 30)
If WinExists("{title_match}") Then
    WinActivate("{title_match}")
    WinWaitActive("{title_match}", "", 10)

    ; Click through standard wizard pages
    ; Welcome page → Next
    {welcome_code}
    ; License Agreement → I Agree
    {license_code}
    ; Installation Folder → Keep default
    {folder_code}
    ; Components → Keep default
    {components_code}
    ; Ready to Install → Install
    {install_code}
    ; Completion → Finish
    {finish_code}
EndIf

; Clean up
ProcessWaitClose("{process_name}")
Exit
"""


def generate_autoit_script(installer_path, app_name="MyApp", output_path=None):
    """Generate an AutoIt .au3 script to automate the installer's GUI."""
    if output_path is None:
        base = os.path.splitext(os.path.basename(installer_path))[0]
        output_path = os.path.join(os.path.dirname(installer_path) or ".", f"{base}_Silent.au3")

    # Detect installer type for better defaults
    installer_type = detect_installer_type(installer_path)

    title_match = app_name
    if installer_type == "Inno Setup":
        welcome_code = 'Send("!n")'  # Alt+N = Next
        license_code = 'Send("!a")'  # Alt+A = I Agree\nSend("!n")'  # Alt+N = Next
        folder_code = 'Send("!n")'   # Alt+N = Next
        components_code = 'Send("!n")'  # Alt+N = Next
        install_code = 'Send("!i")'  # Alt+I = Install
        finish_code = 'WinWait("Completing", "", 30)\nSend("!f")'  # Alt+F = Finish
    elif installer_type == "Nullsoft (NSIS)":
        welcome_code = 'Send("!n")'
        license_code = 'Send("{TAB}")\nSend("{SPACE}")\nSend("!n")'  # Tab to agree + Next
        folder_code = 'Send("!n")'
        components_code = ""
        install_code = 'Send("!i")'
        finish_code = 'Send("!f")'
    elif installer_type == "InstallShield":
        welcome_code = 'Send("!n")'
        license_code = 'Send("!y")'
        folder_code = 'Send("!n")'
        components_code = 'Send("!n")'
        install_code = 'Send("!i")'
        finish_code = 'Send("!f")'
    else:
        # Generic Inno-like
        welcome_code = 'Send("!n")'
        license_code = 'Send("!a")\nSend("!n")'
        folder_code = 'Send("!n")'
        components_code = 'Send("!n")'
        install_code = 'Send("!i")'
        finish_code = 'Send("!f")'

    silent_flags = suggest_silent_flags(installer_path, app_name)
    process_name = os.path.basename(installer_path)

    script = AUTOIT_TEMPLATE.format(
        date=datetime.now().strftime("%Y-%m-%d %H:%M"),
        app_name=app_name,
        installer_path=os.path.abspath(installer_path),
        silent_flags=silent_flags,
        title_match=title_match,
        welcome_code=welcome_code,
        license_code=license_code,
        folder_code=folder_code,
        components_code=components_code,
        install_code=install_code,
        finish_code=finish_code,
        process_name=process_name,
    )

    with open(output_path, "w") as f:
        f.write(script)

    return output_path


# ──────────────────────────────────────────────
# METHOD 4: SYSTEM CAPTURE SNAPSHOT (Basic)
# ──────────────────────────────────────────────

def take_snapshot(base_dir="."):
    """
    Take a snapshot of all files in a directory.
    Returns a dict of {relative_path: (size, mtime, hash)}.
    """
    snapshot = {}
    base = os.path.abspath(base_dir)
    for root, dirs, files in os.walk(base):
        for f in files:
            fpath = os.path.join(root, f)
            relpath = os.path.relpath(fpath, base)
            try:
                stat = os.stat(fpath)
                snapshot[relpath] = {
                    "size": stat.st_size,
                    "mtime": stat.st_mtime,
                    "hash": _quick_hash(fpath),
                }
            except (OSError, PermissionError):
                continue
    return snapshot


def diff_snapshots(before, after):
    """Compare two snapshots and return added/modified/removed files."""
    added = {k: v for k, v in after.items() if k not in before}
    removed = {k: v for k, v in before.items() if k not in after}
    modified = {}
    for k, v in after.items():
        if k in before and (before[k]["size"] != v["size"] or before[k]["hash"] != v["hash"]):
            modified[k] = v
    return {
        "added": added,
        "removed": removed,
        "modified": modified,
        "total_added": len(added),
        "total_removed": len(removed),
        "total_modified": len(modified),
    }


def _quick_hash(filepath, blocksize=65536):
    """SHA256 hash of a file (first 64KB for speed)."""
    hasher = hashlib.sha256()
    try:
        with open(filepath, "rb") as f:
            buf = f.read(blocksize)
            hasher.update(buf)
        return hasher.hexdigest()[:16]
    except Exception:
        return ""


# ──────────────────────────────────────────────
# CLI ENTRY POINT
# ──────────────────────────────────────────────

def main():
    import argparse
    parser = argparse.ArgumentParser(description="Silent Installer Factory")
    parser.add_argument("input", help="Input installer (.exe or .msi)")
    parser.add_argument("--method", choices=["sfx", "msi", "autoit", "detect", "all"],
                        default="detect", help="Repackaging method")
    parser.add_argument("--name", default="", help="Application name")
    parser.add_argument("--output", help="Output file path")
    parser.add_argument("--flags", help="Override silent flags")

    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(json.dumps({"error": f"File not found: {args.input}"}))
        sys.exit(1)

    result = {"input": args.input, "size": os.path.getsize(args.input)}

    # Detect installer type
    installer_type = detect_installer_type(args.input)
    result["installer_type"] = installer_type

    if args.method == "detect":
        flags = suggest_silent_flags(args.input, args.name)
        result["suggested_flags"] = flags
        result["message"] = f"Detected: {installer_type} → Suggested flags: {flags}"
        print(json.dumps(result, indent=2))
        return

    # SFX Repack
    if args.method in ("sfx", "all"):
        sfx_result = repack_as_sfx(args.input, args.output)
        result["sfx_output"] = sfx_result

    # MSI Wrap
    if args.method in ("msi", "all"):
        msi_result = wrap_as_msi(args.input, args.output)
        result["msi_output"] = msi_result

    # AutoIt
    if args.method in ("autoit", "all"):
        autoit_result = generate_autoit_script(args.input, args.name, args.output)
        result["autoit_output"] = autoit_result

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
