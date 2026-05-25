#!/usr/bin/env python3
"""
Windows Remote Software Installer — by Echo
Remote software installation tool for IT administrators.
Supports WinRM, PsExec, and schtasks for remote execution.
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import threading
import queue
import json
import os
import subprocess
import time
import datetime
import re
import sys
import tempfile
import urllib.request
import urllib.error
import shutil
import socket
import struct
import webbrowser
from pathlib import Path
from functools import partial
from collections import OrderedDict

from app_library import AppLibrary, CATEGORIES, LIBRARY_FILE
from app_store import StoreDialog, STORE_CATEGORIES, FEATURED_STORE_URL

# Silent Installer Factory
try:
    from silent_factory import (
        detect_installer_type, suggest_silent_flags,
        repack_as_sfx, wrap_as_msi, generate_autoit_script,
        take_snapshot, diff_snapshots,
    )
    HAS_SILENT_FACTORY = True
except ImportError:
    HAS_SILENT_FACTORY = False

# ============================================================
# CONSTANTS
# ============================================================

APP_TITLE = "Windows Remote Software Installer \u2014 by Echo"
APP_VERSION = "1.0.0"
CONFIG_DIR = Path.home() / ".windows_software_installer"
RECENT_FILE = CONFIG_DIR / "recent.json"
PROFILES_DIR = CONFIG_DIR / "profiles"

DEFAULT_SOFTWARE = [
    "Google Chrome",
    "7-Zip",
    "VLC Media Player",
    "Adobe Acrobat Reader",
    "Microsoft Teams",
    "Notepad++",
    "Python 3.x",
    "Git for Windows",
    "VS Code",
    "Zoom",
]

DARK_BG = "#1e1e1e"
DARK_FG = "#d4d4d4"
DARK_SELECT_BG = "#264f78"
DARK_ENTRY_BG = "#2d2d2d"
DARK_LISTBOX_BG = "#252526"
DARK_BUTTON_BG = "#333333"
DARK_ACTIVE_BG = "#454545"
DARK_DISABLED_FG = "#6e6e6e"
DARK_SCROLLBAR_BG = "#424242"
DARK_SCROLLBAR_ACTIVE = "#505050"
DARK_TROUGH = "#3c3c3c"
GREEN = "#4ec9b0"
GREEN_BG = "#1a5a3a"
YELLOW = "#dcdcaa"
YELLOW_BG = "#5a5a1a"
RED = "#f44747"
RED_BG = "#5a1a1a"
GRAY = "#6e6e6e"
WHITE = "#ffffff"
PROGRESS_GREEN = "#4ec9b0"

STATUS_PENDING = "pending"
STATUS_INSTALLING = "installing"
STATUS_DONE = "done"
STATUS_FAILED = "failed"

STATUS_SYMBOLS = {
    STATUS_PENDING: "\u25cb",
    STATUS_INSTALLING: "\u25cc",
    STATUS_DONE: "\u25cf",
    STATUS_FAILED: "\u2715",
    }
STATUS_LABELS = {
    STATUS_PENDING: "Pending",
    STATUS_INSTALLING: "Installing",
    STATUS_DONE: "Done",
    STATUS_FAILED: "Failed",
    }
STATUS_COLORS = {
    STATUS_PENDING: GRAY,
    STATUS_INSTALLING: YELLOW,
    STATUS_DONE: GREEN,
    STATUS_FAILED: RED,
    }

SILENT_FLAGS = {
    "Google Chrome": "/silent /install",
    "7-Zip": "/S",
    "VLC Media Player": "/S",
    "Adobe Acrobat Reader": "/sPB /rs /l",
    "Microsoft Teams": "/quiet",
    "Notepad++": "/S",
    "Python 3.x": "/quiet InstallAllUsers=1 PrependPath=1",
    "Git for Windows": "/VERYSILENT /NORESTART",
    "VS Code": "/verysilent /suppressmsgboxes /mergetasks=!runcode",
    "Zoom": "/quiet",
    }

INSTALLER_URLS = {
    "Google Chrome": "https://dl.google.com/chrome/install/ChromeSetup.exe",
    "7-Zip": "https://www.7-zip.org/a/7z2409-x64.exe",
    "VLC Media Player": "https://get.videolan.org/vlc/3.0.21/win64/vlc-3.0.21-win64.exe",
    "Adobe Acrobat Reader": "https://ardownload2.adobe.com/pub/adobe/reader/win/AcrobatDC/2400320083/AcroRdrDC2400320083_en_US.exe",
    "Microsoft Teams": "https://go.microsoft.com/fwlink/?linkid=2241235&clcid=0x409",
    "Notepad++": "https://github.com/notepad-plus-plus/notepad-plus-plus/releases/download/v8.7.5/npp.8.7.5.Installer.x64.exe",
    "Python 3.x": "https://www.python.org/ftp/python/3.12.3/python-3.12.3-amd64.exe",
    "Git for Windows": "https://github.com/git-for-windows/git/releases/download/v2.47.1.windows.1/Git-2.47.1-64-bit.exe",
    "VS Code": "https://update.code.visualstudio.com/latest/win32-x64-user/stable",
    "Zoom": "https://zoom.us/client/latest/ZoomInstaller.exe",
}

INSTALLED_CHECKS = {
    "Google Chrome": r'if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" echo INSTALLED',
    "7-Zip": r'if exist "%ProgramFiles%\7-Zip\7z.exe" echo INSTALLED',
    "VLC Media Player": r'if exist "%ProgramFiles%\VideoLAN\VLC\vlc.exe" echo INSTALLED',
    "Notepad++": r'if exist "%ProgramFiles%\Notepad++\notepad++.exe" echo INSTALLED',
    "Git for Windows": r'if exist "%ProgramFiles%\Git\bin\git.exe" echo INSTALLED',
    "VS Code": r'if exist "%ProgramFiles%\Microsoft VS Code\Code.exe" echo INSTALLED',
    "Python 3.x": r'if exist "%ProgramFiles%\Python311\python.exe" echo INSTALLED',
    "Adobe Acrobat Reader": r'if exist "%ProgramFiles%\Adobe\Acrobat Reader DC\Reader\AcroRd32.exe" echo INSTALLED',
    "Microsoft Teams": r'if exist "%LocalAppData%\Microsoft\Teams\current\Teams.exe" echo INSTALLED',
    "Zoom": r'if exist "%AppData%\Zoom\bin\Zoom.exe" echo INSTALLED',
    }

LOG_LEVEL_COLORS = {
    "INFO": DARK_FG,
    "WARNING": YELLOW,
    "ERROR": RED,
    "SUCCESS": GREEN,
    }


# ============================================================
# SOFTWARE ITEM
# ============================================================

class SoftwareItem:
    __slots__ = ("name", "enabled", "installer_url", "silent_flags", "status", "status_message")
    def __init__(self, name, enabled=True, installer_url="", silent_flags=""):
        self.name = name
        self.enabled = enabled
        self.installer_url = installer_url or INSTALLER_URLS.get(name, "")
        self.silent_flags = silent_flags or SILENT_FLAGS.get(name, "/quiet")
        self.status = STATUS_PENDING
        self.status_message = ""


# ============================================================
# PROFILE MANAGER
# ============================================================

class ProfileManager:
    @staticmethod
    def ensure_dirs():
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        PROFILES_DIR.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def get_recent():
        if RECENT_FILE.exists():
            try:
                with open(RECENT_FILE) as f:
                    return json.load(f)
            except (json.JSONDecodeError, OSError):
                return []
        return []

    @staticmethod
    def add_recent(path):
        recent = ProfileManager.get_recent()
        path = os.path.abspath(path)
        if path in recent:
            recent.remove(path)
        recent.insert(0, path)
        with open(RECENT_FILE, "w") as f:
            json.dump(recent[:15], f, indent=2)

    @staticmethod
    def serialize_items(items):
        return [
            {
                "name": item.name,
                "enabled": item.enabled,
                "installer_url": item.installer_url,
                "silent_flags": item.silent_flags,
                }
            for item in items
            ]

    @staticmethod
    def deserialize_items(data):
        return [
            SoftwareItem(
                name=entry["name"],
                enabled=entry.get("enabled", True),
                installer_url=entry.get("installer_url", ""),
                silent_flags=entry.get("silent_flags", ""),
                )
            for entry in data
            ]


# ============================================================
# REMOTE EXECUTOR
# ============================================================

class RemoteExecutor:
    def __init__(self, computer, username, password, log_callback=None):
        self.computer = computer
        self.username = username
        self.password = password
        self.log = log_callback or (lambda msg, level="INFO": None)
        self.method = None
        self._winrm_session = None
        self._detect()

    def _detect(self):
        try:
            import winrm
            self.method = "winrm"
            self.log("WinRM module available \u2014 will use WinRM", "INFO")
            return
        except ImportError:
            self.log("WinRM module not found", "WARNING")

        if self._has_psexec():
            self.method = "psexec"
            self.log("PsExec found \u2014 will use PsExec", "INFO")
            return

        if self._has_schtasks():
            self.method = "schtasks"
            self.log("Using schtasks as fallback", "WARNING")
            return

        self.method = None
        self.log("No remote execution method available!", "ERROR")

    def _has_psexec(self):
        try:
            result = subprocess.run(["psexec", "/accepteula", "/?"],
                                    capture_output=True, timeout=10)
            return result.returncode in (0, 1)
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            return False

    def _has_schtasks(self):
        try:
            result = subprocess.run(["schtasks", "/?"],
                                    capture_output=True, timeout=10)
            return result.returncode == 0
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            return False

    def test_connection(self):
        if not self.method:
            return False, "No execution method available"
        success, stdout, stderr = self.run_command("echo CONNECTED")
        if success and "CONNECTED" in stdout:
            return True, f"Connected via {self.method.upper()}"
        return False, f"Connection failed: {(stderr or stdout)[:200]}"

    def run_command(self, command):
        if self.method == "winrm":
            return self._run_winrm(command)
        elif self.method == "psexec":
            return self._run_psexec(command)
        elif self.method == "schtasks":
            return self._run_schtasks(command)
        return False, "", "No execution method available"

    def _get_winrm_session(self):
        if self._winrm_session is not None:
            return self._winrm_session
        from winrm import Session
        self._winrm_session = Session(
            self.computer,
            auth=(self.username, self.password),
            transport="ntlm",
            server_cert_validation="ignore",
            )
        return self._winrm_session

    def _run_winrm(self, command):
        try:
            session = self._get_winrm_session()
            result = session.run_ps(command)
            stdout = result.std_out.decode("utf-8", errors="replace") if result.std_out else ""
            stderr = result.std_err.decode("utf-8", errors="replace") if result.std_err else ""
            return result.status_code == 0, stdout, stderr
        except Exception as e:
            return False, "", str(e)

    def _run_psexec(self, command):
        try:
            cmd = [
                "psexec", f"\\\\{self.computer}",
                "-u", self.username,
                "-p", self.password,
                "-s", "-h", "-accepteula",
                "cmd", "/c", command,
                ]
            result = subprocess.run(cmd, capture_output=True, timeout=600)
            stdout = result.stdout.decode("utf-8", errors="replace")
            stderr = result.stderr.decode("utf-8", errors="replace")
            return result.returncode == 0, stdout, stderr
        except subprocess.TimeoutExpired:
            return False, "", "Command timed out"
        except Exception as e:
            return False, "", str(e)

    def _run_schtasks(self, command):
        timestamp = str(int(time.time() * 1000))
        task_name = f"Installer_{timestamp}"
        try:
            create_cmd = [
                "schtasks", "/create",
                "/s", self.computer,
                "/u", self.username,
                "/p", self.password,
                "/tn", task_name,
                "/tr", command,
                "/sc", "once",
                "/st", "00:00",
                "/f",
                ]
            subprocess.run(create_cmd, capture_output=True, timeout=30)

            run_cmd = [
                "schtasks", "/run",
                "/s", self.computer,
                "/u", self.username,
                "/p", self.password,
                "/tn", task_name,
                ]
            result = subprocess.run(run_cmd, capture_output=True, timeout=600)
            stdout = result.stdout.decode("utf-8", errors="replace") if result.stdout else ""
            stderr = result.stderr.decode("utf-8", errors="replace") if result.stderr else ""

            delete_cmd = [
                "schtasks", "/delete",
                "/s", self.computer,
                "/u", self.username,
                "/p", self.password,
                "/tn", task_name,
                "/f",
                ]
            subprocess.run(delete_cmd, capture_output=True, timeout=30)
            return result.returncode == 0, stdout, stderr
        except subprocess.TimeoutExpired:
            return False, "", "Command timed out"
        except Exception as e:
            return False, "", str(e)

    def check_installed(self, software_name):
        check_cmd = INSTALLED_CHECKS.get(software_name)
        if not check_cmd:
            return None
        success, stdout, _ = self.run_command(check_cmd)
        return "INSTALLED" in stdout

    def install_command(self, installer_path, silent_flags):
        ext = os.path.splitext(installer_path)[1].lower()
        if ext == ".msi":
            return f'msiexec /i "{installer_path}" {silent_flags} /norestart'
        elif ext == ".msp":
            return f'msiexec /p "{installer_path}" {silent_flags} /norestart'
        else:
            return f'"{installer_path}" {silent_flags}'

    def download_and_install_command(self, url, silent_flags):
        safe_name = "installer_" + str(abs(hash(url)) % 1000000)
        parts = []
        parts.append('param()')
        parts.append('$u="' + url + '"')
        parts.append('$o="$env:TEMP\\' + safe_name + '.exe"')
        parts.append('[Net.ServicePointManager]::SecurityProtocol=3072')
        parts.append('try{')
        parts.append('Invoke-WebRequest -Uri $u -OutFile $o -UseBasicParsing -ErrorAction Stop')
        parts.append('$p=Start-Process -FilePath $o -ArgumentList @("' + silent_flags + '") -Wait -NoNewWindow -PassThru')
        parts.append('Remove-Item $o -Force -ErrorAction SilentlyContinue')
        parts.append('if($p.ExitCode -eq 0){write-output "SUCCESS"}else{write-output ("FAILED:"+$p.ExitCode)}')
        parts.append('}catch{write-output ("FAILED:"+$_.Exception.Message)}')
        return ";".join(parts)

    def download_and_install_cmd_wrapped(self, url, silent_flags):
        return 'powershell -NoProfile -ExecutionPolicy Bypass -Command "' + \
               self.download_and_install_command(url, silent_flags).replace('"', '\\"') + '"'


# ============================================================
# MAIN APPLICATION
# ============================================================

class InstallerApp:
    def __init__(self, headless_profile=None):
        self.root = tk.Tk() if not headless_profile else None
        self.headless_profile = headless_profile

        self.software_items = []
        self.install_running = False
        self.install_stopped = False
        self.install_paused = False
        self.install_queue = queue.Queue()
        self.current_profile_path = None
        self.install_thread = None
        self.download_progress = {"current": 0, "total": 0}
        self._delay_remaining = 0

        self.app_library = AppLibrary()

        ProfileManager.ensure_dirs()
        self._init_data()

        if self.root:
            self._setup_window()
            self._setup_styles()
            self._build_menu()
            self._build_ui()
            self._load_recent_profiles_menu()
            self.root.protocol("WM_DELETE_WINDOW", self._on_close)
            self._poll_queue()
        elif headless_profile:
            self._run_headless()

    def _init_data(self):
        self.software_items = [SoftwareItem(name) for name in DEFAULT_SOFTWARE]

    def _setup_window(self):
        self.root.title(APP_TITLE)
        self.root.geometry("1300x850")
        self.root.minsize(1000, 700)
        self.root.configure(bg=DARK_BG)
        try:
            self.root.iconbitmap(default="")
        except Exception:
            pass

    def _setup_styles(self):
        style = ttk.Style()
        available = style.theme_names()
        for theme in ("clam", "alt", "default"):
            if theme in available:
                style.theme_use(theme)
                break

        style.configure(".", background=DARK_BG, foreground=DARK_FG,
                        fieldbackground=DARK_ENTRY_BG, troughcolor=DARK_TROUGH,
                        selectbackground=DARK_SELECT_BG, selectforeground=DARK_FG)

        style.configure("TFrame", background=DARK_BG)
        style.configure("TLabel", background=DARK_BG, foreground=DARK_FG)
        style.configure("TLabelframe", background=DARK_BG, foreground=DARK_FG)
        style.configure("TLabelframe.Label", background=DARK_BG, foreground=DARK_FG)
        style.configure("TButton", background=DARK_BUTTON_BG, foreground=DARK_FG,
                        borderwidth=1, focusthickness=0, padding=(8, 4))
        style.map("TButton",
                  background=[("active", DARK_ACTIVE_BG), ("pressed", DARK_SELECT_BG)],
                  foreground=[("disabled", DARK_DISABLED_FG)])

        style.configure("Install.TButton", background=GREEN_BG, foreground=WHITE,
                        font=("Segoe UI", 12, "bold"), padding=(16, 8))
        style.map("Install.TButton",
                  background=[("active", "#2d7a4d"), ("pressed", "#1d5b3b"), ("disabled", DARK_BUTTON_BG)],
                  foreground=[("disabled", DARK_DISABLED_FG)])

        style.configure("Stop.TButton", background=RED_BG, foreground=WHITE,
                        font=("Segoe UI", 12, "bold"), padding=(16, 8))
        style.map("Stop.TButton",
                  background=[("active", "#7a2d2d"), ("pressed", "#5b1d1d"), ("disabled", DARK_BUTTON_BG)],
                  foreground=[("disabled", DARK_DISABLED_FG)])

        style.configure("Small.TButton", padding=(4, 2), font=("Segoe UI", 9))

        style.configure("Treeview", background=DARK_LISTBOX_BG, foreground=DARK_FG,
                        fieldbackground=DARK_LISTBOX_BG, rowheight=28)
        style.map("Treeview", background=[("selected", DARK_SELECT_BG)])

        style.configure("Treeview.Heading", background=DARK_BG, foreground=DARK_FG,
                        relief="flat", padding=(4, 3))
        style.map("Treeview.Heading", background=[("active", DARK_ACTIVE_BG)])

        style.configure("TProgressbar", background=PROGRESS_GREEN, troughcolor=DARK_TROUGH)

        style.configure("TSpinbox", fieldbackground=DARK_ENTRY_BG, foreground=DARK_FG)
        style.map("TSpinbox",
                  fieldbackground=[("focus", DARK_ENTRY_BG)],
                  foreground=[("focus", DARK_FG)])

        style.configure("TScrollbar", background=DARK_SCROLLBAR_BG, troughcolor=DARK_BG,
                        arrowcolor=DARK_FG, borderwidth=0)
        style.map("TScrollbar",
                  background=[("active", DARK_SCROLLBAR_ACTIVE)],
                  arrowcolor=[("active", DARK_FG)])

        style.configure("TNotebook", background=DARK_BG, foreground=DARK_FG,
                        borderwidth=0)
        style.configure("TNotebook.Tab", background=DARK_BUTTON_BG, foreground=DARK_FG,
                        padding=(16, 6), borderwidth=1)
        style.map("TNotebook.Tab",
                  background=[("selected", DARK_SELECT_BG), ("active", DARK_ACTIVE_BG)],
                  foreground=[("selected", WHITE)])

    def _build_menu(self):
        menubar = tk.Menu(self.root, bg=DARK_BG, fg=DARK_FG,
                          activebackground=DARK_SELECT_BG, activeforeground=DARK_FG,
                          borderwidth=0)

        file_menu = tk.Menu(menubar, tearoff=0, bg=DARK_BG, fg=DARK_FG,
                            activebackground=DARK_SELECT_BG, activeforeground=DARK_FG)
        file_menu.add_command(label="New Profile", command=self.new_profile, accelerator="Ctrl+N")
        file_menu.add_command(label="Open Profile...", command=self.open_profile, accelerator="Ctrl+O")
        file_menu.add_command(label="Save", command=self.save_profile, accelerator="Ctrl+S")
        file_menu.add_command(label="Save As...", command=self.save_as_profile, accelerator="Ctrl+Shift+S")
        file_menu.add_separator()
        self.recent_menu = tk.Menu(file_menu, tearoff=0, bg=DARK_BG, fg=DARK_FG,
                                   activebackground=DARK_SELECT_BG, activeforeground=DARK_FG)
        file_menu.add_cascade(label="Recent Profiles", menu=self.recent_menu)
        file_menu.add_separator()
        file_menu.add_command(label="Export Report...", command=self.export_report)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self._on_close, accelerator="Alt+F4")
        menubar.add_cascade(label="File", menu=file_menu)

        tools_menu = tk.Menu(menubar, tearoff=0, bg=DARK_BG, fg=DARK_FG,
                             activebackground=DARK_SELECT_BG, activeforeground=DARK_FG)
        tools_menu.add_command(label="Test Connection", command=self.test_connection)
        tools_menu.add_command(label="Clear Log", command=self._clear_log)
        tools_menu.add_separator()
        tools_menu.add_command(label="Wake-on-LAN...", command=self._wake_on_lan_dialog)
        tools_menu.add_separator()
        tools_menu.add_command(label="Silent Installer Factory\u2122...",
                               command=lambda: self.notebook.select(self.factory_tab))
        menubar.add_cascade(label="Tools", menu=tools_menu)

        help_menu = tk.Menu(menubar, tearoff=0, bg=DARK_BG, fg=DARK_FG,
                            activebackground=DARK_SELECT_BG, activeforeground=DARK_FG)
        help_menu.add_command(label="About", command=self._show_about)
        menubar.add_cascade(label="Help", menu=help_menu)

        self.root.config(menu=menubar)

        self.root.bind("<Control-n>", lambda e: self.new_profile())
        self.root.bind("<Control-o>", lambda e: self.open_profile())
        self.root.bind("<Control-s>", lambda e: self.save_profile())
        self.root.bind("<Control-S>", lambda e: self.save_as_profile())

    def _build_ui(self):
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(0, weight=1)

        self.notebook = ttk.Notebook(self.root)
        self.notebook.grid(row=0, column=0, sticky="nsew", padx=4, pady=(4, 0))

        self.library_tab = ttk.Frame(self.notebook)
        self.install_tab = ttk.Frame(self.notebook)
        self.store_tab = ttk.Frame(self.notebook)
        self.factory_tab = ttk.Frame(self.notebook)

        self.notebook.add(self.library_tab, text="\U0001f4da Library")
        self.notebook.add(self.install_tab, text="\U0001f4e6 Install")
        self.notebook.add(self.store_tab, text="\U0001f4ed Store")
        self.notebook.add(self.factory_tab, text="\U0001f527 Factory")

        self._build_library_tab(self.library_tab)
        self._build_install_tab(self.install_tab)
        self._build_store_tab(self.store_tab)
        self._build_factory_tab(self.factory_tab)

        bottom_frame = ttk.Frame(self.root)
        bottom_frame.grid(row=1, column=0, sticky="nsew", padx=4, pady=(2, 4))
        self.root.grid_rowconfigure(1, weight=0)
        self._build_bottom_panel(bottom_frame)

    # ================================================================
    # LIBRARY TAB
    # ================================================================

    def _build_library_tab(self, parent):
        parent.grid_rowconfigure(1, weight=1)
        parent.grid_columnconfigure(1, weight=1)

        toolbar = ttk.Frame(parent)
        toolbar.grid(row=0, column=0, columnspan=2, sticky="ew", padx=6, pady=(6, 4))

        ttk.Label(toolbar, text="\U0001f50d Search:", font=("Segoe UI", 10)).pack(side=tk.LEFT)
        self.lib_search_var = tk.StringVar()
        self.lib_search_var.trace_add("write", lambda *a: self._library_filter())
        lib_search_entry = tk.Entry(toolbar, textvariable=self.lib_search_var,
                                    bg=DARK_ENTRY_BG, fg=DARK_FG, insertbackground=DARK_FG,
                                    relief=tk.FLAT, highlightbackground=DARK_BG,
                                    highlightthickness=1, width=25)
        lib_search_entry.pack(side=tk.LEFT, padx=(4, 10))

        ttk.Label(toolbar, text="Category:").pack(side=tk.LEFT)
        self.lib_cat_var = tk.StringVar(value="All")
        lib_cat_combo = ttk.Combobox(toolbar, textvariable=self.lib_cat_var,
                                     values=["All"] + CATEGORIES, state="readonly", width=14)
        lib_cat_combo.pack(side=tk.LEFT, padx=(4, 10))
        lib_cat_combo.bind("<<ComboboxSelected>>", lambda e: self._library_filter())

        ttk.Button(toolbar, text="\U0001f504 Reset", command=self._library_reset_filter,
                   style="Small.TButton").pack(side=tk.LEFT, padx=2)

        sidebar = ttk.Frame(parent, width=180)
        sidebar.grid(row=1, column=0, sticky="ns", padx=(6, 2), pady=2)
        sidebar.grid_propagate(False)

        ttk.Label(sidebar, text="Categories", font=("Segoe UI", 10, "bold")).pack(fill=tk.X, pady=(0, 4))

        self.lib_cat_listbox = tk.Listbox(sidebar, bg=DARK_LISTBOX_BG, fg=DARK_FG,
                                          selectbackground=DARK_SELECT_BG, relief=tk.FLAT,
                                          highlightbackground=DARK_BG, highlightthickness=1,
                                          borderwidth=0, font=("Segoe UI", 10))
        self.lib_cat_listbox.pack(fill=tk.BOTH, expand=True)
        for cat in ["All"] + CATEGORIES:
            self.lib_cat_listbox.insert(tk.END, cat)
        self.lib_cat_listbox.selection_set(0)
        self.lib_cat_listbox.bind("<<ListboxSelect>>", lambda e: self._library_filter())

        main_area = ttk.Frame(parent)
        main_area.grid(row=1, column=1, sticky="nsew", padx=(2, 6), pady=2)
        main_area.grid_rowconfigure(0, weight=1)
        main_area.grid_columnconfigure(0, weight=1)

        tree_frame = ttk.Frame(main_area)
        tree_frame.grid(row=0, column=0, sticky="nsew")
        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)

        columns = ("name", "category", "author", "flags")
        self.library_tree = ttk.Treeview(tree_frame, columns=columns, show="headings",
                                         selectmode="browse", height=16)
        self.library_tree.heading("name", text="App Name")
        self.library_tree.heading("category", text="Category")
        self.library_tree.heading("author", text="Author")
        self.library_tree.heading("flags", text="Silent Flags")
        self.library_tree.column("name", width=200, minwidth=120)
        self.library_tree.column("category", width=100, minwidth=80)
        self.library_tree.column("author", width=120, minwidth=80)
        self.library_tree.column("flags", width=180, minwidth=100)

        lib_vsb = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.library_tree.yview)
        self.library_tree.configure(yscrollcommand=lib_vsb.set)
        self.library_tree.grid(row=0, column=0, sticky="nsew")
        lib_vsb.grid(row=0, column=1, sticky="ns")
        self.library_tree.bind("<Double-Button-1>", self._library_add_to_install)

        btn_frame = ttk.Frame(main_area)
        btn_frame.grid(row=1, column=0, sticky="ew", pady=(4, 0))

        ttk.Button(btn_frame, text="\u2795 Add to Install",
                   command=self._library_add_selected_to_install,
                   style="Small.TButton").pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="\u270f Edit", command=self._library_edit,
                   style="Small.TButton").pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="\u2795 New", command=self._library_add_new,
                   style="Small.TButton").pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="\u2716 Delete", command=self._library_delete,
                   style="Small.TButton").pack(side=tk.LEFT, padx=2)

        self.lib_status_var = tk.StringVar(value=f"{len(self.app_library.entries)} apps in library")
        ttk.Label(main_area, textvariable=self.lib_status_var,
                  font=("Segoe UI", 9, "italic"), foreground=GRAY).grid(row=2, column=0, sticky=tk.W, pady=(2, 0))

        self._library_refresh()

    def _library_filter(self):
        query = self.lib_search_var.get().lower().strip()
        sel = self.lib_cat_listbox.curselection()
        category = self.lib_cat_listbox.get(sel[0]) if sel else "All"
        self.lib_cat_var.set(category)
        results = self.app_library.search(query=query, category="" if category == "All" else category)
        self._library_refresh(results)

    def _library_reset_filter(self):
        self.lib_search_var.set("")
        self.lib_cat_listbox.selection_set(0)
        self.lib_cat_var.set("All")
        self._library_refresh()

    def _library_refresh(self, entries=None):
        for item in self.library_tree.get_children():
            self.library_tree.delete(item)
        if entries is None:
            entries = self.app_library.entries
        for i, app in enumerate(entries):
            self.library_tree.insert("", tk.END, iid=str(i),
                                     values=(app["name"], app.get("category", ""),
                                             app.get("author", ""), app.get("silent_flags", "")))
        self.lib_status_var.set(f"{len(entries)} app(s)")

    def _library_add_selected_to_install(self):
        selected = self.library_tree.selection()
        if not selected:
            return
        idx = int(selected[0])
        entries = self._current_library_entries()
        if 0 <= idx < len(entries):
            app = entries[idx]
            item = SoftwareItem(
                name=app["name"],
                installer_url=app.get("url", ""),
                silent_flags=app.get("silent_flags", "/quiet"),
            )
            self.software_items.append(item)
            self._refresh_install_tree()
            self.log(f"Added '{app['name']}' from library to install list", "INFO")

    def _library_add_to_install(self, event=None):
        self._library_add_selected_to_install()

    def _current_library_entries(self):
        query = self.lib_search_var.get().lower().strip()
        sel = self.lib_cat_listbox.curselection()
        category = self.lib_cat_listbox.get(sel[0]) if sel else "All"
        return self.app_library.search(query=query, category="" if category == "All" else category)

    def _library_edit(self):
        selected = self.library_tree.selection()
        if not selected:
            return
        idx = int(selected[0])
        entries = self._current_library_entries()
        if 0 <= idx < len(entries):
            app = entries[idx]
            global_idx = self.app_library.entries.index(app)
            self._library_edit_dialog(global_idx)

    def _library_edit_dialog(self, idx):
        app = self.app_library.entries[idx]
        dialog = tk.Toplevel(self.root)
        dialog.title(f"Edit: {app['name']}")
        dialog.geometry("520x420")
        dialog.configure(bg=DARK_BG)
        dialog.transient(self.root)
        dialog.grab_set()

        frame = ttk.Frame(dialog, padding=12)
        frame.pack(fill=tk.BOTH, expand=True)

        fields = [
            ("Name:", "name"),
            ("URL:", "url"),
            ("Silent Flags:", "silent_flags"),
            ("Category:", "category"),
            ("Description:", "description"),
            ("Author:", "author"),
            ("Check Path:", "check_path"),
        ]
        vars = {}
        for i, (label, key) in enumerate(fields):
            ttk.Label(frame, text=label).grid(row=i, column=0, sticky=tk.W, pady=2)
            if key == "category":
                var = tk.StringVar(value=app.get(key, ""))
                w = ttk.Combobox(frame, textvariable=var, values=CATEGORIES,
                                 state="readonly", width=30)
            elif key == "description":
                var = tk.StringVar(value=app.get(key, ""))
                w = tk.Entry(frame, textvariable=var, bg=DARK_ENTRY_BG, fg=DARK_FG,
                             insertbackground=DARK_FG, relief=tk.FLAT,
                             highlightbackground=DARK_BG, highlightthickness=1, width=40)
            else:
                var = tk.StringVar(value=app.get(key, ""))
                w = tk.Entry(frame, textvariable=var, bg=DARK_ENTRY_BG, fg=DARK_FG,
                             insertbackground=DARK_FG, relief=tk.FLAT,
                             highlightbackground=DARK_BG, highlightthickness=1, width=40)
            w.grid(row=i, column=1, sticky="ew", padx=(6, 0), pady=2)
            vars[key] = var

        frame.grid_columnconfigure(1, weight=1)

        def do_save():
            entry = {key: vars[key].get().strip() for key in ("name", "url", "silent_flags", "category", "description", "author", "check_path")}
            entry["tags"] = app.get("tags", [])
            if not entry["name"]:
                messagebox.showwarning("Validation", "Name is required.", parent=dialog)
                return
            self.app_library.update(idx, entry)
            self._library_refresh()
            self.log(f"Updated library entry: {entry['name']}", "INFO")
            dialog.destroy()

        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=len(fields), column=0, columnspan=2, pady=(12, 0))
        ttk.Button(btn_frame, text="Save", command=do_save).pack(side=tk.LEFT, padx=4)
        ttk.Button(btn_frame, text="Cancel", command=dialog.destroy).pack(side=tk.LEFT, padx=4)
        dialog.wait_window()

    def _library_add_new(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("New Library Entry")
        dialog.geometry("520x420")
        dialog.configure(bg=DARK_BG)
        dialog.transient(self.root)
        dialog.grab_set()

        frame = ttk.Frame(dialog, padding=12)
        frame.pack(fill=tk.BOTH, expand=True)

        fields = [
            ("Name:", "name", ""),
            ("URL:", "url", ""),
            ("Silent Flags:", "silent_flags", "/quiet"),
            ("Category:", "category", "Utilities"),
            ("Description:", "description", ""),
            ("Author:", "author", ""),
            ("Check Path:", "check_path", ""),
        ]
        vars = {}
        for i, (label, key, default) in enumerate(fields):
            ttk.Label(frame, text=label).grid(row=i, column=0, sticky=tk.W, pady=2)
            if key == "category":
                var = tk.StringVar(value=default)
                w = ttk.Combobox(frame, textvariable=var, values=CATEGORIES,
                                 state="readonly", width=30)
            elif key == "description":
                var = tk.StringVar(value=default)
                w = tk.Entry(frame, textvariable=var, bg=DARK_ENTRY_BG, fg=DARK_FG,
                             insertbackground=DARK_FG, relief=tk.FLAT,
                             highlightbackground=DARK_BG, highlightthickness=1, width=40)
            else:
                var = tk.StringVar(value=default)
                w = tk.Entry(frame, textvariable=var, bg=DARK_ENTRY_BG, fg=DARK_FG,
                             insertbackground=DARK_FG, relief=tk.FLAT,
                             highlightbackground=DARK_BG, highlightthickness=1, width=40)
            w.grid(row=i, column=1, sticky="ew", padx=(6, 0), pady=2)
            vars[key] = var

        frame.grid_columnconfigure(1, weight=1)

        def do_add():
            entry = {key: vars[key].get().strip() for key in ("name", "url", "silent_flags", "category", "description", "author", "check_path")}
            entry["tags"] = []
            if not entry["name"]:
                messagebox.showwarning("Validation", "Name is required.", parent=dialog)
                return
            self.app_library.add(entry)
            self._library_refresh()
            self.log(f"Added library entry: {entry['name']}", "INFO")
            dialog.destroy()

        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=len(fields), column=0, columnspan=2, pady=(12, 0))
        ttk.Button(btn_frame, text="Add", command=do_add).pack(side=tk.LEFT, padx=4)
        ttk.Button(btn_frame, text="Cancel", command=dialog.destroy).pack(side=tk.LEFT, padx=4)
        dialog.wait_window()

    def _library_delete(self):
        selected = self.library_tree.selection()
        if not selected:
            return
        idx = int(selected[0])
        entries = self._current_library_entries()
        if 0 <= idx < len(entries):
            app = entries[idx]
            global_idx = self.app_library.entries.index(app)
            if messagebox.askyesno("Delete", f"Delete '{app['name']}' from library?"):
                self.app_library.remove(global_idx)
                self._library_refresh()
                self.log(f"Deleted library entry: {app['name']}", "INFO")

    # ================================================================
    # INSTALL TAB
    # ================================================================

    def _build_install_tab(self, parent):
        parent.grid_rowconfigure(0, weight=1)
        parent.grid_columnconfigure(0, weight=1)

        main_pw = tk.PanedWindow(parent, orient=tk.HORIZONTAL, bg=DARK_BG,
                                 sashrelief=tk.FLAT, sashwidth=4, sashpad=0)
        main_pw.grid(row=0, column=0, sticky="nsew", padx=2, pady=2)

        left_frame = ttk.Frame(main_pw)
        right_frame = ttk.Frame(main_pw)
        main_pw.add(left_frame, width=420, minsize=300)
        main_pw.add(right_frame, width=580, minsize=400)

        self._build_install_left(left_frame)
        self._build_install_right(right_frame)

    def _build_install_left(self, parent):
        header = ttk.Label(parent, text="Software List", font=("Segoe UI", 11, "bold"))
        header.pack(fill=tk.X, padx=6, pady=(6, 2))

        tree_frame = ttk.Frame(parent)
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=6, pady=2)
        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)

        columns = ("check", "name", "status")
        self.install_tree = ttk.Treeview(tree_frame, columns=columns, show="headings",
                                         selectmode="extended", height=18)
        self.install_tree.heading("check", text="", anchor=tk.CENTER)
        self.install_tree.heading("name", text="Software")
        self.install_tree.heading("status", text="Status", anchor=tk.CENTER)
        self.install_tree.column("check", width=32, minwidth=28, anchor=tk.CENTER, stretch=False)
        self.install_tree.column("name", width=200, minwidth=120, anchor=tk.W)
        self.install_tree.column("status", width=110, minwidth=80, anchor=tk.CENTER, stretch=False)

        self.install_tree.tag_configure("pending", foreground=GRAY)
        self.install_tree.tag_configure("enabled_pending", foreground=DARK_FG)
        self.install_tree.tag_configure("installing", foreground=YELLOW)
        self.install_tree.tag_configure("done", foreground=GREEN)
        self.install_tree.tag_configure("failed", foreground=RED)
        self.install_tree.tag_configure("disabled", foreground=DARK_DISABLED_FG)

        vsb = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.install_tree.yview)
        self.install_tree.configure(yscrollcommand=vsb.set)
        self.install_tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")

        self.install_tree.bind("<ButtonRelease-1>", self._on_install_tree_click)
        self.install_tree.bind("<Double-Button-1>", self._on_install_tree_double_click)
        self.install_tree.bind("<Key-space>", self._toggle_selected_checkbox)

        btn_frame = ttk.Frame(parent)
        btn_frame.pack(fill=tk.X, padx=6, pady=(4, 6))

        buttons = [
            ("\u25b2 Up", self._move_up, "Move selected item up"),
            ("\u25bc Down", self._move_down, "Move selected item down"),
            ("+ Add", self._add_dialog, "Add software"),
            ("\u2212 Remove", self._remove_selected, "Remove selected"),
            ("\u21bb Reset", self._reset_statuses, "Reset all statuses"),
            ]
        for text, cmd, tooltip in buttons:
            btn = ttk.Button(btn_frame, text=text, command=cmd, style="Small.TButton")
            btn.pack(side=tk.LEFT, padx=1)
            self._create_tooltip(btn, tooltip)

        self._refresh_install_tree()

    def _build_install_right(self, parent):
        canvas = tk.Canvas(parent, bg=DARK_BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=canvas.yview)
        scroll_frame = ttk.Frame(canvas)

        scroll_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        canvas.bind_all("<MouseWheel>", _on_mousewheel, add="+")

        self._build_connection_section(scroll_frame)
        self._build_timing_section(scroll_frame)
        self._build_options_section(scroll_frame)
        self._build_action_buttons(scroll_frame)
        self._build_progress_section(scroll_frame)
        self._build_profile_buttons(scroll_frame)

    # --- RIGHT PANEL SECTIONS (unchanged) ---

    def _build_connection_section(self, parent):
        lf = ttk.LabelFrame(parent, text="Remote Connection", padding=8)
        lf.pack(fill=tk.X, padx=8, pady=4)

        row = 0
        ttk.Label(lf, text="Computer:").grid(row=row, column=0, sticky=tk.W, pady=2)
        self.computer_var = tk.StringVar()
        self.computer_entry = tk.Entry(lf, textvariable=self.computer_var, bg=DARK_ENTRY_BG,
                                       fg=DARK_FG, insertbackground=DARK_FG, relief=tk.FLAT,
                                       highlightbackground=DARK_BG, highlightthickness=1)
        self.computer_entry.grid(row=row, column=1, sticky="ew", padx=(4, 0), pady=2)
        row += 1

        ttk.Label(lf, text="Username:").grid(row=row, column=0, sticky=tk.W, pady=2)
        self.username_var = tk.StringVar()
        self.username_entry = tk.Entry(lf, textvariable=self.username_var, bg=DARK_ENTRY_BG,
                                       fg=DARK_FG, insertbackground=DARK_FG, relief=tk.FLAT,
                                       highlightbackground=DARK_BG, highlightthickness=1)
        self.username_entry.grid(row=row, column=1, sticky="ew", padx=(4, 0), pady=2)
        row += 1

        ttk.Label(lf, text="Password:").grid(row=row, column=0, sticky=tk.W, pady=2)
        self.password_var = tk.StringVar()
        self.password_entry = tk.Entry(lf, textvariable=self.password_var, show="\u2022",
                                       bg=DARK_ENTRY_BG, fg=DARK_FG, insertbackground=DARK_FG,
                                       relief=tk.FLAT, highlightbackground=DARK_BG, highlightthickness=1)
        self.password_entry.grid(row=row, column=1, sticky="ew", padx=(4, 0), pady=2)

        lf.grid_columnconfigure(1, weight=1)

    def _build_timing_section(self, parent):
        lf = ttk.LabelFrame(parent, text="Installation Timing", padding=8)
        lf.pack(fill=tk.X, padx=8, pady=4)

        row = 0
        ttk.Label(lf, text="Delay between:").grid(row=row, column=0, sticky=tk.W, pady=2)
        delay_frame = ttk.Frame(lf)
        delay_frame.grid(row=row, column=1, sticky=tk.W, padx=(4, 0), pady=2)

        self.delay_min_var = tk.IntVar(value=0)
        self.delay_sec_var = tk.IntVar(value=30)
        self.delay_min_spin = tk.Spinbox(delay_frame, from_=0, to=59, width=3,
                                         textvariable=self.delay_min_var, bg=DARK_ENTRY_BG,
                                         fg=DARK_FG, insertbackground=DARK_FG, relief=tk.FLAT,
                                         highlightbackground=DARK_BG, highlightthickness=1,
                                         buttonbackground=DARK_SCROLLBAR_BG)
        self.delay_min_spin.pack(side=tk.LEFT)
        ttk.Label(delay_frame, text="min").pack(side=tk.LEFT, padx=2)

        self.delay_sec_spin = tk.Spinbox(delay_frame, from_=0, to=59, width=3,
                                         textvariable=self.delay_sec_var, bg=DARK_ENTRY_BG,
                                         fg=DARK_FG, insertbackground=DARK_FG, relief=tk.FLAT,
                                         highlightbackground=DARK_BG, highlightthickness=1,
                                         buttonbackground=DARK_SCROLLBAR_BG)
        self.delay_sec_spin.pack(side=tk.LEFT, padx=(4, 0))
        ttk.Label(delay_frame, text="sec").pack(side=tk.LEFT, padx=2)
        row += 1

        ttk.Label(lf, text="Retry count:").grid(row=row, column=0, sticky=tk.W, pady=2)
        self.retry_var = tk.IntVar(value=2)
        self.retry_spin = tk.Spinbox(lf, from_=0, to=10, width=4,
                                     textvariable=self.retry_var, bg=DARK_ENTRY_BG,
                                     fg=DARK_FG, insertbackground=DARK_FG, relief=tk.FLAT,
                                     highlightbackground=DARK_BG, highlightthickness=1,
                                     buttonbackground=DARK_SCROLLBAR_BG)
        self.retry_spin.grid(row=row, column=1, sticky=tk.W, padx=(4, 0), pady=2)

        self.delay_label_var = tk.StringVar(value="")
        self.delay_remaining_label = ttk.Label(lf, textvariable=self.delay_label_var,
                                               foreground=YELLOW)
        self.delay_remaining_label.grid(row=row, column=1, sticky=tk.E, padx=4)

    def _build_options_section(self, parent):
        lf = ttk.LabelFrame(parent, text="Options", padding=8)
        lf.pack(fill=tk.X, padx=8, pady=4)

        self.skip_if_installed_var = tk.BooleanVar(value=True)
        self.skip_cb = ttk.Checkbutton(lf, text="Skip if already installed",
                                       variable=self.skip_if_installed_var)
        self.skip_cb.pack(anchor=tk.W)

        self.wol_var = tk.BooleanVar(value=False)
        self.wol_cb = ttk.Checkbutton(lf, text="Send Wake-on-LAN before installation",
                                      variable=self.wol_var)
        self.wol_cb.pack(anchor=tk.W)

        self.wol_mac_frame = ttk.Frame(lf)
        ttk.Label(self.wol_mac_frame, text="MAC address:").pack(side=tk.LEFT)
        self.wol_mac_var = tk.StringVar()
        self.wol_mac_entry = tk.Entry(self.wol_mac_frame, textvariable=self.wol_mac_var,
                                      width=20, bg=DARK_ENTRY_BG, fg=DARK_FG,
                                      insertbackground=DARK_FG, relief=tk.FLAT,
                                      highlightbackground=DARK_BG, highlightthickness=1)
        self.wol_mac_entry.pack(side=tk.LEFT, padx=(4, 0))

    def _build_action_buttons(self, parent):
        btn_frame = ttk.Frame(parent)
        btn_frame.pack(fill=tk.X, padx=8, pady=6)

        self.install_btn = ttk.Button(btn_frame, text="\u25b6 == INSTALL ==", command=self.start_installation,
                                      style="Install.TButton", width=16)
        self.install_btn.pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)

        self.stop_btn = ttk.Button(btn_frame, text="\u25a0 STOP", command=self.stop_installation,
                                   style="Stop.TButton", width=10, state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=2)

    def _build_progress_section(self, parent):
        lf = ttk.LabelFrame(parent, text="Progress", padding=8)
        lf.pack(fill=tk.X, padx=8, pady=4)

        self.progress_var = tk.DoubleVar(value=0)
        self.progress_bar = ttk.Progressbar(lf, variable=self.progress_var, maximum=100,
                                            mode="determinate")
        self.progress_bar.pack(fill=tk.X, pady=(0, 2))

        progress_info_frame = ttk.Frame(lf)
        progress_info_frame.pack(fill=tk.X)

        self.progress_label = ttk.Label(progress_info_frame, text="Ready",
                                        font=("Segoe UI", 9))
        self.progress_label.pack(side=tk.LEFT)

        self.progress_pct = ttk.Label(progress_info_frame, text="0%",
                                      font=("Segoe UI", 9))
        self.progress_pct.pack(side=tk.RIGHT)

    def _build_profile_buttons(self, parent):
        btn_frame = ttk.Frame(parent)
        btn_frame.pack(fill=tk.X, padx=8, pady=(4, 8))

        ttk.Button(btn_frame, text="Load Profile", command=self.open_profile,
                   style="Small.TButton").pack(side=tk.LEFT, padx=2, fill=tk.X, expand=True)
        ttk.Button(btn_frame, text="Save Profile", command=self.save_profile,
                   style="Small.TButton").pack(side=tk.LEFT, padx=2, fill=tk.X, expand=True)
        ttk.Button(btn_frame, text="Save As...", command=self.save_as_profile,
                   style="Small.TButton").pack(side=tk.LEFT, padx=2, fill=tk.X, expand=True)

    # ================================================================
    # STORE TAB
    # ================================================================

    def _build_store_tab(self, parent):
        parent.grid_rowconfigure(1, weight=1)
        parent.grid_columnconfigure(0, weight=1)

        header = ttk.Label(parent, text="App Store — Discover & Import Community Apps",
                           font=("Segoe UI", 14, "bold"), foreground=GREEN)
        header.grid(row=0, column=0, sticky=tk.W, padx=12, pady=(10, 4))

        store_content = ttk.Frame(parent)
        store_content.grid(row=1, column=0, sticky="nsew", padx=8, pady=4)
        store_content.grid_rowconfigure(1, weight=1)
        store_content.grid_columnconfigure(0, weight=1)

        toolbar = ttk.Frame(store_content)
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 6))

        ttk.Label(toolbar, text="Search:").pack(side=tk.LEFT)
        self.store_search_var = tk.StringVar()
        self.store_search_var.trace_add("write", lambda *a: self._store_filter())
        tk.Entry(toolbar, textvariable=self.store_search_var,
                 bg=DARK_ENTRY_BG, fg=DARK_FG, insertbackground=DARK_FG,
                 relief=tk.FLAT, highlightbackground=DARK_BG, highlightthickness=1,
                 width=20).pack(side=tk.LEFT, padx=(4, 10))

        ttk.Label(toolbar, text="Category:").pack(side=tk.LEFT)
        self.store_cat_var = tk.StringVar(value="All")
        store_cat_combo = ttk.Combobox(toolbar, textvariable=self.store_cat_var,
                                       values=STORE_CATEGORIES, state="readonly", width=12)
        store_cat_combo.pack(side=tk.LEFT, padx=(4, 10))
        store_cat_combo.bind("<<ComboboxSelected>>", lambda e: self._store_filter())

        ttk.Button(toolbar, text="\U0001f310 Fetch from URL",
                   command=self._store_fetch_url, style="Small.TButton").pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="\U0001f4c2 Import...",
                   command=self._store_import, style="Small.TButton").pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="\U0001f4e4 Export",
                   command=self._store_export, style="Small.TButton").pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="\U0001f4da Browse Store",
                   command=self._store_open_dialog, style="Small.TButton").pack(side=tk.LEFT, padx=2)

        paned = tk.PanedWindow(store_content, orient=tk.HORIZONTAL, bg=DARK_BG,
                               sashrelief=tk.FLAT, sashwidth=4)
        paned.grid(row=1, column=0, sticky="nsew")

        list_frame = ttk.Frame(paned)
        paned.add(list_frame, width=500)

        columns = ("name", "category", "author")
        self.store_tree = ttk.Treeview(list_frame, columns=columns, show="headings",
                                       selectmode="browse", height=16)
        self.store_tree.heading("name", text="App Name")
        self.store_tree.heading("category", text="Category")
        self.store_tree.heading("author", text="Author")
        self.store_tree.column("name", width=200)
        self.store_tree.column("category", width=100)
        self.store_tree.column("author", width=130)

        store_vsb = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.store_tree.yview)
        self.store_tree.configure(yscrollcommand=store_vsb.set)
        self.store_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        store_vsb.pack(side=tk.RIGHT, fill=tk.Y)
        self.store_tree.bind("<<TreeviewSelect>>", self._store_on_select)
        self.store_tree.bind("<Double-Button-1>", lambda e: self._store_add_to_library())

        detail_frame = ttk.Frame(paned)
        paned.add(detail_frame, width=350)

        ttk.Label(detail_frame, text="App Details",
                  font=("Segoe UI", 11, "bold")).pack(anchor=tk.W, pady=(0, 6))

        self.store_detail_text = tk.Text(detail_frame, bg=DARK_ENTRY_BG, fg=DARK_FG,
                                         wrap=tk.WORD, relief=tk.FLAT,
                                         highlightbackground=DARK_BG, highlightthickness=1,
                                         font=("Segoe UI", 10), padx=8, pady=8,
                                         state=tk.DISABLED, height=12)
        self.store_detail_text.pack(fill=tk.BOTH, expand=True)

        btn_frame = ttk.Frame(detail_frame)
        btn_frame.pack(fill=tk.X, pady=(8, 0))

        self.store_add_btn = ttk.Button(btn_frame, text="\u2795 Add to Library",
                                        command=self._store_add_to_library, state=tk.DISABLED)
        self.store_add_btn.pack(fill=tk.X, padx=2, pady=2)

        ttk.Button(btn_frame, text="\u2795 Add to Install List",
                   command=self._store_add_to_install).pack(fill=tk.X, padx=2, pady=2)

        self.store_status_var = tk.StringVar(value=f"{len(self.app_library.entries)} apps in library")
        ttk.Label(store_content, textvariable=self.store_status_var,
                  font=("Segoe UI", 9, "italic"), foreground=GRAY).grid(row=2, column=0, sticky=tk.W, pady=(4, 0))

        self._store_refresh()

    def _store_filter(self):
        query = self.store_search_var.get().lower().strip()
        category = self.store_cat_var.get()
        results = self.app_library.entries
        if query:
            results = [a for a in results if query in a["name"].lower() or query in a.get("description", "").lower()]
        if category and category != "All":
            results = [a for a in results if a.get("category") == category]
        for item in self.store_tree.get_children():
            self.store_tree.delete(item)
        for i, app in enumerate(results):
            self.store_tree.insert("", tk.END, iid=str(i),
                                   values=(app["name"], app.get("category", ""), app.get("author", "")))
        self.store_filtered_apps = results

    def _store_refresh(self, entries=None):
        for item in self.store_tree.get_children():
            self.store_tree.delete(item)
        apps = entries if entries is not None else self.app_library.entries
        for i, app in enumerate(apps):
            self.store_tree.insert("", tk.END, iid=str(i),
                                   values=(app["name"], app.get("category", ""), app.get("author", "")))
        self.store_filtered_apps = apps
        self.store_status_var.set(f"{len(apps)} app(s)")

    def _store_on_select(self, event):
        selected = self.store_tree.selection()
        if not selected:
            self.store_detail_text.config(state=tk.NORMAL)
            self.store_detail_text.delete(1.0, tk.END)
            self.store_detail_text.config(state=tk.DISABLED)
            self.store_add_btn.config(state=tk.DISABLED)
            return
        idx = int(selected[0])
        if 0 <= idx < len(self.store_filtered_apps):
            app = self.store_filtered_apps[idx]
            self.store_detail_text.config(state=tk.NORMAL)
            self.store_detail_text.delete(1.0, tk.END)
            lines = [
                f"Name: {app['name']}\n",
                f"Category: {app.get('category', 'N/A')}\n",
                f"Author: {app.get('author', 'N/A')}\n",
                f"Description: {app.get('description', 'N/A')}\n",
                f"\nSilent Flags: {app.get('silent_flags', 'N/A')}\n",
                f"\nURL: {app.get('url', 'N/A')}\n",
                f"\nCheck Path: {app.get('check_path', 'N/A')}\n",
                f"\nTags: {', '.join(app.get('tags', []))}\n",
            ]
            for line in lines:
                self.store_detail_text.insert(tk.END, line)
            self.store_detail_text.config(state=tk.DISABLED)
            self.store_add_btn.config(state=tk.NORMAL)

    def _store_add_to_library(self):
        selected = self.store_tree.selection()
        if not selected:
            return
        idx = int(selected[0])
        if 0 <= idx < len(self.store_filtered_apps):
            app = self.store_filtered_apps[idx]
            existing_names = {a["name"] for a in self.app_library.entries}
            if app["name"] not in existing_names:
                self.app_library.add(dict(app))
                self.store_status_var.set(f"Added '{app['name']}' to library")
                self.log(f"Added '{app['name']}' to library", "INFO")
            else:
                self.store_status_var.set(f"'{app['name']}' already in library")

    def _store_add_to_install(self):
        selected = self.store_tree.selection()
        if not selected:
            return
        idx = int(selected[0])
        if 0 <= idx < len(self.store_filtered_apps):
            app = self.store_filtered_apps[idx]
            item = SoftwareItem(
                name=app["name"],
                installer_url=app.get("url", ""),
                silent_flags=app.get("silent_flags", "/quiet"),
            )
            self.software_items.append(item)
            self._refresh_install_tree()
            self.log(f"Added '{app['name']}' to install list", "INFO")
            self.store_status_var.set(f"Added '{app['name']}' to install list")

    def _store_fetch_url(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Import from URL")
        dialog.geometry("550x120")
        dialog.configure(bg=DARK_BG)
        dialog.transient(self.root)
        dialog.grab_set()

        frame = ttk.Frame(dialog, padding=12)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frame, text="Library JSON URL:").pack(anchor=tk.W)
        url_var = tk.StringVar(value=FEATURED_STORE_URL)
        url_entry = tk.Entry(frame, textvariable=url_var,
                             bg=DARK_ENTRY_BG, fg=DARK_FG, insertbackground=DARK_FG,
                             relief=tk.FLAT, highlightbackground=DARK_BG, highlightthickness=1)
        url_entry.pack(fill=tk.X, pady=4)

        def do_fetch():
            url = url_var.get().strip()
            if not url:
                return
            dialog.destroy()
            self.store_status_var.set("Fetching...")
            self.root.update()

            def fetch_worker():
                try:
                    added = self.app_library.import_from_url(url)
                    self.root.after(0, lambda: self._store_refresh())
                    msg = f"Imported {added} new app(s)" if added else "No new apps found"
                    self.root.after(0, lambda: self.store_status_var.set(msg))
                except Exception as e:
                    self.root.after(0, lambda: self.store_status_var.set(f"Fetch failed: {e}"))

            threading.Thread(target=fetch_worker, daemon=True).start()

        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill=tk.X, pady=(8, 0))
        ttk.Button(btn_frame, text="Fetch", command=do_fetch).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="Cancel", command=dialog.destroy).pack(side=tk.LEFT, padx=2)

    def _store_import(self):
        filepath = filedialog.askopenfilename(
            title="Import Library JSON",
            filetypes=[("JSON Files", "*.json"), ("All Files", "*.*")],
        )
        if not filepath:
            return
        try:
            with open(filepath) as f:
                data = json.load(f)
            imported = data.get("apps", [])
            if not imported and isinstance(data, list):
                imported = data
            existing_names = {a["name"] for a in self.app_library.entries}
            added = 0
            for app in imported:
                if app["name"] not in existing_names:
                    self.app_library.entries.append(app)
                    existing_names.add(app["name"])
                    added += 1
            if added > 0:
                self.app_library.save()
            self._store_refresh()
            self.store_status_var.set(f"Imported {added} app(s) from file")
        except Exception as e:
            messagebox.showerror("Import Error", str(e))

    def _store_export(self):
        filepath = filedialog.asksaveasfilename(
            title="Export Library",
            defaultextension=".json",
            filetypes=[("JSON Files", "*.json"), ("All Files", "*.*")],
        )
        if not filepath:
            return
        try:
            with open(filepath, "w") as f:
                f.write(self.app_library.export_json())
            self.store_status_var.set(f"Exported to {os.path.basename(filepath)}")
        except Exception as e:
            messagebox.showerror("Export Error", str(e))

    def _store_open_dialog(self):
        StoreDialog(self.root, self.app_library, add_callback=self._store_dialog_add)

    def _store_dialog_add(self, item):
        self.software_items.append(item)
        self._refresh_install_tree()
        self.log(f"Added '{item.name}' from store to install list", "INFO")

    # ================================================================
    # FACTORY TAB
    # ================================================================

    def _build_factory_tab(self, parent):
        if not HAS_SILENT_FACTORY:
            ttk.Label(parent, text="Silent Installer Factory not available.\n\n"
                                    "Install silent_factory.py to enable this feature.",
                      font=("Segoe UI", 12), foreground=RED).pack(expand=True)
            return

        nb = ttk.Notebook(parent)
        nb.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        tab1 = ttk.Frame(nb)
        nb.add(tab1, text="\U0001f4e6 Repackager")
        self._build_factory_repack_tab(tab1)

        tab2 = ttk.Frame(nb)
        nb.add(tab2, text="\U0001f50d Flags Database")
        self._build_factory_flags_tab(tab2)

        tab3 = ttk.Frame(nb)
        nb.add(tab3, text="\U0001f4d6 Guide")
        self._build_factory_guide_tab(tab3)

    def _build_factory_repack_tab(self, parent):
        ttk.Label(parent, text="Input Installer (.exe/.msi):",
                  font=("Segoe UI", 9)).pack(anchor=tk.W, padx=10, pady=(15, 5))

        input_frame = ttk.Frame(parent)
        input_frame.pack(fill=tk.X, padx=10)

        self.factory_input_var = tk.StringVar()
        tk.Entry(input_frame, textvariable=self.factory_input_var,
                 bg=DARK_ENTRY_BG, fg=DARK_FG, insertbackground=DARK_FG,
                 relief=tk.FLAT, highlightbackground=DARK_BG, highlightthickness=1
                 ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        ttk.Button(input_frame, text="Browse...",
                   command=lambda: self.factory_input_var.set(
                       filedialog.askopenfilename(
                           title="Select Installer",
                           filetypes=[("Installers", "*.exe *.msi"), ("All", "*.*")]
                       ) or self.factory_input_var.get()
                   )).pack(side=tk.RIGHT)

        ttk.Button(parent, text="\U0001f50d Detect Installer Type",
                   command=self._factory_detect).pack(anchor=tk.W, padx=10, pady=8)

        self.factory_detect_var = tk.StringVar(value="Ready to detect...")
        detect_label = ttk.Label(parent, textvariable=self.factory_detect_var,
                                 font=("Segoe UI", 8))
        detect_label.pack(anchor=tk.W, padx=10)

        name_frame = ttk.Frame(parent)
        name_frame.pack(fill=tk.X, padx=10, pady=8)
        ttk.Label(name_frame, text="App Name:").pack(side=tk.LEFT)
        self.factory_name_var = tk.StringVar()
        tk.Entry(name_frame, textvariable=self.factory_name_var,
                 bg=DARK_ENTRY_BG, fg=DARK_FG, insertbackground=DARK_FG,
                 relief=tk.FLAT, highlightbackground=DARK_BG, highlightthickness=1,
                 width=40).pack(side=tk.LEFT, padx=(8, 0))

        out_frame = ttk.Frame(parent)
        out_frame.pack(fill=tk.X, padx=10, pady=4)
        ttk.Label(out_frame, text="Output:").pack(side=tk.LEFT)
        self.factory_output_var = tk.StringVar()
        tk.Entry(out_frame, textvariable=self.factory_output_var,
                 bg=DARK_ENTRY_BG, fg=DARK_FG, insertbackground=DARK_FG,
                 relief=tk.FLAT, highlightbackground=DARK_BG, highlightthickness=1,
                 width=40).pack(side=tk.LEFT, padx=(8, 0), fill=tk.X, expand=True)

        btn_frame = ttk.Frame(parent)
        btn_frame.pack(fill=tk.X, padx=10, pady=15)

        ttk.Button(btn_frame, text="\U0001f4e6 Repack as SFX (Silent)",
                   command=self._factory_repack_sfx).pack(
                       side=tk.LEFT, padx=3, fill=tk.X, expand=True)
        ttk.Button(btn_frame, text="\U0001f4e6 Generate MSI Wrapper",
                   command=self._factory_wrap_msi).pack(
                       side=tk.LEFT, padx=3, fill=tk.X, expand=True)
        ttk.Button(btn_frame, text="\U0001f4dd Generate AutoIt Script",
                   command=self._factory_autoit).pack(
                       side=tk.LEFT, padx=3, fill=tk.X, expand=True)

        self.factory_status_var = tk.StringVar(value="Ready")
        ttk.Label(parent, textvariable=self.factory_status_var,
                  font=("Segoe UI", 9, "italic")).pack(anchor=tk.W, padx=10, pady=8)

    def _build_factory_flags_tab(self, parent):
        search_frame = ttk.Frame(parent)
        search_frame.pack(fill=tk.X, padx=10, pady=10)

        ttk.Label(search_frame, text="Search App:",
                  font=("Segoe UI", 9)).pack(side=tk.LEFT)
        self.flags_search_var = tk.StringVar()
        tk.Entry(search_frame, textvariable=self.flags_search_var,
                 bg=DARK_ENTRY_BG, fg=DARK_FG, insertbackground=DARK_FG,
                 relief=tk.FLAT, highlightbackground=DARK_BG, highlightthickness=1,
                 width=30).pack(side=tk.LEFT, padx=(8, 0))

        ttk.Button(search_frame, text="Search",
                   command=self._factory_search_flags).pack(side=tk.LEFT, padx=5)

        self.flags_result_text = tk.Text(parent, bg=DARK_ENTRY_BG, fg=DARK_FG,
                                         insertbackground=DARK_FG, height=20,
                                         wrap=tk.WORD, relief=tk.FLAT,
                                         highlightbackground=DARK_BG, highlightthickness=1)
        self.flags_result_text.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        self._factory_search_flags()

    def _build_factory_guide_tab(self, parent):
        guide_text = tk.Text(parent, bg=DARK_ENTRY_BG, fg=DARK_FG,
                             insertbackground=DARK_FG, wrap=tk.WORD,
                             relief=tk.FLAT, highlightbackground=DARK_BG,
                             highlightthickness=1, font=("Segoe UI", 9))
        guide_text.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        guide_content = """\
SILENT INSTALLER FACTORY -- USER GUIDE
======================================

WHAT THIS DOES
Turns any GUI installer (.exe/.msi) into a fully silent installer that
can be pushed remotely with zero user interaction.

METHODS AVAILABLE
-----------------

\U0001f4e6 METHOD 1: SFX EXTRACTION BYPASS
  Extracts the installer contents with 7-Zip, repackages as a silent
  self-extracting archive (.exe). When run, it extracts + auto-launches
  setup with silent flags in the background.

  * Works on: Linux (build) + Windows (deploy)
  * Requires: 7-Zip installed
  * Output: YourApp_Silent.exe (single file, double-click to run silently)

\U0001f4e6 METHOD 2: MSI WRAPPER
  Wraps the .exe inside a Windows Installer (.msi) package. Managed by
  msiexec.exe, which forces silent installation.
  * On Linux: Generates a WiX .wxs file (compile on Windows with candle.exe)
  * On Windows: Uses msiwrap.exe if available
  * Command to install: msiexec /i YourApp.msi /qn /norestart

\U0001f4dd METHOD 3: AUTOIT SCRIPT GENERATOR
  Generates an AutoIt .au3 script that acts as an invisible "button clicker".
  The script waits for installer windows, presses Next/Agree/Finish
  automatically, and runs the installer in a hidden window.
  * Compile: C:\\Program Files (x86)\\AutoIt3\\Aut2Exe\\Aut2exe.exe
  * Output: YourApp_Silent.au3 (or compile to .exe)

DETECTING INSTALLER TYPES
-------------------------
Click "Detect Installer Type" to automatically identify:
  - Inno Setup, NSIS (Nullsoft), InstallShield, Wise, MSI, SFX Archive

The factory will suggest the correct silent flags based on the type.

TESTING ON YOUR SETUP
=====================

LINUX LAPTOP (what you can test now):
  - Run the detect feature to identify any .exe/.msi files
  - Generate AutoIt scripts (fully cross-platform)
  - Generate WiX source files (.wxs) for MSI wrapping
  - Browse the full silent flags database
  - Note: SFX repack requires 7-Zip (pacman -S p7zip)

WINDOWS COMPUTER (remote testing):
  1. Copy the repackaged silent installer to the Windows machine
  2. Test locally by double-clicking (should install silently)
  3. Use the main "Windows Remote Software Installer" app to push it:
     - Enter the Windows machine IP + credentials
     - Add your repackaged .exe/.msi to the software list
     - Click INSTALL
  4. Verify: installer runs silently with no popups

QUICK SILENT FLAGS REFERENCE
----------------------------
  Inno Setup:     /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-
  NSIS:           /S
  InstallShield:  -s -sms
  Wise:           /s /x /r /w
  MSI:            /quiet /qn /norestart
  Chrome:         /silent /install
  7-Zip:          /S
  VLC:            /S
  Python:         /quiet InstallAllUsers=1 PrependPath=1
"""
        guide_text.insert(tk.END, guide_content)
        guide_text.config(state=tk.DISABLED)

    # ================================================================
    # BOTTOM PANEL (Log)
    # ================================================================

    def _build_bottom_panel(self, parent):
        header_frame = ttk.Frame(parent)
        header_frame.pack(fill=tk.X)
        ttk.Label(header_frame, text="Log", font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT)
        ttk.Button(header_frame, text="Clear", command=self._clear_log,
                   style="Small.TButton").pack(side=tk.RIGHT)

        log_frame = ttk.Frame(parent)
        log_frame.pack(fill=tk.BOTH, expand=True)

        self.log_text = tk.Text(log_frame, wrap=tk.WORD, state=tk.DISABLED,
                                bg=DARK_LISTBOX_BG, fg=DARK_FG,
                                insertbackground=DARK_FG, relief=tk.FLAT,
                                highlightbackground=DARK_BG, highlightthickness=1,
                                font=("Consolas", 10), borderwidth=0,
                                padx=6, pady=4, height=8)
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        log_vsb = ttk.Scrollbar(log_frame, orient=tk.VERTICAL, command=self.log_text.yview)
        log_vsb.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text.configure(yscrollcommand=log_vsb.set)

        self.log_text.tag_configure("INFO", foreground=DARK_FG)
        self.log_text.tag_configure("WARNING", foreground=YELLOW)
        self.log_text.tag_configure("ERROR", foreground=RED)
        self.log_text.tag_configure("SUCCESS", foreground=GREEN)
        self.log_text.tag_configure("bold", font=("Consolas", 10, "bold"))

        self.status_bar = ttk.Label(parent, text="Ready", relief=tk.FLAT,
                                    background=DARK_BG, foreground=DARK_DISABLED_FG,
                                    anchor=tk.W, padding=(6, 1))
        self.status_bar.pack(fill=tk.X)

    # --- TOOLTIP ---

    def _create_tooltip(self, widget, text):
        tip_window = None

        def show(event):
            nonlocal tip_window
            if tip_window:
                return
            x = event.x_root + 15
            y = event.y_root + 10
            tip_window = tk.Toplevel(widget)
            tip_window.wm_overrideredirect(True)
            tip_window.wm_geometry(f"+{x}+{y}")
            label = tk.Label(tip_window, text=text, justify=tk.LEFT,
                             background="#333333", foreground=DARK_FG,
                             relief=tk.SOLID, borderwidth=1,
                             font=("Segoe UI", 9), padx=4, pady=2)
            label.pack()

        def hide(event):
            nonlocal tip_window
            if tip_window:
                tip_window.destroy()
                tip_window = None

        widget.bind("<Enter>", show)
        widget.bind("<Leave>", hide)

    # ================================================================
    # SOFTWARE LIST MANAGEMENT (Install tab)
    # ================================================================

    def _refresh_install_tree(self):
        for item in self.install_tree.get_children():
            self.install_tree.delete(item)

        for i, sw in enumerate(self.software_items):
            check = "\u2611" if sw.enabled else "\u2610"
            status_text = f"{STATUS_SYMBOLS[sw.status]} {STATUS_LABELS[sw.status]}"
            values = (check, sw.name, status_text)
            if not sw.enabled:
                tag = "disabled"
            elif sw.status == STATUS_PENDING:
                tag = "enabled_pending"
            else:
                tag = sw.status
            self.install_tree.insert("", tk.END, iid=str(i), values=values, tags=(tag,))

    def _on_install_tree_click(self, event):
        region = self.install_tree.identify_region(event.x, event.y)
        column = self.install_tree.identify_column(event.x)
        if region == "cell" and column == "#1":
            item = self.install_tree.identify_row(event.y)
            if item and item.isdigit():
                idx = int(item)
                if 0 <= idx < len(self.software_items):
                    self.software_items[idx].enabled = not self.software_items[idx].enabled
                    self._refresh_install_tree()

    def _on_install_tree_double_click(self, event):
        item = self.install_tree.identify_row(event.y)
        if item and item.isdigit():
            idx = int(item)
            if 0 <= idx < len(self.software_items):
                self._edit_item_dialog(idx)

    def _toggle_selected_checkbox(self, event=None):
        selected = self.install_tree.selection()
        for item_id in selected:
            if item_id.isdigit():
                idx = int(item_id)
                if 0 <= idx < len(self.software_items):
                    self.software_items[idx].enabled = not self.software_items[idx].enabled
        self._refresh_install_tree()

    def _move_up(self):
        selected = self.install_tree.selection()
        if len(selected) == 1 and selected[0].isdigit():
            idx = int(selected[0])
            if idx > 0:
                self.software_items[idx], self.software_items[idx - 1] = \
                    self.software_items[idx - 1], self.software_items[idx]
                self._refresh_install_tree()
                self.install_tree.selection_set(str(idx - 1))
                self.install_tree.see(str(idx - 1))

    def _move_down(self):
        selected = self.install_tree.selection()
        if len(selected) == 1 and selected[0].isdigit():
            idx = int(selected[0])
            if idx < len(self.software_items) - 1:
                self.software_items[idx], self.software_items[idx + 1] = \
                    self.software_items[idx + 1], self.software_items[idx]
                self._refresh_install_tree()
                self.install_tree.selection_set(str(idx + 1))
                self.install_tree.see(str(idx + 1))

    def _add_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Add Software")
        dialog.geometry("500x280")
        dialog.configure(bg=DARK_BG)
        dialog.transient(self.root)
        dialog.grab_set()

        frame = ttk.Frame(dialog, padding=12)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frame, text="Software Name:").grid(row=0, column=0, sticky=tk.W, pady=4)
        name_var = tk.StringVar()
        name_entry = tk.Entry(frame, textvariable=name_var, bg=DARK_ENTRY_BG, fg=DARK_FG,
                              insertbackground=DARK_FG, relief=tk.FLAT,
                              highlightbackground=DARK_BG, highlightthickness=1)
        name_entry.grid(row=0, column=1, sticky="ew", padx=(6, 0), pady=4)

        ttk.Label(frame, text="Installer URL/Path:").grid(row=1, column=0, sticky=tk.W, pady=4)
        url_var = tk.StringVar()
        url_entry = tk.Entry(frame, textvariable=url_var, bg=DARK_ENTRY_BG, fg=DARK_FG,
                             insertbackground=DARK_FG, relief=tk.FLAT,
                             highlightbackground=DARK_BG, highlightthickness=1)
        url_entry.grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=4)

        ttk.Label(frame, text="Silent Flags:").grid(row=2, column=0, sticky=tk.W, pady=4)
        flags_var = tk.StringVar(value="/quiet")
        flags_entry = tk.Entry(frame, textvariable=flags_var, bg=DARK_ENTRY_BG, fg=DARK_FG,
                               insertbackground=DARK_FG, relief=tk.FLAT,
                               highlightbackground=DARK_BG, highlightthickness=1)
        flags_entry.grid(row=2, column=1, sticky="ew", padx=(6, 0), pady=4)

        def do_add():
            name = name_var.get().strip()
            if not name:
                messagebox.showwarning("Validation", "Software name is required.", parent=dialog)
                return
            item = SoftwareItem(name=name, enabled=True,
                                installer_url=url_var.get().strip(),
                                silent_flags=flags_var.get().strip())
            self.software_items.append(item)
            self._refresh_install_tree()
            self.log(f"Added software: {name}", "INFO")
            dialog.destroy()

        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=3, column=0, columnspan=2, pady=(12, 0))
        ttk.Button(btn_frame, text="Add", command=do_add).pack(side=tk.LEFT, padx=4)
        ttk.Button(btn_frame, text="Cancel", command=dialog.destroy).pack(side=tk.LEFT, padx=4)

        frame.grid_columnconfigure(1, weight=1)
        name_entry.focus_set()
        dialog.wait_window()

    def _edit_item_dialog(self, idx):
        item = self.software_items[idx]
        dialog = tk.Toplevel(self.root)
        dialog.title(f"Edit: {item.name}")
        dialog.geometry("500x280")
        dialog.configure(bg=DARK_BG)
        dialog.transient(self.root)
        dialog.update_idletasks()
        dialog.grab_set()

        frame = ttk.Frame(dialog, padding=12)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frame, text="Software Name:").grid(row=0, column=0, sticky=tk.W, pady=4)
        name_var = tk.StringVar(value=item.name)
        name_entry = tk.Entry(frame, textvariable=name_var, bg=DARK_ENTRY_BG, fg=DARK_FG,
                              insertbackground=DARK_FG, relief=tk.FLAT,
                              highlightbackground=DARK_BG, highlightthickness=1)
        name_entry.grid(row=0, column=1, sticky="ew", padx=(6, 0), pady=4)

        ttk.Label(frame, text="Installer URL/Path:").grid(row=1, column=0, sticky=tk.W, pady=4)
        url_var = tk.StringVar(value=item.installer_url)
        url_entry = tk.Entry(frame, textvariable=url_var, bg=DARK_ENTRY_BG, fg=DARK_FG,
                             insertbackground=DARK_FG, relief=tk.FLAT,
                             highlightbackground=DARK_BG, highlightthickness=1)
        url_entry.grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=4)

        ttk.Label(frame, text="Silent Flags:").grid(row=2, column=0, sticky=tk.W, pady=4)
        flags_var = tk.StringVar(value=item.silent_flags)
        flags_entry = tk.Entry(frame, textvariable=flags_var, bg=DARK_ENTRY_BG, fg=DARK_FG,
                               insertbackground=DARK_FG, relief=tk.FLAT,
                               highlightbackground=DARK_BG, highlightthickness=1)
        flags_entry.grid(row=2, column=1, sticky="ew", padx=(6, 0), pady=4)

        def do_save():
            name = name_var.get().strip()
            if not name:
                messagebox.showwarning("Validation", "Software name is required.", parent=dialog)
                return
            item.name = name
            item.installer_url = url_var.get().strip()
            item.silent_flags = flags_var.get().strip()
            self._refresh_install_tree()
            self.log(f"Updated software: {name}", "INFO")
            dialog.destroy()

        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=3, column=0, columnspan=2, pady=(12, 0))
        ttk.Button(btn_frame, text="Save", command=do_save).pack(side=tk.LEFT, padx=4)
        ttk.Button(btn_frame, text="Cancel", command=dialog.destroy).pack(side=tk.LEFT, padx=4)

        frame.grid_columnconfigure(1, weight=1)
        dialog.wait_window()

    def _remove_selected(self):
        selected = self.install_tree.selection()
        if not selected:
            return
        indices = sorted([int(s) for s in selected if s.isdigit()], reverse=True)
        for idx in indices:
            if 0 <= idx < len(self.software_items):
                name = self.software_items[idx].name
                del self.software_items[idx]
                self.log(f"Removed software: {name}", "INFO")
        self._refresh_install_tree()

    def _reset_statuses(self):
        for item in self.software_items:
            item.status = STATUS_PENDING
            item.status_message = ""
        self._refresh_install_tree()
        self.progress_var.set(0)
        self.progress_label.config(text="Ready")
        self.progress_pct.config(text="0%")
        self.log("Statuses reset", "INFO")

    # ================================================================
    # PROFILE MANAGEMENT
    # ================================================================

    def new_profile(self):
        if self.install_running:
            messagebox.showwarning("Warning", "Cannot change profile during installation.")
            return
        if messagebox.askyesno("New Profile", "Clear current list and start fresh?"):
            self.software_items = [SoftwareItem(name) for name in DEFAULT_SOFTWARE]
            self.current_profile_path = None
            self.computer_var.set("")
            self.username_var.set("")
            self.password_var.set("")
            self.delay_min_var.set(0)
            self.delay_sec_var.set(30)
            self.retry_var.set(2)
            self._refresh_install_tree()
            self._clear_log()
            self.log("New profile created", "INFO")
            self._update_title()

    def open_profile(self, filepath=None):
        if self.install_running:
            messagebox.showwarning("Warning", "Cannot change profile during installation.")
            return

        if not filepath:
            filepath = filedialog.askopenfilename(
                title="Open Profile",
                filetypes=[("Installer Profile", "*.json"), ("All Files", "*.*")],
                initialdir=str(PROFILES_DIR),
                )
            if not filepath:
                return

        try:
            with open(filepath) as f:
                data = json.load(f)

            items_data = data.get("software", [])
            if not items_data and "software_list" in data:
                items_data = data["software_list"]

            self.software_items = ProfileManager.deserialize_items(items_data)
            self.computer_var.set(data.get("computer", ""))
            self.username_var.set(data.get("username", ""))
            self.password_var.set(data.get("password", ""))

            delay = data.get("delay_seconds", 30)
            self.delay_min_var.set(delay // 60)
            self.delay_sec_var.set(delay % 60)
            self.retry_var.set(data.get("retry_count", 2))

            self.current_profile_path = filepath
            ProfileManager.add_recent(filepath)
            self._load_recent_profiles_menu()
            self._refresh_install_tree()
            self._clear_log()
            self.log(f"Loaded profile: {os.path.basename(filepath)}", "SUCCESS")
            self._update_title()
        except (json.JSONDecodeError, KeyError, OSError) as e:
            messagebox.showerror("Error", f"Failed to load profile:\n{e}")

    def save_profile(self):
        if self.current_profile_path:
            self._do_save(self.current_profile_path)
        else:
            self.save_as_profile()

    def save_as_profile(self):
        filepath = filedialog.asksaveasfilename(
            title="Save Profile As",
            defaultextension=".json",
            filetypes=[("Installer Profile", "*.json"), ("All Files", "*.*")],
            initialdir=str(PROFILES_DIR),
            )
        if filepath:
            self._do_save(filepath)
            self.current_profile_path = filepath
            ProfileManager.add_recent(filepath)
            self._load_recent_profiles_menu()
            self._update_title()

    def _do_save(self, filepath):
        delay = self.delay_min_var.get() * 60 + self.delay_sec_var.get()
        data = {
            "version": APP_VERSION,
            "computer": self.computer_var.get(),
            "username": self.username_var.get(),
            "password": self.password_var.get(),
            "delay_seconds": delay,
            "retry_count": self.retry_var.get(),
            "software": ProfileManager.serialize_items(self.software_items),
            }
        try:
            os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
            with open(filepath, "w") as f:
                json.dump(data, f, indent=2)
            self.log(f"Saved profile: {os.path.basename(filepath)}", "SUCCESS")
        except OSError as e:
            messagebox.showerror("Error", f"Failed to save profile:\n{e}")

    def _load_recent_profiles_menu(self):
        self.recent_menu.delete(0, tk.END)
        recent = ProfileManager.get_recent()
        if not recent:
            self.recent_menu.add_command(label="(No recent profiles)", state=tk.DISABLED)
            return
        for path in recent:
            if os.path.exists(path):
                self.recent_menu.add_command(
                    label=os.path.basename(path),
                    command=partial(self.open_profile, path),
                    )

    def _update_title(self):
        if self.current_profile_path:
            name = os.path.basename(self.current_profile_path)
            self.root.title(f"{APP_TITLE} \u2014 [{name}]")
        else:
            self.root.title(APP_TITLE)

    # ================================================================
    # INSTALLATION
    # ================================================================

    def start_installation(self):
        computer = self.computer_var.get().strip()
        if not computer:
            messagebox.showwarning("Validation", "Remote computer name/IP is required.")
            return

        enabled_items = [item for item in self.software_items if item.enabled]
        if not enabled_items:
            messagebox.showwarning("Validation", "No software items are enabled.")
            return

        if self.install_running:
            return

        for item in self.software_items:
            item.status = STATUS_PENDING
            item.status_message = ""
        self._refresh_install_tree()

        self.install_running = True
        self.install_stopped = False
        self.install_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)

        self.progress_var.set(0)
        self.progress_pct.config(text="0%")
        self.progress_label.config(text="Starting...")
        self.status_bar.config(text="Installation in progress...", foreground=YELLOW)

        delay = self.delay_min_var.get() * 60 + self.delay_sec_var.get()
        retry = self.retry_var.get()
        skip = self.skip_if_installed_var.get()
        send_wol = self.wol_var.get()
        mac = self.wol_mac_var.get().strip()

        self.install_queue = queue.Queue()

        self.install_thread = threading.Thread(
            target=self._installation_worker,
            args=(computer, self.username_var.get(), self.password_var.get(),
                  delay, retry, skip, send_wol, mac),
            daemon=True,
            )
        self.install_thread.start()

    def stop_installation(self):
        if self.install_running:
            self.install_stopped = True
            self.install_queue.put(("log", "Installation stopped by user.", "WARNING"))
            self.status_bar.config(text="Stopping...", foreground=RED)

    def _installation_worker(self, computer, username, password,
                              delay_seconds, retry_count, skip_installed,
                              send_wol, mac_address):
        executor = RemoteExecutor(computer, username, password,
                                  log_callback=lambda msg, level: self.install_queue.put(("log", msg, level)))

        if not executor.method:
            self.install_queue.put(("log", "No remote execution method available. Aborting.", "ERROR"))
            self.install_queue.put(("done",))
            return

        self.install_queue.put(("log", f"Remote method: {executor.method.upper()}", "INFO"))
        self.install_queue.put(("log", f"Target: {computer}", "INFO"))

        if send_wol and mac_address:
            self.install_queue.put(("log", f"Sending Wake-on-LAN to {mac_address}...", "INFO"))
            try:
                self._send_wol(mac_address)
                self.install_queue.put(("log", "WOL packet sent. Waiting 30s for boot...", "INFO"))
                if not self._wait_with_stop(30):
                    self.install_queue.put(("done",))
                    return
            except Exception as e:
                self.install_queue.put(("log", f"WOL failed: {e}", "WARNING"))

        test_ok, test_msg = executor.test_connection()
        if not test_ok:
            self.install_queue.put(("log", f"Connection test failed: {test_msg}", "ERROR"))
            self.install_queue.put(("log", "Check credentials, firewall, and target availability.", "ERROR"))
            if not messagebox.askyesno("Connection Failed",
                                        "Failed to connect to remote machine. Continue anyway?"):
                self.install_queue.put(("done",))
                return

        self.install_queue.put(("log", f"Connection OK: {test_msg}", "SUCCESS"))

        enabled_items = [(i, item) for i, item in enumerate(self.software_items) if item.enabled]
        total = len(enabled_items)
        completed = 0

        for idx, (orig_idx, item) in enumerate(enabled_items):
            if self.install_stopped:
                break

            self.install_queue.put(("status_update", orig_idx, STATUS_INSTALLING))
            self.install_queue.put(("log", f"[{idx + 1}/{total}] Installing: {item.name}", "INFO"))
            self.install_queue.put(("progress_label", f"Installing: {item.name}"))

            if skip_installed:
                self.install_queue.put(("log", "Checking if already installed...", "INFO"))
                try:
                    already = executor.check_installed(item.name)
                    if already is True:
                        self.install_queue.put(("log", f"{item.name} is already installed. Skipping.", "SUCCESS"))
                        self.install_queue.put(("status_update", orig_idx, STATUS_DONE))
                        completed += 1
                        self.install_queue.put(("progress", completed, total))
                        if idx < total - 1:
                            self._do_delay(executor, delay_seconds)
                        continue
                    elif already is False:
                        self.install_queue.put(("log", "Not installed. Proceeding with install.", "INFO"))
                    else:
                        self.install_queue.put(("log", "Install check not available for this software.", "INFO"))
                except Exception as e:
                    self.install_queue.put(("log", f"Install check failed: {e}", "WARNING"))

            installer_path = item.installer_url
            if installer_path.startswith(("http://", "https://")):
                self.install_queue.put(("log", f"Downloading directly on Windows: {item.name}...", "INFO"))
                try:
                    cmd = executor.download_and_install_command(installer_path, item.silent_flags)
                    self.install_queue.put(("log", f"Running remote download + install...", "INFO"))
                    ok, stdout, stderr = executor.run_command(cmd)
                    if ok and "SUCCESS" in stdout:
                        self.install_queue.put(("log", f"\u2713 {item.name} installed successfully via remote download!", "SUCCESS"))
                        self.install_queue.put(("status_update", orig_idx, STATUS_DONE))
                        completed += 1
                        self.install_queue.put(("progress", completed, total))
                        if idx < total - 1:
                            self._do_delay(executor, delay_seconds)
                        continue
                    else:
                        err_msg = (stderr or stdout or "Unknown error").strip()[:300]
                        self.install_queue.put(("log", f"Remote download + install failed: {err_msg}", "ERROR"))
                        self.install_queue.put(("status_update", orig_idx, STATUS_FAILED))
                        completed += 1
                        self.install_queue.put(("progress", completed, total))
                        continue
                except Exception as e:
                    self.install_queue.put(("log", f"Remote download failed: {e}", "ERROR"))
                    self.install_queue.put(("status_update", orig_idx, STATUS_FAILED))
                    completed += 1
                    self.install_queue.put(("progress", completed, total))
                    continue

            success = False
            for attempt in range(retry_count + 1):
                if self.install_stopped:
                    break

                attempt_label = f" (attempt {attempt + 1}/{retry_count + 1})" if retry_count > 0 else ""
                self.install_queue.put(("log", f"Running installer{attempt_label}...", "INFO"))

                try:
                    cmd = executor.install_command(installer_path, item.silent_flags)
                    self.install_queue.put(("log", f"Command: {cmd}", "INFO"))
                    ok, stdout, stderr = executor.run_command(cmd)

                    if ok:
                        self.install_queue.put(("log", f"\u2713 {item.name} installed successfully!", "SUCCESS"))
                        success = True
                        break
                    else:
                        err_msg = (stderr or stdout or "Unknown error").strip()[:300]
                        self.install_queue.put(("log", f"Installation failed: {err_msg}", "ERROR"))
                        if attempt < retry_count:
                            self.install_queue.put(("log", f"Retrying in 5 seconds...", "WARNING"))
                            if not self._wait_with_stop(5):
                                break
                except Exception as e:
                    self.install_queue.put(("log", f"Exception during installation: {e}", "ERROR"))
                    if attempt < retry_count:
                        self.install_queue.put(("log", "Retrying...", "WARNING"))
                        if not self._wait_with_stop(5):
                            break

            if self.install_stopped:
                break

            if success:
                self.install_queue.put(("status_update", orig_idx, STATUS_DONE))
            else:
                self.install_queue.put(("status_update", orig_idx, STATUS_FAILED))

            completed += 1
            self.install_queue.put(("progress", completed, total))

            if idx < total - 1 and not self.install_stopped:
                self._do_delay(executor, delay_seconds)

        self.install_queue.put(("done",))

    def _do_delay(self, executor, seconds):
        if seconds <= 0:
            return
        self.install_queue.put(("log", f"Waiting {seconds}s before next installation...", "INFO"))
        for remaining in range(seconds, 0, -1):
            if self.install_stopped:
                break
            mins, secs = divmod(remaining, 60)
            self.install_queue.put(("delay_update", f"Next install in {mins:02d}:{secs:02d}"))
            time.sleep(1)
        self.install_queue.put(("delay_update", ""))

    def _wait_with_stop(self, seconds):
        for _ in range(seconds):
            if self.install_stopped:
                return False
            time.sleep(1)
        return True

    def _download_installer(self, name, url):
        local_dir = Path(tempfile.gettempdir()) / "windows_software_installer"
        local_dir.mkdir(parents=True, exist_ok=True)

        ext = os.path.splitext(url.split("?")[0])[1] or ".exe"
        safe_name = re.sub(r"[^\w\-.]", "_", name)
        local_path = str(local_dir / f"{safe_name}_installer{ext}")

        def reporthook(block_num, block_size, total_size):
            if total_size > 0:
                downloaded = block_num * block_size
                percent = min(int(downloaded * 100 / total_size), 100)
                self.install_queue.put(("log", f"Downloading {name}: {percent}%", "INFO"))
                self.install_queue.put(("progress_label", f"Downloading {name}... {percent}%"))

        urllib.request.urlretrieve(url, local_path, reporthook)
        return local_path

    def _send_wol(self, mac):
        mac = mac.replace(":", "").replace("-", "").replace(" ", "")
        if len(mac) != 12:
            raise ValueError("Invalid MAC address format")

        data = b"\xff" * 6 + bytes.fromhex(mac) * 16
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.sendto(data, ("255.255.255.255", 9))
        sock.sendto(data, ("192.168.1.255", 9))
        sock.close()

    # --- QUEUE POLLING ---

    def _poll_queue(self):
        try:
            while True:
                msg = self.install_queue.get_nowait()
                self._handle_message(msg)
        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    def _handle_message(self, msg):
        msg_type = msg[0]

        if msg_type == "log":
            _, text, level = msg
            self.log(text, level)

        elif msg_type == "status_update":
            _, idx, status = msg
            if 0 <= idx < len(self.software_items):
                self.software_items[idx].status = status
                self._refresh_install_tree()

        elif msg_type == "progress":
            _, current, total = msg
            pct = int(current * 100 / total) if total > 0 else 0
            self.progress_var.set(pct)
            self.progress_pct.config(text=f"{pct}%")
            self.progress_label.config(text=f"{current}/{total} completed")

        elif msg_type == "progress_label":
            _, text = msg
            self.progress_label.config(text=text)

        elif msg_type == "delay_update":
            _, text = msg
            self.delay_label_var.set(text)

        elif msg_type == "done":
            self.install_running = False
            self.install_btn.config(state=tk.NORMAL)
            self.stop_btn.config(state=tk.DISABLED)
            self.delay_label_var.set("")
            if not self.install_stopped:
                self.status_bar.config(text="Installation complete", foreground=GREEN)
                self.log("=" * 50, "INFO")
                self.log("Installation complete!", "SUCCESS")
                self.progress_label.config(text="Complete")
            else:
                self.status_bar.config(text="Installation stopped", foreground=RED)
                self.progress_label.config(text="Stopped")
            self.install_stopped = False

    # --- LOGGING ---

    def log(self, message, level="INFO"):
        if not self.root:
            return
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        formatted = f"[{timestamp}] [{level}] {message}\n"

        self.log_text.config(state=tk.NORMAL)
        self.log_text.insert(tk.END, formatted, level)
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)

        if level == "ERROR":
            self.status_bar.config(text=message[:80], foreground=RED)

    def _clear_log(self):
        self.log_text.config(state=tk.NORMAL)
        self.log_text.delete(1.0, tk.END)
        self.log_text.config(state=tk.DISABLED)

    # --- TOOLS ---

    def test_connection(self):
        computer = self.computer_var.get().strip()
        if not computer:
            messagebox.showwarning("Validation", "Enter a computer name/IP first.")
            return

        self.log(f"Testing connection to {computer}...", "INFO")
        executor = RemoteExecutor(computer,
                                  self.username_var.get(),
                                  self.password_var.get(),
                                  log_callback=lambda msg, level: self.log(msg, level))

        if not executor.method:
            messagebox.showerror("Connection Test", "No remote execution method available.")
            return

        ok, msg = executor.test_connection()
        if ok:
            self.log(f"Connection test: {msg}", "SUCCESS")
            messagebox.showinfo("Connection Test", msg)
        else:
            self.log(f"Connection test failed: {msg}", "ERROR")
            messagebox.showerror("Connection Test", msg)

    def export_report(self):
        if not self.software_items:
            messagebox.showwarning("Export", "No data to export.")
            return

        filepath = filedialog.asksaveasfilename(
            title="Export Report",
            defaultextension=".html",
            filetypes=[("HTML Report", "*.html"), ("CSV Report", "*.csv"), ("All Files", "*.*")],
            )
        if not filepath:
            return

        ext = os.path.splitext(filepath)[1].lower()
        try:
            if ext == ".csv":
                self._export_csv(filepath)
            else:
                self._export_html(filepath)
            self.log(f"Report exported: {filepath}", "SUCCESS")
            if messagebox.askyesno("Export", "Report saved. Open it now?"):
                webbrowser.open(filepath)
        except Exception as e:
            messagebox.showerror("Export Error", str(e))

    def _export_csv(self, filepath):
        import csv
        with open(filepath, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["Software", "Enabled", "Status", "Installer URL", "Silent Flags"])
            for item in self.software_items:
                writer.writerow([
                    item.name,
                    "Yes" if item.enabled else "No",
                    STATUS_LABELS[item.status],
                    item.installer_url,
                    item.silent_flags,
                    ])

    def _export_html(self, filepath):
        rows_html = ""
        for i, item in enumerate(self.software_items, 1):
            color = STATUS_COLORS[item.status]
            rows_html += f"""
            <tr>
                <td>{i}</td>
                <td>{item.name}</td>
                <td>{'&#x2611;' if item.enabled else '&#x2610;'}</td>
                <td style="color:{color};font-weight:bold">{STATUS_SYMBOLS[item.status]} {STATUS_LABELS[item.status]}</td>
                <td style="font-size:12px">{item.installer_url or '-'}</td>
            </tr>"""

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Installation Report</title>
<style>
body {{ font-family: 'Segoe UI', sans-serif; background: #1e1e1e; color: #d4d4d4; padding: 20px; }}
h1 {{ color: #4ec9b0; border-bottom: 2px solid #333; padding-bottom: 8px; }}
table {{ width: 100%; border-collapse: collapse; margin-top: 16px; }}
th {{ background: #333; color: #d4d4d4; padding: 8px 12px; text-align: left; }}
td {{ padding: 6px 12px; border-bottom: 1px solid #333; }}
tr:hover {{ background: #2a2a2a; }}
.footer {{ margin-top: 20px; font-size: 12px; color: #6e6e6e; }}
</style>
</head>
<body>
<h1>Windows Remote Software Installer - Report</h1>
<p>Generated: {datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>
<table>
<thead><tr><th>#</th><th>Software</th><th>Enabled</th><th>Status</th><th>Installer</th></tr></thead>
<tbody>{rows_html}</tbody>
</table>
<div class="footer">Windows Remote Software Installer &mdash; by Echo v{APP_VERSION}</div>
</body>
</html>"""

        with open(filepath, "w") as f:
            f.write(html)

    def _wake_on_lan_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Wake-on-LAN")
        dialog.geometry("400x150")
        dialog.configure(bg=DARK_BG)
        dialog.transient(self.root)
        dialog.grab_set()

        frame = ttk.Frame(dialog, padding=12)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frame, text="MAC Address:").grid(row=0, column=0, sticky=tk.W, pady=4)
        mac_var = tk.StringVar()
        mac_entry = tk.Entry(frame, textvariable=mac_var, width=20,
                             bg=DARK_ENTRY_BG, fg=DARK_FG, insertbackground=DARK_FG,
                             relief=tk.FLAT, highlightbackground=DARK_BG, highlightthickness=1)
        mac_entry.grid(row=0, column=1, sticky=tk.W, padx=(6, 0), pady=4)
        ttk.Label(frame, text="e.g. AA:BB:CC:DD:EE:FF", foreground=GRAY).grid(row=0, column=2, padx=4)

        ttk.Label(frame, text="Computer:").grid(row=1, column=0, sticky=tk.W, pady=4)
        comp_var = tk.StringVar(value=self.computer_var.get())
        comp_entry = tk.Entry(frame, textvariable=comp_var, width=20,
                              bg=DARK_ENTRY_BG, fg=DARK_FG, insertbackground=DARK_FG,
                              relief=tk.FLAT, highlightbackground=DARK_BG, highlightthickness=1)
        comp_entry.grid(row=1, column=1, sticky=tk.W, padx=(6, 0), pady=4)

        def do_wol():
            mac = mac_var.get().strip()
            if not mac:
                messagebox.showwarning("Validation", "MAC address is required.", parent=dialog)
                return
            try:
                self._send_wol(mac)
                self.log(f"WOL packet sent to {mac}", "SUCCESS")
                self.wol_mac_var.set(mac)
                self.wol_var.set(True)
                messagebox.showinfo("WoL", f"Wake-on-LAN packet sent to {mac}.", parent=dialog)
                dialog.destroy()
            except Exception as e:
                messagebox.showerror("WoL Error", str(e), parent=dialog)

        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=2, column=0, columnspan=3, pady=(12, 0))
        ttk.Button(btn_frame, text="Send WOL", command=do_wol).pack(side=tk.LEFT, padx=4)
        ttk.Button(btn_frame, text="Cancel", command=dialog.destroy).pack(side=tk.LEFT, padx=4)

        dialog.wait_window()

    # --- HEADLESS / CLI MODE ---

    def _run_headless(self):
        try:
            profile_path = self.headless_profile
            self.log = lambda msg, level="INFO": print(f"[{level}] {msg}")

            with open(profile_path) as f:
                data = json.load(f)

            items_data = data.get("software", [])
            self.software_items = ProfileManager.deserialize_items(items_data)
            computer = data.get("computer", "")
            username = data.get("username", "")
            password = data.get("password", "")
            delay = data.get("delay_seconds", 30)
            retry = data.get("retry_count", 2)

            if not computer:
                print("ERROR: No computer specified in profile.")
                sys.exit(1)

            print(f"Windows Remote Software Installer - Headless Mode")
            print(f"Target: {computer}")
            print(f"Software items: {len(self.software_items)}")
            print()

            self.install_queue = queue.Queue()

            self.install_thread = threading.Thread(
                target=self._installation_worker,
                args=(computer, username, password, delay, retry, True, False, ""),
                daemon=True,
                )
            self.install_thread.start()

            while self.install_thread.is_alive():
                try:
                    msg = self.install_queue.get(timeout=0.5)
                    self._handle_message_headless(msg)
                except queue.Empty:
                    pass

            failed = sum(1 for item in self.software_items if item.status == STATUS_FAILED)
            if failed > 0:
                print(f"\nCompleted with {failed} failure(s).")
                sys.exit(1)
            sys.exit(0)

        except Exception as e:
            print(f"FATAL: {e}")
            sys.exit(1)

    def _handle_message_headless(self, msg):
        msg_type = msg[0]
        if msg_type == "log":
            _, text, level = msg
            print(f"[{level}] {text}")
        elif msg_type == "status_update":
            _, idx, status = msg
            if 0 <= idx < len(self.software_items):
                self.software_items[idx].status = status
                sym = STATUS_SYMBOLS[status]
                name = self.software_items[idx].name
                print(f"[STATUS] {name}: {sym} {status.upper()}")
        elif msg_type == "progress":
            _, current, total = msg
            print(f"[PROGRESS] {current}/{total} ({int(current * 100 / total)}%)")
        elif msg_type == "done":
            print("Installation complete.")

    # --- SILENT INSTALLER FACTORY METHODS ---

    def _factory_detect(self):
        path = self.factory_input_var.get()
        if not path or not os.path.exists(path):
            self.factory_detect_var.set("Please select a valid installer file first")
            return

        installer_type = detect_installer_type(path)
        flags = suggest_silent_flags(path, self.factory_name_var.get())
        size = os.path.getsize(path)
        size_str = f"{size / 1024:.0f} KB" if size < 1024 * 1024 else f"{size / 1024 / 1024:.1f} MB"

        self.factory_detect_var.set(
            f"\u2705 Detected: {installer_type} | Size: {size_str} | Suggested flags: {flags}"
        )
        self.factory_status_var.set(f"Detected: {installer_type}")

    def _factory_repack_sfx(self):
        path = self.factory_input_var.get()
        if not path or not os.path.exists(path):
            self.factory_status_var.set("Error: Select an installer file first")
            return

        self.factory_status_var.set("\U0001f4e6 Repackaging as SFX...")
        self.root.update()

        try:
            output = self.factory_output_var.get() or None
            result = repack_as_sfx(path, output)
            if result:
                self.factory_status_var.set(f"\u2705 SFX created: {result}")
                self.factory_output_var.set(result)
            else:
                self.factory_status_var.set(
                    "\u274c SFX failed. Ensure 7-Zip is installed (pacman -S p7zip on Linux)")
        except Exception as e:
            self.factory_status_var.set(f"\u274c Error: {e}")

    def _factory_wrap_msi(self):
        path = self.factory_input_var.get()
        if not path or not os.path.exists(path):
            self.factory_status_var.set("Error: Select an installer file first")
            return

        self.factory_status_var.set("Generating MSI wrapper...")
        self.root.update()

        try:
            output = self.factory_output_var.get() or None
            result = wrap_as_msi(path, output)
            if result:
                self.factory_status_var.set(f"\u2705 Generated: {result}")
                self.factory_output_var.set(result)
            else:
                self.factory_status_var.set("\u274c MSI wrapping failed")
        except Exception as e:
            self.factory_status_var.set(f"\u274c Error: {e}")

    def _factory_autoit(self):
        path = self.factory_input_var.get()
        if not path or not os.path.exists(path):
            self.factory_status_var.set("Error: Select an installer file first")
            return

        app_name = self.factory_name_var.get() or os.path.splitext(os.path.basename(path))[0]
        self.factory_status_var.set("Generating AutoIt script...")
        self.root.update()

        try:
            output = self.factory_output_var.get() or None
            result = generate_autoit_script(path, app_name, output)
            if result:
                self.factory_status_var.set(f"\u2705 AutoIt script: {result}")
                self.factory_output_var.set(result)
            else:
                self.factory_status_var.set("\u274c AutoIt generation failed")
        except Exception as e:
            self.factory_status_var.set(f"\u274c Error: {e}")

    def _factory_search_flags(self, parent=None):
        from silent_factory import SILENT_FLAGS as SF_TYPE_FLAGS, APP_SILENT_FLAGS
        query = self.flags_search_var.get().lower().strip()

        header = "=" * 50 + "\n"
        header += "  SILENT FLAGS DATABASE\n"
        header += "=" * 50 + "\n\n"

        header += "\U0001f3f7 INSTALLER TYPE FLAGS:\n" + "-" * 30 + "\n"
        lines = []
        for itype, iflags in SF_TYPE_FLAGS.items():
            if not query or query in itype.lower():
                lines.append(f"  {itype:20s}  {iflags}")

        if lines:
            for l in lines:
                header += l + "\n"

        header += "\n\U0001f4cb APP-SPECIFIC FLAGS:\n" + "-" * 30 + "\n"
        app_lines = []
        for app, aflags in APP_SILENT_FLAGS.items():
            if not query or query in app.lower():
                app_lines.append(f"  {app:20s}  {aflags}")

        if app_lines:
            for l in app_lines:
                header += l + "\n"
        else:
            header += "  (no matches)\n"

        if not query:
            header += "\n\U0001f50d Type in the search box above and click Search to filter."

        self.flags_result_text.delete(1.0, tk.END)
        self.flags_result_text.insert(tk.END, header)
        self.flags_result_text.config(state=tk.NORMAL)

    # --- ABOUT ---

    def _show_about(self):
        messagebox.showinfo(
            "About",
            f"{APP_TITLE}\n"
            f"Version {APP_VERSION}\n\n"
            "A remote software installation tool for IT administrators.\n\n"
            "Supports:\n"
            "\u2022 WinRM (Python pywinrm)\n"
            "\u2022 PsExec (Sysinternals)\n"
            "\u2022 Scheduled Tasks (schtasks)\n\n"
            "Built with Python tkinter",
            )

    # --- CLEANUP ---

    def _on_close(self):
        if self.install_running:
            if not messagebox.askyesno("Installation in Progress",
                                        "Installation is still running. Stop and exit?"):
                return
            self.install_stopped = True
            time.sleep(0.5)

        self.root.destroy()

    def run(self):
        if self.root:
            self.root.mainloop()


# ============================================================
# ENTRY POINT
# ============================================================

def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--profile" and len(sys.argv) > 2:
        profile_path = sys.argv[2]
        if not os.path.exists(profile_path):
            print(f"Profile not found: {profile_path}")
            sys.exit(1)
        app = InstallerApp(headless_profile=profile_path)
    else:
        app = InstallerApp()
        app.run()


if __name__ == "__main__":
    main()
