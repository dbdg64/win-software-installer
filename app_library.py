"""
App Library — persistent app definitions for Windows Remote Software Installer.
Supports search, category filtering, import/export, and CRUD operations.
"""

import json
import os
import urllib.request
import urllib.error
from pathlib import Path

CONFIG_DIR = Path.home() / ".windows_software_installer"
LIBRARY_FILE = CONFIG_DIR / "app_library.json"

CATEGORIES = ["Browsers", "Utilities", "Development", "Media", "Communication", "Office", "Security"]

EMBEDDED_LIBRARY_PATH = Path(__file__).parent / "library.json"

DEFAULT_APPS = []

def _load_embedded():
    if EMBEDDED_LIBRARY_PATH.exists():
        try:
            with open(EMBEDDED_LIBRARY_PATH) as f:
                data = json.load(f)
            return data.get("apps", [])
        except (json.JSONDecodeError, OSError):
            pass
    return []

class AppLibrary:
    def __init__(self):
        self.entries = []
        self.load()

    def load(self):
        global DEFAULT_APPS
        if not DEFAULT_APPS:
            DEFAULT_APPS.extend(_load_embedded())

        if LIBRARY_FILE.exists():
            try:
                with open(LIBRARY_FILE) as f:
                    data = json.load(f)
                self.entries = data.get("apps", [])
                return
            except (json.JSONDecodeError, OSError):
                pass
        self.entries = [dict(a) for a in DEFAULT_APPS]
        self.save()

    def save(self):
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        with open(LIBRARY_FILE, "w") as f:
            json.dump({"version": 1, "apps": self.entries}, f, indent=2)

    def search(self, query="", category=""):
        results = self.entries
        if query:
            q = query.lower()
            results = [
                a for a in results
                if q in a["name"].lower()
                or q in a.get("description", "").lower()
                or q in " ".join(a.get("tags", []))
            ]
        if category:
            results = [a for a in results if a.get("category") == category]
        return results

    def add(self, entry):
        self.entries.append(entry)
        self.save()

    def update(self, index, entry):
        if 0 <= index < len(self.entries):
            self.entries[index] = entry
            self.save()

    def remove(self, index):
        if 0 <= index < len(self.entries):
            del self.entries[index]
            self.save()

    def import_from_url(self, url):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "WinInstaller/1.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.load(resp)
        except Exception as e:
            raise RuntimeError(f"Failed to fetch from URL: {e}")

        imported = data.get("apps", [])
        if not imported and isinstance(data, list):
            imported = data

        existing_names = {a["name"] for a in self.entries}
        added = 0
        for app in imported:
            if app["name"] not in existing_names:
                self.entries.append(app)
                existing_names.add(app["name"])
                added += 1
        if added > 0:
            self.save()
        return added

    def export_json(self):
        return json.dumps({"version": 1, "apps": self.entries}, indent=2)

    def to_software_items(self):
        from installer_app import SoftwareItem
        return [
            SoftwareItem(
                name=entry["name"],
                installer_url=entry.get("url", ""),
                silent_flags=entry.get("silent_flags", "/quiet"),
            )
            for entry in self.entries
        ]
