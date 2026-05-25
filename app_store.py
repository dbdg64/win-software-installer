"""
App Store — marketplace dialog for browsing, importing, and exporting
app definitions for the Windows Remote Software Installer.
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import json
import threading
import os
from functools import partial

DARK_BG = "#1e1e1e"
DARK_FG = "#d4d4d4"
DARK_SELECT_BG = "#264f78"
DARK_ENTRY_BG = "#2d2d2d"
DARK_LISTBOX_BG = "#252526"
DARK_BUTTON_BG = "#333333"
DARK_ACTIVE_BG = "#454545"
DARK_DISABLED_FG = "#6e6e6e"
DARK_SCROLLBAR_BG = "#424242"
GREEN = "#4ec9b0"
YELLOW = "#dcdcaa"
RED = "#f44747"
GRAY = "#6e6e6e"

FEATURED_STORE_URL = "https://raw.githubusercontent.com/example/win-installer-community/main/library.json"

STORE_CATEGORIES = ["All", "Browsers", "Utilities", "Development", "Media", "Communication", "Office", "Security"]


class StoreDialog:
    def __init__(self, parent, library, add_callback=None):
        self.parent = parent
        self.library = library
        self.add_callback = add_callback
        self.store_apps = []
        self.filtered_apps = []

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("App Store")
        self.dialog.geometry("950x700")
        self.dialog.configure(bg=DARK_BG)
        self.dialog.transient(parent)
        self.dialog.grab_set()

        self._build_ui()
        self._load_default()

    def _build_ui(self):
        main_frame = ttk.Frame(self.dialog, padding=8)
        main_frame.pack(fill=tk.BOTH, expand=True)

        header = ttk.Label(main_frame, text="App Store — Community Library",
                           font=("Segoe UI", 14, "bold"), foreground=GREEN)
        header.pack(anchor=tk.W, pady=(0, 8))

        desc = ttk.Label(main_frame, text="Browse, import, and discover community app definitions. "
                         "Click any app to add it to your local library.",
                         font=("Segoe UI", 9), foreground=GRAY)
        desc.pack(anchor=tk.W, pady=(0, 10))

        toolbar = ttk.Frame(main_frame)
        toolbar.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(toolbar, text="Search:").pack(side=tk.LEFT)
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *a: self._filter_apps())
        search_entry = tk.Entry(toolbar, textvariable=self.search_var,
                                bg=DARK_ENTRY_BG, fg=DARK_FG, insertbackground=DARK_FG,
                                relief=tk.FLAT, highlightbackground=DARK_BG, highlightthickness=1,
                                width=25)
        search_entry.pack(side=tk.LEFT, padx=(4, 12))

        ttk.Label(toolbar, text="Category:").pack(side=tk.LEFT)
        self.cat_var = tk.StringVar(value="All")
        cat_combo = ttk.Combobox(toolbar, textvariable=self.cat_var,
                                 values=STORE_CATEGORIES, state="readonly",
                                 width=14)
        cat_combo.pack(side=tk.LEFT, padx=(4, 12))
        cat_combo.bind("<<ComboboxSelected>>", lambda e: self._filter_apps())

        ttk.Button(toolbar, text="\U0001f310 Fetch from URL",
                   command=self._fetch_from_url).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="\U0001f4c2 Import JSON...",
                   command=self._import_json).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="\U0001f4e4 Export Library",
                   command=self._export_library).pack(side=tk.LEFT, padx=2)

        paned = tk.PanedWindow(main_frame, orient=tk.HORIZONTAL, bg=DARK_BG,
                               sashrelief=tk.FLAT, sashwidth=4)
        paned.pack(fill=tk.BOTH, expand=True)

        list_frame = ttk.Frame(paned)
        paned.add(list_frame, width=500)

        columns = ("name", "category", "author")
        self.tree = ttk.Treeview(list_frame, columns=columns, show="headings",
                                 selectmode="browse", height=20)
        self.tree.heading("name", text="App Name")
        self.tree.heading("category", text="Category")
        self.tree.heading("author", text="Author")
        self.tree.column("name", width=200)
        self.tree.column("category", width=100)
        self.tree.column("author", width=130)

        vsb = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        detail_frame = ttk.Frame(paned)
        paned.add(detail_frame, width=350)

        ttk.Label(detail_frame, text="App Details",
                  font=("Segoe UI", 11, "bold")).pack(anchor=tk.W, pady=(0, 6))

        self.detail_text = tk.Text(detail_frame, bg=DARK_ENTRY_BG, fg=DARK_FG,
                                   wrap=tk.WORD, relief=tk.FLAT,
                                   highlightbackground=DARK_BG, highlightthickness=1,
                                   font=("Segoe UI", 10), padx=8, pady=8,
                                   state=tk.DISABLED, height=12)
        self.detail_text.pack(fill=tk.BOTH, expand=True)

        btn_frame = ttk.Frame(detail_frame)
        btn_frame.pack(fill=tk.X, pady=(8, 0))

        self.add_btn = ttk.Button(btn_frame, text="\u2795 Add to Library",
                                  command=self._add_selected, state=tk.DISABLED)
        self.add_btn.pack(fill=tk.X, padx=2, pady=2)

        ttk.Button(btn_frame, text="\u2795 Add to Install List",
                   command=self._add_to_install).pack(fill=tk.X, padx=2, pady=2)

        self.status_var = tk.StringVar(value="Ready")
        ttk.Label(main_frame, textvariable=self.status_var,
                  font=("Segoe UI", 9, "italic"), foreground=GRAY).pack(anchor=tk.W, pady=(6, 0))

    def _load_default(self):
        self.store_apps = list(self.library.entries)
        self._filter_apps()
        self.status_var.set(f"Loaded {len(self.store_apps)} apps from local library")

    def _filter_apps(self):
        query = self.search_var.get().lower().strip()
        category = self.cat_var.get()

        results = self.store_apps
        if query:
            results = [
                a for a in results
                if query in a["name"].lower()
                or query in a.get("description", "").lower()
            ]
        if category and category != "All":
            results = [a for a in results if a.get("category") == category]

        self.filtered_apps = results
        self._refresh_tree()

    def _refresh_tree(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for i, app in enumerate(self.filtered_apps):
            self.tree.insert("", tk.END, iid=str(i),
                             values=(app["name"], app.get("category", ""), app.get("author", "")))

    def _on_select(self, event):
        selected = self.tree.selection()
        if not selected:
            self.detail_text.config(state=tk.NORMAL)
            self.detail_text.delete(1.0, tk.END)
            self.detail_text.config(state=tk.DISABLED)
            self.add_btn.config(state=tk.DISABLED)
            return

        idx = int(selected[0])
        if 0 <= idx < len(self.filtered_apps):
            app = self.filtered_apps[idx]
            self._show_detail(app)
            self.add_btn.config(state=tk.NORMAL)

    def _show_detail(self, app):
        self.detail_text.config(state=tk.NORMAL)
        self.detail_text.delete(1.0, tk.END)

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
            self.detail_text.insert(tk.END, line)
        self.detail_text.config(state=tk.DISABLED)

    def _add_selected(self):
        selected = self.tree.selection()
        if not selected:
            return
        idx = int(selected[0])
        if 0 <= idx < len(self.filtered_apps):
            app = self.filtered_apps[idx]
            existing_names = {a["name"] for a in self.library.entries}
            if app["name"] not in existing_names:
                self.library.add(dict(app))
                self.status_var.set(f"Added '{app['name']}' to library")
            else:
                self.status_var.set(f"'{app['name']}' already in library")

    def _add_to_install(self):
        selected = self.tree.selection()
        if not selected:
            return
        idx = int(selected[0])
        if 0 <= idx < len(self.filtered_apps):
            app = self.filtered_apps[idx]
            if self.add_callback:
                from installer_app import SoftwareItem
                item = SoftwareItem(
                    name=app["name"],
                    installer_url=app.get("url", ""),
                    silent_flags=app.get("silent_flags", "/quiet"),
                )
                self.add_callback(item)
                self.status_var.set(f"Added '{app['name']}' to install list")

    def _fetch_from_url(self):
        dialog = tk.Toplevel(self.dialog)
        dialog.title("Import from URL")
        dialog.geometry("550x120")
        dialog.configure(bg=DARK_BG)
        dialog.transient(self.dialog)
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
            self.status_var.set("Fetching...")
            self.dialog.update()

            def fetch_worker():
                try:
                    added = self.library.import_from_url(url)
                    self.store_apps = list(self.library.entries)
                    self.dialog.after(0, lambda: self._filter_apps())
                    msg = f"Imported {added} new app(s) from URL" if added else "No new apps found (already in library)"
                    self.dialog.after(0, lambda: self.status_var.set(msg))
                except Exception as e:
                    self.dialog.after(0, lambda: self.status_var.set(f"Fetch failed: {e}"))

            threading.Thread(target=fetch_worker, daemon=True).start()

        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill=tk.X, pady=(8, 0))
        ttk.Button(btn_frame, text="Fetch", command=do_fetch).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="Cancel", command=dialog.destroy).pack(side=tk.LEFT, padx=2)

    def _import_json(self):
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
            existing_names = {a["name"] for a in self.library.entries}
            added = 0
            for app in imported:
                if app["name"] not in existing_names:
                    self.library.entries.append(app)
                    existing_names.add(app["name"])
                    added += 1
            if added > 0:
                self.library.save()
            self.store_apps = list(self.library.entries)
            self._filter_apps()
            self.status_var.set(f"Imported {added} app(s) from file")
        except Exception as e:
            messagebox.showerror("Import Error", str(e))

    def _export_library(self):
        filepath = filedialog.asksaveasfilename(
            title="Export Library",
            defaultextension=".json",
            filetypes=[("JSON Files", "*.json"), ("All Files", "*.*")],
        )
        if not filepath:
            return
        try:
            with open(filepath, "w") as f:
                f.write(self.library.export_json())
            self.status_var.set(f"Exported to {os.path.basename(filepath)}")
        except Exception as e:
            messagebox.showerror("Export Error", str(e))
