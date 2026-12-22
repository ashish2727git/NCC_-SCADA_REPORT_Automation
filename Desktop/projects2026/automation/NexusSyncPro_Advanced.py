import customtkinter as ctk
import tkinter as tk
import cv2
from PIL import Image, ImageTk
from tkinter import filedialog, messagebox
import pandas as pd
from datetime import datetime
import os
import threading
import schedule
import time
import glob
import requests
from bs4 import BeautifulSoup
import urllib3
import re
import urllib.parse
from dotenv import load_dotenv
from openpyxl import Workbook
from openpyxl.styles import PatternFill, Font, Border, Side, Alignment
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select, WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains
import selenium.webdriver.chrome.webdriver 
from webdriver_manager.chrome import ChromeDriverManager
import winreg as reg
import json

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
import warnings
warnings.filterwarnings("ignore", category=UserWarning, module="pandas")

# ── 📦 APPDATA RESOLVER ──
import sys
_APPDATA = os.getenv("APPDATA")
if not _APPDATA:
    _APPDATA = os.path.expanduser("~")

_BASE_DIR = os.path.join(_APPDATA, "NexusSyncPro")
os.makedirs(_BASE_DIR, exist_ok=True)

# Load secure credentials explicitly from the app folder
load_dotenv(os.path.join(_BASE_DIR, ".env"))

# ==========================================
# ⚙️ MASTER CONFIGURATION
# ==========================================
CLIENT_VERSION = "19.1"
BASE_RUNTIME_VER = "18.1"

def _patch_ver_tuple(v_str):
    nums = []
    for part in str(v_str or "").split("-")[0].split("."):
        try:
            nums.append(int(part))
        except ValueError:
            nums.append(0)
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums[:3])

# ── SAFE HOT-PATCH LOADER (runs ~200 KB code patches without replacing full EXE) ──
_PATCH_DIR = os.path.join(_BASE_DIR, "app_patch")
_PATCH_META_FILE = os.path.join(_PATCH_DIR, "patch_meta.json")
if getattr(sys, 'frozen', False) and os.environ.get("NEXUS_PATCH_ACTIVE") != "1":
    try:
        if os.path.exists(_PATCH_META_FILE):
            with open(_PATCH_META_FILE, "r", encoding="utf-8") as _pmf:
                _pm = json.load(_pmf)
            _patched_py = os.path.join(_PATCH_DIR, "NexusSyncPro_Advanced.py")
            _patch_ver = _pm.get("version", "")
            if _patch_ver_tuple(_patch_ver) <= _patch_ver_tuple(CLIENT_VERSION):
                # Built-in EXE is already >= cached patch; discard stale patch so newer EXE runs its own code
                try:
                    os.replace(_PATCH_META_FILE, _PATCH_META_FILE + ".stale")
                except Exception:
                    pass
            elif (_pm.get("base_runtime") == BASE_RUNTIME_VER
                    and os.path.exists(_patched_py)):
                import hashlib as _hl
                _h = _hl.sha256()
                with open(_patched_py, "rb") as _pf:
                    for _blk in iter(lambda: _pf.read(65536), b""):
                        _h.update(_blk)
                if _h.hexdigest().lower() == str(_pm.get("py_sha256", "")).lower():
                    os.environ["NEXUS_PATCH_ACTIVE"] = "1"
                    if _PATCH_DIR not in sys.path:
                        sys.path.insert(0, _PATCH_DIR)
                    import runpy as _runpy
                    _runpy.run_path(_patched_py, run_name="__main__")
                    os._exit(0)
    except Exception:
        # Automatic fallback: quarantine broken patch and boot built-in EXE code cleanly
        os.environ.pop("NEXUS_PATCH_ACTIVE", None)
        try:
            if os.path.exists(_PATCH_META_FILE):
                os.replace(_PATCH_META_FILE, _PATCH_META_FILE + ".bad")
        except Exception:
            pass

# ── SELF-HEALING FILENAME UPDATE ──
try:
    current_exe = sys.executable if getattr(sys, 'frozen', False) else None
    if current_exe and current_exe.endswith(".exe") and os.environ.get("NEXUS_PATCH_ACTIVE") != "1":
        current_name = os.path.basename(current_exe)
        # Extract version from filename using regex
        match = re.search(r'Ashish_Kumar_NexusSyncPro_v([\d\.]+)', current_name)
        if match:
            filename_version = match.group(1)
            if filename_version != CLIENT_VERSION:
                current_dir = os.path.dirname(current_exe)
                correct_name = f"Ashish_Kumar_NexusSyncPro_v{CLIENT_VERSION}.exe"
                correct_exe_path = os.path.join(current_dir, correct_name)
                
                import shutil, subprocess
                # Copy self to the correct path
                shutil.copy2(current_exe, correct_exe_path)
                
                # Launch the correct path
                subprocess.Popen([correct_exe_path] + sys.argv[1:],
                                 creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                                 close_fds=True)
                # Exit this mismatched process
                os._exit(0)
except Exception:
    pass

def parse_version(version_str):
    """Parses a version string like '15.4-beta' or '15.5' into a comparable tuple.
    Example: '15.4-beta' -> (15, 4, 0, 'beta')
             '15.5'      -> (15, 5, 0, 'release')
    """
    if not version_str:
        return (0, 0, 0, '')
    parts = re.split(r'[-_]', str(version_str).strip())
    version_nums = parts[0].split('.')
    nums = []
    for num in version_nums:
        try:
            nums.append(int(num))
        except ValueError:
            nums.append(0)
    while len(nums) < 3:
        nums.append(0)
    suffix = parts[1].lower() if len(parts) > 1 else 'release'
    return (nums[0], nums[1], nums[2], suffix)

def is_newer_version(latest_str, current_str):
    """Compares two version strings. Returns True if latest_str is newer than current_str."""
    try:
        latest = parse_version(latest_str)
        current = parse_version(current_str)
        # Compare numerical parts first
        if latest[:3] > current[:3]:
            return True
        elif latest[:3] < current[:3]:
            return False
        # If numerical parts are identical, release is newer than beta/alpha
        suffixes = {'alpha': 1, 'beta': 2, 'rc': 3, 'release': 4}
        latest_suffix_score = suffixes.get(latest[3], 0)
        current_suffix_score = suffixes.get(current[3], 0)
        return latest_suffix_score > current_suffix_score
    except Exception:
        # Fallback to float coercion if parsing fails unexpectedly
        try:
            latest_clean = "".join(c for c in str(latest_str) if c.isdigit() or c == '.')
            current_clean = "".join(c for c in str(current_str) if c.isdigit() or c == '.')
            return float(latest_clean) > float(current_clean)
        except Exception:
            return False

# ──────────────────────────────────────────────
# 🎨 UI_THEME: Switch visual style without rebuilding
#   "classic"  → current Arctic-Ice light theme (production)
#   "nextgen"  → new dark glassmorphism redesign (testing)
#   "cyberpunk"→ new Obsidian Cyberpunk neon theme (testing)
# ──────────────────────────────────────────────
PORTAL_URL = "http://122.186.209.30:8068/NCC/Sitapur/Sign-In-Users.php"
CONFIG_FILE = os.path.join(_BASE_DIR, "nexus_config.json")

def _load_ui_theme():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE) as f:
                cfg = json.load(f)
            return cfg.get("ui_theme", "classic")
        except Exception:
            pass
    return "classic"

UI_THEME = _load_ui_theme()

def _load_app_config():
    """Load credentials from nexus_config.json if it exists, else fall back to .env."""
    import json
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE) as f:
                cfg = json.load(f)
            return cfg.get("portal_user") or os.getenv("PORTAL_USER"), \
                   cfg.get("portal_pass") or os.getenv("PORTAL_PASS"), \
                   cfg.get("district", "Sitapur")
        except Exception:
            pass
    return os.getenv("PORTAL_USER"), os.getenv("PORTAL_PASS"), os.getenv("PORTAL_DISTRICT", "Sitapur")

MY_USER, MY_PASS, MY_DISTRICT = _load_app_config()

CHROME_DATA_DIR = os.path.join(_BASE_DIR, "Nexus_Chrome_Profile")
CONTACT_FILE = os.path.join(_BASE_DIR, "whatsapp_contacts.txt")

# ──────────────────────────────────────────────
# 🌤  CLASSIC (Arctic Ice) — current production theme
# ──────────────────────────────────────────────
_CLR_CLASSIC = dict(
    BG       = "#f8f9fa",
    SIDEBAR  = "#ffffff",
    CARD     = "#ffffff",
    BORDER   = "#d1d5db",
    CYAN     = "#0ea5e9",
    GREEN    = "#10b981",
    GOLD     = "#f59e0b",
    TEXT     = "#111827",
    DIM      = "#6b7280",
    LOG_BG   = "#f3f4f6",
    LOG_FG   = "#111827",
    TREE_BG  = "#1e293b",
    TREE_FG  = "#f1f5f9",
    TREE_HDR = "#0f172a",
    TREE_SEL = "#0ea5e9",
)

# ──────────────────────────────────────────────
# 🌑  NEXTGEN (Dark Glassmorphism) — v15.3 redesign
# ──────────────────────────────────────────────
_CLR_NEXTGEN = dict(
    BG       = "#0a0f1e",   # Deep navy black
    SIDEBAR  = "#0d1425",   # Slightly lighter navy
    CARD     = "#111827",   # Card dark
    BORDER   = "#1e3a5f",   # Blue-tinted border
    CYAN     = "#22d3ee",   # Electric cyan (brighter)
    GREEN    = "#34d399",   # Neon emerald
    GOLD     = "#fbbf24",   # Vivid amber
    TEXT     = "#f0f9ff",   # Near-white text
    DIM      = "#64748b",   # Muted slate
    LOG_BG   = "#0d1425",
    LOG_FG   = "#94a3b8",
    TREE_BG  = "#0d1425",
    TREE_FG  = "#e2e8f0",
    TREE_HDR = "#0a0f1e",
    TREE_SEL = "#22d3ee",
)

# ──────────────────────────────────────────────
# 🎨  CYBERPUNK (Obsidian Cyberpunk) — v15.4 addition
# ──────────────────────────────────────────────
_CLR_CYBERPUNK = dict(
    BG       = "#020204",   # Jet-black
    SIDEBAR  = "#0b0a0f",   # Dark charcoal
    CARD     = "#13111b",   # Deep purple/magenta card
    BORDER   = "#bd00ff",   # Vibrant purple border
    CYAN     = "#00f0ff",   # Neon cyber cyan
    GREEN    = "#39ff14",   # Toxic green
    GOLD     = "#fffb00",   # Cyber neon yellow
    TEXT     = "#ffffff",   # Pure white
    DIM      = "#716c87",   # Muted gray-purple
    LOG_BG   = "#08070b",
    LOG_FG   = "#dcd7ec",
    TREE_BG  = "#08070b",
    TREE_FG  = "#f2ebfa",
    TREE_HDR = "#020204",
    TREE_SEL = "#ff007f",   # Hot pink
)

# Apply selected theme
_T = _CLR_CYBERPUNK if UI_THEME == "cyberpunk" else (_CLR_CLASSIC if UI_THEME == "classic" else _CLR_NEXTGEN)
CLR_BG      = _T["BG"]
CLR_SIDEBAR = _T["SIDEBAR"]
CLR_CARD    = _T["CARD"]
CLR_BORDER  = _T["BORDER"]
CLR_CYAN    = _T["CYAN"]
CLR_GREEN   = _T["GREEN"]
CLR_GOLD    = _T["GOLD"]
CLR_TEXT    = _T["TEXT"]
CLR_DIM     = _T["DIM"]
CLR_LOG_BG  = _T["LOG_BG"]
CLR_LOG_FG  = _T["LOG_FG"]
CLR_TREE_BG = _T["TREE_BG"]
CLR_TREE_FG = _T["TREE_FG"]
CLR_TREE_HDR= _T["TREE_HDR"]
CLR_TREE_SEL= _T["TREE_SEL"]


class _ExcelTreeController:
    """Reusable Excel-style column filter & sort controller for any ttk.Treeview."""

    def __init__(self, tree, parent_win, base_headers, sr_no_col="sr_no", on_render=None):
        self.tree = tree
        self.parent_win = parent_win
        self.base_headers = dict(base_headers)  # {col_id: display_label}
        self.sr_no_col = sr_no_col
        self.on_render = on_render
        self.all_rows = []
        self.col_filters = {}  # {col_id: set_of_str_values}
        self.sort_col = None
        self.sort_rev = False
        self._active_popover = None
        self._bind_headings()

    def update_columns(self, new_base_headers):
        self.base_headers = dict(new_base_headers)
        self.col_filters = {c: v for c, v in self.col_filters.items() if c in self.base_headers}
        if self.sort_col not in self.base_headers:
            self.sort_col = None
            self.sort_rev = False
        self._bind_headings()

    def _bind_headings(self):
        for col_id in self.base_headers:
            self.tree.heading(col_id, command=lambda c=col_id: self.open_column_menu(c))
        self._update_heading_labels()

    def _update_heading_labels(self):
        for col_id, base_txt in self.base_headers.items():
            suffix = ""
            if self.sort_col == col_id:
                suffix += " ▲" if not self.sort_rev else " ▼"
            if col_id in self.col_filters:
                suffix += " [F]"
            suffix += " ▾"
            try:
                self.tree.heading(col_id, text=f"{base_txt}{suffix}")
            except Exception:
                pass

    def _smart_sort_key(self, val):
        s = "" if val is None else str(val).strip()
        if not s or s in ("No recent data", "Not Set", "N/A"):
            return (2, 0, "")
        # Numeric check
        try:
            return (0, float(s.replace(",", "")), "")
        except ValueError:
            pass
        # Date/time check
        for fmt in ("%d-%m-%Y %H:%M:%S", "%d-%m-%Y %I:%M %p", "%d-%b-%Y %I:%M %p",
                    "%d-%m-%Y %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%H:%M"):
            try:
                return (0, datetime.strptime(s, fmt).timestamp(), "")
            except ValueError:
                pass
        return (1, 0, s.lower())

    def set_rows(self, rows):
        self.all_rows = [tuple(r) for r in rows]
        self.render()

    def render(self):
        cols = list(self.base_headers.keys())
        col_idx_map = {c: i for i, c in enumerate(cols)}

        filtered = []
        for row in self.all_rows:
            keep = True
            for f_col, allowed in self.col_filters.items():
                idx = col_idx_map.get(f_col)
                if idx is not None and idx < len(row):
                    val_str = "" if row[idx] is None else str(row[idx]).strip()
                    if val_str not in allowed:
                        keep = False
                        break
            if keep:
                filtered.append(list(row))

        if self.sort_col and self.sort_col in col_idx_map:
            s_idx = col_idx_map[self.sort_col]
            filtered.sort(
                key=lambda r: self._smart_sort_key(r[s_idx] if s_idx < len(r) else ""),
                reverse=self.sort_rev
            )

        sr_idx = col_idx_map.get(self.sr_no_col)
        self.tree.delete(*self.tree.get_children())
        for i, row in enumerate(filtered, 1):
            if sr_idx is not None and sr_idx < len(row):
                row[sr_idx] = i
            self.tree.insert("", "end", values=tuple(row))

        self._update_heading_labels()
        if self.on_render:
            try:
                self.on_render(len(filtered), len(self.all_rows))
            except Exception:
                pass

    def _close_popover(self):
        if self._active_popover is not None:
            try:
                if self._active_popover.winfo_exists():
                    self._active_popover.destroy()
            except Exception:
                pass
            self._active_popover = None

    def open_column_menu(self, col_id):
        self._close_popover()
        cols = list(self.base_headers.keys())
        if col_id not in cols:
            return
        col_idx = cols.index(col_id)
        col_idx_map = {c: i for i, c in enumerate(cols)}

        # Compute unique values from rows matching OTHER active column filters (Excel cascading)
        value_counts = {}
        for row in self.all_rows:
            keep = True
            for f_col, allowed in self.col_filters.items():
                if f_col == col_id:
                    continue
                idx = col_idx_map.get(f_col)
                if idx is not None and idx < len(row):
                    if str(row[idx]).strip() not in allowed:
                        keep = False
                        break
            if keep and col_idx < len(row):
                v = "" if row[col_idx] is None else str(row[col_idx]).strip()
                value_counts[v] = value_counts.get(v, 0) + 1

        sorted_vals = sorted(value_counts.keys(), key=self._smart_sort_key)

        pop = ctk.CTkToplevel(self.parent_win)
        self._active_popover = pop
        pop.title(f"Filter: {self.base_headers[col_id]}")
        pop.resizable(False, False)
        pop.configure(fg_color="#0f172a")
        pop.lift()
        pop.focus_force()

        pw, ph = 310, 440
        px = self.parent_win.winfo_pointerx()
        py = self.parent_win.winfo_pointery()
        sw = self.parent_win.winfo_screenwidth()
        sh = self.parent_win.winfo_screenheight()
        if px + pw > sw - 10:
            px = max(10, sw - pw - 10)
        if py + ph > sh - 40:
            py = max(10, sh - ph - 40)
        pop.geometry(f"{pw}x{ph}+{px}+{py}")
        pop.bind("<Escape>", lambda e: self._close_popover())

        # Header
        hdr = ctk.CTkFrame(pop, fg_color="#1e293b", corner_radius=0)
        hdr.pack(fill="x")
        ctk.CTkLabel(
            hdr, text=f"Filter & Sort: {self.base_headers[col_id]}",
            font=("Segoe UI", 11, "bold"), text_color="#38bdf8"
        ).pack(side="left", padx=10, pady=7)
        ctk.CTkButton(
            hdr, text="✕", width=26, height=24, fg_color="transparent",
            hover_color="#334155", text_color="#cbd5e1", command=self._close_popover
        ).pack(side="right", padx=6, pady=4)

        # Sort buttons
        sort_row = ctk.CTkFrame(pop, fg_color="transparent")
        sort_row.pack(fill="x", padx=10, pady=(8, 4))

        def do_sort(rev):
            self.sort_col = col_id
            self.sort_rev = rev
            self.render()
            self._close_popover()

        ctk.CTkButton(
            sort_row, text="▲ Sort A → Z", height=28, fg_color="#1e293b",
            hover_color="#0284c7", text_color="#f1f5f9", font=("Segoe UI", 10, "bold"),
            command=lambda: do_sort(False)
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))

        ctk.CTkButton(
            sort_row, text="▼ Sort Z → A", height=28, fg_color="#1e293b",
            hover_color="#0284c7", text_color="#f1f5f9", font=("Segoe UI", 10, "bold"),
            command=lambda: do_sort(True)
        ).pack(side="left", fill="x", expand=True, padx=(4, 0))

        # Clear filter row
        clr_row = ctk.CTkFrame(pop, fg_color="transparent")
        clr_row.pack(fill="x", padx=10, pady=(0, 6))

        def clear_this():
            self.col_filters.pop(col_id, None)
            self.render()
            self._close_popover()

        def clear_all():
            self.col_filters.clear()
            self.sort_col = None
            self.sort_rev = False
            self.render()
            self._close_popover()

        ctk.CTkButton(
            clr_row, text="Clear Column Filter", height=24, fg_color="#334155",
            hover_color="#475569", text_color="#f8fafc", font=("Segoe UI", 9, "bold"),
            command=clear_this
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))

        ctk.CTkButton(
            clr_row, text="Clear All Filters", height=24, fg_color="#7f1d1d",
            hover_color="#991b1b", text_color="#fecaca", font=("Segoe UI", 9, "bold"),
            command=clear_all
        ).pack(side="left", fill="x", expand=True, padx=(4, 0))

        # Fast search box (no textvariable + placeholder_text conflict in CTkEntry)
        val_search = ctk.CTkEntry(
            pop, placeholder_text="🔍 Search values...", height=28,
            fg_color="#1e293b", border_color="#334155", text_color="#f1f5f9"
        )
        val_search.pack(fill="x", padx=10, pady=(0, 6))

        # Fast boolean state map + native Listbox (opens in <10ms even for 1000+ values)
        current_allowed = self.col_filters.get(col_id)
        checked_set = set(sorted_vals) if current_allowed is None else {v for v in sorted_vals if v in current_allowed}
        manual_toggled = False
        visible_vals = []

        select_all_var = tk.BooleanVar(value=(len(checked_set) == len(sorted_vals)))

        list_frame = tk.Frame(pop, bg="#1e293b", highlightbackground="#334155", highlightthickness=1)
        lb = tk.Listbox(
            list_frame, bg="#1e293b", fg="#e2e8f0", selectbackground="#0284c7",
            selectforeground="#ffffff", font=("Segoe UI", 10), borderwidth=0,
            highlightthickness=0, activestyle="none"
        )
        lb_sb = tk.Scrollbar(list_frame, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=lb_sb.set)

        def _row_text(v):
            mark = "☑" if v in checked_set else "☐"
            disp = "(Blanks)" if v == "" else v
            txt = f" {mark}  {disp} ({value_counts[v]})"
            return txt[:42] + "..." if len(txt) > 45 else txt

        def rebuild_list(_e=None):
            nonlocal visible_vals
            q = val_search.get().strip().lower()
            visible_vals = [v for v in sorted_vals if not q or q in ("(blanks)" if v == "" else v.lower())]
            lb.delete(0, tk.END)
            for v in visible_vals:
                lb.insert(tk.END, _row_text(v))
            select_all_var.set(bool(visible_vals) and all(v in checked_set for v in visible_vals))

        def on_toggle_all():
            nonlocal manual_toggled
            manual_toggled = True
            state = select_all_var.get()
            for v in visible_vals:
                if state:
                    checked_set.add(v)
                else:
                    checked_set.discard(v)
            rebuild_list()

        def on_lb_click(event):
            nonlocal manual_toggled
            idx = lb.nearest(event.y)
            if idx < 0 or idx >= len(visible_vals):
                return
            manual_toggled = True
            v = visible_vals[idx]
            if v in checked_set:
                checked_set.discard(v)
            else:
                checked_set.add(v)
            lb.delete(idx)
            lb.insert(idx, _row_text(v))
            lb.selection_clear(0, tk.END)
            select_all_var.set(bool(visible_vals) and all(x in checked_set for x in visible_vals))

        ctk.CTkCheckBox(
            pop, text=f"(Select All) [{len(sorted_vals)}]", variable=select_all_var,
            command=on_toggle_all, font=("Segoe UI", 10, "bold"), text_color="#38bdf8",
            checkbox_width=18, checkbox_height=18
        ).pack(anchor="w", padx=14, pady=(0, 4))

        list_frame.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        lb.pack(side="left", fill="both", expand=True, padx=(2, 0), pady=2)
        lb_sb.pack(side="right", fill="y", pady=2)

        lb.bind("<Button-1>", on_lb_click)
        val_search.bind("<KeyRelease>", rebuild_list)
        rebuild_list()

        # Bottom Apply / Cancel
        btn_row = ctk.CTkFrame(pop, fg_color="transparent")
        btn_row.pack(fill="x", padx=10, pady=(0, 10))

        def apply_filter(_e=None):
            q = val_search.get().strip()
            # Excel behavior: if user searched for text and didn't manually toggle other rows, apply visible search matches
            if q and not manual_toggled:
                selected = set(visible_vals)
            else:
                selected = set(checked_set)
            if len(selected) == len(sorted_vals) and not q:
                self.col_filters.pop(col_id, None)
            else:
                self.col_filters[col_id] = selected
            self.render()
            self._close_popover()

        val_search.bind("<Return>", apply_filter)

        ctk.CTkButton(
            btn_row, text="Apply Filter", height=30, fg_color="#0ea5e9",
            hover_color="#0284c7", text_color="#0f172a", font=("Segoe UI", 10, "bold"),
            command=apply_filter
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))

        ctk.CTkButton(
            btn_row, text="Cancel", height=30, fg_color="#334155",
            hover_color="#475569", text_color="#f1f5f9", font=("Segoe UI", 10),
            command=self._close_popover
        ).pack(side="left", fill="x", expand=True, padx=(4, 0))

        pop.after(20, val_search.focus_set)


class NexusSyncPro(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(f"NEXUS SYNC | Enterprise Suite v{CLIENT_VERSION} (Production)")
        
        # --- Dynamic Resolution Discovery & Auto-Scaling ---
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()

        default_scale = 0.85 if screen_w <= 1280 else 1.0
        self._ui_scale = self._load_ui_scale(default_scale)
        ctk.set_widget_scaling(self._ui_scale)
        ctk.set_window_scaling(self._ui_scale)

        # Calculate optimal size based on display
        if screen_w <= 1280:
            width = int(screen_w * 0.95)
            height = int(screen_h * 0.9)
        else:
            width = min(1366, int(screen_w * 0.8))
            height = min(800, int(screen_h * 0.8))

        # Center the window
        x = (screen_w // 2) - (width // 2)
        y = (screen_h // 2) - (height // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.withdraw()
        self.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.license_file = os.path.join(_BASE_DIR, ".nexus_license")
        if self._verify_saved_license():
            if self._has_credentials():
                self.boot_system()
            else:
                self.show_setup_wizard()
        else:
            self.show_license_screen()
        self.deiconify()
        self.after(20, lambda: self.state('zoomed'))

    def _verify_saved_license(self):
        if os.path.exists(self.license_file):
            try:
                with open(self.license_file, "r") as f:
                    key = f.read().strip()
                return self._is_key_valid(key)
            except Exception: pass
        return False

    def _get_hwid(self):
        import uuid
        return str(uuid.getnode())

    def _is_key_valid(self, key):
        import requests
        try:
            hwid = self._get_hwid()
            resp = requests.post("http://devash.in/api/verify_license", json={"key": key, "hwid": hwid, "version": CLIENT_VERSION}, timeout=5)
            if resp.status_code == 200:
                return True
            else:
                self.last_license_error = resp.json().get("detail", "Invalid License")
                return False
        except Exception:
            # Graceful Degradation: If the Control Tower server is offline, allow the user to continue working
            return True

    def show_license_screen(self):
        for w in self.winfo_children(): w.destroy()
        
        frame = ctk.CTkFrame(self, fg_color=CLR_CARD, corner_radius=10)
        frame.place(relx=0.5, rely=0.5, anchor="center")
        
        ctk.CTkLabel(frame, text="🔒 ENTERPRISE LICENSE REQUIRED", font=("Segoe UI", 22, "bold"), text_color=CLR_CYAN).pack(pady=(30, 10), padx=50)
        ctk.CTkLabel(frame, text="Please enter a valid Product Key to unlock the Nexus Sync Engine.", font=("Segoe UI", 12), text_color=CLR_DIM).pack(pady=(0, 20))
        
        self.key_entry = ctk.CTkEntry(frame, width=320, height=45, font=("Consolas", 16, "bold"), justify="center", placeholder_text="XXXX-XXXX-XXXX")
        self.key_entry.pack(pady=10)
        
        self.err_lbl = ctk.CTkLabel(frame, text="", text_color="#ff4d4d", font=("Segoe UI", 12))
        self.err_lbl.pack(pady=5)
        
        ctk.CTkButton(frame, text="ACTIVATE NOW", width=220, height=45, font=("Segoe UI", 14, "bold"), fg_color=CLR_GREEN, hover_color="#059669", command=self.submit_license).pack(pady=(10, 30))
        
    def submit_license(self):
        key = self.key_entry.get().strip().upper()
        if self._is_key_valid(key):
            try:
                with open(self.license_file, "w") as f:
                    f.write(key)
            except Exception: pass
            self.err_lbl.configure(text="✅ Activation Successful!", text_color=CLR_GREEN)
            self.after(800, self.show_setup_wizard)  # Go to credentials wizard next
        else:
            err_msg = getattr(self, 'last_license_error', "❌ Invalid Product Key.")
            self.err_lbl.configure(text=f"❌ {err_msg}", text_color="#ff4d4d")

    def _has_credentials(self):
        """Check if user has already completed the setup wizard."""
        import json
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE) as f:
                    cfg = json.load(f)
                return bool(cfg.get("portal_user") and cfg.get("portal_pass"))
            except Exception: pass
        return False

    def show_setup_wizard(self):
        """Full-screen credentials setup wizard shown on first launch."""
        for w in self.winfo_children(): w.destroy()

        outer = ctk.CTkFrame(self, fg_color="#0f172a")
        outer.place(relx=0, rely=0, relwidth=1, relheight=1)

        frame = ctk.CTkFrame(outer, fg_color=CLR_CARD, corner_radius=14, width=520)
        frame.place(relx=0.5, rely=0.5, anchor="center")

        # Header
        ctk.CTkLabel(frame, text="⚙️ FIRST-TIME SETUP", font=("Segoe UI", 22, "bold"), text_color=CLR_CYAN).pack(pady=(30, 4), padx=40)
        ctk.CTkLabel(frame, text="Enter your portal credentials below.\nThese are saved securely on this device only.",
                     font=("Segoe UI", 12), text_color=CLR_DIM, justify="center").pack(pady=(0, 20))

        ctk.CTkFrame(frame, fg_color=CLR_BORDER, height=1).pack(fill="x", padx=30, pady=(0, 20))

        # ── Portal credentials section ──
        ctk.CTkLabel(frame, text="🌐  PORTAL LOGIN", font=("Segoe UI", 11, "bold"), text_color=CLR_GOLD).pack(anchor="w", padx=40)

        self.setup_user = ctk.CTkEntry(frame, width=440, height=40, placeholder_text="Portal Username",
                                        font=("Segoe UI", 13), fg_color="#f1f5f9", border_color=CLR_BORDER)
        self.setup_user.pack(pady=(8, 6), padx=40)

        self.setup_pass = ctk.CTkEntry(frame, width=440, height=40, placeholder_text="Portal Password",
                                        font=("Segoe UI", 13), show="●", fg_color="#f1f5f9", border_color=CLR_BORDER)
        self.setup_pass.pack(pady=(0, 6), padx=40)

        self.setup_district = ctk.CTkEntry(frame, width=440, height=40, placeholder_text="District (e.g. Sitapur)",
                                            font=("Segoe UI", 13), fg_color="#f1f5f9", border_color=CLR_BORDER)
        self.setup_district.insert(0, "Sitapur")
        self.setup_district.pack(pady=(0, 16), padx=40)

        ctk.CTkFrame(frame, fg_color=CLR_BORDER, height=1).pack(fill="x", padx=30, pady=(0, 16))

        # Error label
        self.setup_err = ctk.CTkLabel(frame, text="", text_color="#ff4d4d", font=("Segoe UI", 12))
        self.setup_err.pack(pady=(0, 6))

        # Save button
        ctk.CTkButton(frame, text="✅  SAVE & LAUNCH", width=440, height=48,
                      font=("Segoe UI", 15, "bold"), fg_color=CLR_GREEN, hover_color="#059669",
                      command=self.submit_setup).pack(pady=(0, 30), padx=40)

    def submit_setup(self):
        """Validate and save credentials from the setup wizard."""
        import json
        global MY_USER, MY_PASS, MY_DISTRICT

        user = self.setup_user.get().strip()
        pwd  = self.setup_pass.get().strip()
        dist = self.setup_district.get().strip() or "Sitapur"

        if not user or not pwd:
            self.setup_err.configure(text="❌ Username and Password are required.")
            return

        cfg = {"portal_user": user, "portal_pass": pwd, "district": dist}
        try:
            with open(CONFIG_FILE, "w") as f:
                json.dump(cfg, f, indent=2)
        except Exception as e:
            self.setup_err.configure(text=f"❌ Could not save: {e}")
            return

        # Update globals in-memory so the current session uses them immediately
        MY_USER   = user
        MY_PASS   = pwd
        MY_DISTRICT = dist

        self.boot_system()

    def reboot_to_main(self):
        for w in self.winfo_children(): w.destroy()
        if self._has_credentials():
            self.boot_system()
        else:
            self.show_setup_wizard()


    def boot_system(self):
        self.service_active = tk.BooleanVar(value=True)
        
        self.contacts = self.load_contacts()
        self.browser_lock = threading.Lock()
        self._jjm_cache = {"count": {"total": "0", "live": "0", "not_received": "0", "leftover": "0"}, "timestamp": 0.0}
        self.scada_data = {}
        self.historical_data_cache = {}
        self.overall_history_cache = {}
        self.discovered_gps = []
        self.discovered_jjm_names = []
        self.jjm_list_data = {
            "total": ["Detailed per-scheme list not locally extracted.", "JJM portal aggregates these numbers at district level."],
            "live": ["Detailed per-scheme list not locally extracted.", "JJM portal aggregates these numbers at district level."],
            "not_recv": ["Detailed per-scheme list not locally extracted.", "JJM portal aggregates these numbers at district level."],
            "leftover": ["Detailed per-scheme list not locally extracted.", "(Computed aggregate difference)."],
            "new": []
        }
        
        self.today_str = datetime.today().strftime("%d-%m-%Y")
        # ── INITIALIZE WORKSPACE (Auto-selects last location) ──
        self.watch_folder = self._select_workspace_folder()
        
        self.setup_ui()
        
        # Clean up old executable versions from the directory in a background thread
        def run_cleanup():
            import time
            time.sleep(2)  # Wait for the old process to completely terminate and release file locks
            try:
                current_exe_path = sys.executable if getattr(sys, 'frozen', False) else None
                if current_exe_path and current_exe_path.endswith(".exe"):
                    current_dir = os.path.dirname(current_exe_path)
                    current_name = os.path.basename(current_exe_path)
                    cleaned_any = False
                    
                    # Scan directory for versioned executables or standard named executables that are not the current running one
                    for f in os.listdir(current_dir):
                        if (f.startswith("Ashish_Kumar_NexusSyncPro_v") or f.startswith("Ashish_Kumar_NexusSyncPro.exe")) and f.endswith(".exe") and f != current_name:
                            old_path = os.path.join(current_dir, f)
                            for _ in range(5):
                                try:
                                    if os.path.exists(old_path):
                                        os.remove(old_path)
                                    cleaned_any = True
                                    break
                                except Exception:
                                    time.sleep(1)
                                    
                    # Clean up old .old backup if any
                    old_bak = current_exe_path + ".old"
                    if os.path.exists(old_bak):
                        try:
                            os.remove(old_bak)
                            cleaned_any = True
                        except: pass
                        
                    if cleaned_any:
                        self.safe_log_update("[OTA] Cleaned up previous version executable files.")
                        self.after(2000, lambda: self.safe_log_update(f"[OTA] 🎉 System successfully upgraded to v{CLIENT_VERSION}!"))
            except Exception:
                pass
        threading.Thread(target=run_cleanup, daemon=True).start()

        os.makedirs(CHROME_DATA_DIR, exist_ok=True)

        # ── OTA Update Check — runs every 2 hours throughout the day ──
        threading.Thread(target=self._periodic_update_check, daemon=True).start()

        # ── Remote Command Listener ──
        threading.Thread(target=self._remote_command_listener, daemon=True).start()

        # ── What's New Popup (shown once per version) ──
        self.after(1500, self._check_whats_new)

        # ── INITIALIZE WORKSPACE (Already mapped) ──
        self.refresh_historical_dates()

        self.safe_log_update(f"[SYS] System Architecture v{CLIENT_VERSION} (Production Ready) Initialized.")
        self.safe_log_update(f"[SYS] Daily data directory mapped: {self.watch_folder}")
        if os.listdir(self.watch_folder):
            self.safe_log_update(f"[SYS] Existing files detected in today's folder — reusing workspace.")
        
        self._register_startup()
        
        # Populate operators notebook from the latest file in a background thread if empty
        def init_operators_on_startup():
            if not hasattr(self, "scada_operator_data") or self.scada_operator_data is None:
                self.scada_operator_data = {}
            if not hasattr(self, "jjm_operator_data") or self.jjm_operator_data is None:
                self.jjm_operator_data = {}
            if not hasattr(self, "op_mode"):
                self.op_mode = "scada"
            self.operator_data = self.scada_operator_data
            
            self.load_local_operators()
                
            # We don't populate JJM from operator_details.xlsx anymore.
            # Instead, the JJM phonebook is dynamically populated with active schemes pulled from the portal.
                
            # If SCADA phonebook is empty, fallback to scanning daily files
            if not self.scada_operator_data:
                try:
                    xlsx_files = []
                    folders_to_scan = [self.watch_folder]
                    if hasattr(self, 'workspace_base') and self.workspace_base:
                        folders_to_scan.append(self.workspace_base)
                    
                    for folder in folders_to_scan:
                        if folder and os.path.exists(folder):
                            for f in os.listdir(folder):
                                if f.endswith(".xlsx") and not f.startswith("Final_Daily_Report"):
                                    xlsx_files.append(os.path.join(folder, f))
                    
                    if xlsx_files:
                        latest_xlsx = max(xlsx_files, key=os.path.getctime)
                        self.safe_log_update(f"[SYS] First-time startup: Populating SCADA GPs from {os.path.basename(latest_xlsx)}...")
                        df = pd.read_excel(latest_xlsx, header=None, nrows=15)
                        header_row = df.notna().sum(axis=1).idxmax()
                        df = pd.read_excel(latest_xlsx, header=header_row)
                        df.columns = [str(c).strip().lower() for c in df.columns]
                        
                        gp_idx = None
                        block_idx = None
                        df_header = pd.read_excel(latest_xlsx, header=None, nrows=5)
                        for col_idx in range(df_header.shape[1]):
                            col_values = df_header.iloc[:, col_idx].dropna().astype(str).str.lower().tolist()
                            for val in col_values:
                                if gp_idx is None and ("gram panchayat" in val or val == "gp" or "gp name" in val):
                                    gp_idx = col_idx
                                if block_idx is None and "block" in val:
                                    block_idx = col_idx
                        
                        if gp_idx is None:
                            gp_idx = 10 if df_header.shape[1] > 10 else (1 if df_header.shape[1] > 1 else 0)
                            
                        gp_col = df.columns[gp_idx]
                        block_col = df.columns[block_idx] if block_idx is not None else None
                        
                        gp_block_map = {}
                        for _, row in df.iterrows():
                            g_val = str(row[gp_col]).strip() if pd.notna(row[gp_col]) else ""
                            if not g_val or g_val == "nan" or any(x in g_val.upper() for x in ["SUCCESS COUNT", "STALE COUNT", "NEW GP COUNT", "TOTAL"]):
                                continue
                            
                            if g_val not in self.scada_operator_data:
                                self.scada_operator_data[g_val] = {
                                    "gp_name": g_val,
                                    "block_name": "",
                                    "operator_name": "",
                                    "phone_number": "",
                                    "last_updated": 0,
                                    "hwid": ""
                                }
                        self.save_local_operators()
                except Exception as e:
                    self.safe_log_update(f"[SYS] Failed to pre-populate operators on boot: {e}")
            
            # Switch to active phonebook mode and refresh the table
            self.after(0, lambda: self.switch_phonebook_mode(getattr(self, "op_mode", "scada")))

        threading.Thread(target=init_operators_on_startup, daemon=True).start()
        
        threading.Thread(target=self.run_scheduler, daemon=True).start()
        threading.Thread(target=self.startup_check, daemon=True).start()

    def _check_whats_new(self):
        """Show What's New popup once per version after an update."""
        CURRENT_VER = CLIENT_VERSION
        ver_file = os.path.join(_BASE_DIR, ".last_seen_version")
        try:
            if os.path.exists(ver_file):
                with open(ver_file, "r") as f:
                    last_seen = f.read().strip()
                if last_seen == CURRENT_VER:
                    return  # Already seen this version, don't show
            # Show the popup
            self._show_whats_new(CURRENT_VER)
            # Record that we've shown it
            with open(ver_file, "w") as f:
                f.write(CURRENT_VER)
        except Exception:
            pass

    def _show_whats_new(self, version):
        """Display a premium What's New popup for the current version."""
        popup = ctk.CTkToplevel(self)
        popup.title(f"What's New in v{version}")
        popup.transient(self)
        popup.grab_set()
        popup.configure(fg_color="#0f172a")

        # Center the popup
        pw, ph = 520, 540
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        popup.geometry(f"{pw}x{ph}+{(sw-pw)//2}+{(sh-ph)//2}")
        popup.resizable(False, False)

        # Header
        header = ctk.CTkFrame(popup, fg_color="#1e3a5f", corner_radius=0)
        header.pack(fill="x")
        ctk.CTkLabel(header, text="⚡", font=("Segoe UI", 36)).pack(pady=(20, 0))
        ctk.CTkLabel(header, text=f"What's New in v{version}",
                     font=("Segoe UI", 22, "bold"), text_color="#60a5fa").pack(pady=(4, 4))
        ctk.CTkLabel(header, text="Nexus Sync Enterprise Suite",
                     font=("Segoe UI", 11), text_color="#94a3b8").pack(pady=(0, 16))

        # Features list
        scroll = ctk.CTkScrollableFrame(popup, fg_color="#0f172a", height=320)
        scroll.pack(fill="both", expand=True, padx=20, pady=16)

        features = [
            ("\U0001f3a8", "JJM & SCADA Panel Redesign",
             "JJM and SCADA metric tiles are now visually separated with distinct cyan and purple color themes, left-accent stripes, and color-coded section badges for instant identification."),
            ("\u2699\ufe0f", "Dashboard Layout Customizer",
             "A new Layout Settings panel lets you resize Log Terminals, JJM Panel, SCADA Panel, and WhatsApp Preview tiles using live sliders. Includes Compact, Default, and Spacious presets. Layout is saved and restored on every launch."),
            ("\U0001f4c5", "Historical Viewer — Date Display Fix",
             "The Report Date box is now a bright solid cyan pill with white bold text, always clearly readable. The calendar popup shows a live selected-date preview that updates as you click days."),
            ("\U0001f50d", "Historical Viewer — Zoom & Hourly Button Fix",
             "The Zoom slider has been moved to its own dedicated row below the controls bar. The Hourly GP Metrics button now has a solid dark background with clearly visible cyan text."),
            ("\U0001f4ac", "Admin Command Chat Console",
             "A full Telegram-style command chat panel is now available in the Admin Dashboard. Select a client and send commands like /scada, /jjm, /status, /broadcast directly — responses appear as live chat bubbles."),
        ]

        for icon, title, desc in features:
            row = ctk.CTkFrame(scroll, fg_color="#1e293b", corner_radius=10)
            row.pack(fill="x", pady=6, padx=4)
            top = ctk.CTkFrame(row, fg_color="transparent")
            top.pack(fill="x", padx=14, pady=(12, 2))
            ctk.CTkLabel(top, text=icon, font=("Segoe UI", 20), width=30).pack(side="left")
            ctk.CTkLabel(top, text=title, font=("Segoe UI", 13, "bold"),
                         text_color="#e2e8f0").pack(side="left", padx=8)
            ctk.CTkLabel(row, text=desc, font=("Segoe UI", 11),
                         text_color="#94a3b8", wraplength=440, justify="left").pack(
                             padx=14, pady=(0, 12), anchor="w")

        # Close button
        ctk.CTkButton(
            popup, text="Got it — Let's Go! 🚀",
            font=("Segoe UI", 13, "bold"), height=44,
            fg_color="#3b82f6", hover_color="#2563eb",
            command=popup.destroy
        ).pack(fill="x", padx=20, pady=(0, 20))

    def manual_check_updates(self):
        """Manually triggered update check from sidebar button."""
        CURRENT_VER = CLIENT_VERSION
        try:
            resp = requests.get("http://devash.in/api/update_check", timeout=6)
            if resp.status_code == 200:
                data = resp.json()
                latest_ver = data.get("latest_version", "0.0")
                dl_url = data.get("download_url", "")
                has_update = is_newer_version(latest_ver, CURRENT_VER)
                self.after(0, lambda: self._show_update_status_popup(CURRENT_VER, latest_ver, dl_url, has_update, online=True))
            else:
                self.after(0, lambda: self._show_update_status_popup(CURRENT_VER, "?", "", False, online=False))
        except Exception:
            self.after(0, lambda: self._show_update_status_popup(CURRENT_VER, "?", "", False, online=False))

    def _show_update_status_popup(self, current_ver, latest_ver, dl_url, has_update, online=True):
        """Show a rich update status popup."""
        popup = ctk.CTkToplevel(self)
        popup.title("Software Update")
        popup.transient(self)
        popup.grab_set()
        popup.configure(fg_color="#0f172a")
        pw, ph = 500, 540
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        popup.geometry(f"{pw}x{ph}+{(sw-pw)//2}+{(sh-ph)//2}")
        popup.resizable(False, False)

        # ── Header ──
        hdr_color = "#14532d" if (online and not has_update) else ("#1e3a5f" if has_update else "#3b1f00")
        header = ctk.CTkFrame(popup, fg_color=hdr_color, corner_radius=0)
        header.pack(fill="x")

        if not online:
            icon, title, subtitle = "⚠️", "Server Unreachable", "Could not connect to the update server"
            hdr_text_color = "#fbbf24"
        elif has_update:
            icon, title, subtitle = "🚀", f"Update Available — v{latest_ver}", "A new version of Nexus Sync is ready"
            hdr_text_color = "#60a5fa"
        else:
            icon, title, subtitle = "✅", "You're Up to Date!", f"Nexus Sync v{current_ver} is the latest version"
            hdr_text_color = "#4ade80"

        ctk.CTkLabel(header, text=icon, font=("Segoe UI", 32)).pack(pady=(18, 0))
        ctk.CTkLabel(header, text=title, font=("Segoe UI", 20, "bold"), text_color=hdr_text_color).pack(pady=(4, 2))
        ctk.CTkLabel(header, text=subtitle, font=("Segoe UI", 11), text_color="#94a3b8").pack(pady=(0, 14))

        # ── Version badge row ──
        badge_frame = ctk.CTkFrame(popup, fg_color="#1e293b", corner_radius=8)
        badge_frame.pack(fill="x", padx=20, pady=12)
        left = ctk.CTkFrame(badge_frame, fg_color="transparent")
        left.pack(side="left", padx=20, pady=10)
        ctk.CTkLabel(left, text="INSTALLED", font=("Segoe UI", 9, "bold"), text_color="#64748b").pack(anchor="w")
        ctk.CTkLabel(left, text=f"v{current_ver}", font=("Segoe UI", 20, "bold"), text_color="#e2e8f0").pack(anchor="w")
        if online:
            right = ctk.CTkFrame(badge_frame, fg_color="transparent")
            right.pack(side="right", padx=20, pady=10)
            ctk.CTkLabel(right, text="LATEST", font=("Segoe UI", 9, "bold"), text_color="#64748b").pack(anchor="e")
            color = "#4ade80" if not has_update else "#60a5fa"
            ctk.CTkLabel(right, text=f"v{latest_ver}", font=("Segoe UI", 20, "bold"), text_color=color).pack(anchor="e")

        # ── What's New list ──
        ctk.CTkLabel(popup, text="📌  WHAT'S IN v15.9", font=("Segoe UI", 11, "bold"),
                     text_color="#94a3b8").pack(anchor="w", padx=24, pady=(4, 0))
        scroll = ctk.CTkScrollableFrame(popup, fg_color="transparent", height=190)
        scroll.pack(fill="x", padx=20, pady=(4, 0))

        features = [
            ("💬", "Command Chat Console — control machines via an interactive admin chat"),
            ("📊", "Historical Viewer Fixes — resolved hourly scheme metrics display problems"),
            ("🎯", "Symmetric Dashboard — aligned SCADA count cards and JJM boxes neatly"),
            ("🔧", "Notebook Sr. No. — added sequential serial numbers to operator list"),
            ("📈", "Live & Disconnected Trends — performance graph now shows proper data curves"),
            ("🛡", "Robust Version Comparison — alphanumeric version-checks prevent runtime errors"),
        ]
        for icon_f, text_f in features:
            row = ctk.CTkFrame(scroll, fg_color="#1e293b", corner_radius=8)
            row.pack(fill="x", pady=3)
            ctk.CTkLabel(row, text=icon_f, font=("Segoe UI", 14), width=28).pack(side="left", padx=(10, 4), pady=8)
            ctk.CTkLabel(row, text=text_f, font=("Segoe UI", 11), text_color="#cbd5e1",
                         wraplength=380, justify="left").pack(side="left", padx=4, pady=8)

        # ── Action buttons ──
        btn_frame = ctk.CTkFrame(popup, fg_color="transparent")
        btn_frame.pack(fill="x", padx=20, pady=12)

        if has_update:
            def _start_download():
                popup.destroy()
                self.show_download_progress_popup(latest_ver)
            dl_btn = ctk.CTkButton(btn_frame, text="⬇ Download & Install",
                font=("Segoe UI", 13, "bold"), height=44, fg_color="#3b82f6",
                hover_color="#2563eb", command=_start_download)
            dl_btn.pack(fill="x", pady=(0, 6))

        close_text = "Close" if not has_update else "Later"
        ctk.CTkButton(btn_frame, text=close_text,
            font=("Segoe UI", 12), height=36,
            fg_color="transparent", border_width=1, border_color=CLR_BORDER,
            text_color=CLR_DIM, command=popup.destroy).pack(fill="x")

    def _select_workspace_folder(self, force_prompt=False):
        """Pick a base folder. Auto-selects if config exists unless force_prompt is True."""
        config_path = os.path.join(_BASE_DIR, ".nexus_workspace_path")
        last_dir = None
        if os.path.exists(config_path):
            with open(config_path, "r") as fp:
                last_dir = fp.read().strip() or None

        if not force_prompt and last_dir and os.path.exists(last_dir):
            chosen = last_dir
        else:
            self.safe_log_update("[SYS] Requesting workspace folder selection...")
            self.update()
            chosen = filedialog.askdirectory(
                title="Select Base Workspace Folder for NEXUS SYNC Data",
                initialdir=last_dir or os.path.expanduser("~"),
                mustexist=True,
            )

        if not chosen:
            if last_dir: 
                chosen = last_dir 
            else:
                self.safe_log_update("[SYS] No folder chosen — using default workspace.")
                chosen = os.path.join(_BASE_DIR, "JJM_Daily_Data")

        # Persist the base folder choice
        with open(config_path, "w") as fp:
            fp.write(chosen)

        self.workspace_base = chosen
        dated_folder = os.path.join(chosen, self.today_str)
        os.makedirs(dated_folder, exist_ok=True)
        return dated_folder

    def manual_change_workspace(self):
        new_folder = self._select_workspace_folder(force_prompt=True)
        if new_folder:
            self.watch_folder = new_folder
            self.safe_log_update(f"[SYS] Workspace switched: {self.watch_folder}")
            self.rebuild_history_log()
            self.refresh_historical_dates()
            # Run a fresh analysis on the new folder context
            files = glob.glob(os.path.join(self.watch_folder, '*.xlsx'))
            raw_files = [f for f in files if not os.path.basename(f).startswith("Final_Daily_Report")]
            if raw_files:
                self.analyze_data(max(raw_files, key=os.path.getctime))

    def manual_open_chrome_profile(self):
        """Launches a visible Chrome window using the client's WhatsApp profile and keeps it open."""
        def run_chrome():
            with self.browser_lock:
                self.safe_log_update("\n--- 🌐 LAUNCHING CHROME PROFILE ---")
                self.safe_log_update("[SYS] Opening Chrome with your WhatsApp profile. Please do not run broadcasts or pulls until you close this browser window.")
                driver = None
                try:
                    driver = self._launch_chrome_driver(is_download=False)
                    driver.get("https://web.whatsapp.com")
                    self.safe_log_update("[SYS] Chrome is open. Close the Chrome window when you are finished.")
                    
                    while True:
                        try:
                            # Ping window handles to check if closed by user
                            _ = driver.window_handles
                            time.sleep(1)
                        except Exception:
                            break
                except Exception as e:
                    self.safe_log_update(f"[SYS] ❌ Failed to open Chrome: {e}")
                finally:
                    if driver:
                        try:
                            driver.quit()
                        except: pass
                    self.safe_log_update("[SYS] Chrome session closed. Control returned to Nexus.")
        
        threading.Thread(target=run_chrome, daemon=True).start()

    def _periodic_update_check(self):
        """Run OTA update check at startup and then every 2 hours throughout the day."""
        time.sleep(5)
        while True:
            self.check_for_updates()
            time.sleep(2 * 60 * 60)  # 2 hours

    def _show_update_banner(self):
        """Show the orange update-ready banner in the sidebar."""
        try:
            self.update_banner.pack(side="bottom", fill="x", padx=12, pady=(0, 4), before=self.sidebar.winfo_children()[-1])
        except Exception:
            pass

    def _restart_app(self):
        """Restart the application immediately (applies staged update if present)."""
        import subprocess
        import shutil
        current_exe = sys.executable if getattr(sys, 'frozen', False) else sys.executable
        update_path = getattr(self, '_update_pending_path', None)
        pending_filename = getattr(self, '_update_pending_filename', None)

        # Prepare clean environment for the new PyInstaller process
        env = os.environ.copy()
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        env.pop("NEXUS_PATCH_ACTIVE", None)
        
        # Remove all PyInstaller-specific environment variables to force
        # the new subprocess to perform a clean boot and extract its files.
        for key in list(env.keys()):
            if key.upper().startswith("_MEIPASS") or key.upper().startswith("_PYI_"):
                try:
                    del env[key]
                except:
                    pass

        if update_path and os.path.exists(update_path) and pending_filename:
            current_exe_path = sys.executable if getattr(sys, 'frozen', False) else None
            if current_exe_path and current_exe_path.endswith(".exe"):
                current_dir = os.path.dirname(current_exe_path)
                new_exe_path = os.path.join(current_dir, pending_filename)
                
                try:
                    # Copy the new executable to its versioned name in the target directory
                    shutil.copy2(update_path, new_exe_path)
                    
                    # Launch the new versioned EXE and kill this old process
                    subprocess.Popen([new_exe_path] + sys.argv,
                                     creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                                     close_fds=True,
                                     env=env)
                    os._exit(0)
                except Exception as e:
                    self.safe_log_update(f"[OTA] ⚠️ Restart fail (Privilege/Copy Error): {e}")
            
            # Fallback if uncompiled
            subprocess.Popen([current_exe] + sys.argv,
                creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                env=env)
            os._exit(0)
        else:
            # No update — just restart the current exe
            subprocess.Popen([current_exe] + sys.argv,
                creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                env=env)
            os._exit(0)

    def check_for_updates(self, progress_callback=None):
        try:
            self.safe_log_update("[SYS] Checking Control Tower for updates...")
            resp = requests.get("http://devash.in/api/update_check", timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                latest_ver = data.get("latest_version", "0.0")
                current_ver = CLIENT_VERSION
                if is_newer_version(latest_ver, current_ver):
                    import hashlib, zipfile
                    patch_url_path = data.get("patch_url", "")
                    patch_sha = data.get("patch_sha256", "")
                    srv_runtime = data.get("base_runtime", "")

                    # ── FAST PATH: ~200 KB App Patch Zip (when base EXE runtime matches) ──
                    if patch_url_path and srv_runtime == BASE_RUNTIME_VER and getattr(sys, 'frozen', False):
                        try:
                            self.safe_log_update(f"[OTA] Patch available: v{latest_ver} (~200 KB). Downloading...")
                            p_resp = requests.get(f"http://devash.in{patch_url_path}", stream=True, timeout=30)
                            if p_resp.status_code == 200:
                                p_total = int(p_resp.headers.get("content-length", 0))
                                p_zip = os.path.join(_BASE_DIR, "app_patch_download.zip")
                                p_dl = 0
                                with open(p_zip, "wb") as pf:
                                    for chunk in p_resp.iter_content(chunk_size=16384):
                                        if not chunk:
                                            break
                                        pf.write(chunk)
                                        p_dl += len(chunk)
                                        if progress_callback:
                                            progress_callback("progress", (p_dl, p_total or p_dl))

                                # Verify patch zip SHA-256
                                if patch_sha:
                                    zh = hashlib.sha256()
                                    with open(p_zip, "rb") as zf_check:
                                        for blk in iter(lambda: zf_check.read(65536), b""):
                                            zh.update(blk)
                                    if zh.hexdigest().lower() != patch_sha.lower():
                                        raise ValueError("Patch zip SHA-256 mismatch")

                                os.makedirs(_PATCH_DIR, exist_ok=True)
                                with zipfile.ZipFile(p_zip, "r") as zf:
                                    zf.extractall(_PATCH_DIR)
                                try:
                                    os.remove(p_zip)
                                except Exception:
                                    pass

                                patched_py = os.path.join(_PATCH_DIR, "NexusSyncPro_Advanced.py")
                                if not os.path.exists(patched_py):
                                    raise FileNotFoundError("Patched main script missing in zip")

                                py_h = hashlib.sha256()
                                with open(patched_py, "rb") as pyf:
                                    for blk in iter(lambda: pyf.read(65536), b""):
                                        py_h.update(blk)

                                meta = {
                                    "version": latest_ver,
                                    "base_runtime": BASE_RUNTIME_VER,
                                    "py_sha256": py_h.hexdigest(),
                                }
                                with open(_PATCH_META_FILE, "w", encoding="utf-8") as mf:
                                    json.dump(meta, mf, indent=2)

                                self._update_pending_path = "PATCH_READY"
                                self._update_pending_filename = None
                                self.safe_log_update(f"[OTA] ✅ Patch v{latest_ver} applied ({max(1, p_dl // 1024)} KB). Restart to activate.")
                                self.after(0, self._show_update_banner)
                                if progress_callback:
                                    progress_callback("complete", p_dl)
                                return
                        except Exception as pe:
                            self.safe_log_update(f"[OTA] Patch skipped ({pe}), falling back to full EXE...")

                    # ── FULL EXE PATH (with Range-header resume retry on slow connections) ──
                    self.safe_log_update(f"[OTA] Update available: v{latest_ver}. Initiating download...")
                    dl_url_path = data.get('download_url', '')
                    dl_url = f"http://devash.in{dl_url_path}"
                    
                    # Store the target versioned filename for update placement
                    pending_filename = os.path.basename(dl_url_path) if dl_url_path else f"Ashish_Kumar_NexusSyncPro_v{latest_ver}.exe"
                    self._update_pending_filename = pending_filename
                    
                    new_file = os.path.join(_BASE_DIR, "NexusSyncPro_Update.exe")
                    if os.path.exists(new_file):
                        try:
                            os.remove(new_file)
                        except Exception:
                            pass

                    total_size = 0
                    downloaded_size = 0
                    chunk_size = 65536 # 64KB
                    max_attempts = 5
                    for attempt in range(1, max_attempts + 1):
                        headers = {"Range": f"bytes={downloaded_size}-"} if downloaded_size > 0 else {}
                        response = requests.get(dl_url, headers=headers, stream=True, timeout=60)
                        if response.status_code not in (200, 206):
                            if attempt == max_attempts:
                                self.safe_log_update(f"[OTA] ⚠️ Update download failed (HTTP {response.status_code}).")
                                if progress_callback:
                                    progress_callback("error", f"HTTP {response.status_code}")
                                return
                            time.sleep(2)
                            continue

                        if response.status_code == 200:
                            downloaded_size = 0
                            total_size = int(response.headers.get('content-length', 0))
                        elif not total_size:
                            cr = response.headers.get('content-range', '')
                            if '/' in cr:
                                try:
                                    total_size = int(cr.split('/')[-1])
                                except Exception:
                                    pass

                        mode = "ab" if response.status_code == 206 and downloaded_size > 0 else "wb"
                        try:
                            with open(new_file, mode) as f:
                                for chunk in response.iter_content(chunk_size=chunk_size):
                                    if not chunk:
                                        break
                                    f.write(chunk)
                                    downloaded_size += len(chunk)
                                    if progress_callback:
                                        progress_callback("progress", (downloaded_size, total_size))
                            if total_size == 0 or downloaded_size >= total_size:
                                break
                        except Exception as dl_err:
                            self.safe_log_update(f"[OTA] Download interrupted (attempt {attempt}/{max_attempts}): {dl_err}")
                            if attempt == max_attempts:
                                raise
                            time.sleep(2)
                    
                    # Validate: check PE MZ headers
                    if os.path.exists(new_file) and os.path.getsize(new_file) > 1024:
                        with open(new_file, "rb") as f_check:
                            magic = f_check.read(2)
                        if magic != b'MZ':
                            self.safe_log_update("[OTA] ⚠️ Downloaded file is not a valid Windows executable. Skipping.")
                            try:
                                os.remove(new_file)
                            except: pass
                            if progress_callback:
                                progress_callback("error", "Invalid PE executable magic bytes")
                            return
                        
                        # Validate SHA-256 if provided by server
                        server_sha = data.get("sha256", "")
                        if server_sha:
                            import hashlib
                            sha256_hash = hashlib.sha256()
                            with open(new_file, "rb") as f_hash:
                                for byte_block in iter(lambda: f_hash.read(4096), b""):
                                    sha256_hash.update(byte_block)
                            calc_sha = sha256_hash.hexdigest()
                            if calc_sha.lower() != server_sha.lower():
                                self.safe_log_update(f"[OTA] ⚠️ Checksum mismatch! Expected: {server_sha}, Got: {calc_sha}")
                                try:
                                    os.remove(new_file)
                                except: pass
                                if progress_callback:
                                    progress_callback("error", "Checksum verification failed")
                                return
                            else:
                                self.safe_log_update("[OTA] SHA-256 Checksum verified successfully.")
                        
                        self._update_pending_path = new_file
                        self.safe_log_update(f"[OTA] Update v{latest_ver} downloaded successfully ({downloaded_size//1024//1024} MB). Ready to install.")
                        self.after(0, self._show_update_banner)
                        if progress_callback:
                            progress_callback("complete", downloaded_size)
                    else:
                        if progress_callback:
                            progress_callback("error", "Downloaded file empty or truncated")
                else:
                    self.safe_log_update("[SYS] Application is up to date.")
                    if progress_callback:
                        progress_callback("up_to_date", None)
            else:
                self.safe_log_update("[SYS] Control Tower returned non-200. Running locally.")
                if progress_callback:
                    progress_callback("error", "Control Tower update response error")
        except Exception as e:
            self.safe_log_update(f"[SYS] Update error: {e}")
            if progress_callback:
                progress_callback("error", str(e))

    def show_download_progress_popup(self, latest_ver):
        """Show a premium download progress meter and installation status dialog."""
        popup = ctk.CTkToplevel(self)
        popup.title("Downloading Software Update")
        popup.transient(self)
        popup.grab_set()
        popup.configure(fg_color="#0f172a")
        
        pw, ph = 460, 360
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        popup.geometry(f"{pw}x{ph}+{(sw-pw)//2}+{(sh-ph)//2}")
        popup.resizable(False, False)
        
        # Header Frame
        header = ctk.CTkFrame(popup, fg_color="#1e293b", corner_radius=0)
        header.pack(fill="x")
        
        ctk.CTkLabel(header, text="⬇️", font=("Segoe UI", 36)).pack(pady=(16, 0))
        title_lbl = ctk.CTkLabel(header, text=f"Downloading Update v{latest_ver}", font=("Segoe UI", 18, "bold"), text_color="#60a5fa")
        title_lbl.pack(pady=(4, 2))
        subtitle_lbl = ctk.CTkLabel(header, text="Please wait while the update package is retrieved...", font=("Segoe UI", 11), text_color="#94a3b8")
        subtitle_lbl.pack(pady=(0, 14))
        
        # Progress Bar and Info
        info_frame = ctk.CTkFrame(popup, fg_color="transparent")
        info_frame.pack(fill="x", padx=30, pady=20)
        
        progress_bar = ctk.CTkProgressBar(info_frame, fg_color="#1e293b", progress_color="#0ea5e9", height=12)
        progress_bar.set(0.0)
        progress_bar.pack(fill="x", pady=(0, 6))
        
        stats_lbl = ctk.CTkLabel(info_frame, text="Starting download...", font=("Segoe UI", 12), text_color="#cbd5e1")
        stats_lbl.pack(anchor="w")
        
        status_lbl = ctk.CTkLabel(info_frame, text="Status: Connecting to Control Tower...", font=("Segoe UI", 11, "italic"), text_color="#94a3b8")
        status_lbl.pack(anchor="w", pady=(8, 0))
        
        # Bottom controls frame
        ctrl_frame = ctk.CTkFrame(popup, fg_color="transparent")
        ctrl_frame.pack(fill="x", side="bottom", padx=30, pady=20)
        
        action_btn = ctk.CTkButton(ctrl_frame, text="Later (Background)", font=("Segoe UI", 12, "bold"), height=38,
                                   fg_color="transparent", border_width=1, border_color=CLR_BORDER, text_color=CLR_DIM,
                                   command=popup.destroy)
        action_btn.pack(fill="x")
        
        def progress_callback(status, detail):
            if status == "progress":
                downloaded, total = detail
                percent = (downloaded / total) if total > 0 else 0
                mb_downloaded = downloaded / (1024 * 1024)
                mb_total = total / (1024 * 1024)
                
                self.after(0, lambda: progress_bar.set(percent))
                self.after(0, lambda: stats_lbl.configure(text=f"Downloaded: {mb_downloaded:.1f} MB / {mb_total:.1f} MB ({percent*100:.0f}%)"))
                self.after(0, lambda: status_lbl.configure(text="Status: Downloading files..."))
            
            elif status == "complete":
                mb_downloaded = detail / (1024 * 1024)
                self.after(0, lambda: progress_bar.set(1.0))
                self.after(0, lambda: progress_bar.configure(progress_color="#10b981"))
                self.after(0, lambda: title_lbl.configure(text="Update Ready to Install!", text_color="#4ade80"))
                self.after(0, lambda: subtitle_lbl.configure(text=f"v{latest_ver} downloaded and verified successfully."))
                self.after(0, lambda: stats_lbl.configure(text=f"Verification complete: {mb_downloaded:.1f} MB received."))
                self.after(0, lambda: status_lbl.configure(text="Status: Ready to install. Application restart required."))
                
                def trigger_restart():
                    popup.destroy()
                    self._restart_app()
                
                self.after(0, lambda: action_btn.configure(
                    text="🔄 Restart & Install Now",
                    fg_color="#10b981",
                    hover_color="#059669",
                    text_color="#ffffff",
                    border_width=0,
                    command=trigger_restart
                ))
            
            elif status == "error":
                self.after(0, lambda: title_lbl.configure(text="Download Failed", text_color="#ef4444"))
                self.after(0, lambda: subtitle_lbl.configure(text="An error occurred during update download."))
                self.after(0, lambda: status_lbl.configure(text=f"Error: {detail}"))
                self.after(0, lambda: action_btn.configure(text="Close", command=popup.destroy))
            
            elif status == "up_to_date":
                self.after(0, lambda: title_lbl.configure(text="Already Up to Date", text_color="#4ade80"))
                self.after(0, lambda: subtitle_lbl.configure(text="You are already running the latest version."))
                self.after(0, lambda: status_lbl.configure(text="Status: No action required."))
                self.after(0, lambda: action_btn.configure(text="Close", command=popup.destroy))
        
        threading.Thread(target=self.check_for_updates, args=(progress_callback,), daemon=True).start()

    def trigger_force_update(self):
        """Called when FORCE_UPDATE command is received. Resolves latest version and shows progress UI."""
        def run_force():
            try:
                resp = requests.get("http://devash.in/api/update_check", timeout=5)
                if resp.status_code == 200:
                    data = resp.json()
                    latest_ver = data.get("latest_version", "0.0")
                    current_ver = CLIENT_VERSION
                    if is_newer_version(latest_ver, current_ver):
                        self.safe_log_update(f"[REMOTE] Update v{latest_ver} available. Opening progress UI...")
                        self.after(0, lambda: self.show_download_progress_popup(latest_ver))
                    else:
                        self.safe_log_update("[REMOTE] Force update received, but app is already at the latest version.")
                else:
                    self.safe_log_update("[REMOTE] Force update failed: Control Tower update check failed.")
            except Exception as e:
                self.safe_log_update(f"[REMOTE] Force update check failed: {e}")
        
        threading.Thread(target=run_force, daemon=True).start()

    def _register_startup(self):
        """Register the app in the Windows Registry (Boot) AND Task Scheduler (8 AM Daily)."""
        app_path = sys.executable if getattr(sys, 'frozen', False) else os.path.abspath(__file__)
        if not app_path.endswith(".exe"):
            return # Skip if not compiled

        # 1. Windows startup registry (for boot)
        try:
            key = reg.HKEY_CURRENT_USER
            sub_key = r"Software\Microsoft\Windows\CurrentVersion\Run"
            with reg.OpenKey(key, sub_key, 0, reg.KEY_ALL_ACCESS) as registry_key:
                reg.SetValueEx(registry_key, "NexusSyncPro", 0, reg.REG_SZ, f'"{app_path}"')
            self.safe_log_update("[SYS] Configured automatic startup on Windows boot.")
        except Exception as e:
            self.safe_log_update(f"[SYS] ⚠️ Registry startup fail: {str(e)}")

        # 2. Windows Task Scheduler (for 8 AM Daily Re-open)
        try:
            # We use standard user privileges (/rl limited) to ensure no Admin popups
            cmd = f'schtasks /create /tn "NexusSyncPro_DailyOpen" /tr "\\"{app_path}\\"" /sc daily /st 08:00 /f'
            os.system(cmd)
            self.safe_log_update("[SYS] Configured Daily Re-open Task for 08:00 AM (Standard User).")
        except Exception as e:
            self.safe_log_update(f"[SYS] ⚠️ Task Scheduler fail: {str(e)}")

    def _remote_command_listener(self):
        """Polls the cloud server for commands issued by the Admin."""
        import time, requests
        hwid = self._get_hwid()
        while True:
            try:
                r = requests.get(f"http://devash.in/api/poll_commands?hwid={hwid}&version={CLIENT_VERSION}", timeout=5)
                if r.status_code == 200:
                    commands = r.json()
                    for cmd in commands:
                        c_id = cmd["id"]
                        c_text = cmd["command"]
                        self.safe_log_update(f"[REMOTE] Received cloud command: {c_text}")
                        
                        if c_text == "PULL_DATA":
                            self.trigger_manual_pull()
                        elif c_text == "PULL_JJM":
                            self.trigger_manual_jjm_pull()
                        elif c_text == "BROADCAST":
                            self.trigger_manual_send()
                        elif c_text == "FORCE_UPDATE":
                            self.safe_log_update("[REMOTE] Force Update command received. Triggering update manager UI...")
                            self.trigger_force_update()
                            
                        # Acknowledge execution so it's removed from queue
                        requests.post("http://devash.in/api/ack_command", json={"command_id": c_id}, timeout=5)
            except Exception:
                pass # Fail silently if server is offline
            time.sleep(15)

    def auto_close_app(self):
        """End of day clean shutdown. Applies any pending OTA update before exiting."""
        self.safe_log_update("\n[SYS] 7:00 PM REACHED. System performing scheduled shutdown...")
        self.update()

        # ── OTA AUTO-SWAP: If an update was downloaded today, apply it now ──
        update_path = getattr(self, '_update_pending_path', None)
        pending_filename = getattr(self, '_update_pending_filename', None)
        if update_path and os.path.exists(update_path) and pending_filename:
            try:
                current_exe = sys.executable if getattr(sys, 'frozen', False) else None
                if current_exe and current_exe.endswith(".exe"):
                    self.safe_log_update("[OTA] Staging overnight update swap...")
                    current_dir = os.path.dirname(current_exe)
                    new_exe_path = os.path.join(current_dir, pending_filename)
                    bat_path = os.path.join(_BASE_DIR, "nexus_updater.bat")
                    bat_content = f"""@echo off
:: Nexus Auto-Updater - Runs after app closes at 7 PM
ping -n 4 127.0.0.1 > nul
copy /Y "{update_path}" "{new_exe_path}"
del "{update_path}"
del "{current_exe}"
schtasks /create /tn "NexusSyncPro_DailyOpen" /tr "\\"{new_exe_path}\\"" /sc daily /st 08:00 /f > nul
del "%~f0"
"""
                    with open(bat_path, 'w') as f:
                        f.write(bat_content)
                    # Launch the bat detached so it runs after this process exits
                    import subprocess
                    subprocess.Popen(
                        ['cmd', '/c', bat_path],
                        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                        close_fds=True
                    )
                    self.safe_log_update("[OTA] ✅ Auto-updater launched. New version will be ready at 8:00 AM.")
            except Exception as e:
                self.safe_log_update(f"[OTA] ⚠️ Update swap failed: {e}")

        time.sleep(2)
        os._exit(0)

    def on_closing(self):
        """Handle window close event manually. Silently applies any pending update before exiting."""
        update_path = getattr(self, '_update_pending_path', None)
        pending_filename = getattr(self, '_update_pending_filename', None)
        if update_path and os.path.exists(update_path) and pending_filename:
            try:
                current_exe = sys.executable if getattr(sys, 'frozen', False) else None
                if current_exe and current_exe.endswith(".exe"):
                    current_dir = os.path.dirname(current_exe)
                    new_exe_path = os.path.join(current_dir, pending_filename)
                    bat_path = os.path.join(_BASE_DIR, "nexus_updater.bat")
                    bat_content = f"""@echo off
ping -n 3 127.0.0.1 > nul
copy /Y "{update_path}" "{new_exe_path}"
del "{update_path}"
del "{current_exe}"
schtasks /create /tn "NexusSyncPro_DailyOpen" /tr "\\"{new_exe_path}\\"" /sc daily /st 08:00 /f > nul
del "%~f0"
"""
                    with open(bat_path, 'w') as f:
                        f.write(bat_content)
                    import subprocess
                    subprocess.Popen(
                        ['cmd', '/c', bat_path],
                        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                        close_fds=True
                    )
            except Exception:
                pass
        self.destroy()

    def setup_ui(self):
        # --- SIDEBAR ---
        self.sidebar = ctk.CTkFrame(self, fg_color=CLR_SIDEBAR, width=260, corner_radius=0)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        
        # Scrollable area for sidebar content
        self.sidebar_scroll = ctk.CTkScrollableFrame(self.sidebar, fg_color="transparent", corner_radius=0, label_text="")
        self.sidebar_scroll.pack(fill="both", expand=True)
        
        # NCC branding logo display
        logo_path = os.path.join(_BASE_DIR, "ncc_logo.png")
        if not os.path.exists(logo_path):
            self.generate_ncc_logo(logo_path)
            
        if os.path.exists(logo_path):
            try:
                pil_logo = Image.open(logo_path)
                self.sidebar_logo_img = ctk.CTkImage(light_image=pil_logo, dark_image=pil_logo, size=(100, 100))
                self.sidebar_logo_lbl = ctk.CTkLabel(self.sidebar_scroll, image=self.sidebar_logo_img, text="")
                self.sidebar_logo_lbl.pack(pady=(20, 10))
            except Exception as e:
                print("Failed to load logo image:", e)
                
        ctk.CTkLabel(self.sidebar_scroll, text="NEXUS SYNC", font=("Segoe UI", 24, "bold"), text_color=CLR_CYAN).pack(pady=(10, 5))
        ctk.CTkLabel(self.sidebar_scroll, text=f"PRODUCTION BUILD v{CLIENT_VERSION}", font=("Segoe UI", 9, "bold"), text_color=CLR_GOLD).pack(pady=(0, 20))

        ctrl_frame = ctk.CTkFrame(self.sidebar_scroll, fg_color="transparent")
        ctrl_frame.pack(fill="x", padx=20, pady=10)
        
        self.service_switch = ctk.CTkSwitch(self.sidebar_scroll, text="AUTO-PILOT MODE", variable=self.service_active, font=("Segoe UI", 12, "bold"), fg_color=CLR_DIM, progress_color=CLR_GREEN, command=self.on_autopilot_toggle)
        self.service_switch.pack(pady=(0, 20))

        self.pull_btn = ctk.CTkButton(ctrl_frame, text="📥 PULL NEW DATA", fg_color="#f1f5f9", hover_color="#e2e8f0", 
                                     border_width=1, border_color=CLR_CYAN, text_color=CLR_CYAN, font=("Segoe UI", 13, "bold"), height=40, command=self.trigger_manual_pull)
        self.pull_btn.pack(fill="x", pady=5)
        
        self.pull_jjm_btn = ctk.CTkButton(ctrl_frame, text="💧 PULL JJM DATA", fg_color="#f1f5f9", hover_color="#e2e8f0", 
                                     border_width=1, border_color=CLR_CYAN, text_color=CLR_CYAN, font=("Segoe UI", 13, "bold"), height=40, command=self.trigger_manual_jjm_pull)
        self.pull_jjm_btn.pack(fill="x", pady=5)
        
        self.send_btn = ctk.CTkButton(ctrl_frame, text="📤 BROADCAST REPORT", fg_color=CLR_GREEN, hover_color="#059669", 
                                     text_color="#ffffff", font=("Segoe UI", 13, "bold"), height=40, command=self.trigger_manual_send)
        self.send_btn.pack(fill="x", pady=5)

        self.report_btn = ctk.CTkButton(ctrl_frame, text="📊 GENERATE DAILY REPORT", fg_color=CLR_GOLD, hover_color="#d97706", 
                                     text_color="#ffffff", font=("Segoe UI", 13, "bold"), height=40, command=self.generate_final_report)
        self.report_btn.pack(fill="x", pady=5)

        self.ws_btn = ctk.CTkButton(ctrl_frame, text="📁 CHANGE WORKSPACE", fg_color="transparent", border_width=1, border_color=CLR_BORDER,
                                     text_color=CLR_TEXT, font=("Segoe UI", 13, "bold"), height=40, command=self.manual_change_workspace)
        self.ws_btn.pack(fill="x", pady=5)

        # Theme Selector removed

        # Hidden Chrome Button: Personal WhatsApp access protected.
        # Trigger manually using double-click on version/dev credits in sidebar OR Ctrl+Shift+W shortcut.


        ctk.CTkFrame(self.sidebar_scroll, fg_color=CLR_BORDER, height=2).pack(fill="x", padx=30, pady=20)

        ctk.CTkLabel(self.sidebar_scroll, text="📒 CONTACT BOOK", font=("Segoe UI", 10, "bold"), text_color=CLR_CYAN).pack(anchor="w", padx=30, pady=(0, 6))

        cb_frame = ctk.CTkFrame(self.sidebar_scroll, fg_color="transparent")
        cb_frame.pack(fill="x", padx=20)
        ctk.CTkLabel(cb_frame, text="Name", font=("Segoe UI", 10), text_color="#9599a1").pack(anchor="w")
        self.contact_name_entry = ctk.CTkEntry(cb_frame, placeholder_text="e.g. Gopi Sir", height=34, fg_color=CLR_BG, border_color=CLR_BORDER)
        self.contact_name_entry.pack(fill="x", pady=(2, 6))
        ctk.CTkLabel(cb_frame, text="Phone (with country code)", font=("Segoe UI", 10), text_color="#9599a1").pack(anchor="w")
        self.contact_phone_entry = ctk.CTkEntry(cb_frame, placeholder_text="e.g. 919951092727", height=34, fg_color=CLR_BG, border_color=CLR_BORDER)
        self.contact_phone_entry.pack(fill="x", pady=(2, 8))
        ctk.CTkButton(cb_frame, text="+ Add Contact", command=self.add_contact,
                      fg_color="transparent", border_width=1, border_color=CLR_BORDER,
                      font=("Segoe UI", 12, "bold"), height=34).pack(fill="x")

        listbox_frame = ctk.CTkFrame(self.sidebar_scroll, fg_color="transparent")
        listbox_frame.pack(fill="both", expand=True, padx=25, pady=10)

        self.contact_listbox = tk.Listbox(listbox_frame, bg=CLR_BG, fg=CLR_TEXT, borderwidth=0,
                                          highlightthickness=0, font=("Segoe UI", 11),
                                          selectbackground=CLR_CYAN, selectforeground=CLR_BG)
        self.contact_listbox.pack(side="left", fill="both", expand=True)

        list_scroll = ctk.CTkScrollbar(listbox_frame, orientation="vertical", command=self.contact_listbox.yview)
        list_scroll.pack(side="right", fill="y")
        self.contact_listbox.configure(yscrollcommand=list_scroll.set)

        self.refresh_contact_ui()
        ctk.CTkButton(self.sidebar_scroll, text="🗑 Remove Selected", text_color="#ff4d4d",
                      fg_color="transparent", command=self.remove_contact).pack(pady=(0, 10))

        # ── UPDATE READY BANNER (hidden until update is staged) ──
        self.update_banner = ctk.CTkFrame(self.sidebar, fg_color="#92400e", corner_radius=8)
        # Not packed yet — shown dynamically when update is ready
        self.update_banner_label = ctk.CTkLabel(
            self.update_banner,
            text="📦 Update Ready!",
            font=("Segoe UI", 10, "bold"), text_color="#fef3c7"
        )
        self.update_banner_label.pack(pady=(6, 0))
        ctk.CTkLabel(
            self.update_banner,
            text="Applies tonight at 7 PM",
            font=("Segoe UI", 9), text_color="#fde68a"
        ).pack(pady=(0, 4))
        ctk.CTkButton(
            self.update_banner,
            text="⏰ Restart Now to Apply",
            font=("Segoe UI", 10, "bold"),
            fg_color="#d97706", hover_color="#b45309",
            text_color="#ffffff", height=30,
            command=self._restart_app
        ).pack(fill="x", padx=8, pady=(0, 8))

        # ── BOTTOM BUTTONS (Check Updates + Restart) ──
        bottom_btns = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        bottom_btns.pack(side="bottom", fill="x", padx=20, pady=(0, 6))

        ctk.CTkButton(
            bottom_btns,
            text="🔄 Check Updates",
            font=("Segoe UI", 10, "bold"),
            fg_color="transparent", border_width=1, border_color=CLR_BORDER,
            text_color=CLR_DIM, height=30,
            command=lambda: threading.Thread(target=self.manual_check_updates, daemon=True).start()
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))

        ctk.CTkButton(
            bottom_btns,
            text="↻",
            font=("Segoe UI", 13, "bold"),
            fg_color="transparent", border_width=1, border_color=CLR_BORDER,
            text_color=CLR_DIM, height=30, width=36,
            command=self._restart_app
        ).pack(side="right")

        # ── DEVELOPER CREDIT (Double-Click Secret Shortcut to Open WhatsApp Chrome) ──
        dev_lbl = ctk.CTkLabel(self.sidebar, text="DEVELOPED BY: ASHISH KUMAR", font=("Segoe UI", 9, "italic"), text_color=CLR_DIM)
        dev_lbl.pack(side="bottom", pady=(10, 4))
        dev_lbl.bind("<Double-Button-1>", lambda e: self.manual_open_chrome_profile())

        ver_lbl = ctk.CTkLabel(self.sidebar, text=f"v{CLIENT_VERSION} • Enterprise Suite", font=("Segoe UI", 9), text_color=CLR_DIM)
        ver_lbl.pack(side="bottom", pady=(0, 0))
        ver_lbl.bind("<Double-Button-1>", lambda e: self.manual_open_chrome_profile())

        # Global Keyboard Shortcut: Ctrl + Shift + W to open WhatsApp Chrome
        self.bind_all("<Control-Shift-W>", lambda e: self.manual_open_chrome_profile())
        self.bind_all("<Control-plus>", lambda e: self._step_ui_scale(0.05))
        self.bind_all("<Control-equal>", lambda e: self._step_ui_scale(0.05))
        self.bind_all("<Control-minus>", lambda e: self._step_ui_scale(-0.05))
        self.bind_all("<Control-0>", lambda e: self._set_global_ui_scale(1.0))


        # --- MAIN TABVIEW ---
        self.main_tabs = ctk.CTkTabview(self, fg_color="transparent", command=self.on_tab_changed)
        self.main_tabs.pack(side="right", fill="both", expand=True, padx=20, pady=20)
        
        self.tab_dash = self.main_tabs.add("📊 SCADA DASHBOARD")
        self.tab_history = self.main_tabs.add("📂 HISTORICAL VIEWER")
        self.tab_notebook = self.main_tabs.add("📞 OPERATOR NOTEBOOK")
        self.tab_master5 = self.main_tabs.add("🗂️ MASTER SHEET")
        # Hidden in client build (can be reactivated for testing)
        # self.tab_charts = self.main_tabs.add("📈 PERFORMANCE CHARTS")
        
        self.init_notebook_tab()
        self.init_master5_tab()
        # self.init_charts_tab()

        
        # --- DASHBOARD TAB ---
        # Layout settings & Global UI Scale controls (top of dashboard tab)
        dash_header_row = ctk.CTkFrame(self.tab_dash, fg_color="transparent")
        dash_header_row.pack(fill="x", padx=8, pady=(4, 0))
        ctk.CTkButton(
            dash_header_row, text="\u2699\ufe0f  Layout Settings",
            font=("Segoe UI", 10, "bold"),
            fg_color="transparent", border_width=1, border_color=CLR_BORDER,
            text_color=CLR_DIM, hover_color=CLR_LOG_BG,
            height=26, width=130,
            command=self._open_layout_settings
        ).pack(side="right", padx=4)

        scale_box = ctk.CTkFrame(dash_header_row, fg_color="transparent")
        scale_box.pack(side="right", padx=(0, 8))

        self._dark_mode_var = tk.BooleanVar(value=(UI_THEME != "classic"))
        ctk.CTkSwitch(
            scale_box, text="🌙 Dark Mode", variable=self._dark_mode_var,
            font=("Segoe UI", 10, "bold"), text_color=CLR_DIM,
            progress_color=CLR_CYAN, width=40,
            command=self._toggle_dark_mode
        ).pack(side="left", padx=(0, 12))

        ctk.CTkLabel(scale_box, text="🔍 UI Scale:", font=("Segoe UI", 10, "bold"),
                     text_color=CLR_DIM).pack(side="left", padx=(0, 4))
        self._ui_scale_var = tk.StringVar(value=f"{int(round(getattr(self, '_ui_scale', 1.0) * 100))}%")
        self._ui_scale_menu = ctk.CTkOptionMenu(
            scale_box,
            values=["50%", "60%", "75%", "85%", "90%", "100%", "110%", "125%", "150%"],
            variable=self._ui_scale_var,
            width=82, height=26,
            font=("Segoe UI", 10, "bold"),
            fg_color=CLR_CARD, button_color=CLR_CYAN, button_hover_color="#0284c7",
            text_color=CLR_TEXT,
            command=lambda val: self._set_global_ui_scale(int(val.rstrip("%")) / 100.0)
        )
        self._ui_scale_menu.pack(side="left")

        self.display = ctk.CTkScrollableFrame(self.tab_dash, fg_color="transparent")
        self.display.pack(fill="both", expand=True)

        # Top Split Frame (Logs & History)
        self.top_split = ctk.CTkFrame(self.display, fg_color="transparent")
        self.top_split.pack(fill="x", pady=(0, 15))

        # Load layout config (heights/widths saved by user)
        _lc = self._get_layout_config()

        # 1. System Log Terminal
        self.log_container = ctk.CTkFrame(self.top_split, fg_color=CLR_CARD, border_width=1, border_color=CLR_BORDER,
                                           height=_lc["log_height"])
        self.log_container.pack(side="left", fill="both", expand=True, padx=(0, 10))
        self.log_container.pack_propagate(False)
        ctk.CTkLabel(self.log_container, text="\U0001f4e1 SYSTEM LOG ENGINE",
                     font=("Segoe UI", 11, "bold"), text_color=CLR_CYAN).pack(anchor="w", padx=15, pady=5)
        self.log_terminal = ctk.CTkTextbox(self.log_container, fg_color=CLR_LOG_BG, text_color=CLR_LOG_FG,
                                            font=("Consolas", 11))
        self.log_terminal.pack(fill="both", expand=True, padx=10, pady=10)

        # 2. Daily Mapping History Terminal
        self.history_container = ctk.CTkFrame(self.top_split, fg_color=CLR_CARD, border_width=1, border_color=CLR_BORDER,
                                               height=_lc["log_height"])
        self.history_container.pack(side="right", fill="both", expand=True, padx=(10, 0))
        self.history_container.pack_propagate(False)
        ctk.CTkLabel(self.history_container, text="\u23f1\ufe0f DAILY MAPPING HISTORY",
                     font=("Segoe UI", 11, "bold"), text_color=CLR_CYAN).pack(anchor="w", padx=15, pady=5)
        self.history_terminal = ctk.CTkTextbox(self.history_container, fg_color=CLR_LOG_BG, text_color=CLR_CYAN,
                                               font=("Consolas", 11))
        self.history_terminal.pack(fill="both", expand=True, padx=10, pady=10)

        # Bottom Split Frame (Metrics & WhatsApp)
        self.bottom_split = ctk.CTkFrame(self.display, fg_color="transparent")
        self.bottom_split.pack(fill="both", expand=True)

        # Left side: Metrics wrapper container
        self.metrics_wrapper = ctk.CTkFrame(self.bottom_split, fg_color="transparent")
        self.metrics_wrapper.pack(side="left", fill="both", expand=True, padx=(0, 10))

        # 1. JJM Portal Panel — Cyan accent theme
        # Outer wrapper with strong LEFT border accent (cyan) to visually identify JJM section
        self.jjm_outer = ctk.CTkFrame(self.metrics_wrapper,
                                       fg_color="#e0f7fa" if UI_THEME == "classic" else "#0d2333",
                                       border_width=0, corner_radius=10,
                                       height=_lc["jjm_height"])
        self.jjm_outer.pack(fill="x", expand=False, pady=(0, 12))
        self.jjm_outer.pack_propagate(False)

        # Left accent bar (thick cyan stripe)
        jjm_accent = ctk.CTkFrame(self.jjm_outer, fg_color=CLR_CYAN, width=5, corner_radius=10)
        jjm_accent.pack(side="left", fill="y", padx=(0, 0))
        jjm_accent.pack_propagate(False)

        self.jjm_panel = ctk.CTkFrame(self.jjm_outer, fg_color=CLR_CARD, border_width=1,
                                       border_color=CLR_CYAN, corner_radius=8)
        self.jjm_panel.pack(side="left", fill="both", expand=True)

        # Watermark label in the background corner
        self.jjm_watermark = ctk.CTkLabel(self.jjm_panel, text="JJM PORTAL",
                                           font=("Segoe UI", 36, "bold"), text_color=CLR_LOG_BG)
        self.jjm_watermark.place(relx=0.98, rely=0.08, anchor="ne")

        # Header row with title + badge
        jjm_header = ctk.CTkFrame(self.jjm_panel, fg_color="transparent")
        jjm_header.pack(fill="x", padx=15, pady=(8, 2))
        ctk.CTkLabel(jjm_header, text="\U0001f310 JJM PORTAL STATUS (PORTAL METRICS)",
                     font=("Segoe UI", 11, "bold"), text_color=CLR_CYAN).pack(side="left")
        ctk.CTkLabel(jjm_header, text=" JJM ",
                     font=("Segoe UI", 9, "bold"), text_color="#ffffff",
                     fg_color=CLR_CYAN, corner_radius=4, padx=6, pady=2).pack(side="right", padx=(0, 2))

        self.jjm_grid = ctk.CTkFrame(self.jjm_panel, fg_color="transparent")
        self.jjm_grid.pack(fill="both", expand=True, padx=10, pady=8)
        self.jjm_grid.columnconfigure((0, 1, 2), weight=1)
        self.jjm_grid.rowconfigure((0, 1), weight=1)

        # Row 0: TOTAL JJM | OFF-GRID | DISCONNECTED
        self.jjm_total_lbl = self._create_metric_card_grid(self.jjm_grid, "TOTAL JJM SCHEMES", "0", CLR_CYAN, 0, 0, command=lambda e: self.show_list_popup("JJM TOTAL", self.jjm_list_data.get("total", [])))
        self.jjm_leftover_lbl = self._create_metric_card_grid(self.jjm_grid, "OFF-GRID", "0", "#ef4444", 0, 1, command=lambda e: self.show_list_popup("JJM OFF-GRID", self.jjm_list_data.get("leftover", [])))
        self.jjm_not_recv_lbl = self._create_metric_card_grid(self.jjm_grid, "DISCONNECTED", "0", CLR_GOLD, 0, 2, command=lambda e: self.show_list_popup("JJM DISCONNECTED", self.jjm_list_data.get("not_recv", [])))

        # Row 1: LIVE CONNECTED | NEWLY ADDED | (empty spacer)
        self.jjm_live_lbl = self._create_metric_card_grid(self.jjm_grid, "LIVE CONNECTED", "0", CLR_GREEN, 1, 0, command=lambda e: self.show_list_popup("JJM LIVE CONNECTED", self.jjm_list_data.get("live", [])))
        self.jjm_new_lbl = self._create_metric_card_grid(self.jjm_grid, "NEWLY ADDED", "0", "#fb7185", 1, 1, command=lambda e: self.show_list_popup("JJM NEWLY ADDED", self.jjm_list_data.get("new", [])))

        # 6th slot in JJM grid is left empty/symmetric (JJM has 5 boxes, SCADA has 4)
        self.jjm_empty_lbl = ctk.CTkFrame(self.jjm_grid, fg_color="transparent", height=62, width=10)
        self.jjm_empty_lbl.grid(row=1, column=2, padx=5, pady=5, sticky="nsew")
        self.jjm_empty_lbl.grid_propagate(False)

        # 2. SCADA Telemetry Panel — Purple accent theme
        # Outer wrapper with strong LEFT border accent (purple) to visually identify SCADA section
        self.scada_outer = ctk.CTkFrame(self.metrics_wrapper,
                                         fg_color="#f5f0ff" if UI_THEME == "classic" else "#1a0d33",
                                         border_width=0, corner_radius=10,
                                         height=_lc["scada_height"])
        self.scada_outer.pack(fill="x", expand=False)
        self.scada_outer.pack_propagate(False)

        # Left accent bar (thick purple stripe)
        scada_accent = ctk.CTkFrame(self.scada_outer, fg_color="#8b5cf6", width=5, corner_radius=10)
        scada_accent.pack(side="left", fill="y", padx=(0, 0))
        scada_accent.pack_propagate(False)

        self.scada_panel = ctk.CTkFrame(self.scada_outer, fg_color=CLR_CARD, border_width=1,
                                         border_color="#8b5cf6", corner_radius=8)
        self.scada_panel.pack(side="left", fill="both", expand=True)

        # Watermark label in the background corner
        self.scada_watermark = ctk.CTkLabel(self.scada_panel, text="LOCAL SCADA",
                                             font=("Segoe UI", 36, "bold"), text_color=CLR_LOG_BG)
        self.scada_watermark.place(relx=0.98, rely=0.08, anchor="ne")

        # Header row with title + badge
        scada_header = ctk.CTkFrame(self.scada_panel, fg_color="transparent")
        scada_header.pack(fill="x", padx=15, pady=(8, 2))
        ctk.CTkLabel(scada_header, text="\U0001f4ca SCADA TELEMETRY (LOCAL FILES)",
                     font=("Segoe UI", 11, "bold"), text_color="#a78bfa").pack(side="left")
        ctk.CTkLabel(scada_header, text=" SCADA ",
                     font=("Segoe UI", 9, "bold"), text_color="#ffffff",
                     fg_color="#8b5cf6", corner_radius=4, padx=6, pady=2).pack(side="right", padx=(0, 2))

        self.scada_grid = ctk.CTkFrame(self.scada_panel, fg_color="transparent")
        self.scada_grid.pack(fill="both", expand=True, padx=10, pady=8)
        self.scada_grid.columnconfigure((0, 1), weight=1)
        self.scada_grid.rowconfigure((0, 1), weight=1)

        # SCADA Colors: Purple, Teal, Orange, Pink (2×2 grid = 4 boxes)
        self.scada_total_lbl = self._create_metric_card_grid(self.scada_grid, "SCADA TOTAL (EXCEL)", "0", "#8b5cf6", 0, 0, command=lambda e: self.show_list_popup("SCADA TOTAL SCHEMES", self.scada_data.get("total", [])))
        self.scada_sync_lbl = self._create_metric_card_grid(self.scada_grid, "NOW SCADA SYNCED", "0", "#14b8a6", 1, 0, command=lambda e: self.show_list_popup("SCADA SYNCED SCHEMES", self.scada_data.get("synced", [])))
        self.scada_unsync_lbl = self._create_metric_card_grid(self.scada_grid, "NOT YET SYNCED", "0", "#f97316", 0, 1, command=lambda e: self.show_list_popup("SCADA NOT SYNCED", self.scada_data.get("not_synced", [])))
        self.scada_new_lbl = self._create_metric_card_grid(self.scada_grid, "NEWLY ADDED IN SCADA", "0", "#ec4899", 1, 1, command=lambda e: self.show_list_popup("SCADA NEWLY ADDED", self.scada_data.get("new", [])))

        # 4. WhatsApp Preview Terminal (Right side of bottom split)
        self.preview_container = ctk.CTkFrame(self.bottom_split, fg_color=CLR_CARD, border_width=1,
                                               border_color=CLR_BORDER,
                                               width=_lc["preview_width"])
        self.preview_container.pack(side="right", fill="y", padx=(10, 0))
        self.preview_container.pack_propagate(False)
        ctk.CTkLabel(self.preview_container, text="\U0001f4f1 WHATSAPP PAYLOAD PREVIEW",
                     font=("Segoe UI", 11, "bold"), text_color=CLR_GREEN).pack(anchor="w", padx=15, pady=5)
        self.preview_terminal = ctk.CTkTextbox(self.preview_container, fg_color=CLR_LOG_BG,
                                               text_color=CLR_TEXT, font=("Segoe UI", 12))
        self.preview_terminal.pack(fill="both", expand=True, padx=10, pady=10)

        # 5. Broadcast Activity / Last Sync Status Block
        self.activity_outer = ctk.CTkFrame(self.display, fg_color="transparent")
        self.activity_outer.pack(fill="x", pady=(10, 0))

        self.broadcast_status_frame = ctk.CTkFrame(self.activity_outer, fg_color=CLR_CARD, border_width=1, border_color=CLR_BORDER)
        self.broadcast_status_frame.pack(side="left", fill="both", expand=True, padx=(0, 8))
        ctk.CTkLabel(self.broadcast_status_frame, text="📡 LAST BROADCAST STATUS", font=("Segoe UI", 11, "bold"), text_color=CLR_GOLD).pack(anchor="w", padx=15, pady=(10, 2))
        self.broadcast_status_lbl = ctk.CTkLabel(self.broadcast_status_frame, text="No broadcast sent yet.", font=("Segoe UI", 11), text_color=CLR_DIM, wraplength=380, justify="left")
        self.broadcast_status_lbl.pack(anchor="w", padx=15, pady=(0, 8))
        self.broadcast_count_lbl = ctk.CTkLabel(self.broadcast_status_frame, text="Contacts Reached: --", font=("Segoe UI", 10, "bold"), text_color=CLR_GREEN)
        self.broadcast_count_lbl.pack(anchor="w", padx=15, pady=(0, 10))

        self.sync_status_frame = ctk.CTkFrame(self.activity_outer, fg_color=CLR_CARD, border_width=1, border_color=CLR_BORDER)
        self.sync_status_frame.pack(side="left", fill="both", expand=True, padx=(8, 8))
        ctk.CTkLabel(self.sync_status_frame, text="⏱️ LAST DATA SYNC", font=("Segoe UI", 11, "bold"), text_color=CLR_CYAN).pack(anchor="w", padx=15, pady=(10, 2))
        self.sync_status_lbl = ctk.CTkLabel(self.sync_status_frame, text="No sync recorded yet.", font=("Segoe UI", 11), text_color=CLR_DIM, wraplength=380, justify="left")
        self.sync_status_lbl.pack(anchor="w", padx=15, pady=(0, 8))
        self.sync_file_lbl = ctk.CTkLabel(self.sync_status_frame, text="Latest File: --", font=("Segoe UI", 10, "bold"), text_color=CLR_TEXT)
        self.sync_file_lbl.pack(anchor="w", padx=15, pady=(0, 10))

        self.report_status_frame = ctk.CTkFrame(self.activity_outer, fg_color=CLR_CARD, border_width=1, border_color=CLR_BORDER)
        self.report_status_frame.pack(side="left", fill="both", expand=True, padx=(8, 0))
        ctk.CTkLabel(self.report_status_frame, text="📊 DAILY REPORT STATUS", font=("Segoe UI", 11, "bold"), text_color="#a78bfa").pack(anchor="w", padx=15, pady=(10, 2))
        self.report_status_lbl = ctk.CTkLabel(self.report_status_frame, text="No report generated yet.", font=("Segoe UI", 11), text_color=CLR_DIM, wraplength=380, justify="left")
        self.report_status_lbl.pack(anchor="w", padx=15, pady=(0, 8))
        self.report_path_lbl = ctk.CTkLabel(self.report_status_frame, text="Saved to: --", font=("Segoe UI", 10, "bold"), text_color=CLR_TEXT)
        self.report_path_lbl.pack(anchor="w", padx=15, pady=(0, 10))


        # --- HISTORICAL VIEWER TAB ---
        self.setup_history_ui()

    # ──────────────────────────────────────────────────────────────
    # 🧩  DASHBOARD LAYOUT CUSTOMIZER
    # ──────────────────────────────────────────────────────────────
    _LAYOUT_DEFAULTS = {
        "log_height":     180,   # px — System Log + Mapping History terminals
        "jjm_height":     225,   # px — JJM Portal panel (fits 2 rows cleanly)
        "scada_height":   210,   # px — SCADA Telemetry panel (fits 2 rows cleanly)
        "preview_width":  300,   # px — WhatsApp Payload Preview column width
    }

    def _toggle_dark_mode(self):
        new_theme = "nextgen" if self._dark_mode_var.get() else "classic"
        cfg = {}
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE) as f:
                    cfg = json.load(f)
            except Exception:
                pass
        cfg["ui_theme"] = new_theme
        try:
            with open(CONFIG_FILE, "w") as f:
                json.dump(cfg, f, indent=2)
        except Exception as e:
            self.safe_log_update(f"[WARN] Could not save theme: {e}")
        self._restart_app()

    def _load_ui_scale(self, default_scale=1.0):
        """Load persisted global UI scale factor from nexus_config.json."""
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE) as f:
                    cfg = json.load(f)
                val = float(cfg.get("ui_scale", default_scale))
                return max(0.50, min(1.50, val))
            except Exception:
                pass
        return default_scale

    def _apply_treeview_scaling(self, scale=None):
        """Scale all ttk.Treeview styles (rowheight, fonts) and column widths to match Global UI Scale."""
        if scale is None:
            scale = getattr(self, "_ui_scale", 1.0)
        try:
            import tkinter.ttk as ttk
            style = ttk.Style()
            rh_main = max(15, int(round(28 * scale)))
            fs_main = max(7, int(round(10 * scale)))
            rh_pop = max(14, int(round(24 * scale)))
            fs_pop = max(7, int(round(9 * scale)))

            for tname in ("Nexus.Treeview", "Notebook.Treeview"):
                style.configure(tname, rowheight=rh_main, font=("Segoe UI", fs_main))
                style.configure(f"{tname}.Heading", font=("Segoe UI", fs_main, "bold"))
            style.configure("Popup.Treeview", rowheight=rh_pop, font=("Segoe UI", fs_pop))
            style.configure("Popup.Treeview.Heading", font=("Segoe UI", fs_pop, "bold"))

            if hasattr(self, "notebook_tree") and self.notebook_tree.winfo_exists():
                nb_widths = {
                    "sr_no": (65, 45),
                    "gp_name": (240, 120),
                    "block_name": (150, 80),
                    "operator_name": (180, 90),
                    "phone_number": (160, 90),
                    "last_updated": (150, 85),
                }
                for col, (w, mw) in nb_widths.items():
                    self.notebook_tree.column(col, width=max(35, int(round(w * scale))), minwidth=max(30, int(round(mw * scale))))
        except Exception:
            pass

    def _set_global_ui_scale(self, scale):
        """Apply and persist global UI scale (0.50 to 1.50) across the whole app."""
        scale = max(0.50, min(1.50, round(float(scale), 2)))
        self._ui_scale = scale
        ctk.set_widget_scaling(scale)
        ctk.set_window_scaling(scale)
        self._apply_treeview_scaling(scale)
        if hasattr(self, "_ui_scale_var"):
            self._ui_scale_var.set(f"{int(round(scale * 100))}%")
        cfg = {}
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE) as f:
                    cfg = json.load(f)
            except Exception:
                pass
        cfg["ui_scale"] = scale
        try:
            with open(CONFIG_FILE, "w") as f:
                json.dump(cfg, f, indent=2)
        except Exception as e:
            self.safe_log_update(f"[WARN] Could not save UI scale: {e}")

    def _step_ui_scale(self, delta):
        current = getattr(self, "_ui_scale", 1.0)
        self._set_global_ui_scale(current + delta)

    def _get_layout_config(self):
        """Load layout config from nexus_config.json, falling back to defaults."""
        import json
        defaults = dict(self._LAYOUT_DEFAULTS)
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE) as f:
                    cfg = json.load(f)
                layout = cfg.get("layout", {})
                for k in defaults:
                    if k in layout:
                        try:
                            defaults[k] = int(layout[k])
                        except Exception:
                            pass
            except Exception:
                pass
        # Enforce minimum heights to ensure all metric card rows are fully visible
        defaults["jjm_height"] = max(defaults["jjm_height"], 225)
        defaults["scada_height"] = max(defaults["scada_height"], 210)
        return defaults

    def _save_layout_config(self, layout: dict):
        """Persist layout config into nexus_config.json."""
        import json
        cfg = {}
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE) as f:
                    cfg = json.load(f)
            except Exception:
                pass
        cfg["layout"] = layout
        try:
            with open(CONFIG_FILE, "w") as f:
                json.dump(cfg, f, indent=2)
        except Exception as e:
            self.safe_log_update(f"[WARN] Could not save layout config: {e}")

    def _apply_layout_settings(self, layout: dict):
        """Apply layout dict to live widgets without rebuilding the UI."""
        try:
            lh = max(80, min(400, int(layout["log_height"])))
            jh = max(100, min(400, int(layout["jjm_height"])))
            sh = max(100, min(400, int(layout["scada_height"])))
            pw = max(180, min(600, int(layout["preview_width"])))

            if hasattr(self, "log_container"):
                self.log_container.configure(height=lh)
            if hasattr(self, "history_container"):
                self.history_container.configure(height=lh)
            if hasattr(self, "jjm_outer"):
                self.jjm_outer.configure(height=jh)
            if hasattr(self, "scada_outer"):
                self.scada_outer.configure(height=sh)
            if hasattr(self, "preview_container"):
                self.preview_container.configure(width=pw)
        except Exception as e:
            self.safe_log_update(f"[WARN] Layout apply error: {e}")

    def _bring_popup_to_front(self, win):
        """Bring a non-modal popup in front of the app on open without keeping it pinned on top."""
        def _raise():
            try:
                if win.winfo_exists():
                    win.lift()
                    win.attributes("-topmost", True)
                    win.focus_force()
                    win.after(80, lambda: win.attributes("-topmost", False) if win.winfo_exists() else None)
            except Exception:
                pass
        win.after(60, _raise)

    def _open_layout_settings(self):
        """Open the Dashboard Layout Customizer popup with live-preview sliders."""
        popup = ctk.CTkToplevel(self)
        popup.title("Dashboard Layout Settings")
        popup.resizable(False, False)
        popup.configure(fg_color="#0f172a")
        self._bring_popup_to_front(popup)
        popup.update_idletasks()
        px = self.winfo_x() + (self.winfo_width() // 2) - 220
        py = self.winfo_y() + (self.winfo_height() // 2) - 230
        popup.geometry(f"440x460+{px}+{py}")

        current = self._get_layout_config()

        # ── Header ──────────────────────────────────────────────
        ctk.CTkLabel(popup, text="\u2699\ufe0f  Dashboard Layout Settings",
                     font=("Segoe UI", 15, "bold"), text_color="#0ea5e9").pack(pady=(18, 4))
        ctk.CTkLabel(popup, text="Drag sliders to resize tiles. Changes preview live.",
                     font=("Segoe UI", 10), text_color="#64748b").pack(pady=(0, 14))

        sliders_frame = ctk.CTkFrame(popup, fg_color="#1e293b", corner_radius=10)
        sliders_frame.pack(fill="x", padx=20, pady=(0, 12))

        def _make_slider(parent, label, key, min_v, max_v, unit="px"):
            row = ctk.CTkFrame(parent, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=(12, 0))
            top_row = ctk.CTkFrame(row, fg_color="transparent")
            top_row.pack(fill="x")
            ctk.CTkLabel(top_row, text=label, font=("Segoe UI", 11, "bold"),
                         text_color="#f1f5f9").pack(side="left")
            val_lbl = ctk.CTkLabel(top_row, text=f"{current[key]}{unit}",
                                   font=("Segoe UI", 11, "bold"), text_color="#0ea5e9", width=60)
            val_lbl.pack(side="right")

            var = tk.IntVar(value=current[key])

            def on_change(v, k=key, lbl=val_lbl, vr=var):
                iv = int(float(v))
                lbl.configure(text=f"{iv}{unit}")
                current[k] = iv
                self._apply_layout_settings(current)

            slider = ctk.CTkSlider(row, from_=min_v, to=max_v, number_of_steps=max_v - min_v,
                                   variable=var, command=on_change)
            slider.pack(fill="x", pady=(4, 6))
            return var

        _make_slider(sliders_frame, "\U0001f4dc  Log Terminal Height",   "log_height",    80,  350)
        _make_slider(sliders_frame, "\U0001f310  JJM Panel Height",      "jjm_height",   100,  380)
        _make_slider(sliders_frame, "\U0001f4ca  SCADA Panel Height",    "scada_height", 100,  380)
        _make_slider(sliders_frame, "\U0001f4f1  WhatsApp Preview Width","preview_width", 180,  560)

        ctk.CTkFrame(sliders_frame, fg_color="transparent", height=10).pack()

        # ── Preset Buttons ────────────────────────────────────────
        preset_row = ctk.CTkFrame(popup, fg_color="transparent")
        preset_row.pack(fill="x", padx=20, pady=(0, 10))
        ctk.CTkLabel(preset_row, text="Presets:", font=("Segoe UI", 10),
                     text_color="#64748b").pack(side="left", padx=(0, 8))

        def _apply_preset(preset):
            for k, v in preset.items():
                current[k] = v
            self._apply_layout_settings(current)
            popup.destroy()
            self._open_layout_settings()

        presets = [
            ("Compact",  {"log_height": 110, "jjm_height": 145, "scada_height": 130, "preview_width": 240}),
            ("Default",  dict(NexusSyncPro._LAYOUT_DEFAULTS)),
            ("Spacious", {"log_height": 240, "jjm_height": 220, "scada_height": 200, "preview_width": 380}),
        ]
        for name, vals in presets:
            ctk.CTkButton(preset_row, text=name, width=90, height=28,
                          font=("Segoe UI", 10, "bold"),
                          fg_color="#334155", hover_color="#475569", text_color="#f1f5f9",
                          command=lambda v=vals: _apply_preset(v)).pack(side="left", padx=3)

        # ── Action Buttons ────────────────────────────────────────
        btn_row = ctk.CTkFrame(popup, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=(4, 18))

        def on_save():
            self._save_layout_config(current)
            self.safe_log_update("[SYS] Dashboard layout saved.")
            popup.destroy()

        def on_reset():
            reset_vals = dict(NexusSyncPro._LAYOUT_DEFAULTS)
            self._apply_layout_settings(reset_vals)
            self._save_layout_config(reset_vals)
            popup.destroy()
            self.safe_log_update("[SYS] Dashboard layout reset to defaults.")

        ctk.CTkButton(btn_row, text="\U0001f4be  Save Layout",
                      font=("Segoe UI", 12, "bold"),
                      fg_color="#10b981", hover_color="#059669",
                      text_color="#ffffff", height=38,
                      command=on_save).pack(side="left", fill="x", expand=True, padx=(0, 6))

        ctk.CTkButton(btn_row, text="\u21ba  Reset Defaults",
                      font=("Segoe UI", 12, "bold"),
                      fg_color="transparent", border_width=1, border_color="#475569",
                      text_color="#94a3b8", height=38,
                      command=on_reset).pack(side="left", fill="x", expand=True, padx=(6, 0))

    def setup_history_ui(self):
        # ── HISTORICAL VIEWER: Top Control Bar ──────────────────────
        controls_frame = ctk.CTkFrame(self.tab_history, fg_color=CLR_CARD, border_width=1, border_color=CLR_BORDER)
        controls_frame.pack(fill="x", padx=15, pady=(10, 0))

        # LEFT: Report Date label + date display pill + calendar button + refresh
        date_block = ctk.CTkFrame(controls_frame, fg_color="transparent")
        date_block.pack(side="left", padx=15, pady=10)

        ctk.CTkLabel(date_block, text="\U0001f4c5 Report Date:",
                     font=("Segoe UI", 11, "bold"), text_color=CLR_DIM).pack(anchor="w", pady=(0, 4))

        picker_row = ctk.CTkFrame(date_block, fg_color="transparent")
        picker_row.pack(fill="x")

        self.selected_date_var = tk.StringVar(value="No reports found")
        # Date pill: prominent background so the selected date is always clearly visible
        self.cal_date_display = ctk.CTkLabel(
            picker_row,
            textvariable=self.selected_date_var,
            font=("Segoe UI", 14, "bold"),
            text_color="#ffffff",
            fg_color="#0ea5e9",
            corner_radius=8,
            padx=14, pady=7,
            width=170
        )
        self.cal_date_display.pack(side="left", padx=(0, 8))

        self.cal_open_btn = ctk.CTkButton(
            picker_row,
            text="\U0001f4c6 Open Calendar",
            font=("Segoe UI", 11, "bold"),
            fg_color="#1e293b", hover_color="#334155",
            text_color="#f1f5f9", border_width=1, border_color="#0ea5e9",
            height=36, width=145,
            command=self._open_calendar_picker
        )
        self.cal_open_btn.pack(side="left")

        self.refresh_dates_btn = ctk.CTkButton(
            picker_row, text="\U0001f504", width=36, height=36,
            fg_color="transparent", border_width=1, border_color=CLR_BORDER,
            text_color=CLR_TEXT, font=("Segoe UI", 14),
            command=self.refresh_historical_dates
        )
        self.refresh_dates_btn.pack(side="left", padx=(6, 0))

        # RIGHT side of top bar: Hourly Metrics + Save Changes buttons
        self.save_edit_btn = ctk.CTkButton(
            controls_frame, text="\U0001f4be Save Changes",
            fg_color=CLR_GREEN, hover_color="#059669",
            text_color="#ffffff", height=36,
            command=self.save_historical_changes, state="disabled"
        )
        self.save_edit_btn.pack(side="right", padx=(0, 15), pady=10)

        # Hourly GP Metrics button — solid colored so text is always readable
        self.view_metrics_btn = ctk.CTkButton(
            controls_frame, text="\U0001f55b  Hourly GP Metrics",
            fg_color="#0f172a", hover_color="#1e293b",
            border_width=1, border_color=CLR_CYAN,
            text_color=CLR_CYAN, font=("Segoe UI", 11, "bold"),
            height=36,
            command=self.view_gp_hourly_metrics
        )
        self.view_metrics_btn.pack(side="right", padx=(0, 8), pady=10)

        # ── ZOOM CONTROL — Moved to bottom of tab ──
        self.history_zoom_frame = ctk.CTkFrame(self.tab_history, fg_color=CLR_CARD, border_width=1, border_color=CLR_BORDER)
        self.history_zoom_frame.pack(fill="x", side="bottom", padx=15, pady=(0, 10))

        zoom_inner = ctk.CTkFrame(self.history_zoom_frame, fg_color="transparent")
        zoom_inner.pack(side="right", padx=15, pady=8)

        ctk.CTkLabel(zoom_inner, text="🔍",
                     font=("Segoe UI", 13), text_color=CLR_DIM).pack(side="left", padx=(0, 3))
        self.zoom_var = tk.IntVar(value=100)
        self.zoom_label = ctk.CTkLabel(zoom_inner, text="100%",
                                        font=("Segoe UI", 10, "bold"), text_color=CLR_CYAN, width=38)
        self.zoom_label.pack(side="left")
        self.zoom_slider = ctk.CTkSlider(
            zoom_inner, from_=10, to=200, number_of_steps=38,
            variable=self.zoom_var, width=160,
            command=self._on_zoom_change
        )
        self.zoom_slider.pack(side="left", padx=(4, 0))

        # Grid View Frame
        self.grid_frame = ctk.CTkFrame(self.tab_history, fg_color="transparent")
        self.grid_frame.pack(fill="both", expand=True, padx=15, pady=(0, 15))

        self.history_tree = None
        self.loaded_df = None
        self.loaded_filepath = None
        self.active_cell_entry = None
        self._current_zoom = 100
        self._available_report_dates = []   # list of datetime objects with reports
        self._all_dated_folders = {}        # date_str -> folder path (all data folders)

        # File strip panel (shown after date pick)
        self.file_strip_frame = ctk.CTkFrame(self.tab_history, fg_color="#0f172a", border_width=1, border_color=CLR_BORDER)
        # Not packed yet — shown dynamically when a date is chosen

        self.refresh_historical_dates()

    def on_tab_changed(self):
        if hasattr(self, 'main_tabs'):
            try:
                current_tab = self.main_tabs.get()
                if current_tab == "📂 HISTORICAL VIEWER":
                    self.refresh_historical_dates()
                elif current_tab == "📞 OPERATOR NOTEBOOK":
                    self.refresh_notebook_table()
                elif current_tab == "📈 PERFORMANCE CHARTS":
                    self.draw_history_chart()
            except Exception:
                pass

    def refresh_historical_dates(self):
        if not hasattr(self, 'workspace_base') or not os.path.exists(self.workspace_base):
            if hasattr(self, 'watch_folder') and os.path.exists(self.watch_folder):
                base_dir = os.path.dirname(self.watch_folder)
            else:
                return
        else:
            base_dir = self.workspace_base

        # ── Discover Final Daily Report dates (for calendar highlight) ──
        final_files = glob.glob(os.path.join(base_dir, '**', 'Final_Daily_Report_*.xlsx'), recursive=True)
        report_dates = []
        self.history_file_map = {}
        for f in final_files:
            basename = os.path.basename(f)
            match = re.search(r'Final_Daily_Report_(.*?)\.xlsx', basename)
            if match:
                date_str = match.group(1)
                report_dates.append(date_str)
                self.history_file_map[date_str] = f

        # ── Discover ALL dated folders (dd-mm-yyyy pattern) with any xlsx ──
        self._all_dated_folders = {}
        try:
            for entry in os.scandir(base_dir):
                if entry.is_dir():
                    folder_name = entry.name
                    # Match dd-mm-yyyy OR ddmm (legacy) folder patterns
                    if re.match(r'^\d{2}-\d{2}-\d{4}$', folder_name):
                        xlsx_in_folder = glob.glob(os.path.join(entry.path, '*.xlsx'))
                        if xlsx_in_folder:
                            self._all_dated_folders[folder_name] = entry.path
        except Exception:
            pass

        def parse_date(d):
            try:
                return datetime.strptime(d, "%d-%m-%Y")
            except:
                return datetime.min
        report_dates.sort(key=parse_date, reverse=True)

        # All known calendar dates = union of report dates + all data folder dates
        all_calendar_dates = set(report_dates) | set(self._all_dated_folders.keys())

        def update_gui():
            self._available_report_dates = []
            for d in all_calendar_dates:
                try:
                    self._available_report_dates.append(datetime.strptime(d, "%d-%m-%Y"))
                except:
                    pass

            if report_dates:
                if not self.selected_date_var.get() or self.selected_date_var.get() not in report_dates:
                    self.selected_date_var.set(report_dates[0])
                    self._show_file_strip(report_dates[0])
                    self.load_historical_file(report_dates[0])
            elif self._all_dated_folders:
                first_date = sorted(self._all_dated_folders.keys(), key=parse_date, reverse=True)[0]
                self.selected_date_var.set(first_date)
                self._show_file_strip(first_date)
            else:
                self.selected_date_var.set("No reports found")

        self.after(0, update_gui)

    def _open_calendar_picker(self):
        """Open a premium dark-themed calendar popup with report dates highlighted."""
        try:
            from tkcalendar import Calendar as TkCalendar
        except ImportError:
            messagebox.showerror("Missing Library", "tkcalendar is not installed.\nRun: pip install tkcalendar")
            return

        popup = ctk.CTkToplevel(self)
        popup.title("Select Report Date")
        popup.resizable(False, False)
        popup.configure(fg_color="#0f172a")
        self._bring_popup_to_front(popup)

        popup.update_idletasks()
        x = self.winfo_x() + (self.winfo_width() // 2) - 210
        y = self.winfo_y() + (self.winfo_height() // 2) - 220
        popup.geometry(f"420+{x}+{y}")

        ctk.CTkLabel(
            popup, text="📅  Select Date",
            font=("Segoe UI", 15, "bold"), text_color=CLR_CYAN
        ).pack(pady=(16, 4))
        ctk.CTkLabel(
            popup, text="🟢 Green Text = Available Data",
            font=("Segoe UI", 10, "bold"), text_color=CLR_DIM
        ).pack(pady=(0, 10))

        current_str = self.selected_date_var.get()
        try:
            init_date = datetime.strptime(current_str, "%d-%m-%Y")
        except:
            init_date = datetime.today()

        cal = TkCalendar(
            popup,
            selectmode='day',
            year=init_date.year,
            month=init_date.month,
            day=init_date.day,
            background="#1e293b",
            foreground="#f1f5f9",
            bordercolor="#334155",
            headersbackground="#0f172a",
            headersforeground="#0ea5e9",
            selectbackground="#0ea5e9",
            selectforeground="#0f172a",
            normalbackground="#1e293b",
            normalforeground="#f1f5f9",
            weekendbackground="#1e293b",
            weekendforeground="#94a3b8",
            othermonthbackground="#0f172a",
            othermonthforeground="#475569",
            othermonthwebackground="#0f172a",
            othermonthweforeground="#475569",
            disabledbackground="#0f172a",
            cursor="hand2",
            font=("Segoe UI", 10),
            date_pattern="dd-mm-yyyy",
        )
        cal.pack(padx=20, pady=6, fill="both", expand=True)

        # Highlight all dates with data with green text (no background highlight to avoid conflict with selection)
        for dt in getattr(self, '_available_report_dates', []):
            cal.calevent_create(dt, "Available Data", "data_day")
        cal.tag_config("data_day", foreground="#10b981", font=("Segoe UI", 10, "bold"))

        # Live preview: show selected date in a prominent pill below the calendar
        preview_frame = ctk.CTkFrame(popup, fg_color="transparent")
        preview_frame.pack(fill="x", padx=20, pady=(0, 4))
        ctk.CTkLabel(preview_frame, text="Selected:", font=("Segoe UI", 10), text_color=CLR_DIM).pack(side="left", padx=(0, 8))
        self._cal_preview_var = tk.StringVar(value=cal.get_date())
        preview_pill = ctk.CTkLabel(
            preview_frame,
            textvariable=self._cal_preview_var,
            font=("Segoe UI", 13, "bold"),
            text_color="#ffffff", fg_color="#0ea5e9",
            corner_radius=8, padx=12, pady=4
        )
        preview_pill.pack(side="left")

        def _on_cal_date_selected(event=None):
            self._cal_preview_var.set(cal.get_date())

        cal.bind("<<CalendarSelected>>", _on_cal_date_selected)

        btn_row = ctk.CTkFrame(popup, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=(8, 16))

        def on_select():
            chosen = cal.get_date()   # dd-mm-yyyy
            folder_has_data = chosen in self.history_file_map or chosen in getattr(self, '_all_dated_folders', {})
            if folder_has_data:
                self.selected_date_var.set(chosen)
                self._show_file_strip(chosen)
                # Auto-load Final report if it exists; else let user pick from strip
                if chosen in self.history_file_map:
                    self.load_historical_file(chosen)
                popup.destroy()
            else:
                err_lbl.configure(text=f"❌ No data found for {chosen}")

        ctk.CTkButton(
            btn_row, text="✅  Open Date",
            font=("Segoe UI", 12, "bold"),
            fg_color=CLR_GREEN, hover_color="#059669",
            text_color="#ffffff", height=38,
            command=on_select
        ).pack(side="left", fill="x", expand=True, padx=(0, 6))

        ctk.CTkButton(
            btn_row, text="✕  Cancel",
            font=("Segoe UI", 12, "bold"),
            fg_color="transparent", border_width=1, border_color=CLR_BORDER,
            text_color=CLR_DIM, height=38,
            command=popup.destroy
        ).pack(side="left", fill="x", expand=True, padx=(6, 0))

        err_lbl = ctk.CTkLabel(popup, text="", font=("Segoe UI", 10), text_color="#f87171")
        err_lbl.pack(pady=(0, 8))

    def _show_file_strip(self, date_str):
        """Show a horizontal scrollable strip of all xlsx files for the chosen date folder."""
        # Clear old strip contents
        for w in self.file_strip_frame.winfo_children():
            w.destroy()

        # Gather files: Final report + raw data files from folder
        files_info = []   # list of (label, filepath, is_final)

        # Final report
        final_path = self.history_file_map.get(date_str)
        if final_path and os.path.exists(final_path):
            files_info.append(("★ FINAL REPORT", final_path, True))

        # Raw GP data files from folder
        folder = getattr(self, '_all_dated_folders', {}).get(date_str)
        if folder and os.path.exists(folder):
            for f in sorted(os.listdir(folder)):
                if f.endswith('.xlsx') and not f.startswith('Final_Daily_Report'):
                    files_info.append((os.path.splitext(f)[0], os.path.join(folder, f), False))

        if not files_info:
            self.file_strip_frame.pack_forget()
            return

        # Header row
        header_row = ctk.CTkFrame(self.file_strip_frame, fg_color="transparent")
        header_row.pack(fill="x", padx=12, pady=(8, 4))
        ctk.CTkLabel(
            header_row,
            text=f"📂  Files in {date_str}  —  {len(files_info)} file(s) found",
            font=("Segoe UI", 11, "bold"), text_color=CLR_CYAN
        ).pack(side="left")
        ctk.CTkLabel(
            header_row,
            text="Click any file to load it into the viewer →",
            font=("Segoe UI", 10), text_color=CLR_DIM
        ).pack(side="right")

        # Scrollable horizontal card strip
        scroll_canvas = tk.Canvas(
            self.file_strip_frame,
            height=72, bg="#0f172a", highlightthickness=0
        )
        h_scroll = tk.Scrollbar(self.file_strip_frame, orient="horizontal", command=scroll_canvas.xview)
        scroll_canvas.configure(xscrollcommand=h_scroll.set)
        h_scroll.pack(side="bottom", fill="x", padx=12)
        scroll_canvas.pack(side="left", fill="x", expand=True, padx=12)

        inner_frame = tk.Frame(scroll_canvas, bg="#0f172a")
        scroll_canvas.create_window((0, 0), window=inner_frame, anchor="nw")

        def on_inner_configure(e):
            scroll_canvas.configure(scrollregion=scroll_canvas.bbox("all"))
        inner_frame.bind("<Configure>", on_inner_configure)

        # Mouse-wheel horizontal scroll
        def on_mousewheel(e):
            scroll_canvas.xview_scroll(int(-1 * (e.delta / 120)), "units")
        scroll_canvas.bind("<MouseWheel>", on_mousewheel)

        for label, fpath, is_final in files_info:
            card_bg  = "#1a3a52" if is_final else "#1e293b"
            card_hl  = "#0ea5e9" if is_final else "#334155"
            tag_color = CLR_GOLD if is_final else CLR_CYAN
            tag_text  = "FINAL" if is_final else "RAW"
            fname = os.path.basename(fpath)

            card = tk.Frame(inner_frame, bg=card_bg, padx=8, pady=6, cursor="hand2",
                            highlightbackground=card_hl, highlightthickness=1)
            card.pack(side="left", padx=(0, 8), pady=4)

            tag_lbl = tk.Label(card, text=f"  {tag_text}  ", bg=tag_color,
                               fg="#0f172a", font=("Segoe UI", 7, "bold"))
            tag_lbl.pack(anchor="w")

            name_lbl = tk.Label(card, text=label[:30] + ("..." if len(label) > 30 else ""),
                                bg=card_bg, fg="#f1f5f9",
                                font=("Segoe UI", 9, "bold"), wraplength=160, justify="left")
            name_lbl.pack(anchor="w", pady=(2, 0))

            size_kb = os.path.getsize(fpath) // 1024
            size_lbl = tk.Label(card, text=f"{size_kb} KB",
                                bg=card_bg, fg="#64748b", font=("Segoe UI", 8))
            size_lbl.pack(anchor="w")

            def make_loader(fp, lbl):
                def _load(e=None):
                    self._load_any_file(fp, lbl)
                return _load

            loader = make_loader(fpath, label)
            for widget in [card, tag_lbl, name_lbl, size_lbl]:
                widget.bind("<Button-1>", loader)
                widget.bind("<Enter>", lambda e, c=card, h=card_hl: c.config(highlightbackground="#38bdf8", highlightthickness=2))
                widget.bind("<Leave>", lambda e, c=card, h=card_hl: c.config(highlightbackground=h, highlightthickness=1))

        # Show the strip between controls and grid
        self.file_strip_frame.pack(fill="x", padx=15, pady=(0, 5),
                                   before=self.grid_frame)

    def _load_any_file(self, filepath, label):
        """Load any xlsx into the viewer grid (final report or raw GP data)."""
        if not filepath or not os.path.exists(filepath):
            messagebox.showerror("File Not Found", f"Cannot find:\n{filepath}")
            return
        try:
            df = pd.read_excel(filepath, header=None, nrows=20)
            # Auto-detect header row (row with most non-null values)
            header_row = int(df.notna().sum(axis=1).idxmax())
            df = pd.read_excel(filepath, header=header_row)
            df.columns = [str(c).strip() for c in df.columns]
            # Drop code columns and serial number columns
            cols_to_drop = []
            for c in df.columns:
                c_str = str(c).strip().lower()
                if "code" in c_str:
                    cols_to_drop.append(c)
                elif c_str in ["sr. no", "sr no", "sr.no", "sr_no", "s.no", "s.no.", "sno", "serial no", "serial number", "sr. number", "sl. no", "sl no", "sl.no", "slno"]:
                    cols_to_drop.append(c)
            df = df.drop(columns=cols_to_drop)
            if df.empty:
                messagebox.showwarning("Empty File", "The selected file has no readable data.")
                return

            self.loaded_filepath = filepath
            self.loaded_df = df

            for child in self.grid_frame.winfo_children():
                child.destroy()

            import tkinter.ttk as ttk
            style = ttk.Style()
            style.theme_use('clam')
            zoom = getattr(self, '_current_zoom', 100)
            rh = max(14, int(28 * zoom / 100))
            fs = max(7, int(10 * zoom / 100))
            style.configure("Nexus.Treeview",
                            background=CLR_TREE_BG, foreground=CLR_TREE_FG,
                            rowheight=rh, fieldbackground=CLR_TREE_BG,
                            font=("Segoe UI", fs))
            style.map("Nexus.Treeview",
                      background=[('selected', CLR_TREE_SEL)],
                      foreground=[('selected', CLR_TREE_HDR)])
            style.configure("Nexus.Treeview.Heading",
                            background=CLR_TREE_HDR, foreground=CLR_CYAN,
                            font=("Segoe UI", fs, "bold"),
                            borderwidth=1, bordercolor=CLR_BORDER)

            cols = ["sr_no"] + list(df.columns)
            self.grid_frame.rowconfigure(0, weight=0)
            self.grid_frame.rowconfigure(1, weight=1)
            self.grid_frame.rowconfigure(2, weight=0)
            self.grid_frame.columnconfigure(0, weight=1)

            # File info banner (top frame containing search and info, now at row 0)
            row_count = len(df)
            col_count = len(df.columns)
            top_frame = ctk.CTkFrame(self.grid_frame, fg_color="transparent")
            top_frame.grid(row=0, column=0, columnspan=2, sticky="ew", padx=4, pady=(0, 4))
            top_frame.columnconfigure(0, weight=1)

            self.history_tree = ttk.Treeview(self.grid_frame, columns=cols, show="headings", style="Nexus.Treeview")
            self.history_tree.grid(row=1, column=0, sticky="nsew")

            history_headers = {"sr_no": "Sr.No"}
            for col in df.columns:
                history_headers[col] = str(col)
                self.history_tree.column(col, width=150, minwidth=80, anchor="w")
            self.history_tree.column("sr_no", width=55, minwidth=50, anchor="center")

            v_scroll = ctk.CTkScrollbar(self.grid_frame, orientation="vertical", command=self.history_tree.yview)
            v_scroll.grid(row=1, column=1, sticky="ns")
            h_scroll = ctk.CTkScrollbar(self.grid_frame, orientation="horizontal", command=self.history_tree.xview)
            h_scroll.grid(row=2, column=0, sticky="ew")
            self.history_tree.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)

            info_lbl = ctk.CTkLabel(
                top_frame,
                text=f"📄  {os.path.basename(filepath)}  │  {row_count} rows × {col_count} columns",
                font=("Segoe UI", 10, "bold"), text_color=CLR_DIM,
                anchor="w"
            )
            info_lbl.grid(row=0, column=0, sticky="w")
            
            search_var = tk.StringVar()
            search_entry = ctk.CTkEntry(top_frame, textvariable=search_var, placeholder_text="🔍 Search rows...", width=200, height=24)
            search_entry.grid(row=0, column=1, sticky="e")

            history_ctrl = _ExcelTreeController(self.history_tree, self, history_headers, sr_no_col="sr_no")
            
            def filter_tree(*args):
                query = search_var.get().strip().lower()
                rows_out = []
                for idx, row in enumerate(df.values, 1):
                    vals = [idx] + ["" if pd.isna(x) else str(x) for x in row]
                    if query and not any(query in str(v).lower() for v in vals):
                        continue
                    rows_out.append(vals)
                history_ctrl.set_rows(rows_out)
                    
            search_var.trace_add("write", filter_tree)
            filter_tree()

            self.history_tree.bind("<Double-1>", self.on_history_cell_double_click)
            self.history_tree.bind("<Button-3>", lambda event: self.show_context_menu(event, self.history_tree, "history", None))
            self.history_tree.bind("<Button-2>", lambda event: self.show_context_menu(event, self.history_tree, "history", None))
            self.save_edit_btn.configure(state="normal")

        except Exception as e:
            messagebox.showerror("Load Error", f"Failed to load file:\n{os.path.basename(filepath)}\n\n{e}")

    def load_historical_file(self, date_str):
        filepath = getattr(self, 'history_file_map', {}).get(date_str)
        if not filepath or not os.path.exists(filepath):
            return
        
        try:
            self.loaded_filepath = filepath
            self.loaded_df = pd.read_excel(filepath)
            # Drop code columns and serial number columns
            cols_to_drop = []
            for c in self.loaded_df.columns:
                c_str = str(c).strip().lower()
                if "code" in c_str:
                    cols_to_drop.append(c)
                elif c_str in ["sr. no", "sr no", "sr.no", "sr_no", "s.no", "s.no.", "sno", "serial no", "serial number", "sr. number", "sl. no", "sl no", "sl.no", "slno"]:
                    cols_to_drop.append(c)
            self.loaded_df = self.loaded_df.drop(columns=cols_to_drop)
            if self.loaded_df.empty:
                return
                
            for child in self.grid_frame.winfo_children():
                child.destroy()
                
            import tkinter.ttk as ttk
            style = ttk.Style()
            style.theme_use('clam')
            style.configure("Nexus.Treeview",
                            background=CLR_TREE_BG,
                            foreground=CLR_TREE_FG,
                            rowheight=28,
                            fieldbackground=CLR_TREE_BG,
                            gridcolor=CLR_BORDER,
                            font=("Segoe UI", 10))
            style.map("Nexus.Treeview",
                      background=[('selected', CLR_TREE_SEL)],
                      foreground=[('selected', CLR_TREE_HDR)])
            style.configure("Nexus.Treeview.Heading",
                            background=CLR_TREE_HDR,
                            foreground=CLR_CYAN,
                            font=("Segoe UI", 10, "bold"),
                            borderwidth=1,
                            bordercolor=CLR_BORDER)
            
            cols = ["sr_no"] + list(self.loaded_df.columns)
            self.grid_frame.rowconfigure(0, weight=0)
            self.grid_frame.rowconfigure(1, weight=1)
            self.grid_frame.rowconfigure(2, weight=0)
            self.grid_frame.columnconfigure(0, weight=1)
            
            # File info banner (top frame containing search and info, now at row 0)
            row_count = len(self.loaded_df)
            col_count = len(self.loaded_df.columns)
            top_frame = ctk.CTkFrame(self.grid_frame, fg_color="transparent")
            top_frame.grid(row=0, column=0, columnspan=2, sticky="ew", padx=4, pady=(0, 4))
            top_frame.columnconfigure(0, weight=1)
            
            info_lbl = ctk.CTkLabel(
                top_frame,
                text=f"📄  {os.path.basename(filepath)}  │  {row_count} rows × {col_count} columns",
                font=("Segoe UI", 10, "bold"), text_color=CLR_DIM,
                anchor="w"
            )
            info_lbl.grid(row=0, column=0, sticky="w")
            
            self.history_tree = ttk.Treeview(self.grid_frame, columns=cols, show="headings", style="Nexus.Treeview")
            self.history_tree.grid(row=1, column=0, sticky="nsew")
            
            history_headers = {"sr_no": "Sr. No."}
            self.history_tree.column("sr_no", width=60, minwidth=60, anchor="center")
            
            for col in self.loaded_df.columns:
                history_headers[col] = str(col)
                self.history_tree.column(col, width=150, minwidth=100, anchor="w")
                
            v_scroll = ctk.CTkScrollbar(self.grid_frame, orientation="vertical", command=self.history_tree.yview)
            v_scroll.grid(row=1, column=1, sticky="ns")
            
            h_scroll = ctk.CTkScrollbar(self.grid_frame, orientation="horizontal", command=self.history_tree.xview)
            h_scroll.grid(row=2, column=0, sticky="ew")
            
            self.history_tree.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)
            
            search_var = tk.StringVar()
            search_entry = ctk.CTkEntry(top_frame, textvariable=search_var, placeholder_text="🔍 Search rows...", width=200, height=24)
            search_entry.grid(row=0, column=1, sticky="e")

            history_ctrl = _ExcelTreeController(self.history_tree, self, history_headers, sr_no_col="sr_no")
            
            def filter_tree(*args):
                query = search_var.get().strip().lower()
                rows_out = []
                for idx, row in enumerate(self.loaded_df.values, 1):
                    vals = [idx] + ["" if pd.isna(x) else str(x) for x in row]
                    if query and not any(query in str(v).lower() for v in vals):
                        continue
                    rows_out.append(vals)
                history_ctrl.set_rows(rows_out)
                    
            search_var.trace_add("write", filter_tree)
            filter_tree()
                
            self.history_tree.bind("<Double-1>", self.on_history_cell_double_click)
            self.history_tree.bind("<Button-3>", lambda event: self.show_context_menu(event, self.history_tree, "history", None))
            self.history_tree.bind("<Button-2>", lambda event: self.show_context_menu(event, self.history_tree, "history", None))
            self.save_edit_btn.configure(state="normal")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load daily report:\n{e}")

    def _on_zoom_change(self, value):
        """Scale treeview row height and font size based on zoom slider."""
        zoom = int(float(value))
        self._current_zoom = zoom
        self.zoom_label.configure(text=f"{zoom}%")
        if not self.history_tree:
            return
        import tkinter.ttk as ttk
        base_row_height = 28
        base_font_size = 10
        new_row_height = max(14, int(base_row_height * zoom / 100))
        new_font_size = max(7, int(base_font_size * zoom / 100))
        style = ttk.Style()
        style.configure("Nexus.Treeview", rowheight=new_row_height, font=("Segoe UI", new_font_size))
        style.configure("Nexus.Treeview.Heading", font=("Segoe UI", new_font_size, "bold"))

    def on_history_cell_double_click(self, event):
        # Close any previously opened cell editor first
        if self.active_cell_entry is not None:
            try:
                self.active_cell_entry.destroy()
            except Exception:
                pass
            self.active_cell_entry = None

        region = self.history_tree.identify_region(event.x, event.y)
        if region != "cell":
            return
            
        column_id = self.history_tree.identify_column(event.x)
        item_id = self.history_tree.identify_row(event.y)
        if not item_id or not column_id:
            return
            
        col_idx = int(column_id.replace("#", "")) - 1
        if col_idx == 0:
            return
            
        x, y, w, h = self.history_tree.bbox(item_id, column_id)
        entry = ctk.CTkEntry(self.history_tree, width=w, height=h, font=("Segoe UI", 10), fg_color=CLR_LOG_BG, text_color=CLR_TEXT, border_width=1, border_color=CLR_CYAN)
        self.active_cell_entry = entry
        current_val = self.history_tree.item(item_id, "values")[col_idx]
        entry.insert(0, current_val)
        entry.place(x=x, y=y)
        entry.focus()
        
        def save_cell_edit(event=None):
            new_val = entry.get().strip()
            vals = list(self.history_tree.item(item_id, "values"))
            vals[col_idx] = new_val
            self.history_tree.item(item_id, values=vals)
            all_items = self.history_tree.get_children("")
            row_idx = all_items.index(item_id)
            self.loaded_df.iat[row_idx, col_idx - 1] = new_val
            if self.active_cell_entry is entry:
                self.active_cell_entry = None
            try:
                entry.destroy()
            except Exception:
                pass
            
        def cancel_cell_edit(event=None):
            if self.active_cell_entry is entry:
                self.active_cell_entry = None
            try:
                entry.destroy()
            except Exception:
                pass
            
        entry.bind("<Return>", save_cell_edit)
        entry.bind("<FocusOut>", save_cell_edit)
        entry.bind("<Escape>", cancel_cell_edit)

    def save_historical_changes(self):
        if self.loaded_df is None or not self.loaded_filepath:
            return
        try:
            self.loaded_df.to_excel(self.loaded_filepath, index=False)
            messagebox.showinfo("Success", f"Changes successfully saved to:\n{os.path.basename(self.loaded_filepath)}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to save changes: {e}")

    def sort_history_column(self, col, reverse):
        if not self.history_tree:
            return
        l = [(self.history_tree.set(k, col), k) for k in self.history_tree.get_children("")]
        if col == "sr_no":
            try:
                l.sort(key=lambda t: int(t[0]), reverse=reverse)
            except:
                l.sort(key=lambda t: t[0], reverse=reverse)
        else:
            def try_numeric(val):
                try:
                    return float(val)
                except ValueError:
                    return val.lower()
            l.sort(key=lambda t: try_numeric(t[0]), reverse=reverse)
            
        for index, (val, k) in enumerate(l):
            self.history_tree.move(k, "", index)
            self.history_tree.set(k, "sr_no", index + 1)
            
        self.history_tree.heading(col, command=lambda: self.sort_history_column(col, not reverse))

    def on_autopilot_toggle(self):
        if self.service_active.get():
            self.safe_log_update("[SYS] Auto-Pilot enabled.")
        else:
            self.safe_log_update("[SYS] Auto-Pilot disabled.")


    def _create_metric_card_grid(self, parent, title, val, color, row, col, command=None):
        card_bg = "#f8fafc" if UI_THEME == "classic" else CLR_LOG_BG
        card = ctk.CTkFrame(parent, fg_color=card_bg, border_width=2, border_color=color,
                            corner_radius=8, height=62)  # fixed min-height so numbers never overflow
        card.grid(row=row, column=col, sticky="nsew", padx=4, pady=4)
        card.pack_propagate(False)  # prevent children from resizing the card

        title_lbl = ctk.CTkLabel(card, text=title,
                                  font=("Segoe UI", 9, "bold"),
                                  text_color=CLR_DIM, fg_color="transparent",
                                  wraplength=110)
        title_lbl.pack(pady=(6, 0), anchor="center")
        lbl = ctk.CTkLabel(card, text=val,
                           font=("Segoe UI", 20, "bold"),
                           text_color=color, fg_color="transparent")
        lbl.pack(expand=True, anchor="center", pady=(0, 4))

        if command:
            card.bind("<Button-1>", command)
            title_lbl.bind("<Button-1>", command)
            lbl.bind("<Button-1>", command)
            card.configure(cursor="hand2")
            lbl.configure(cursor="hand2")
            title_lbl.configure(cursor="hand2")

        return lbl

    def _create_metric_card(self, parent, title, val, color, command=None):
        card_bg = "#f8fafc" if UI_THEME == "classic" else CLR_LOG_BG
        card = ctk.CTkFrame(parent, fg_color=card_bg, border_width=2, border_color=color, corner_radius=8, height=85)
        card.pack(side="left", fill="both", expand=True, padx=(0, 8))
        card.pack_propagate(False)
        title_lbl = ctk.CTkLabel(card, text=title, font=("Segoe UI", 10, "bold"), text_color=CLR_DIM, fg_color="transparent")
        title_lbl.pack(pady=(12, 0), anchor="center")
        lbl = ctk.CTkLabel(card, text=val, font=("Segoe UI", 24, "bold"), text_color=color, fg_color="transparent")
        lbl.pack(expand=True, anchor="center")
        
        if command:
            card.bind("<Button-1>", command)
            title_lbl.bind("<Button-1>", command)
            lbl.bind("<Button-1>", command)
            card.configure(cursor="hand2")
            lbl.configure(cursor="hand2")
            title_lbl.configure(cursor="hand2")
            
        return lbl

    def _sync_custom_schemes_cloud(self, new_entries=None, on_done=None):
        """Push new/edited Scheme IDs & Blocks and pull cloud Master Schemes for all clients."""
        def _worker():
            try:
                hwid = self._get_hwid() if hasattr(self, "_get_hwid") else ""
                if new_entries:
                    requests.post(
                        "http://devash.in/api/sync_custom_schemes",
                        json={"hwid": hwid, "entries": new_entries},
                        timeout=6
                    )
                resp = requests.get("http://devash.in/api/get_custom_schemes", timeout=6)
                if resp.status_code == 200:
                    entries = resp.json().get("entries", [])
                    custom_master_file = os.path.join(_BASE_DIR, "custom_master_schemes.json")
                    cm = {"by_scheme_id": {}, "by_scada_name": {}, "by_jjm_name": {}, "operators_by_id": {}, "blocks": []}
                    if os.path.exists(custom_master_file):
                        try:
                            with open(custom_master_file, "r", encoding="utf-8") as cf:
                                cm = json.load(cf)
                        except Exception:
                            pass
                    changed = False
                    for e in entries:
                        sid = str(e.get("scheme_id", "")).strip()
                        gp = str(e.get("gp_name", "")).strip()
                        blk = str(e.get("block_name", "")).strip()
                        opn = str(e.get("operator_name", "")).strip()
                        ph = str(e.get("phone_number", "")).strip()
                        if not sid:
                            continue
                        cm.setdefault("by_scheme_id", {})[sid] = {"scheme_id": sid, "block": blk, "scada_name": gp, "jjm_name": gp}
                        if gp:
                            nk = " ".join(gp.lower().split())
                            cm.setdefault("by_scada_name", {})[nk] = {"scheme_id": sid, "block": blk}
                            cm.setdefault("by_jjm_name", {})[nk] = {"scheme_id": sid, "block": blk}
                        if blk and blk not in cm.setdefault("blocks", []):
                            cm["blocks"].append(blk)
                        if opn or ph:
                            cm.setdefault("operators_by_id", {})[sid] = {
                                "operator_name": opn, "phone_number": ph,
                                "gp_name": gp, "block": blk, "scheme_id": sid
                            }
                        changed = True
                    if changed:
                        with open(custom_master_file, "w", encoding="utf-8") as cf:
                            json.dump(cm, cf, indent=2, ensure_ascii=False)
                        if on_done:
                            self.after(0, on_done)
            except Exception:
                pass
        threading.Thread(target=_worker, daemon=True).start()

    def show_list_popup(self, title, items):
        if not items:
            items = ["No data available or empty list."]
            
        popup = ctk.CTkToplevel(self)
        popup.title(title)
        popup.geometry("950x620")
        popup.configure(fg_color="#0f172a")
        self._bring_popup_to_front(popup)
        
        # Center the popup relative to main window
        sc = getattr(self, "_ui_scale", 1.0)
        popup.update_idletasks()
        x = max(10, self.winfo_x() + (self.winfo_width() // 2) - (int(950 * sc) // 2))
        y = max(10, self.winfo_y() + (self.winfo_height() // 2) - (int(620 * sc) // 2))
        popup.geometry(f"+{x}+{y}")
        
        header_lbl = ctk.CTkLabel(popup, text=f"{title} (Count: {len(items)})", font=("Segoe UI", 14, "bold"), text_color=CLR_CYAN)
        header_lbl.pack(pady=(15, 5))
        
        # Control Frame (Search + Block Filter + Toggle Switch)
        control_frame = ctk.CTkFrame(popup, fg_color="transparent")
        control_frame.pack(fill="x", padx=15, pady=(0, 10))
        
        # Search Box
        search_var = tk.StringVar()
        search_entry = ctk.CTkEntry(control_frame, placeholder_text="🔍 Search schemes / ID / block...", height=35, fg_color="#f3f4f6", border_color=CLR_BORDER, text_color=CLR_TEXT, placeholder_text_color="#64748b", textvariable=search_var)
        search_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        
        block_filter_var = tk.StringVar(value="All Blocks")
        
        show_op_var = tk.BooleanVar(value=False)
        
        # Style configuration for a premium, Excel-like dark table
        import tkinter.ttk as ttk
        style = ttk.Style()
        style.theme_use('clam')
        
        sc = getattr(self, "_ui_scale", 1.0)
        style.configure("Nexus.Treeview",
                        background="#1e293b",
                        foreground="#f1f5f9",
                        rowheight=max(15, int(round(28 * sc))),
                        fieldbackground="#1e293b",
                        gridcolor="#334155",
                        font=("Segoe UI", max(7, int(round(10 * sc)))))
                        
        style.map("Nexus.Treeview",
                  background=[('selected', '#0ea5e9')],
                  foreground=[('selected', '#0f172a')])
                  
        style.configure("Nexus.Treeview.Heading",
                        background="#0f172a",
                        foreground="#0ea5e9",
                        font=("Segoe UI", max(7, int(round(10 * sc))), "bold"),
                        borderwidth=1,
                        bordercolor="#334155")
                        
        # Create a container frame for Treeview & Scrollbar
        table_frame = ctk.CTkFrame(popup, fg_color="transparent")
        table_frame.pack(fill="both", expand=True, padx=15, pady=(0, 15))
        
        # Columns definition
        cols = ("sr_no", "scheme_id", "name", "block_name", "timestamp")
        tree = ttk.Treeview(table_frame, columns=cols, show="headings", style="Nexus.Treeview")
        
        # Load bundled Master Schemes + custom user overrides
        master_data = {"by_scheme_id": {}, "by_scada_name": {}, "by_jjm_name": {}, "by_master_name": {}, "operators_by_id": {}, "operators_by_name": {}, "blocks": []}
        try:
            candidate_paths = [
                os.path.join(_PATCH_DIR, "master_schemes.json"),
                os.path.join(_BASE_DIR, "master_schemes.json"),
                os.path.join(getattr(sys, "_MEIPASS", ""), "master_schemes.json"),
                os.path.join(os.path.dirname(os.path.abspath(__file__)), "master_schemes.json"),
            ]
            for mp in candidate_paths:
                if mp and os.path.exists(mp):
                    with open(mp, "r", encoding="utf-8") as mf:
                        master_data = json.load(mf)
                    break
        except Exception as e_master:
            print("Failed to load master_schemes.json:", e_master)

        custom_master_file = os.path.join(_BASE_DIR, "custom_master_schemes.json")
        if os.path.exists(custom_master_file):
            try:
                with open(custom_master_file, "r", encoding="utf-8") as cf:
                    cm = json.load(cf)
                master_data.setdefault("by_scheme_id", {}).update(cm.get("by_scheme_id", {}))
                master_data.setdefault("by_scada_name", {}).update(cm.get("by_scada_name", {}))
                master_data.setdefault("by_jjm_name", {}).update(cm.get("by_jjm_name", {}))
                master_data.setdefault("operators_by_id", {}).update(cm.get("operators_by_id", {}))
                for b in cm.get("blocks", []):
                    if b and b not in master_data.setdefault("blocks", []):
                        master_data["blocks"].append(b)
                master_data["blocks"] = sorted(master_data["blocks"])
            except Exception as e_cm:
                print("Failed to load custom_master_schemes.json:", e_cm)

        rws_info_map = {}
        for section_key in ("by_scada_name", "by_jjm_name", "by_master_name"):
            for k, v in master_data.get(section_key, {}).items():
                nk = " ".join(k.lower().split())
                if nk not in rws_info_map:
                    rws_info_map[nk] = {"id": v.get("scheme_id", ""), "block": v.get("block", "")}
        by_id_map = master_data.get("by_scheme_id", {})
        ops_by_id_map = master_data.get("operators_by_id", {})
        ops_by_name_map = master_data.get("operators_by_name", {})
            
        def clean_key(txt):
            t = str(txt).lower().strip()
            for word in ["water supply scheme", "water supply", "scheme", "jjm", "supply", "w/s", "ws", "wtater"]:
                t = t.replace(word, "")
            t = "".join(c for c in t if c.isalnum() or c.isspace())
            return " ".join(t.split())
            
        rws_clean_map = {clean_key(k): v for k, v in rws_info_map.items()}

        # Block Filter Dropdown
        block_options = ["All Blocks"] + master_data.get("blocks", [])
        block_dropdown = ctk.CTkOptionMenu(
            control_frame,
            values=block_options,
            variable=block_filter_var,
            width=165, height=35,
            fg_color="#1e293b", button_color=CLR_CYAN, button_hover_color="#0284c7",
            text_color="#f1f5f9", font=("Segoe UI", 11, "bold"),
            command=lambda *_: update_list()
        )
        block_dropdown.pack(side="left", padx=(0, 10))
        
        base_headers_5 = {
            "sr_no": "Sr. No.",
            "scheme_id": "OHT Code / Scheme ID",
            "name": "Scheme / Gram Panchayat Name",
            "block_name": "Block Name",
            "timestamp": "Last Data Receive Date",
        }
        base_headers_7 = {
            "sr_no": "Sr. No.",
            "scheme_id": "OHT Code / Scheme ID",
            "name": "Scheme / Gram Panchayat Name",
            "block_name": "Block Name",
            "operator_name": "Operator Name",
            "operator_phone": "Operator Phone",
            "timestamp": "Last Data Receive Date",
        }

        # Define columns layout (scaled to current UI scale)
        def _sw(w, mw):
            return max(35, int(round(w * sc))), max(30, int(round(mw * sc)))

        w_sr, mw_sr = _sw(60, 50)
        w_id, mw_id = _sw(140, 90)
        w_nm, mw_nm = _sw(340, 160)
        w_bk, mw_bk = _sw(140, 80)
        w_ts, mw_ts = _sw(200, 110)
        tree.column("sr_no", width=w_sr, minwidth=mw_sr, anchor="center")
        tree.column("scheme_id", width=w_id, minwidth=mw_id, anchor="center")
        tree.column("name", width=w_nm, minwidth=mw_nm, anchor="w")
        tree.column("block_name", width=w_bk, minwidth=mw_bk, anchor="w")
        tree.column("timestamp", width=w_ts, minwidth=mw_ts, anchor="w")

        excel_ctrl = _ExcelTreeController(
            tree, popup, base_headers_5, sr_no_col="sr_no",
            on_render=lambda m, _t: header_lbl.configure(text=f"{title} (Filtered: {m} / Total: {len(items)})")
        )
        
        # Scrollbars (Vertical & Horizontal Grid Layout)
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)
        
        v_scrollbar = ctk.CTkScrollbar(table_frame, orientation="vertical", command=tree.yview)
        h_scrollbar = ctk.CTkScrollbar(table_frame, orientation="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=v_scrollbar.set, xscrollcommand=h_scrollbar.set)
        
        tree.grid(row=0, column=0, sticky="nsew")
        v_scrollbar.grid(row=0, column=1, sticky="ns")
        h_scrollbar.grid(row=1, column=0, sticky="ew")
        
        tree.bind("<Button-3>", lambda event, p=popup: self.show_context_menu(event, tree, "popup", p))
        tree.bind("<Button-2>", lambda event, p=popup: self.show_context_menu(event, tree, "popup", p))
        
        def update_list(*args):
            query = search_var.get().strip().lower()
            sel_block = block_filter_var.get()
            rows_out = []
            matched_count = 0
            for it in items:
                name_str = str(it)
                time_str = ""
                if hasattr(self, "jjm_gp_times") and name_str in self.jjm_gp_times:
                    time_str = self.jjm_gp_times[name_str]
                elif hasattr(self, "scada_gp_times") and name_str in self.scada_gp_times:
                    time_str = self.scada_gp_times[name_str]
                
                if not time_str or time_str == "N/A":
                    time_str = "No recent data"
                    
                # Look up ID and Block: 1) Scheme ID from JJM portal, 2) Exact name, 3) Clean key
                id_str = ""
                if hasattr(self, "jjm_gp_ids") and name_str in self.jjm_gp_ids:
                    id_str = str(self.jjm_gp_ids[name_str]).strip()
                
                block_str = ""
                if id_str and id_str in by_id_map:
                    block_str = by_id_map[id_str].get("block", "")
                else:
                    norm_name = " ".join(name_str.lower().split())
                    info = rws_info_map.get(norm_name) or rws_clean_map.get(clean_key(name_str))
                    if info:
                        if not id_str:
                            id_str = info['id']
                        block_str = info['block']

                # Apply Block filter and text search filter
                if sel_block != "All Blocks" and block_str.lower() != sel_block.lower():
                    continue
                if query and (query not in name_str.lower() and query not in id_str.lower() and query not in block_str.lower()):
                    continue

                matched_count += 1
                idx = matched_count
                    
                if show_op_var.get():
                    op_name = ""
                    op_phone = ""
                    clean_gp = clean_key(name_str)
                    m_op = ops_by_id_map.get(id_str) if id_str else None
                    if not m_op:
                        m_op = ops_by_name_map.get(" ".join(name_str.lower().split()))
                    if m_op:
                        op_name = m_op.get("operator_name", "")
                        op_phone = m_op.get("phone_number", "")
                    elif hasattr(self, "jjm_operator_data") and self.jjm_operator_data:
                        clean_gp = clean_key(name_str)
                        if name_str in self.jjm_operator_data:
                            op_name = self.jjm_operator_data[name_str].get("operator_name", "")
                            op_phone = self.jjm_operator_data[name_str].get("phone_number", "")
                        else:
                            for gp_key, o_info in self.jjm_operator_data.items():
                                if gp_key.lower().strip() == name_str.lower().strip() or clean_key(gp_key) == clean_gp:
                                    op_name = o_info.get("operator_name", "")
                                    op_phone = o_info.get("phone_number", "")
                                    break
                    rows_out.append((idx, id_str, name_str, block_str, op_name, op_phone, time_str))
                else:
                    rows_out.append((idx, id_str, name_str, block_str, time_str))
            excel_ctrl.set_rows(rows_out)

        def on_toggle_op():
            cur_sc = getattr(self, "_ui_scale", 1.0)
            def _cw(w, mw):
                return max(35, int(round(w * cur_sc))), max(30, int(round(mw * cur_sc)))
            if show_op_var.get():
                tree.configure(columns=("sr_no", "scheme_id", "name", "block_name", "operator_name", "operator_phone", "timestamp"))
                for cid, cw, cmw, anc in (
                    ("sr_no", 50, 45, "center"),
                    ("scheme_id", 120, 80, "center"),
                    ("name", 220, 140, "w"),
                    ("block_name", 110, 75, "w"),
                    ("operator_name", 120, 80, "w"),
                    ("operator_phone", 110, 80, "w"),
                    ("timestamp", 150, 95, "w"),
                ):
                    sw_v, smw_v = _cw(cw, cmw)
                    tree.column(cid, width=sw_v, minwidth=smw_v, anchor=anc)
                excel_ctrl.update_columns(base_headers_7)
            else:
                tree.configure(columns=("sr_no", "scheme_id", "name", "block_name", "timestamp"))
                for cid, cw, cmw, anc in (
                    ("sr_no", 60, 50, "center"),
                    ("scheme_id", 140, 90, "center"),
                    ("name", 340, 160, "w"),
                    ("block_name", 140, 80, "w"),
                    ("timestamp", 200, 110, "w"),
                ):
                    sw_v, smw_v = _cw(cw, cmw)
                    tree.column(cid, width=sw_v, minwidth=smw_v, anchor=anc)
                excel_ctrl.update_columns(base_headers_5)
                
            update_list()

        op_toggle = ctk.CTkSwitch(control_frame, text="Show Operator Info", progress_color=CLR_CYAN, variable=show_op_var, command=on_toggle_op)
        op_toggle.pack(side="right")

        search_var.trace_add("write", update_list)
        
        # Initial fill
        update_list()
        search_entry.focus()

        # Add Action Buttons Frame at the bottom
        btn_frame = ctk.CTkFrame(popup, fg_color="transparent")
        btn_frame.pack(fill="x", padx=15, pady=(0, 15))
        
        def copy_data():
            if show_op_var.get():
                headers = ["Sr. No.", "OHT Code / Scheme ID", "Scheme / Gram Panchayat Name", "Block Name", "Operator Name", "Operator Phone", "Last Data Receive Date"]
            else:
                headers = ["Sr. No.", "OHT Code / Scheme ID", "Scheme / Gram Panchayat Name", "Block Name", "Last Data Receive Date"]
            lines = ["\t".join(headers)]
            for k in tree.get_children(""):
                vals = [str(x) for x in tree.item(k, "values")]
                lines.append("\t".join(vals))
            data_str = "\n".join(lines)
            popup.clipboard_clear()
            popup.clipboard_append(data_str)
            messagebox.showinfo("Success", "Table data copied to clipboard!", parent=popup)

        def download_data():
            filepath = filedialog.asksaveasfilename(
                parent=popup,
                title="Export Table Data",
                defaultextension=".csv",
                filetypes=[("CSV Files", "*.csv"), ("Text Files", "*.txt")],
                initialfile=f"{title.replace(' ', '_')}_export.csv"
            )
            if filepath:
                try:
                    import csv
                    with open(filepath, "w", newline="", encoding="utf-8") as f:
                        writer = csv.writer(f)
                        if show_op_var.get():
                            headers = ["Sr. No.", "OHT Code / Scheme ID", "Scheme / Gram Panchayat Name", "Block Name", "Operator Name", "Operator Phone", "Last Data Receive Date"]
                        else:
                            headers = ["Sr. No.", "OHT Code / Scheme ID", "Scheme / Gram Panchayat Name", "Block Name", "Last Data Receive Date"]
                        writer.writerow(headers)
                        for k in tree.get_children(""):
                            writer.writerow(tree.item(k, "values"))
                    messagebox.showinfo("Success", f"Data exported successfully to:\n{filepath}", parent=popup)
                except Exception as e:
                    messagebox.showerror("Error", f"Failed to export data: {e}", parent=popup)

        def open_edit_scheme_dialog():
            sel = tree.selection()
            init_id = ""
            init_name = ""
            init_block = ""
            init_op = ""
            init_phone = ""
            if sel:
                vals = tree.item(sel[0], "values")
                if len(vals) >= 4:
                    init_id = str(vals[1]).strip()
                    init_name = str(vals[2]).strip()
                    init_block = str(vals[3]).strip()
                if len(vals) >= 7:
                    init_op = str(vals[4]).strip()
                    init_phone = str(vals[5]).strip()

            dlg = ctk.CTkToplevel(popup)
            dlg.title("Add / Edit Scheme ID & Operator")
            dlg.geometry("460x430")
            dlg.transient(popup)
            dlg.configure(fg_color="#0f172a")

            ctk.CTkLabel(dlg, text="✏️ Add / Edit Scheme Mapping", font=("Segoe UI", 14, "bold"), text_color=CLR_CYAN).pack(pady=(14, 4))
            ctk.CTkLabel(dlg, text="Enter Scheme ID and click Lookup to auto-fill Block & Operator from Master.", font=("Segoe UI", 10), text_color="#94a3b8").pack(pady=(0, 10))

            frm = ctk.CTkFrame(dlg, fg_color="#1e293b", corner_radius=10)
            frm.pack(fill="both", expand=True, padx=16, pady=(0, 12))

            def _field(lbl_txt, init_val):
                ctk.CTkLabel(frm, text=lbl_txt, font=("Segoe UI", 10, "bold"), text_color="#cbd5e1").pack(anchor="w", padx=14, pady=(8, 2))
                ent = ctk.CTkEntry(frm, height=32, fg_color="#0f172a", border_color="#334155", text_color="#f1f5f9")
                if init_val:
                    ent.insert(0, init_val)
                ent.pack(fill="x", padx=14)
                return ent

            ent_name = _field("Scheme / GP Name", init_name)
            id_row = ctk.CTkFrame(frm, fg_color="transparent")
            id_row.pack(fill="x", padx=14, pady=(8, 0))
            ctk.CTkLabel(id_row, text="Scheme ID", font=("Segoe UI", 10, "bold"), text_color="#cbd5e1").pack(anchor="w")
            id_inner = ctk.CTkFrame(id_row, fg_color="transparent")
            id_inner.pack(fill="x", pady=(2, 0))
            ent_id = ctk.CTkEntry(id_inner, height=32, fg_color="#0f172a", border_color="#334155", text_color="#f1f5f9")
            if init_id:
                ent_id.insert(0, init_id)
            ent_id.pack(side="left", fill="x", expand=True, padx=(0, 8))

            ent_block = _field("Block Name", init_block)
            ent_op = _field("Pump Operator Name", init_op)
            ent_phone = _field("Operator Mobile Number", init_phone)

            def do_lookup_by_id():
                sid = ent_id.get().strip()
                if not sid:
                    return
                m_entry = by_id_map.get(sid)
                if m_entry:
                    if m_entry.get("block"):
                        ent_block.delete(0, tk.END)
                        ent_block.insert(0, m_entry["block"])
                    if not ent_name.get().strip():
                        nm = m_entry.get("scada_name") or m_entry.get("jjm_name") or m_entry.get("master_name") or ""
                        if nm:
                            ent_name.insert(0, nm)
                op_entry = ops_by_id_map.get(sid)
                if op_entry:
                    ent_op.delete(0, tk.END)
                    ent_op.insert(0, op_entry.get("operator_name", ""))
                    ent_phone.delete(0, tk.END)
                    ent_phone.insert(0, op_entry.get("phone_number", ""))

            ctk.CTkButton(id_inner, text="🔍 Lookup", width=85, height=32, fg_color=CLR_CYAN, command=do_lookup_by_id).pack(side="right")

            def save_custom_scheme():
                sname = ent_name.get().strip()
                sid = ent_id.get().strip()
                blk = ent_block.get().strip()
                opn = ent_op.get().strip()
                ph = ent_phone.get().strip()
                if not sname:
                    messagebox.showwarning("Required", "Scheme / GP Name is required.", parent=dlg)
                    return

                cm = {"by_scheme_id": {}, "by_scada_name": {}, "by_jjm_name": {}, "operators_by_id": {}, "blocks": []}
                if os.path.exists(custom_master_file):
                    try:
                        with open(custom_master_file, "r", encoding="utf-8") as cf:
                            cm = json.load(cf)
                    except Exception:
                        pass
                norm_n = " ".join(sname.lower().split())
                if sid:
                    cm.setdefault("by_scheme_id", {})[sid] = {"scheme_id": sid, "block": blk, "scada_name": sname, "jjm_name": sname}
                    by_id_map[sid] = cm["by_scheme_id"][sid]
                cm.setdefault("by_scada_name", {})[norm_n] = {"scheme_id": sid, "block": blk}
                cm.setdefault("by_jjm_name", {})[norm_n] = {"scheme_id": sid, "block": blk}
                rws_info_map[norm_n] = {"id": sid, "block": blk}
                rws_clean_map[clean_key(sname)] = {"id": sid, "block": blk}

                if blk and blk not in cm.setdefault("blocks", []):
                    cm["blocks"].append(blk)
                if blk and blk not in block_options:
                    block_options.append(blk)
                    block_dropdown.configure(values=["All Blocks"] + sorted(b for b in block_options if b != "All Blocks"))

                if sid and (opn or ph):
                    op_obj = {"operator_name": opn, "phone_number": ph, "gp_name": sname, "block": blk, "scheme_id": sid}
                    cm.setdefault("operators_by_id", {})[sid] = op_obj
                    ops_by_id_map[sid] = op_obj

                if opn or ph:
                    if not hasattr(self, "jjm_operator_data"):
                        self.jjm_operator_data = {}
                    self.jjm_operator_data[sname] = {
                        "operator_name": opn,
                        "phone_number": ph,
                        "block_name": blk,
                        "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M")
                    }
                    if hasattr(self, "save_local_operators"):
                        try:
                            self.save_local_operators()
                        except Exception:
                            pass

                with open(custom_master_file, "w", encoding="utf-8") as cf:
                    json.dump(cm, cf, indent=2, ensure_ascii=False)

                if sid:
                    self._sync_custom_schemes_cloud([{
                        "scheme_id": sid, "gp_name": sname, "block_name": blk,
                        "operator_name": opn, "phone_number": ph,
                        "last_updated": int(time.time())
                    }])

                update_list()
                dlg.destroy()

            ctk.CTkButton(dlg, text="💾 Save Mapping", height=36, fg_color=CLR_GREEN, hover_color="#059669", font=("Segoe UI", 12, "bold"), command=save_custom_scheme).pack(fill="x", padx=16, pady=(0, 14))

        copy_btn = ctk.CTkButton(btn_frame, text="📋 Copy Table", width=120, height=36, font=("Segoe UI", 12, "bold"), fg_color=CLR_CYAN, hover_color="#0284c7", command=copy_data)
        copy_btn.pack(side="left", padx=(0, 10))
        
        export_btn = ctk.CTkButton(btn_frame, text="💾 Export CSV", width=120, height=36, font=("Segoe UI", 12, "bold"), fg_color=CLR_GREEN, hover_color="#059669", command=download_data)
        export_btn.pack(side="left", padx=(0, 10))

        edit_btn = ctk.CTkButton(btn_frame, text="✏️ Add / Edit Scheme ID", width=170, height=36, font=("Segoe UI", 12, "bold"), fg_color="#7c3aed", hover_color="#6d28d9", command=open_edit_scheme_dialog)
        edit_btn.pack(side="left")
        
        close_btn = ctk.CTkButton(btn_frame, text="Close", width=100, height=36, font=("Segoe UI", 12, "bold"), fg_color="transparent", border_width=1, border_color=CLR_BORDER, text_color=CLR_DIM, command=popup.destroy)
        close_btn.pack(side="right")


    # --- UI Thread Safety Wrappers ---
    def safe_log_update(self, text):
        self.after(0, lambda: self._log_update(text))

    def _log_update(self, text):
        self.log_terminal.insert("end", f"{text}\n")
        self.log_terminal.see("end")

    def safe_history_update(self, text):
        self.after(0, lambda: self._history_update(text))

    def _history_update(self, text):
        self.history_terminal.insert("end", f"{text}\n")
        self.history_terminal.see("end")

    def safe_report_update(self, report_text, preview_text):
        self.after(0, lambda: self._report_update(report_text, preview_text))

    def _report_update(self, report_text, preview_text):
        if hasattr(self, 'report_terminal'):
            try:
                self.report_terminal.delete("1.0", "end")
                self.report_terminal.insert("end", report_text)
            except Exception: pass
        self.preview_terminal.delete("1.0", "end")
        self.preview_terminal.insert("end", preview_text)

    # ==================================================
    # 🤖 CORE LOGIC
    # ==================================================
    
    def rebuild_history_log(self):
        self.after(0, lambda: self.history_terminal.delete("1.0", "end"))
        files = glob.glob(os.path.join(self.watch_folder, '*.xlsx'))
        raw_files = [f for f in files if not os.path.basename(f).startswith("Final_Daily_Report")]
        raw_files.sort(key=os.path.getctime)
        
        if raw_files:
            self.safe_history_update(f"[SYS] Fetched {len(raw_files)} data modules from workspace.")
            self.safe_history_update("[SYS] Initializing core engine...\n")
            for f in raw_files:
                try:
                    df = pd.read_excel(f, header=None, nrows=15)
                    header_row = df.notna().sum(axis=1).idxmax()
                    df = pd.read_excel(f, header=header_row)
                    df.columns = [str(c).strip().lower() for c in df.columns]
                    dt_col = next((c for c in df.columns if "date" in c or "time" in c), df.columns[-1])
                    df[dt_col] = pd.to_datetime(df[dt_col], errors="coerce", format="mixed")
                    today = datetime.today().date()
                    
                    synced = len(df[df[dt_col].dt.date == today])
                    not_synced = len(df[df[dt_col].dt.date != today])
                    
                    c_time = datetime.fromtimestamp(os.path.getctime(f))
                    timestamp = c_time.strftime("%b %d - %I:%M %p")
                    self.safe_history_update(f"[+] Mapped: {timestamp} | Sync: {synced:03d} | Unsync: {not_synced:03d}")
                except Exception:
                    pass
        else:
             self.safe_history_update("[SYS] Workspace empty. Awaiting first download...")

    def auto_fetch_jjm_count(self, force=False):
        """Lightweight HTTP fetch — cached for 2 minutes unless forced."""
        if not force and (time.time() - self._jjm_cache["timestamp"]) < 120:
            return self._jjm_cache["count"]

        self.safe_log_update("> [WEB] Connecting to JJM UP Portal...")
        url = "https://jjm.up.gov.in/site/OS_AutomationIntegration_DistrictWise"
        try:
            hdrs = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}
            response = requests.get(url, headers=hdrs, timeout=15, verify=False)

            if response.status_code != 200:
                self.safe_log_update(f"❌ [WEB] Website rejected connection (HTTP {response.status_code})")
                return "0"

            self.safe_log_update("> [WEB] Connection successful! Reading data table...")
            soup = BeautifulSoup(response.text, 'html.parser')
            tables = soup.find_all('table')

            if not tables:
                self.safe_log_update("❌ [WEB] Error: Table not found on the page.")
                return "0"

            current_district = ""
            for row in tables[0].find_all('tr'):
                cells = row.find_all(['td', 'th'])
                texts = [c.text.strip() for c in cells]

                # Track district across rows (Sitapur & NCC may be on different rows)
                for text in texts:
                    if "Sitapur" in text:
                        current_district = "Sitapur"
                        break

                if current_district == "Sitapur":
                    agency_idx = -1
                    for i, t in enumerate(texts):
                        if "NCC" in t.upper():
                            agency_idx = i
                            break

                    if agency_idx != -1:
                        self.safe_log_update("🎯 [WEB] Found Sitapur → NCC Ltd!")
                        try:
                            tot_val = texts[agency_idx + 8]
                            live_val = texts[agency_idx + 10]
                            not_recv_val = texts[agency_idx + 11]
                            
                            if not hasattr(self, "jjm_gp_times"):
                                self.jjm_gp_times = {}

                            def fetch_list(col_idx):
                                try:
                                    a_tag = cells[col_idx].find('a')
                                    if a_tag and a_tag.has_attr('href'):
                                        link_url = 'https://jjm.up.gov.in' + a_tag['href']
                                        r = requests.get(link_url, headers=hdrs, timeout=15, verify=False)
                                        s = BeautifulSoup(r.text, 'html.parser')
                                        t = s.find_all('table')
                                        if t:
                                            names = []
                                            for r_ in t[0].find_all('tr')[1:]:
                                                c_ = [c.text.strip() for c in r_.find_all(['td', 'th'])]
                                                if len(c_) > 9 and c_[0].isdigit():
                                                    name = c_[6]
                                                    last_date = c_[9]
                                                    scheme_id = c_[5]
                                                    names.append(name)
                                                    self.jjm_gp_times[name] = last_date
                                                    if not hasattr(self, "jjm_gp_ids"):
                                                        self.jjm_gp_ids = {}
                                                    self.jjm_gp_ids[name] = scheme_id
                                            return sorted(names)
                                except Exception:
                                    pass
                                return []

                            self.safe_log_update("> [WEB] Deeply fetching per-scheme JJM breakdowns (may take a few seconds)...")
                            tot_list = fetch_list(agency_idx + 8)
                            live_list = fetch_list(agency_idx + 10)
                            not_recv_list = fetch_list(agency_idx + 11)
                            
                            leftover_list = sorted(list(set(tot_list) - set(live_list) - set(not_recv_list)))
                            
                            # Determine daily new JJM schemes
                            daily_new_jjm = []
                            if tot_list:
                                try:
                                    os.makedirs(self.watch_folder, exist_ok=True)
                                    baseline_path = os.path.join(self.watch_folder, "jjm_baseline.json")
                                    if not os.path.exists(baseline_path):
                                        with open(baseline_path, "w", encoding="utf-8") as f_base:
                                            json.dump(tot_list, f_base)
                                    else:
                                        with open(baseline_path, "r", encoding="utf-8") as f_base:
                                            baseline_list = json.load(f_base)
                                        if isinstance(baseline_list, list):
                                            daily_new_jjm = list(set(tot_list) - set(baseline_list))
                                except Exception as e_base:
                                    self.safe_log_update(f"⚠️ Could not process JJM baseline: {e_base}")

                            tot_connected = int(re.sub(r'\D', '', tot_val) or 0)
                            live_connected = int(re.sub(r'\D', '', live_val) or 0)
                            not_received = int(re.sub(r'\D', '', not_recv_val) or 0)
                            leftover = tot_connected - live_connected - not_received
                            
                            self.safe_log_update(f"⮑ [WEB] Fetched -> Total: {tot_connected}, Live: {live_connected}, Not Received: {not_received}, Remaining: {leftover}")
                            
                            result = {
                                "total": str(tot_connected),
                                "live": str(live_connected),
                                "not_received": str(not_received),
                                "leftover": str(leftover),
                                "_lists": {
                                    "total": tot_list,
                                    "live": live_list,
                                    "not_received": not_recv_list,
                                    "leftover": leftover_list,
                                    "new": sorted(daily_new_jjm)
                                }
                            }
                            self._jjm_cache = {"count": result, "timestamp": time.time()}
                            return result
                        except IndexError:
                            self.safe_log_update("❌ [WEB] Table structure mismatch — column offset wrong.")
                            return {"total": "0", "live": "0", "not_received": "0", "leftover": "0"}

            self.safe_log_update("❌ [WEB] Sitapur NCC Ltd data not found in table.")
            return {"total": "0", "live": "0", "not_received": "0", "leftover": "0"}
        except Exception as e:
            self.safe_log_update(f"❌ [WEB] Connection failed: {str(e)}")
            return {"total": "0", "live": "0", "not_received": "0", "leftover": "0"}

    def robot_portal_download(self, force=False):
        with self.browser_lock:
            self.safe_log_update("\n[SYS] Initiating portal data pull...")
            if not getattr(self, "_intro_played_once", False):
                self._intro_played_once = True
                self.after(0, lambda: self.play_intro_video(lambda: None))

            # ── ANTI-DUPLICATE DEBOUNCE: Skip if we just downloaded data ──
            existing_files = glob.glob(os.path.join(self.watch_folder, '*.xlsx'))
            if not force and existing_files:
                latest_file = max(existing_files, key=os.path.getctime)
                if (time.time() - os.path.getctime(latest_file)) < 60: # 1 minute
                    self.safe_log_update("⚠️ System pulled data less than a minute ago. Using recent data...")
                    self.analyze_data(latest_file)
                    return

            driver = None
            downloaded_file = None
            try:
                if not MY_USER or not MY_PASS:
                    self.safe_log_update("❌ Error: Credentials missing in .env file.")
                    return

                # Snapshot files before download so we can detect the NEW one
                before_files = set(glob.glob(os.path.join(self.watch_folder, '*.xlsx')))

                self.safe_log_update("> [PORTAL] Launching browser & navigating to login page...")
                driver = self._launch_chrome_driver(is_download=True)
                driver.get(PORTAL_URL)
                wait = WebDriverWait(driver, 25)

                self.safe_log_update("> [PORTAL] Waiting for login form...")
                wait.until(EC.presence_of_element_located((By.ID, "username"))).send_keys(MY_USER)
                driver.find_element(By.ID, "password").send_keys(MY_PASS)

                self.safe_log_update(f"> [PORTAL] Selecting district: {MY_DISTRICT}...")
                dropdown = Select(driver.find_element(By.ID, "selectDistt"))
                for opt in dropdown.options:
                    if MY_DISTRICT.lower() in opt.text.lower():
                        dropdown.select_by_visible_text(opt.text)
                        break

                driver.find_element(By.NAME, "login").click()
                self.safe_log_update("> [PORTAL] Login submitted. Waiting for dashboard to load...")
                time.sleep(6)

                self.safe_log_update("> [PORTAL] Dashboard loaded. Triggering Excel export...")
                btn = wait.until(EC.element_to_be_clickable((By.XPATH, "//button[contains(@class, 'buttons-excel')]")))
                driver.execute_script("arguments[0].click();", btn)
                self.safe_log_update("> [PORTAL] Export clicked. Polling for downloaded file (max 60s)...")

                # Poll until a NEW .xlsx appears in watch_folder (up to 60 seconds)
                timeout, elapsed = 60, 0
                while elapsed < timeout:
                    time.sleep(2); elapsed += 2
                    current_files = set(glob.glob(os.path.join(self.watch_folder, '*.xlsx')))
                    new_files = [f for f in current_files - before_files
                                 if not os.path.basename(f).startswith("Final_Daily_Report")]
                    if new_files:
                        df_tmp = max(new_files, key=os.path.getctime)
                        try:
                            # Verify no temporary chrome downloads are active & file has data
                            if os.path.getsize(df_tmp) > 0 and not glob.glob(os.path.join(self.watch_folder, '*.crdownload')):
                                time.sleep(1) # Extra buffer for I/O flush
                                downloaded_file = df_tmp
                                self.safe_log_update(f"✅ [PORTAL] File captured: {os.path.basename(downloaded_file)}")
                                break
                        except Exception:
                            pass

                if not downloaded_file:
                    self.safe_log_update("❌ [PORTAL] Download timed out — no new file detected.")

            except Exception as e:
                self.safe_log_update(f"❌ Portal Error: {str(e)}")
            finally:
                # ⚠️ CRITICAL: Close portal browser BEFORE opening JJM browser
                # Both use the same Chrome profile — only one can be open at a time
                if driver:
                    driver.quit()
                    self.safe_log_update("> [PORTAL] Browser closed.")

            # Analyze AFTER browser is fully closed (avoids Chrome profile conflict)
            if downloaded_file:
                self.rebuild_history_log()
                self.analyze_data(downloaded_file)

    def analyze_data(self, latest_file_path):
        try:
            jjm_data = self.auto_fetch_jjm_count()
            if isinstance(jjm_data, str) or not jjm_data:
                jjm_data = {"total": "0", "live": "0", "not_received": "0", "leftover": "0"}
                
            jjm_live = jjm_data.get("live", "0")
            jjm_total = jjm_data.get("total", "0")
            jjm_not_recv = jjm_data.get("not_received", "0")
            jjm_leftover = jjm_data.get("leftover", "0")
            
            jjm_lists = jjm_data.get("_lists", {})
            if jjm_lists:
                self.jjm_list_data["total"] = jjm_lists.get("total", ["Data could not be fetched internally."])
                self.jjm_list_data["live"] = jjm_lists.get("live", ["Data could not be fetched internally."])
                self.jjm_list_data["not_recv"] = jjm_lists.get("not_received", ["Data could not be fetched internally."])
                self.jjm_list_data["leftover"] = jjm_lists.get("leftover", ["Data could not be fetched internally."])
                self.jjm_list_data["new"] = jjm_lists.get("new", [])

            df = pd.read_excel(latest_file_path, header=None, nrows=15)
            header_row = df.notna().sum(axis=1).idxmax()
            df = pd.read_excel(latest_file_path, header=header_row)
            df.columns = [str(c).strip().lower() for c in df.columns]
            
            gp_col = next((c for c in df.columns if "gp" in c or "panchayat" in c or "name" in c), df.columns[1])
            dt_col = next((c for c in df.columns if "date" in c or "time" in c), df.columns[-1])
            
            df[dt_col] = pd.to_datetime(df[dt_col], errors="coerce", format="mixed")
            today = datetime.today().date()
            
            synced = df[df[dt_col].dt.date == today]
            not_synced = df[df[dt_col].dt.date != today]
            
            # Identify Newly Added GPs by comparing against the FIRST file of today
            files = glob.glob(os.path.join(self.watch_folder, '*.xlsx'))
            raw_files = [f for f in files if not os.path.basename(f).startswith("Final_Daily_Report")]
            raw_files.sort(key=os.path.getctime)
            
            daily_new_gps = []
            if len(raw_files) > 1:
                first_file = raw_files[0]
                if first_file != latest_file_path:
                    try:
                        df_old = pd.read_excel(first_file, header=None, nrows=15)
                        h_row = df_old.notna().sum(axis=1).idxmax()
                        df_old = pd.read_excel(first_file, header=h_row)
                        df_old.columns = [str(c).strip().lower() for c in df_old.columns]
                        old_gp_col = next((c for c in df_old.columns if "gp" in c or "panchayat" in c or "name" in c), df_old.columns[1])
                        old_gps_baseline = set(df_old[old_gp_col].dropna().astype(str).unique())
                        
                        current_gps = set(df[gp_col].dropna().astype(str).unique())
                        daily_new_gps = list(current_gps - old_gps_baseline)
                    except: pass
            
            new_gp_count = len(daily_new_gps)
            
            new_gp_text = ""
            if new_gp_count > 0:
                joined_names = ", ".join(sorted(daily_new_gps))
                new_gp_text = f"\nNewly Added Schemes- {new_gp_count} ({joined_names})"
                
            new_jjm_count = len(self.jjm_list_data.get("new", []))
            new_jjm_text = ""
            if new_jjm_count > 0:
                joined_jjm_names = ", ".join(sorted(self.jjm_list_data["new"]))
                new_jjm_text = f"\nNewly Added Schemes in JJM- {new_jjm_count} ({joined_jjm_names})"
            
            report = f"JJM PORTAL LIVE: {jjm_live} | TOTAL: {jjm_total} | NOT REC: {jjm_not_recv} | MISSING: {jjm_leftover} | NEW ADDED: {new_jjm_count}\nSCADA TOTAL: {len(df)}\nSYNCED: {len(synced)}\nUNSYNCED: {len(not_synced)}\nNEW ADDED: {new_gp_count}\n\n"
            report += "✅ SYNCED LIST:\n" + ", ".join(synced[gp_col].astype(str).tolist()) + "\n\n"
            report += "❌ NOT SYNCED LIST:\n" + ", ".join(not_synced[gp_col].astype(str).tolist()) + "\n\n"
            if new_gp_count > 0:
                report += "⭐ NEWLY ADDED LIST:\n" + joined_names + "\n\n"
            if new_jjm_count > 0:
                report += "🌟 NEWLY ADDED IN JJM:\n" + joined_jjm_names
            
            greet = "Good Evening Sir," if datetime.now().hour >= 16 else ("Good Afternoon Sir," if datetime.now().hour >= 12 else "Good Morning Sir,")
            preview = f"Date: {datetime.today().strftime('%d.%m.%Y')}\n\n{greet}\nNo of schemes connected with SCADA- {len(synced)}\nNo of schemes Lives in JJM Portal- {jjm_live}{new_gp_text}{new_jjm_text}\n\nToday Schemes listed in SCADA- {len(df)}."
            
            self.last_analysis_msg = preview
            self.safe_report_update(report, preview)
            
            # --- Update UI Labels ---
            self.scada_gp_times = {}
            for _, row in df.iterrows():
                gp_name = str(row[gp_col]).strip()
                dt_val = row[dt_col]
                if pd.notna(dt_val):
                    dt_str = dt_val.strftime("%Y-%m-%d %H:%M")
                else:
                    dt_str = "N/A"
                self.scada_gp_times[gp_name] = dt_str

            self.scada_data["total"] = sorted(df[gp_col].dropna().astype(str).tolist())
            self.scada_data["synced"] = sorted(synced[gp_col].dropna().astype(str).tolist())
            self.scada_data["not_synced"] = sorted(not_synced[gp_col].dropna().astype(str).tolist())
            self.scada_data["new"] = sorted(daily_new_gps)
            
            # If the phone book is empty, fetch all schemes from the SCADA data for the first time.
            # Otherwise, just add any newly added schemes from today's SCADA data.
            if not hasattr(self, "scada_operator_data") or self.scada_operator_data is None:
                self.scada_operator_data = {}
                self.load_local_operators()
            
            gps_to_add = []
            is_jjm_file = "jjm" in os.path.basename(latest_file_path).lower() or "jal jeevan" in os.path.basename(latest_file_path).lower()
            if not is_jjm_file:
                if not self.scada_operator_data:
                    gps_to_add = self.scada_data.get("total", [])
                    self.safe_log_update("[SYS] SCADA Operator phone book is empty. Populating all SCADA schemes for the first time...")
                else:
                    gps_to_add = self.scada_data.get("new", [])
                
            has_new_ops = False
            
            # Block mapping logic removed; autofill disabled.
                        
            for gp in gps_to_add:
                if gp not in self.scada_operator_data:
                    self.scada_operator_data[gp] = {
                        "gp_name": gp,
                        "block_name": "",
                        "operator_name": "",
                        "phone_number": "",
                        "last_updated": 0,
                        "hwid": ""
                    }
                    has_new_ops = True
            if has_new_ops:
                self.save_local_operators()
                # Ensure the current active reference is correct if in SCADA mode
                if getattr(self, "op_mode", "scada") == "scada":
                    self.operator_data = self.scada_operator_data

            # ── JJM Phonebook Auto-Population ──
            # If the JJM phone book is empty, populate from all currently active JJM schemes pulled from the portal.
            # Otherwise, just add any newly added JJM schemes from the portal.
            if not hasattr(self, "jjm_operator_data") or self.jjm_operator_data is None:
                self.jjm_operator_data = {}
                self.load_local_operators()
                
            jjm_gps_to_add = []
            if not self.jjm_operator_data:
                jjm_gps_to_add = self.jjm_list_data.get("total", [])
                if jjm_gps_to_add and jjm_gps_to_add != ["Data could not be fetched internally."]:
                    self.safe_log_update("[SYS] JJM Operator phone book is empty. Populating all pulled JJM schemes for the first time...")
            else:
                jjm_gps_to_add = self.jjm_list_data.get("new", [])
                
            has_new_jjm = False
            for gp in jjm_gps_to_add:
                if gp and gp != "Data could not be fetched internally." and gp not in self.jjm_operator_data:
                    self.jjm_operator_data[gp] = {
                        "gp_name": gp,
                        "block_name": "",
                        "operator_name": "",
                        "phone_number": "",
                        "last_updated": 0,
                        "hwid": ""
                    }
                    has_new_jjm = True
            if has_new_jjm:
                self.save_local_operators()
                # Ensure the current active reference is correct if in JJM mode
                if getattr(self, "op_mode", "scada") == "jjm":
                    self.operator_data = self.jjm_operator_data
            
            # --- Update UI Labels ---
            self.after(0, lambda: self.jjm_total_lbl.configure(text=str(jjm_total)))
            self.after(0, lambda: self.jjm_live_lbl.configure(text=str(jjm_live)))
            self.after(0, lambda: self.jjm_not_recv_lbl.configure(text=str(jjm_not_recv)))
            self.after(0, lambda: self.jjm_leftover_lbl.configure(text=str(jjm_leftover)))
            self.after(0, lambda: self.jjm_new_lbl.configure(text=str(new_jjm_count)))
 
            self.after(0, lambda: self.scada_total_lbl.configure(text=str(len(self.scada_data["total"]))))
            self.after(0, lambda: self.scada_sync_lbl.configure(text=str(len(self.scada_data["synced"]))))
            self.after(0, lambda: self.scada_unsync_lbl.configure(text=str(len(self.scada_data["not_synced"]))))
            self.after(0, lambda: self.scada_new_lbl.configure(text=str(len(self.scada_data["new"]))))
            self.after(0, self.refresh_notebook_table)
            try:
                self._reconcile_m5_with_downloads()
                self.after(0, self.refresh_master5_tab)
            except Exception as _m5_e:
                print(f"Master5 auto-reconcile err: {_m5_e}")
            
            timestamp = datetime.now().strftime("%b %d - %I:%M %p")
            history_line = f"[+] Mapped: {timestamp} | Sync: {len(synced):03d} | Unsync: {len(not_synced):03d}"
            self.safe_history_update(history_line)
            
            # --- Export Live Data for Bot ---
            try:
                export_data = {
                    "jjm": {
                        "total": str(jjm_total),
                        "live": str(jjm_live),
                        "not_received": str(jjm_not_recv),
                        "leftover": str(jjm_leftover),
                        "new_count": str(new_jjm_count),
                        "new_list": self.jjm_list_data.get("new", []),
                        "_lists": self.jjm_list_data
                    },
                    "scada": {
                        "total": str(len(self.scada_data["total"])),
                        "synced": str(len(self.scada_data["synced"])),
                        "unsynced": str(len(self.scada_data["not_synced"])),
                        "new_count": str(len(self.scada_data["new"])),
                        "new_list": self.scada_data["new"]
                    },
                    "timestamp": datetime.now().isoformat()
                }
                export_path = os.path.join(self.watch_folder, "nexus_live_data.json")
                with open(export_path, "w") as f:
                    json.dump(export_data, f)
                self.safe_log_update("[SYS] Live data JSON exported for bot.")
            except Exception as e:
                self.safe_log_update(f"⚠️ Could not export live JSON: {e}")
                
            self.safe_log_update("[SYS] Data structured and ready for export.")

            # --- Report live counts to Control Tower (powers /count, /today, /lastfile chat commands) ---
            threading.Thread(
                target=self._post_stats_to_server,
                args=(jjm_total, jjm_live, jjm_not_recv, jjm_leftover, new_jjm_count,
                      len(self.scada_data["total"]), len(self.scada_data["synced"]),
                      len(self.scada_data["not_synced"]), len(self.scada_data["new"]),
                      os.path.basename(latest_file_path)),
                daemon=True
            ).start()

        except Exception as e: self.safe_log_update(f"❌ Analysis Fail: {str(e)}")

    def _post_stats_to_server(self, jjm_total, jjm_live, jjm_not_recv, jjm_missing, jjm_new,
                               scada_total, scada_synced, scada_not_synced, scada_new, last_file):
        """Posts live JJM+SCADA counts to the Control Tower server so admin chat commands return real data."""
        try:
            hwid = self._get_hwid()
            payload = {
                "hwid": hwid,
                "jjm_total": jjm_total,
                "jjm_live": jjm_live,
                "jjm_not_received": jjm_not_recv,
                "jjm_missing": jjm_missing,
                "jjm_new": jjm_new,
                "scada_total": scada_total,
                "scada_synced": scada_synced,
                "scada_not_synced": scada_not_synced,
                "scada_new": scada_new,
                "last_report_file": last_file
            }
            resp = requests.post("http://devash.in/api/report_stats", json=payload, timeout=8)
            if resp.status_code == 200:
                self.safe_log_update("[SYS] Live stats synced to Control Tower ✅")
            else:
                self.safe_log_update(f"[WARN] Stats sync: HTTP {resp.status_code}")
        except Exception as e:
            self.safe_log_update(f"[WARN] Could not sync stats to server: {e}")

    def generate_final_report(self):
        self.safe_log_update("\n[SYS] Generating End of Day Final Report...")
        files = glob.glob(os.path.join(self.watch_folder, '*.xlsx'))
        raw_files = [f for f in files if not os.path.basename(f).startswith("Final_Daily_Report")]
        
        if not raw_files:
            self.safe_log_update("❌ No raw data files found for today.")
            return

        def detect_hour(filepath):
            filename = os.path.basename(filepath)
            date_match = re.search(r'(\d{8})_(\d{4})', filename)
            if date_match:
                try:
                    dt_obj = datetime.strptime(f"{date_match.group(1)}_{date_match.group(2)}", "%Y%m%d_%H%M")
                    return dt_obj, dt_obj.strftime("%b %d - %I:%M %p")
                except ValueError: pass

            time_match = re.search(r'_(\d{4})|(\d{4})', filename)
            if time_match:
                t = time_match.group(1) or time_match.group(2)
                try:
                    time_obj = datetime.strptime(t, "%H%M").time()
                    file_date = datetime.fromtimestamp(os.path.getmtime(filepath)).date()
                    dt_obj = datetime.combine(file_date, time_obj)
                    return dt_obj, dt_obj.strftime("%b %d - %I:%M %p")
                except ValueError: pass
                    
            try:
                timestamp = os.path.getmtime(filepath)
                dt_obj = datetime.fromtimestamp(timestamp)
                return dt_obj, dt_obj.strftime("%b %d - %I:%M %p")
            except Exception: pass
            return None, None
            
        def sort_by_time(filepath):
            dt_obj, _ = detect_hour(filepath)
            return dt_obj if dt_obj else datetime.max 

        raw_files.sort(key=sort_by_time)

        try:
            # 1. READ ALL FILES AND BUILD HOURLY DATA
            hourly_data = []
            today = datetime.today().date()
            previous_hour_gps = set()

            # Find actual columns from the first file
            df_first = pd.read_excel(raw_files[0], header=None, nrows=15)
            header_row_first = df_first.notna().sum(axis=1).idxmax()
            if isinstance(header_row_first, str): header_row_first = 0
            df_first = pd.read_excel(raw_files[0], header=header_row_first)
            df_first.columns = [str(c).strip() for c in df_first.columns]
            headers = list(df_first.columns)
            
            actual_sno = next((c for c in headers if "s no" in str(c).lower() or "s.no" in str(c).lower() or "sl" in str(c).lower() or "serial" in str(c).lower()), headers[0])
            rem_h = [c for c in headers if c != actual_sno]
            actual_primary = next((c for c in rem_h if "name" in str(c).lower() or "gp" in str(c).lower() or "panchayat" in str(c).lower()), rem_h[0] if rem_h else headers[0])
            rem_h2 = [c for c in rem_h if c != actual_primary]
            actual_dt = next((c for c in rem_h2 if "date" in str(c).lower() or "time" in str(c).lower()), rem_h2[0] if rem_h2 else headers[-1])

            for idx, f in enumerate(raw_files):
                hour, display = detect_hour(f)
                if hour is None: continue
                
                # Smart read
                df_raw = pd.read_excel(f, header=None, nrows=15)
                header_row = 0
                for i, row in df_raw.iterrows():
                    if row.notna().sum() >= 3:
                        header_row = i
                        break
                df = pd.read_excel(f, header=header_row)
                df.columns = [str(c).strip() for c in df.columns]
                df = df.loc[:, ~df.columns.str.contains('^Unnamed')]

                primary_col = actual_primary if actual_primary in df.columns else df.columns[0]
                dt_col = actual_dt if actual_dt in df.columns else df.columns[1]

                current_hour_gps = set(df[primary_col].dropna().astype(str).unique())
                previous_hour_gps = current_hour_gps

                df[dt_col] = pd.to_datetime(df[dt_col], errors="coerce", format="mixed")
                syncing = df[df[dt_col].dt.date == today]
                unsync = df[df[dt_col].dt.date != today]

                hourly_data.append({"hour": hour, "display": display, "sync": syncing, "unsync": unsync, "raw": df})

            if not hourly_data:
                self.safe_log_update("❌ No readable data in today's files.")
                return

            # 2. EXPORT MATRIX TO EXCEL
            final_filename = f"Final_Daily_Report_{self.today_str}.xlsx"
            final_path = os.path.join(self.watch_folder, final_filename)

            from openpyxl import Workbook
            from openpyxl.styles import PatternFill, Font, Border, Side, Alignment

            wb = Workbook()
            ws = wb.active
            ws.freeze_panes = "A2"
            
            sync_fill = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
            unsync_fill = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")
            new_gp_fill = PatternFill(start_color="FEF08A", end_color="FEF08A", fill_type="solid") 
            header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid") 
            total_fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
            border = Border(left=Side(style='thin', color="CBD5E1"), right=Side(style='thin', color="CBD5E1"), top=Side(style='thin', color="CBD5E1"), bottom=Side(style='thin', color="CBD5E1"))

            extra_cols = []
            master_df = pd.concat([h["raw"] for h in hourly_data]).drop_duplicates(subset=[actual_primary])
            def get_priority(pk):
                for h in hourly_data:
                    if pk in h["sync"][actual_primary].values: return 0
                return 1
            master_df['_priority'] = master_df[actual_primary].apply(get_priority)
            master_df = master_df.sort_values(by=['_priority', actual_primary])

            all_headers = [actual_sno, actual_primary] + extra_cols + [h["display"] for h in hourly_data]
            for c, text in enumerate(all_headers, 1):
                cell = ws.cell(row=1, column=c, value=text)
                cell.font, cell.fill, cell.border = Font(bold=True, color="FFFFFF", size=11), header_fill, border
                cell.alignment = Alignment(horizontal="center")

            new_gp_counts = {i: 0 for i in range(len(hourly_data))}
            r_idx = 2
            
            for _, row_data in master_df.iterrows():
                ws.cell(row=r_idx, column=1, value=row_data.get(actual_sno, "-")).border = border
                ws.cell(row=r_idx, column=2, value=row_data.get(actual_primary, "-")).border = border
                
                for i, col in enumerate(extra_cols, 3):
                    ws.cell(row=r_idx, column=i, value=row_data.get(col, "-")).border = border

                for i, h_data in enumerate(hourly_data, len(extra_cols) + 3):
                    cell = ws.cell(row=r_idx, column=i)
                    cell.border = border
                    list_idx = i - (len(extra_cols) + 3) 

                    pk = row_data[actual_primary]
                    s_match = h_data["sync"][h_data["sync"][actual_primary] == pk]
                    u_match = h_data["unsync"][h_data["unsync"][actual_primary] == pk]

                    is_newly_added = False
                    if list_idx > 0: 
                        prev_h_data = hourly_data[list_idx - 1]
                        in_current = (not s_match.empty) or (not u_match.empty)
                        in_prev = pk in prev_h_data["raw"][actual_primary].values
                        if in_current and not in_prev:
                            is_newly_added = True
                            new_gp_counts[list_idx] += 1 

                    if not s_match.empty:
                        val = s_match.iloc[0][actual_dt]
                        cell.value = val.strftime("%Y-%m-%d %H:%M") if pd.notnull(val) else "N/A"
                        cell.fill = new_gp_fill if is_newly_added else sync_fill
                    elif not u_match.empty:
                        val = u_match.iloc[0][actual_dt]
                        cell.value = val.strftime("%Y-%m-%d %H:%M") if pd.notnull(val) else "N/A"
                        cell.fill = new_gp_fill if is_newly_added else unsync_fill
                    else:
                        cell.value = "-"
                r_idx += 1

            r_idx += 1
            ws.cell(row=r_idx, column=2, value="SUCCESS COUNT (TODAY)").font = Font(bold=True)
            ws.cell(row=r_idx+1, column=2, value="STALE COUNT (OLD)").font = Font(bold=True)
            ws.cell(row=r_idx+2, column=2, value="NEW GP COUNT (ADDED)").font = Font(bold=True) 

            for i, h_data in enumerate(hourly_data, len(extra_cols) + 3):
                list_idx = i - (len(extra_cols) + 3)
                s_c = ws.cell(row=r_idx, column=i, value=len(h_data["sync"]))
                u_c = ws.cell(row=r_idx+1, column=i, value=len(h_data["unsync"]))
                n_c = ws.cell(row=r_idx+2, column=i, value=new_gp_counts[list_idx]) 
                for c in [s_c, u_c, n_c]:
                    c.fill, c.font, c.border, c.alignment = total_fill, Font(bold=True), border, Alignment(horizontal="center")

            # ── JJM PORTAL SUMMARY SHEET ──
            if hasattr(self, "jjm_list_data") and self.jjm_list_data:
                try:
                    ws_jjm = wb.create_sheet(title="JJM Portal Summary")
                    ws_jjm.cell(row=1, column=1, value="Metric").font = Font(bold=True)
                    ws_jjm.cell(row=1, column=2, value="Count").font = Font(bold=True)
                    
                    jjm_total = "0"
                    jjm_live = "0"
                    jjm_not_recv = "0"
                    jjm_leftover = "0"
                    if hasattr(self, "_jjm_cache") and "count" in self._jjm_cache:
                        c_dict = self._jjm_cache["count"]
                        if isinstance(c_dict, dict):
                            jjm_total = c_dict.get("total", "0")
                            jjm_live = c_dict.get("live", "0")
                            jjm_not_recv = c_dict.get("not_received", "0")
                            jjm_leftover = c_dict.get("leftover", "0")

                    metrics = [
                        ("Total JJM Schemes", jjm_total),
                        ("Live Connected", jjm_live),
                        ("Data Not Received", jjm_not_recv),
                        ("Off-Grid / Missing", jjm_leftover),
                        ("Newly Added Schemes", str(len(self.jjm_list_data.get("new", []))))
                    ]
                    for idx, (m, val) in enumerate(metrics, 2):
                        ws_jjm.cell(row=idx, column=1, value=m)
                        ws_jjm.cell(row=idx, column=2, value=val)
                    
                    ws_jjm.cell(row=8, column=1, value="TOTAL SCHEMES").font = Font(bold=True)
                    ws_jjm.cell(row=8, column=2, value="LIVE SCHEMES").font = Font(bold=True)
                    ws_jjm.cell(row=8, column=3, value="NOT RECEIVED").font = Font(bold=True)
                    ws_jjm.cell(row=8, column=4, value="OFF-GRID / MISSING").font = Font(bold=True)
                    ws_jjm.cell(row=8, column=5, value="NEWLY ADDED").font = Font(bold=True)
                    
                    tot_lst = self.jjm_list_data.get("total", [])
                    live_lst = self.jjm_list_data.get("live", [])
                    nr_lst = self.jjm_list_data.get("not_recv", [])
                    lo_lst = self.jjm_list_data.get("leftover", [])
                    new_lst = self.jjm_list_data.get("new", [])
                    
                    max_len = max(len(tot_lst), len(live_lst), len(nr_lst), len(lo_lst), len(new_lst))
                    for r in range(max_len):
                        t_val = tot_lst[r] if r < len(tot_lst) else ""
                        li_val = live_lst[r] if r < len(live_lst) else ""
                        nr_val = nr_lst[r] if r < len(nr_lst) else ""
                        lo_val = lo_lst[r] if r < len(lo_lst) else ""
                        new_val = new_lst[r] if r < len(new_lst) else ""
                        
                        ws_jjm.cell(row=9+r, column=1, value=t_val)
                        ws_jjm.cell(row=9+r, column=2, value=li_val)
                        ws_jjm.cell(row=9+r, column=3, value=nr_val)
                        ws_jjm.cell(row=9+r, column=4, value=lo_val)
                        ws_jjm.cell(row=9+r, column=5, value=new_val)
                except Exception as e_jjm:
                    self.safe_log_update(f"⚠️ Could not write JJM Portal sheet: {e_jjm}")

            wb.save(final_path)
            self.safe_log_update(f"✅ Final Matrix Report Saved: {final_path}")
            self.refresh_historical_dates()

            # Upload final matrix report to Control Tower server
            try:
                self.safe_log_update("> [PORTAL] Uploading report to Control Tower...")
                with open(final_path, 'rb') as f_upload:
                    files_payload = {'file': (final_filename, f_upload, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
                    upload_resp = requests.post(f"http://devash.in/api/upload_report?hwid={self._get_hwid()}", files=files_payload, timeout=30)
                    if upload_resp.status_code == 200:
                        self.safe_log_update("✅ [PORTAL] Report uploaded successfully to Control Tower server.")
                    else:
                        self.safe_log_update(f"❌ [PORTAL] Upload failed (HTTP {upload_resp.status_code}): {upload_resp.text}")
            except Exception as e:
                self.safe_log_update(f"⚠️ Report upload failed: {e}")

        except Exception as e:
            self.safe_log_update(f"❌ Failed to generate matrix report: {str(e)}")

    # ==================================================
    # 📱 WHATSAPP ENGINE (RESTORED MANUAL METHOD)
    # ==================================================
    
    def _wait_for_message_delivery(self, driver, timeout=15):
        """Waits for the last message to be delivered (status changing to sent/delivered/read)."""
        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                status_elements = driver.find_elements(By.CSS_SELECTOR, "span[aria-label], span[data-icon]")
                if status_elements:
                    last_el = status_elements[-1]
                    label = last_el.get_attribute("aria-label") or ""
                    icon = last_el.get_attribute("data-icon") or ""
                    
                    label_l = label.lower()
                    icon_l = icon.lower()
                    
                    if any(x in label_l for x in ["sent", "delivered", "read"]) or any(x in icon_l for x in ["check", "dblcheck"]):
                        return "sent"
                    elif "alert" in label_l or "failed" in label_l or "status-alert" in icon_l:
                        return "failed"
            except Exception:
                pass
            time.sleep(1)
        return "pending"

    def _is_logged_out(self, driver):
        """Checks if the WhatsApp Web page shows the QR code scan screen."""
        try:
            qr_canvas = driver.find_elements(By.CSS_SELECTOR, "canvas[aria-label*='Scan me'], div[data-ref]")
            if qr_canvas:
                return True
        except Exception:
            pass
        return False

    def show_whatsapp_error_prompt(self, title, message):
        """Displays an on-screen dialog blocking the thread until user resolves/resumes."""
        self.safe_log_update(f"\n[WA] ⚠️ ERROR: {message}")
        self.update()
        response = messagebox.askretrycancel(title, f"{message}\n\nClick 'Retry' once you have resolved this in Chrome, or 'Cancel' to abort.")
        return response

    def robot_whatsapp_blast(self):
        with self.browser_lock:
            self.safe_log_update("\n--- 📱 WHATSAPP BROADCAST ENGINE ---")
            if not self.contacts or not self.last_analysis_msg:
                self.safe_log_update("⚠️ Missing contacts or report. Pull data first.")
                return

            driver = None
            try:
                driver = self._launch_chrome_driver(is_download=False)
                driver.get("https://web.whatsapp.com")
                self.safe_log_update("[WA] Browser opened. Scan QR if needed. Waiting 20s for interface...")
                time.sleep(20)
                
                for contact in self.contacts:
                    name  = contact.get('name', '')
                    phone = contact.get('phone', '')
                    self.safe_log_update(f"\n-> Sending to: {name} ({phone})")
                    
                    retry_count = 0
                    success = False
                    
                    while retry_count < 3 and not success:
                        try:
                            # 1. Check if logged out
                            if self._is_logged_out(driver):
                                self.safe_log_update("[WA] ❌ Session logged out! Requesting user login...")
                                if self.show_whatsapp_error_prompt("WhatsApp Logged Out", "WhatsApp session has logged out. Please scan the QR code to log back in."):
                                    time.sleep(5)
                                    continue
                                else:
                                    raise Exception("User aborted broadcast due to logout.")
                                    
                            # 2. Open chat URL
                            driver.get(f"https://web.whatsapp.com/send?phone={phone}")
                            time.sleep(7)
                            
                            # ── FIND MESSAGE BOX ──
                            msg_box = None
                            for xpath in [
                                '//div[@contenteditable="true"][@data-tab="10"]',
                                '//div[@title="Type a message"]',
                                '//div[contains(@aria-label,"Type a message")][@contenteditable="true"]',
                                '//div[contains(@aria-label,"message")][@contenteditable="true"]',
                            ]:
                                try:
                                    msg_box = WebDriverWait(driver, 12).until(EC.element_to_be_clickable((By.XPATH, xpath)))
                                    break
                                except: continue
                                
                            if not msg_box:
                                if self._is_logged_out(driver):
                                    continue
                                self.safe_log_update(f"   ❌ Message box not found. Is {phone} on WhatsApp?")
                                break
                                
                            msg_box.click()
                            time.sleep(0.5)
                            
                            # ── TYPE MESSAGE ──
                            self.safe_log_update("   [WA] Injecting payload...")
                            for line in self.last_analysis_msg.split('\n'):
                                msg_box.send_keys(line)
                                ActionChains(driver).key_down(Keys.SHIFT).send_keys(Keys.ENTER).key_up(Keys.SHIFT).perform()
                                time.sleep(0.08)
                                
                            time.sleep(0.5)
                            msg_box.send_keys(Keys.ENTER)
                            
                            # ── WAIT FOR DELIVERY STATUS ──
                            status = self._wait_for_message_delivery(driver, timeout=10)
                            self.safe_log_update(f"   ✅ Message queued/sent to {name} (Status: {status}).")
                            success = True
                            time.sleep(5)
                                
                        except Exception as e:
                            retry_count += 1
                            self.safe_log_update(f"   ❌ Error (Attempt {retry_count}/3): {str(e)}")
                            if "user aborted" in str(e).lower():
                                raise e
                            time.sleep(5)
                            
                    if not success:
                        self.safe_log_update(f"   ❌ Failed to send message to {name} after multiple retries. Skipping popup to continue broadcast.")
                        # Removed the blocking show_whatsapp_error_prompt as requested by user


            except Exception as e:
                self.safe_log_update(f"❌ WhatsApp Engine Error: {str(e)}")
            finally:
                if driver:
                    driver.quit()
                    self.safe_log_update("\n[WA] Session closed.")

            self.safe_log_update("\n[SYS] Auto-generating Final Daily Report post-broadcast...")
            self.generate_final_report()

    # ==================================================
    # ⚙️ UTILITIES & BOOT
    # ==================================================
    def _launch_chrome_driver(self, is_download=True):
        """Launch Chrome reliably with CREATE_NO_WINDOW, profile-lock cleanup, and fallbacks."""
        import subprocess
        profile_dir = os.path.join(_BASE_DIR, "chrome_portal_data") if is_download else CHROME_DATA_DIR
        os.makedirs(profile_dir, exist_ok=True)
        prof_folder = os.path.basename(os.path.normpath(profile_dir))

        # Terminate any orphaned chrome.exe specifically locking THIS profile directory
        # (never touches the user's personal Chrome browser).
        if os.name == "nt" and prof_folder:
            try:
                ps_cmd = (
                    f"Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | "
                    f"Where-Object {{ $_.CommandLine -like '*{prof_folder}*' }} | "
                    f"ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }}"
                )
                subprocess.run(
                    ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_cmd],
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=6,
                )
            except Exception:
                pass

        # Clean stale Chromium lock files (lexists handles broken symlinks like SingletonLock)
        lock_paths = [
            os.path.join(profile_dir, n) for n in ("SingletonLock", "SingletonCookie", "SingletonSocket", "Lockfile")
        ] + [os.path.join(profile_dir, "Default", "Lock")]
        for lp in lock_paths:
            if os.path.lexists(lp):
                try:
                    os.remove(lp)
                except Exception:
                    pass

        def _make_svc(driver_path=None):
            svc = Service(driver_path) if driver_path else Service()
            if os.name == "nt":
                svc.creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            return svc

        # Never fall back to a temp (no-profile) session for WhatsApp (is_download=False),
        # otherwise WhatsApp Web opens logged out and asks to scan QR every time.
        if is_download:
            attempts = [
                (True, True, False),   # 1) Selenium Manager + headless + dedicated profile
                (False, True, False),  # 2) ChromeDriverManager + headless + dedicated profile
                (True, False, False),  # 3) Selenium Manager + no profile lock (fresh temp)
                (True, True, True),    # 4) Visible Chrome fallback if headless fails on client
            ]
        else:
            attempts = [
                (True, True, False),   # 1) Selenium Manager + persistent WhatsApp profile
                (False, True, False),  # 2) ChromeDriverManager + persistent WhatsApp profile
            ]
        last_err = None
        for use_sm, use_prof, force_visible in attempts:
            try:
                opts = self.get_armored_options(
                    is_download=(is_download and not force_visible),
                    use_profile=use_prof,
                    profile_dir=profile_dir,
                    force_download_prefs=is_download,
                )
                svc = _make_svc(None if use_sm else ChromeDriverManager().install())
                return webdriver.Chrome(service=svc, options=opts)
            except Exception as e:
                last_err = e
        raise last_err

    def get_armored_options(self, is_download=True, use_profile=True, profile_dir=None, force_download_prefs=None):
        o = webdriver.ChromeOptions()
        if use_profile:
            pdir = profile_dir or (os.path.join(_BASE_DIR, "chrome_portal_data") if is_download else CHROME_DATA_DIR)
            o.add_argument(f"--user-data-dir={pdir}")
            o.add_argument("--profile-directory=Default")
        o.add_argument("--no-first-run")
        o.add_argument("--no-default-browser-check")
        o.add_argument("--no-sandbox")
        o.add_argument("--disable-dev-shm-usage")
        o.add_argument("--disable-gpu")
        o.add_argument("--remote-allow-origins=*")
        o.add_argument("--ignore-certificate-errors")
        o.add_argument("--allow-running-insecure-content")
        o.add_argument("--disable-features=InsecureDownloadWarnings")
        o.add_argument("--unsafely-treat-insecure-origin-as-secure=http://122.186.209.30:8068")
        if is_download:
            o.add_argument("--headless=new")
            o.add_argument("--window-size=1920,1080")
        if is_download if force_download_prefs is None else force_download_prefs:
            prefs = {
                "download.default_directory": os.path.abspath(self.watch_folder), 
                "download.prompt_for_download": False, 
                "download.directory_upgrade": True,
                "safebrowsing.enabled": False,
                "safebrowsing.disable_download_protection": True,
                "safebrowsing_for_trusted_sources_enabled": False,
                "profile.default_content_setting_values.automatic_downloads": 1,
                "profile.default_content_settings.popups": 0
            }
            o.add_experimental_option("prefs", prefs)
        return o

    def load_contacts(self):
        """Load contacts as list of dicts {name, phone}. Supports old plain-number format."""
        contacts = []
        if os.path.exists(CONTACT_FILE):
            with open(CONTACT_FILE, "r") as f:
                for line in f.readlines():
                    line = line.strip()
                    if not line: continue
                    if "|" in line:
                        parts = line.split("|", 1)
                        contacts.append({"name": parts[0].strip(), "phone": parts[1].strip()})
                    else:
                        # Backward compat: plain number entry
                        contacts.append({"name": line, "phone": re.sub(r'\D', '', line)})
        return contacts

    def save_contacts(self):
        with open(CONTACT_FILE, "w") as f:
            for c in self.contacts:
                f.write(f"{c['name']}|{c['phone']}\n")

    def add_contact(self):
        name  = self.contact_name_entry.get().strip()
        phone = re.sub(r'\D', '', self.contact_phone_entry.get().strip())
        if not name or not phone:
            return
        # Prevent duplicate phones
        if any(c['phone'] == phone for c in self.contacts):
            return
        self.contacts.append({"name": name, "phone": phone})
        self.save_contacts()
        self.refresh_contact_ui()
        self.contact_name_entry.delete(0, 'end')
        self.contact_phone_entry.delete(0, 'end')

    def remove_contact(self):
        sel = self.contact_listbox.curselection()
        if sel:
            del self.contacts[sel[0]]
            self.save_contacts()
            self.refresh_contact_ui()

    def show_robot_alert(self, task_name):
        """Centered, self-dismissing warning to notify user of robot takeover."""
        def create_popup():
            popup = ctk.CTkToplevel(self)
            popup.transient(self)
            popup.overrideredirect(True)
            
            # Center on screen
            sw = self.winfo_screenwidth()
            sh = self.winfo_screenheight()
            w, h = 450, 150
            x, y = (sw // 2) - (w // 2), (sh // 2) - (h // 2)
            popup.geometry(f"{w}x{h}+{x}+{y}")
            
            # Minimalist 'Glass' aesthetics
            frame = ctk.CTkFrame(popup, fg_color="#1e293b", border_width=2, border_color=CLR_GOLD)
            frame.pack(fill="both", expand=True)
            
            ctk.CTkLabel(frame, text="⚠️ NEXUS ROBOT ACTIVATING", font=("Segoe UI", 16, "bold"), text_color=CLR_GOLD).pack(pady=(20, 5))
            ctk.CTkLabel(frame, text=f"System will start: {task_name}", font=("Segoe UI", 12), text_color="#cbd5e1").pack()
            ctk.CTkLabel(frame, text="Please STOP using your system now.", font=("Segoe UI", 11, "italic"), text_color="#94a3b8").pack(pady=10)
            
            self.after(3000, popup.destroy)
        
        self.after(0, create_popup)

    def refresh_contact_ui(self):
        self.contact_listbox.delete(0, 'end')
        for c in self.contacts:
            self.contact_listbox.insert('end', f"  {c['name']}  •  {c['phone']}")

    def trigger_manual_pull(self): threading.Thread(target=self.robot_portal_download, kwargs={'force': True}, daemon=True).start()
    def trigger_manual_jjm_pull(self): threading.Thread(target=self.pull_jjm_portal_data, daemon=True).start()
    def trigger_manual_send(self): threading.Thread(target=self.robot_whatsapp_blast, daemon=True).start()
    
    def pull_jjm_portal_data(self):
        self.safe_log_update("\n[SYS] Initiating manual JJM portal data pull...")
        jjm_data = self.auto_fetch_jjm_count(force=True)
        if isinstance(jjm_data, str) or not jjm_data or jjm_data.get("total") == "0":
            self.safe_log_update("❌ [JJM] Pull failed or returned empty data.")
            return
        
        jjm_live = jjm_data.get("live", "0")
        jjm_total = jjm_data.get("total", "0")
        jjm_not_recv = jjm_data.get("not_received", "0")
        jjm_leftover = jjm_data.get("leftover", "0")
        
        jjm_lists = jjm_data.get("_lists", {})
        if jjm_lists:
            self.jjm_list_data["total"] = jjm_lists.get("total", ["Data could not be fetched internally."])
            self.jjm_list_data["live"] = jjm_lists.get("live", ["Data could not be fetched internally."])
            self.jjm_list_data["not_recv"] = jjm_lists.get("not_received", ["Data could not be fetched internally."])
            self.jjm_list_data["leftover"] = jjm_lists.get("leftover", ["Data could not be fetched internally."])
            self.jjm_list_data["new"] = jjm_lists.get("new", [])

        # Update UI Labels
        self.after(0, lambda: self.jjm_total_lbl.configure(text=str(jjm_total)))
        self.after(0, lambda: self.jjm_live_lbl.configure(text=str(jjm_live)))
        self.after(0, lambda: self.jjm_not_recv_lbl.configure(text=str(jjm_not_recv)))
        self.after(0, lambda: self.jjm_leftover_lbl.configure(text=str(jjm_leftover)))
        self.after(0, lambda: self.jjm_new_lbl.configure(text=str(len(self.jjm_list_data.get("new", [])))))
        
        # Auto-populate JJM phonebook with manual pull results
        if not hasattr(self, "jjm_operator_data") or self.jjm_operator_data is None:
            self.jjm_operator_data = {}
            self.load_local_operators()
            
        jjm_gps_to_add = []
        if not self.jjm_operator_data:
            jjm_gps_to_add = self.jjm_list_data.get("total", [])
            if jjm_gps_to_add and jjm_gps_to_add != ["Data could not be fetched internally."]:
                self.safe_log_update("[SYS] JJM Operator phone book is empty. Populating all pulled JJM schemes for the first time...")
        else:
            jjm_gps_to_add = self.jjm_list_data.get("new", [])
            
        has_new_jjm = False
        for gp in jjm_gps_to_add:
            if gp and gp != "Data could not be fetched internally." and gp not in self.jjm_operator_data:
                self.jjm_operator_data[gp] = {
                    "gp_name": gp,
                    "block_name": "",
                    "operator_name": "",
                    "phone_number": "",
                    "last_updated": 0,
                    "hwid": ""
                }
                has_new_jjm = True
        if has_new_jjm:
            self.save_local_operators()
            if getattr(self, "op_mode", "scada") == "jjm":
                self.operator_data = self.jjm_operator_data
                self.after(0, self.refresh_notebook_table)

        timestamp = datetime.now().strftime("%b %d - %I:%M %p")
        self.safe_history_update(f"[+] JJM Pulled: {timestamp} | Live: {jjm_live} | Total: {jjm_total}")
        try:
            self._reconcile_m5_with_downloads()
            self.after(0, self.refresh_master5_tab)
        except Exception as _m5_e:
            print(f"Master5 JJM auto-reconcile err: {_m5_e}")
        
        # Update export JSON
        try:
            export_path = os.path.join(self.watch_folder, "nexus_live_data.json")
            scada_part = {
                "total": str(len(self.scada_data.get("total", []))),
                "synced": str(len(self.scada_data.get("synced", []))),
                "unsynced": str(len(self.scada_data.get("not_synced", []))),
                "new_count": str(len(self.scada_data.get("new", []))),
                "new_list": self.scada_data.get("new", [])
            }
            if os.path.exists(export_path):
                try:
                    with open(export_path, "r") as f:
                        old_data = json.load(f)
                        if "scada" in old_data:
                            scada_part = old_data["scada"]
                except Exception:
                    pass
                    
            export_data = {
                "jjm": {
                    "total": str(jjm_total),
                    "live": str(jjm_live),
                    "not_received": str(jjm_not_recv),
                    "leftover": str(jjm_leftover),
                    "new_count": str(len(self.jjm_list_data.get("new", []))),
                    "new_list": self.jjm_list_data.get("new", []),
                    "_lists": self.jjm_list_data
                },
                "scada": scada_part,
                "timestamp": datetime.now().isoformat()
            }
            with open(export_path, "w") as f:
                json.dump(export_data, f)
            self.safe_log_update("[SYS] Live data JSON exported for bot (JJM pull only).")
        except Exception as e:
            self.safe_log_update(f"⚠️ Could not export live JSON: {e}")
            
        self.safe_log_update("✅ [JJM] JJM portal data pulled successfully.")
    
    def startup_check(self):
        self.rebuild_history_log()
        time.sleep(1)
        files = glob.glob(os.path.join(self.watch_folder, '*.xlsx'))
        raw_files = [f for f in files if not os.path.basename(f).startswith("Final_Daily_Report")]
        
        if raw_files:
            latest_file = max(raw_files, key=os.path.getctime)
            latest_time = datetime.fromtimestamp(os.path.getmtime(latest_file))
            
            if latest_time.hour != datetime.now().hour:
                self.safe_log_update(f"[SYS] No data found for current hour ({datetime.now().hour}:00). Auto-pulling...")
                self.robot_portal_download()
            else:
                if not getattr(self, "_intro_played_once", False):
                    self._intro_played_once = True
                    self.after(0, lambda: self.play_intro_video(lambda: None))
                self.analyze_data(latest_file)
        else:
            self.safe_log_update("[SYS] No data found for today. Auto-pulling from portal...")
            self.robot_portal_download()

    def run_scheduler(self):
        def scheduled_pull():
            self.robot_portal_download()

        def scheduled_blast():
            self.show_robot_alert("EOD WHATSAPP BROADCAST")
            time.sleep(20)
            self.robot_whatsapp_blast()

        for h in range(8, 20): schedule.every().day.at(f"{h:02d}:00").do(self.safe_execute, scheduled_pull)
        schedule.every().day.at("18:05").do(self.safe_execute, scheduled_blast)
        schedule.every().day.at("19:00").do(self.auto_close_app)

        while True:
            schedule.run_pending()
            
            # ── HOURLY DRIFT WATCHDOG ──
            # If it's midway through the hour and we still haven't got data (e.g. net was down)
            if self.service_active.get():
                now = datetime.now()
                if 8 <= now.hour < 19:
                    files = glob.glob(os.path.join(self.watch_folder, '*.xlsx'))
                    raw_files = [f for f in files if not os.path.basename(f).startswith("Final_Daily_Report")]
                    has_current_hour = False
                    for f in raw_files:
                        if datetime.fromtimestamp(os.path.getmtime(f)).hour == now.hour:
                            has_current_hour = True
                            break
                    
                    if not has_current_hour:
                        # Only retry after 10 mins past the hour to allow standard scheduler some buffer
                        if now.minute >= 10: 
                            self.safe_log_update(f"[SYS] Watchdog: Missing data for {now.hour}:00. Attempting recovery pull...")
                            threading.Thread(target=self.robot_portal_download, daemon=True).start()

            time.sleep(60) # Heartbeat: 60 seconds
            
    def safe_execute(self, func):
        """Universal exception wrapper for scheduled tasks."""
        try:
            if not self.service_active.get():
                self.safe_log_update("[SYS] Auto-Pilot is OFF. Skipping scheduled task.")
                return
            func()
        except Exception as e:
            self.safe_log_update(f"[ERR] Scheduler breakdown: {str(e)}")

    # ──────────────────────────────────────────────────────────────────────────
    # 📞 OPERATOR NOTEBOOK TAB & BACKEND SYNC METHODS (v15.4)
    # ──────────────────────────────────────────────────────────────────────────
    def init_notebook_tab(self):
        """Initialize Gram Panchayat (GP) Pump Operator Notebook tab."""
        top_frame = ctk.CTkFrame(self.tab_notebook, fg_color=CLR_CARD, border_width=1, border_color=CLR_BORDER)
        top_frame.pack(fill="x", padx=15, pady=15)
        
        # Search Box
        search_block = ctk.CTkFrame(top_frame, fg_color="transparent")
        search_block.pack(side="left", padx=15, pady=15, fill="both", expand=True)
        ctk.CTkLabel(search_block, text="🔍 Search GP Schemes", font=("Segoe UI", 10, "bold"), text_color=CLR_CYAN).pack(anchor="w")
        self.op_search_var = tk.StringVar()
        self.op_search_var.trace_add("write", lambda *args: self.filter_operators())
        self.op_search_entry = ctk.CTkEntry(search_block, placeholder_text="Type to filter...", height=35, fg_color=CLR_LOG_BG, border_color=CLR_BORDER, textvariable=self.op_search_var, text_color=CLR_TEXT)
        self.op_search_entry.pack(fill="x", pady=(5, 0))
        
        # Detail / Edit form
        self.op_original_gp_name = ""
        edit_block = ctk.CTkFrame(top_frame, fg_color="transparent")
        edit_block.pack(side="right", padx=15, pady=15, fill="both", expand=True)
        
        form_row1 = ctk.CTkFrame(edit_block, fg_color="transparent")
        form_row1.pack(fill="x", pady=(0, 5))
        
        gp_frame = ctk.CTkFrame(form_row1, fg_color="transparent")
        gp_frame.pack(side="left", fill="x", expand=True, padx=(0, 10))
        ctk.CTkLabel(gp_frame, text="Gram Panchayat (GP) Name", font=("Segoe UI", 10, "bold"), text_color=CLR_CYAN).pack(anchor="w")
        self.op_gp_entry = ctk.CTkEntry(gp_frame, placeholder_text="Enter GP Name...", height=35, fg_color=CLR_LOG_BG, border_color=CLR_BORDER, text_color=CLR_TEXT)
        self.op_gp_entry.pack(fill="x", pady=(5, 0))
        
        block_frame = ctk.CTkFrame(form_row1, fg_color="transparent")
        block_frame.pack(side="right", fill="x", expand=True)
        ctk.CTkLabel(block_frame, text="Block Name", font=("Segoe UI", 10, "bold"), text_color=CLR_CYAN).pack(anchor="w")
        self.op_block_entry = ctk.CTkEntry(block_frame, placeholder_text="Enter Block...", height=35, fg_color=CLR_LOG_BG, border_color=CLR_BORDER, text_color=CLR_TEXT)
        self.op_block_entry.pack(fill="x", pady=(5, 0))
        
        form_row2 = ctk.CTkFrame(edit_block, fg_color="transparent")
        form_row2.pack(fill="x", pady=(5, 0))
        
        name_frame = ctk.CTkFrame(form_row2, fg_color="transparent")
        name_frame.pack(side="left", fill="x", expand=True, padx=(0, 10))
        ctk.CTkLabel(name_frame, text="Pump Operator Name", font=("Segoe UI", 10, "bold"), text_color=CLR_CYAN).pack(anchor="w")
        self.op_name_entry = ctk.CTkEntry(name_frame, placeholder_text="Enter Name...", height=35, fg_color=CLR_LOG_BG, border_color=CLR_BORDER, text_color=CLR_TEXT)
        self.op_name_entry.pack(fill="x", pady=(5, 0))
        
        phone_frame = ctk.CTkFrame(form_row2, fg_color="transparent")
        phone_frame.pack(side="right", fill="x", expand=True)
        ctk.CTkLabel(phone_frame, text="Phone Number", font=("Segoe UI", 10, "bold"), text_color=CLR_CYAN).pack(anchor="w")
        self.op_phone_entry = ctk.CTkEntry(phone_frame, placeholder_text="Enter Phone...", height=35, fg_color=CLR_LOG_BG, border_color=CLR_BORDER, text_color=CLR_TEXT)
        self.op_phone_entry.pack(fill="x", pady=(5, 0))
        
        btn_row = ctk.CTkFrame(edit_block, fg_color="transparent")
        btn_row.pack(fill="x", pady=(10, 0))
        
        self.op_selected_gp_lbl = ctk.CTkLabel(btn_row, text="No GP Selected", font=("Segoe UI", 11, "bold"), text_color=CLR_DIM)
        self.op_selected_gp_lbl.pack(side="left")
        
        self.op_save_btn = ctk.CTkButton(btn_row, text="💾 Save & Sync Details", fg_color=CLR_GREEN, hover_color="#059669", text_color="#ffffff", height=35, command=self.save_operator_details)
        self.op_save_btn.pack(side="right")
        
        self.op_delete_btn = ctk.CTkButton(btn_row, text="❌ Delete Record", fg_color="#ef4444", hover_color="#dc2626", text_color="#ffffff", height=35, command=self.delete_operator_record)
        self.op_delete_btn.pack(side="right", padx=(0, 10))
        
        # Cloud Sync Entire Phone Book row (v16.2)
        sync_row = ctk.CTkFrame(edit_block, fg_color="transparent")
        sync_row.pack(fill="x", pady=(8, 0))
        
        self.op_download_btn = ctk.CTkButton(sync_row, text="☁️ Cloud Download All", fg_color="#1d4ed8", hover_color="#1e40af", text_color="#ffffff", height=32, command=self.download_entire_phonebook)
        self.op_download_btn.pack(side="left", padx=(0, 5))
        
        self.op_upload_btn = ctk.CTkButton(sync_row, text="☁️ Cloud Upload All", fg_color="#7c3aed", hover_color="#6d28d9", text_color="#ffffff", height=32, command=self.upload_entire_phonebook)
        self.op_upload_btn.pack(side="left", padx=(5, 0))
        
        # Grid/Table View Frame
        grid_container = ctk.CTkFrame(self.tab_notebook, fg_color=CLR_CARD, border_width=1, border_color=CLR_BORDER)
        grid_container.pack(fill="both", expand=True, padx=15, pady=(0, 15))
        grid_container.rowconfigure(0, weight=1)
        grid_container.columnconfigure(0, weight=1)
        
        import tkinter.ttk as ttk
        style = ttk.Style()
        style.theme_use('clam')
        style.configure("Notebook.Treeview", background=CLR_TREE_BG, foreground=CLR_TREE_FG, rowheight=28, fieldbackground=CLR_TREE_BG, gridcolor=CLR_BORDER, font=("Segoe UI", 10))
        style.map("Notebook.Treeview", background=[('selected', CLR_TREE_SEL)], foreground=[('selected', CLR_TREE_HDR)])
        style.configure("Notebook.Treeview.Heading", background=CLR_TREE_HDR, foreground=CLR_CYAN, font=("Segoe UI", 10, "bold"), borderwidth=1, bordercolor=CLR_BORDER)
        
        cols = ["sr_no", "gp_name", "block_name", "operator_name", "phone_number", "last_updated"]
        self.notebook_tree = ttk.Treeview(grid_container, columns=cols, show="headings", style="Notebook.Treeview")
        self.notebook_tree.grid(row=0, column=0, sticky="nsew", padx=(5, 0), pady=(5, 0))
        
        self.notebook_tree.column("sr_no", width=65, minwidth=60, anchor="center")
        self.notebook_tree.column("gp_name", width=240, minwidth=180, anchor="w")
        self.notebook_tree.column("block_name", width=150, minwidth=110, anchor="w")
        self.notebook_tree.column("operator_name", width=180, minwidth=130, anchor="w")
        self.notebook_tree.column("phone_number", width=160, minwidth=120, anchor="w")
        self.notebook_tree.column("last_updated", width=150, minwidth=110, anchor="center")
        self._apply_treeview_scaling()

        self.notebook_excel_ctrl = _ExcelTreeController(
            self.notebook_tree,
            self,
            {
                "sr_no": "Sr. No.",
                "gp_name": "Gram Panchayat (GP)",
                "block_name": "Block Name",
                "operator_name": "Operator Name",
                "phone_number": "Operator Phone",
                "last_updated": "Last Updated",
            },
            sr_no_col="sr_no",
        )
        
        vscroll = ctk.CTkScrollbar(grid_container, orientation="vertical", command=self.notebook_tree.yview)
        vscroll.grid(row=0, column=1, sticky="ns", pady=(5, 0), padx=(0, 4))
        hscroll = ctk.CTkScrollbar(grid_container, orientation="horizontal", command=self.notebook_tree.xview)
        hscroll.grid(row=1, column=0, sticky="ew", padx=(5, 0), pady=(0, 4))
        self.notebook_tree.configure(yscrollcommand=vscroll.set, xscrollcommand=hscroll.set)
        
        self.notebook_tree.bind("<<TreeviewSelect>>", self.on_notebook_row_selected)
        self.notebook_tree.bind("<Button-3>", lambda event: self.show_context_menu(event, self.notebook_tree, "notebook", None))
        self.notebook_tree.bind("<Button-2>", lambda event: self.show_context_menu(event, self.notebook_tree, "notebook", None))
        
        # Load local phone book cache
        self.scada_operator_data = {}
        self.jjm_operator_data = {}
        self.op_mode = "jjm"
        self.operator_data = self.jjm_operator_data
        
        self.load_local_operators()
        self.switch_phonebook_mode("jjm")
        self._sync_custom_schemes_cloud()

    # =========================================================================
    # 🗂️ CENTRAL 5-SHEET MASTER WORKBOOK MODULE (REAL-TIME CLOUD + EXCEL)
    # =========================================================================
    def _get_m5_cache_file(self):
        return os.path.join(_BASE_DIR, "master_sheet_state.json")

    def _load_m5_state(self):
        p = self._get_m5_cache_file()
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        for bp in (
            os.path.join(_PATCH_DIR, "master_sheet_base.json"),
            os.path.join(_BASE_DIR, "master_sheet_base.json"),
            os.path.join(getattr(sys, "_MEIPASS", ""), "master_sheet_base.json"),
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "master_sheet_base.json"),
        ):
            if bp and os.path.exists(bp):
                try:
                    with open(bp, "r", encoding="utf-8") as f:
                        return json.load(f)
                except Exception:
                    pass
        return {
            "matching_rows": [], "not_live_remarks": {}, "lcs_pending_remarks": {},
            "removed_from_jjm": [], "om_rows": [], "rows_779": [], "sim_mail_rows": [],
            "last_jjm_total": [], "last_scada_total": []
        }

    def _save_m5_state(self, ms, sync_cloud=True):
        try:
            with open(self._get_m5_cache_file(), "w", encoding="utf-8") as f:
                json.dump(ms, f, indent=2, ensure_ascii=False)
        except Exception:
            pass
        if sync_cloud:
            self._sync_m5_cloud(push_state=ms)

    def _sync_m5_cloud(self, push_state=None, refresh_ui=False):
        def _worker():
            try:
                hwid = self._get_hwid() if hasattr(self, "_get_hwid") else ""
                if push_state is not None:
                    r = requests.post("http://devash.in/api/master_sheet/sync", json={"hwid": hwid, "state": push_state}, timeout=10)
                else:
                    r = requests.get("http://devash.in/api/master_sheet", timeout=10)
                if r.status_code == 200:
                    cloud_ms = r.json().get("state")
                    if isinstance(cloud_ms, dict):
                        with open(self._get_m5_cache_file(), "w", encoding="utf-8") as f:
                            json.dump(cloud_ms, f, indent=2, ensure_ascii=False)
                        self.m5_state = cloud_ms
                        if refresh_ui and hasattr(self, "m5_tree"):
                            self.after(0, self.refresh_master5_tab)
            except Exception:
                pass
        threading.Thread(target=_worker, daemon=True).start()

    def _reconcile_m5_with_downloads(self):
        """Merge newly downloaded SCADA & JJM Portal data into Central 5-Sheet Master."""
        ms = self._load_m5_state()
        jjm_raw = [x for x in getattr(self, "jjm_list_data", {}).get("total", []) if x and not str(x).lower().startswith(("detailed per-scheme", "jjm portal", "no data"))]
        scada_raw = [x for x in getattr(self, "scada_data", {}).get("total", []) if x and not str(x).lower().startswith(("detailed per-scheme", "jjm portal", "no data"))]
        if not jjm_raw and not scada_raw:
            return ms

        specs_by_id = {str(r.get("scheme_id", "")).strip(): r for r in ms.get("rows_779", []) if r.get("scheme_id")}
        gp_ids = getattr(self, "jjm_gp_ids", {})
        by_scada_id = {str(r.get("scheme_id", "")).strip(): r for r in ms.get("matching_rows", []) if r.get("scheme_id")}
        by_jjm_id = {str(r.get("jjm_id", "")).strip(): r for r in ms.get("matching_rows", []) if r.get("jjm_id")}
        sim_by_id = {str(r.get("scheme_id", "")).strip(): r for r in ms.get("sim_mail_rows", []) if r.get("scheme_id")}

        # Load existing master_schemes.json + custom_master_schemes.json for Scheme ID, Block & Operator lookup
        m_master = {"by_scheme_id": {}, "by_scada_name": {}, "by_jjm_name": {}, "by_master_name": {}, "operators_by_id": {}, "operators_by_name": {}}
        for mp in (
            os.path.join(_PATCH_DIR, "master_schemes.json"),
            os.path.join(_BASE_DIR, "master_schemes.json"),
            os.path.join(getattr(sys, "_MEIPASS", ""), "master_schemes.json"),
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "master_schemes.json"),
        ):
            if mp and os.path.exists(mp):
                try:
                    with open(mp, "r", encoding="utf-8") as mf:
                        m_master = json.load(mf)
                    break
                except Exception:
                    pass
        cm_file = os.path.join(_BASE_DIR, "custom_master_schemes.json")
        if os.path.exists(cm_file):
            try:
                with open(cm_file, "r", encoding="utf-8") as cf:
                    cm = json.load(cf)
                for k in ("by_scheme_id", "by_scada_name", "by_jjm_name", "operators_by_id", "operators_by_name"):
                    m_master.setdefault(k, {}).update(cm.get(k, {}))
            except Exception:
                pass
        ops_by_id_m = m_master.get("operators_by_id", {})
        ops_by_name_m = {" ".join(k.lower().split()): v for k, v in m_master.get("operators_by_name", {}).items()}
        by_id_m = m_master.get("by_scheme_id", {})

        # Helper to resolve ID from name via 779 (primary), existing master_schemes, and matching rows
        name_to_id = {}
        for r in ms.get("rows_779", []):
            r_id = str(r.get("scheme_id", "")).strip()
            r_nm = " ".join(str(r.get("scheme_name", "")).lower().split())
            if r_id and r_nm:
                name_to_id.setdefault(r_nm, r_id)
        for sec in ("by_scada_name", "by_jjm_name", "by_master_name"):
            for k, v in m_master.get(sec, {}).items():
                nk = " ".join(str(k).lower().split())
                vid = str((v or {}).get("scheme_id", "")).strip()
                if nk and vid:
                    name_to_id.setdefault(nk, vid)
        for r in ms.get("matching_rows", []):
            if r.get("scada_name") and r.get("scheme_id"):
                name_to_id.setdefault(" ".join(r["scada_name"].lower().split()), r["scheme_id"])
            if r.get("jjm_name") and r.get("jjm_id"):
                name_to_id.setdefault(" ".join(r["jjm_name"].lower().split()), r["jjm_id"])

        def _resolve_id_from_779_or_matching(raw_name):
            norm = " ".join(str(raw_name or "").lower().split())
            if not norm:
                return ""
            if norm in name_to_id:
                return name_to_id[norm]
            # Fallback: strip common suffixes/punctuation or match unique substring in 779
            clean = norm.replace("_", " ").replace("-", " ").strip()
            clean = " ".join(clean.split())
            if clean in name_to_id:
                return name_to_id[clean]
            matches = [rid for rnm, rid in name_to_id.items() if clean and (clean in rnm or rnm in clean)]
            return matches[0] if len(set(matches)) == 1 else ""

        op_scada = getattr(self, "scada_operator_data", {}) or {}
        op_jjm = getattr(self, "jjm_operator_data", {}) or {}

        def _lookup_op_and_block(sid, snm, sp):
            blk_val = sp.get("block", "") or (by_id_m.get(sid, {}) or {}).get("block", "")
            op_r = ops_by_id_m.get(sid) or ops_by_name_m.get(" ".join(str(snm or "").lower().split())) or op_scada.get(snm) or op_jjm.get(snm) or {}
            return blk_val, op_r.get("operator_name", ""), op_r.get("phone_number", "")

        last_scada = []
        for snm in scada_raw:
            sid = str(gp_ids.get(snm, "")).strip() or _resolve_id_from_779_or_matching(snm)
            sp = specs_by_id.get(sid, {})
            blk, op_nm, op_ph = _lookup_op_and_block(sid, snm, sp)
            last_scada.append({"scheme_id": sid, "name": snm, "block": blk})
            if sid and sid not in by_scada_id:
                new_mr = {"scheme_id": sid, "block": blk, "scada_name": snm, "jjm_id": "", "jjm_block": "", "jjm_name": "", "remarks": ""}
                ms.setdefault("matching_rows", []).append(new_mr)
                by_scada_id[sid] = new_mr
                if sid not in sim_by_id:
                    new_sr = {
                        "state": "Uttar Pradesh", "district": sp.get("district", "Sitapur"),
                        "scheme_id": sid, "block": blk, "gp": sp.get("scheme_name", snm), "village": sp.get("scheme_name", snm),
                        "sim_no": "", "modem": "", "imei": "", "ncc1": "9866701474", "ncc2": "9121261660",
                        "inst_date": "", "motor": sp.get("motor", ""), "site_status": "FULLY AUTO MODE",
                        "solar": sp.get("solar", ""), "pump_lpm": sp.get("pump_lpm", ""), "tank": sp.get("tank", ""),
                        "op_name": op_nm, "op_no": op_ph, "flow_pos": "", "chl_pos": "", "press_pos": "AT MAIN VALVE",
                        "doser": "YES", "add_info": "AT GOOD CONDITION", "mail_sent_date": ""
                    }
                    ms.setdefault("sim_mail_rows", []).append(new_sr)
                    sim_by_id[sid] = new_sr
            elif sid and sid in sim_by_id:
                sr = sim_by_id[sid]
                if not sr.get("block") and blk: sr["block"] = blk
                if not sr.get("op_name") and op_nm: sr["op_name"] = op_nm
                if not sr.get("op_no") and op_ph: sr["op_no"] = op_ph
                if not sr.get("motor") and sp.get("motor"): sr["motor"] = sp.get("motor", "")
                if not sr.get("solar") and sp.get("solar"): sr["solar"] = sp.get("solar", "")
                if not sr.get("pump_lpm") and sp.get("pump_lpm"): sr["pump_lpm"] = sp.get("pump_lpm", "")
                if not sr.get("tank") and sp.get("tank"): sr["tank"] = sp.get("tank", "")

        last_jjm = []
        jjm_portal_ids = set()
        for jnm in jjm_raw:
            jid = str(gp_ids.get(jnm, "")).strip() or name_to_id.get(" ".join(str(jnm).lower().split()), "")
            sp = specs_by_id.get(jid, {})
            jblk = sp.get("block", "")
            last_jjm.append({"scheme_id": jid, "name": jnm, "block": jblk})
            if jid:
                jjm_portal_ids.add(jid)
            if jid and jid in by_scada_id:
                mr = by_scada_id[jid]
                mr["jjm_id"] = jid
                mr["jjm_block"] = jblk or mr.get("block", "")
                mr["jjm_name"] = jnm  # Exact JJM Portal name!
                by_jjm_id[jid] = mr
            elif jid and jid not in by_jjm_id:
                new_mr = {"scheme_id": "", "block": "", "scada_name": "", "jjm_id": jid, "jjm_block": jblk, "jjm_name": jnm, "remarks": "NOT IN LCS BUT SHOWING IN JJM"}
                ms.setdefault("matching_rows", []).append(new_mr)
                by_jjm_id[jid] = new_mr

        if jjm_portal_ids:
            ms["last_jjm_total"] = last_jjm
            prev_rem = {str(r.get("scheme_id", "")).strip(): r for r in ms.get("removed_from_jjm", []) if r.get("scheme_id")}
            new_rem = []
            for mr in ms.get("matching_rows", []):
                jid = str(mr.get("jjm_id", "")).strip()
                jnm = str(mr.get("jjm_name", "")).strip()
                if jid and jnm and jid not in jjm_portal_ids:
                    new_rem.append({"scheme_id": jid, "gp_name": jnm, "block": mr.get("jjm_block") or mr.get("block") or "", "remarks": prev_rem.get(jid, {}).get("remarks", "")})
            ms["removed_from_jjm"] = new_rem
            rem_ids = {str(r.get("scheme_id", "")).strip() for r in new_rem}
            for om in ms.get("om_rows", []):
                oid = str(om.get("scheme_id", "")).strip()
                om["status"] = "Yes" if oid in jjm_portal_ids else ("Server Issue" if oid in rem_ids else "No")
        if last_scada:
            ms["last_scada_total"] = last_scada
        self._save_m5_state(ms, sync_cloud=True)
        return ms

    def init_master5_tab(self):
        import tkinter.ttk as ttk
        self.m5_state = self._load_m5_state()
        self.m5_sheet_var = tk.StringVar(value="1. SCADA & JJM Matching")
        self._m5_editor = None

        top = ctk.CTkFrame(self.tab_master5, fg_color="transparent")
        top.pack(fill="x", padx=10, pady=(8, 4))
        self.m5_seg = ctk.CTkSegmentedButton(
            top,
            values=[
                "1. SCADA & JJM Matching",
                "2. Target Work List",
                "3. O&M Status",
                "4. 779 Directory",
                "5. SIM Sent Mail Data",
            ],
            variable=self.m5_sheet_var,
            selected_color=CLR_CYAN,
            selected_hover_color="#0284c7",
            command=lambda _v: self.refresh_master5_tab(),
        )
        self.m5_seg.pack(side="left", fill="x", expand=True, padx=(0, 8))

        ctk.CTkButton(top, text="🔄 Sync Cloud", width=100, height=30, fg_color="#1e293b", hover_color="#0284c7", font=("Segoe UI", 10, "bold"), command=lambda: (self._reconcile_m5_with_downloads(), self._sync_m5_cloud(refresh_ui=True), self.refresh_master5_tab())).pack(side="left", padx=(0, 6))
        ctk.CTkButton(top, text="📥 Export Excel (.xlsx)", width=150, height=30, fg_color="#059669", hover_color="#047857", font=("Segoe UI", 10, "bold"), command=self._export_m5_excel).pack(side="left")

        sub = ctk.CTkFrame(self.tab_master5, fg_color="transparent")
        sub.pack(fill="x", padx=10, pady=(0, 6))
        self.m5_search_entry = ctk.CTkEntry(sub, placeholder_text="🔍 Search Scheme ID, Block, GP, SIM...", height=28, width=280, fg_color="#1e293b", text_color="#f1f5f9", border_color=CLR_BORDER)
        self.m5_search_entry.pack(side="left", padx=(0, 8))
        self._m5_search_after = None
        def _on_m5_search_key(_e=None):
            if self._m5_search_after:
                try: self.after_cancel(self._m5_search_after)
                except Exception: pass
            self._m5_search_after = self.after(120, self.refresh_master5_tab)
        self.m5_search_entry.bind("<KeyRelease>", _on_m5_search_key)
        self.m5_info_lbl = ctk.CTkLabel(sub, text="Blue: LCS Not in JJM | Yellow: Sent Not Live | Red: Not in LCS", font=("Segoe UI", 10, "bold"), text_color=CLR_CYAN)
        self.m5_info_lbl.pack(side="left")

        self.m5_btns = ctk.CTkFrame(sub, fg_color="transparent")
        self.m5_btns.pack(side="right")
        self.m5_move_btn = ctk.CTkButton(self.m5_btns, text="⚡ Quick Move", height=26, width=105, fg_color="#7c3aed", hover_color="#6d28d9", font=("Segoe UI", 10, "bold"), command=self._m5_quick_move_selected)
        self.m5_move_btn.pack(side="left", padx=(0, 4))
        self.m5_add_btn = ctk.CTkButton(self.m5_btns, text="➕ Add Row", height=26, width=85, fg_color="#0284c7", hover_color="#0369a1", font=("Segoe UI", 10, "bold"), command=self._m5_add_row)
        self.m5_add_btn.pack(side="left", padx=(0, 4))
        self.m5_del_btn = ctk.CTkButton(self.m5_btns, text="🗑️ Delete", height=26, width=78, fg_color="#dc2626", hover_color="#b91c1c", font=("Segoe UI", 10, "bold"), command=self._m5_delete_row)
        self.m5_del_btn.pack(side="left", padx=(0, 4))
        self.m5_set_mail_btn = ctk.CTkButton(self.m5_btns, text="📅 Set Mail Sent Date (Col Z)", height=26, width=185, fg_color="#eab308", text_color="#0f172a", font=("Segoe UI", 10, "bold"), command=self._m5_set_mail_sent_date)
        self.m5_import_om_btn = ctk.CTkButton(self.m5_btns, text="📥 Import O&M (.xlsx)", height=26, width=135, fg_color="#d97706", font=("Segoe UI", 10, "bold"), command=self._m5_import_om_excel)

        self.m5_box = ctk.CTkFrame(self.tab_master5, fg_color=CLR_LOG_BG, corner_radius=6, border_width=1, border_color=CLR_BORDER)
        self.m5_box.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.m5_box.rowconfigure(0, weight=1)
        self.m5_box.columnconfigure(0, weight=1)

        self.m5_tree = ttk.Treeview(self.m5_box, columns=("sr_no",), show="headings", style="Nexus.Treeview")
        self.m5_tree.tag_configure("blue_lcs", background="#e0f2fe", foreground="#075985")
        self.m5_tree.tag_configure("yellow_notlive", background="#fef9c3", foreground="#854d0e")
        self.m5_tree.tag_configure("red_notlcs", background="#fee2e2", foreground="#991b1b")
        self.m5_tree.tag_configure("om_yes", background="#dcfce7", foreground="#166534")

        v_sb = ctk.CTkScrollbar(self.m5_box, orientation="vertical", command=self.m5_tree.yview)
        h_sb = ctk.CTkScrollbar(self.m5_box, orientation="horizontal", command=self.m5_tree.xview)
        self.m5_tree.configure(yscrollcommand=v_sb.set, xscrollcommand=h_sb.set)
        self.m5_tree.grid(row=0, column=0, sticky="nsew", padx=(2, 0), pady=(2, 0))
        v_sb.grid(row=0, column=1, sticky="ns", pady=(2, 0))
        h_sb.grid(row=1, column=0, sticky="ew", padx=(2, 0), pady=(0, 2))

        self.m5_ctrl = _ExcelTreeController(self.m5_tree, self, {"sr_no": "Sr No"}, sr_no_col="sr_no", on_render=self._m5_on_tree_render)
        self.m5_tree.bind("<Double-1>", self._on_m5_double_click)
        self.m5_tree.bind("<Button-3>", self._on_m5_right_click)
        self.m5_tree.bind("<Delete>", lambda _e: self._m5_delete_row())

        # 4 separate tables container for '2. Target Work List' (2x2 layout matching original Excel)
        self.m5_tw_box = ctk.CTkFrame(self.tab_master5, fg_color="transparent")
        self.m5_tw_box.rowconfigure(0, weight=1)
        self.m5_tw_box.rowconfigure(1, weight=1)
        self.m5_tw_box.columnconfigure(0, weight=1)
        self.m5_tw_box.columnconfigure(1, weight=1)
        self.m5_tw_tables = {}
        tw_specs = [
            ("not_live", 0, 0, "1. INTEGRATION COMPLETED BUT NOT SHOWN IN LIVE EVEN ONCE", "#ca8a04", ("sr_no", "scheme_id", "block", "gp_name", "remarks"), [("sr_no", "Sr", 38), ("scheme_id", "Scheme ID", 82), ("block", "Block", 90), ("gp_name", "GP Name", 175), ("remarks", "Remark", 160)]),
            ("in_lcs", 0, 1, "2. SCHEMES SHOWING IN LCS BUT NOT GIVEN FOR INTEGRATION", "#0284c7", ("sr_no", "scheme_id", "gp_name", "block", "remarks"), [("sr_no", "Sr", 38), ("scheme_id", "Scheme ID", 82), ("gp_name", "SCADA GP Name", 175), ("block", "Block", 90), ("remarks", "Remarks", 160)]),
            ("summary", 1, 0, "3. SUMMARY COUNTS & NOT IN LCS", "#334155", ("metric", "val", "extra"), [("metric", "Category / JJM ID", 230), ("val", "Count / JJM Scheme Name", 210), ("extra", "Block / Note", 110)]),
            ("removed", 1, 1, "4. SCHEMES REMOVED FROM JJM", "#dc2626", ("sr_no", "scheme_id", "gp_name", "block", "remarks"), [("sr_no", "Sr", 38), ("scheme_id", "Scheme ID", 82), ("gp_name", "Scheme Name", 175), ("block", "Block", 90), ("remarks", "Remarks", 160)]),
        ]
        for key, gr, gc, title, hdr_clr, col_ids, col_defs in tw_specs:
            card = ctk.CTkFrame(self.m5_tw_box, fg_color=CLR_LOG_BG, corner_radius=6, border_width=1, border_color=CLR_BORDER)
            card.grid(row=gr, column=gc, sticky="nsew", padx=4, pady=4)
            card.rowconfigure(1, weight=1)
            card.columnconfigure(0, weight=1)
            lbl = ctk.CTkLabel(card, text=title, fg_color=hdr_clr, text_color="#ffffff", font=("Segoe UI", 10, "bold"), corner_radius=4, anchor="w", padx=8)
            lbl.grid(row=0, column=0, columnspan=2, sticky="ew", padx=2, pady=(2, 2))
            tr = ttk.Treeview(card, columns=col_ids, show="headings", style="Nexus.Treeview")
            for cid, cname, cw in col_defs:
                tr.heading(cid, text=cname)
                tr.column(cid, width=cw, minwidth=30, anchor="center" if cid in ("sr_no", "scheme_id") else "w")
            vs = ctk.CTkScrollbar(card, orientation="vertical", command=tr.yview)
            hs = ctk.CTkScrollbar(card, orientation="horizontal", command=tr.xview)
            tr.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
            tr.grid(row=1, column=0, sticky="nsew", padx=(2, 0))
            vs.grid(row=1, column=1, sticky="ns")
            hs.grid(row=2, column=0, sticky="ew", padx=(2, 0), pady=(0, 2))
            if key in ("not_live", "in_lcs", "removed"):
                tr.bind("<Double-1>", lambda e, k=key, t=tr: self._on_m5_tw_double_click(e, k, t))
                tr.bind("<Button-3>", lambda e, k=key, t=tr: self._on_m5_tw_right_click(e, k, t))
                tr.bind("<Delete>", lambda _e, k=key, t=tr: self._m5_tw_delete_selected(k, t))
            tw_ctrl = _ExcelTreeController(tr, self, {cid: cname for cid, cname, _cw in col_defs}, sr_no_col="sr_no" if "sr_no" in col_ids else None)
            self.m5_tw_tables[key] = {"tree": tr, "label": lbl, "base_title": title, "ctrl": tw_ctrl}

        self.refresh_master5_tab()
        self._sync_m5_cloud(refresh_ui=True)

    def _on_m5_tw_double_click(self, event, table_key, tree):
        row_id = tree.identify_row(event.y)
        col_id = tree.identify_column(event.x)
        if not row_id or not col_id:
            return
        c_idx = int(col_id.replace("#", "")) - 1
        if c_idx <= 0 or c_idx > 4:
            return
        bbox = tree.bbox(row_id, col_id)
        if not bbox:
            return
        if self._m5_editor and self._m5_editor.winfo_exists():
            self._m5_editor.destroy()
        vals = list(tree.item(row_id, "values"))
        old_sid = str(vals[1]).strip()
        old_v = str(vals[c_idx]) if c_idx < len(vals) else ""
        x, y, w, h = bbox
        ent = tk.Entry(tree, font=("Segoe UI", 10), bg="#0f172a", fg="#38bdf8", insertbackground="#38bdf8", relief="solid", bd=1)
        ent.place(x=x, y=y, width=max(w, 80), height=h)
        ent.insert(0, old_v)
        ent.select_range(0, tk.END)
        ent.focus_set()
        self._m5_editor = ent

        def commit(_e=None):
            if not ent.winfo_exists():
                return
            nv = ent.get().strip()
            ent.destroy()
            self._m5_editor = None
            if nv == old_v:
                return
            vals[c_idx] = nv
            tree.item(row_id, values=vals)
            ms = self._load_m5_state()
            if table_key == "not_live":
                if c_idx == 4:
                    ms.setdefault("not_live_remarks", {})[old_sid] = nv
                else:
                    fld = {1: "scheme_id", 2: "block", 3: "scada_name"}[c_idx]
                    for mr in ms.get("matching_rows", []):
                        if str(mr.get("scheme_id", "")).strip() == old_sid and mr.get("scada_name") and not mr.get("jjm_name"):
                            mr[fld] = nv
                            break
                    if c_idx == 1 and old_sid in ms.get("not_live_remarks", {}):
                        ms["not_live_remarks"][nv] = ms["not_live_remarks"].pop(old_sid)
            elif table_key == "in_lcs":
                if c_idx == 4:
                    ms.setdefault("lcs_pending_remarks", {})[old_sid] = nv
                else:
                    fld = {1: "scheme_id", 2: "scada_name", 3: "block"}[c_idx]
                    for mr in ms.get("matching_rows", []):
                        if str(mr.get("scheme_id", "")).strip() == old_sid and str(mr.get("scada_name", "")).strip() == str(vals[2] if c_idx != 2 else old_v).strip():
                            mr[fld] = nv
                            break
                    if c_idx == 1 and old_sid in ms.get("lcs_pending_remarks", {}):
                        ms["lcs_pending_remarks"][nv] = ms["lcs_pending_remarks"].pop(old_sid)
            elif table_key == "removed":
                fld = {1: "scheme_id", 2: "gp_name", 3: "block", 4: "remarks"}[c_idx]
                for rr in ms.get("removed_from_jjm", []):
                    if str(rr.get("scheme_id", "")).strip() == old_sid:
                        rr[fld] = nv
                        break
            self._save_m5_state(ms, sync_cloud=True)
            self.refresh_master5_tab()

        ent.bind("<Return>", commit)
        ent.bind("<FocusOut>", commit)
        ent.bind("<Escape>", lambda _e: (ent.destroy(), setattr(self, "_m5_editor", None)))

    def _m5_sheet_list_key(self, sh):
        return {
            "1. SCADA & JJM Matching": "matching_rows",
            "3. O&M Status": "om_rows",
            "4. 779 Directory": "rows_779",
            "5. SIM Sent Mail Data": "sim_mail_rows",
        }.get(sh)

    def _m5_add_row(self):
        sh = self.m5_sheet_var.get()
        key = self._m5_sheet_list_key(sh)
        if not key:
            messagebox.showinfo("Add Row", "Select Sheet 1, 3, 4, or 5 to add a new row directly.")
            return
        ms = self._load_m5_state()
        if key == "matching_rows":
            new_row = {"scheme_id": "", "block": "", "scada_name": "NEW SCHEME", "jjm_id": "", "jjm_block": "", "jjm_name": "", "remarks": ""}
        elif key == "om_rows":
            new_row = {"scheme_id": "", "block": "", "scheme": "NEW O&M SCHEME", "status": "No"}
        elif key == "rows_779":
            new_row = {"agency": "NCC", "district": "Sitapur", "scheme_id": "", "block": "", "phase": "", "scheme_name": "NEW 779 SCHEME", "motor": "", "solar": "", "tank": "", "pump_lpm": "", "staging": ""}
        else:
            new_row = {
                "state": "Uttar Pradesh", "district": "Sitapur", "scheme_id": "", "block": "", "gp": "NEW GP", "village": "",
                "sim_no": "", "modem": "", "imei": "", "ncc1": "9866701474", "ncc2": "9121261660", "inst_date": "",
                "motor": "", "site_status": "FULLY AUTO MODE", "solar": "", "pump_lpm": "", "tank": "",
                "op_name": "", "op_no": "", "flow_pos": "", "chl_pos": "", "press_pos": "AT MAIN VALVE",
                "doser": "YES", "add_info": "AT GOOD CONDITION", "mail_sent_date": ""
            }
        ms.setdefault(key, []).insert(0, new_row)
        self._save_m5_state(ms, sync_cloud=True)
        self.refresh_master5_tab()

    def _m5_delete_row(self):
        sh = self.m5_sheet_var.get()
        key = self._m5_sheet_list_key(sh)
        if not key:
            messagebox.showinfo("Delete Row", "Select row(s) in Sheet 1, 3, 4, or 5 to delete.")
            return
        sel = self.m5_tree.selection()
        if not sel:
            messagebox.showinfo("Select Row", "Select one or more rows first, then click Delete.")
            return
        if not messagebox.askyesno("Confirm Delete", f"Delete {len(sel)} selected row(s) from {sh}?"):
            return
        ms = self._load_m5_state()
        rmap = getattr(self, "_m5_row_map", {})
        del_indices = set()
        for iid in sel:
            vals = self.m5_tree.item(iid, "values")
            rk = tuple(str(x) for x in vals[1:])
            if rk in rmap and rmap[rk]:
                del_indices.add(rmap[rk][0])
        if del_indices:
            ms[key] = [r for i, r in enumerate(ms.get(key, [])) if i not in del_indices]
            self._save_m5_state(ms, sync_cloud=True)
            self.refresh_master5_tab()

    def _m5_move_scheme(self, sid, gp_name, blk, target_stage):
        sid = str(sid or "").strip()
        gp_name = str(gp_name or "").strip()
        blk = str(blk or "").strip()
        if not sid and not gp_name:
            return
        if target_stage == "open_sim":
            self.m5_sheet_var.set("5. SIM Sent Mail Data")
            if hasattr(self, "m5_search_entry"):
                self.m5_search_entry.delete(0, tk.END)
                self.m5_search_entry.insert(0, sid or gp_name)
            self.refresh_master5_tab()
            return
        ms = self._load_m5_state()
        today_s = datetime.now().strftime("%d-%b-%Y")
        specs = {str(r.get("scheme_id", "")).strip(): r for r in ms.get("rows_779", []) if r.get("scheme_id")}
        sim_match = None
        for sr in ms.get("sim_mail_rows", []):
            if (sid and str(sr.get("scheme_id", "")).strip() == sid) or (gp_name and str(sr.get("gp", "")).strip().lower() == gp_name.lower()):
                sim_match = sr
                break
        if target_stage == "not_live":
            if sid:
                ms.setdefault("manual_stage", {})[sid] = "not_live"
            if sim_match is None:
                sp = specs.get(sid, {})
                sim_match = {
                    "state": "Uttar Pradesh", "district": sp.get("district", "Sitapur"), "scheme_id": sid,
                    "block": blk or sp.get("block", ""), "gp": sp.get("scheme_name", gp_name), "village": sp.get("scheme_name", gp_name),
                    "sim_no": "", "modem": "", "imei": "", "ncc1": "9866701474", "ncc2": "9121261660", "inst_date": "",
                    "motor": sp.get("motor", ""), "site_status": "FULLY AUTO MODE", "solar": sp.get("solar", ""),
                    "pump_lpm": sp.get("pump_lpm", ""), "tank": sp.get("tank", ""), "op_name": "", "op_no": "",
                    "flow_pos": "", "chl_pos": "", "press_pos": "AT MAIN VALVE", "doser": "YES", "add_info": "AT GOOD CONDITION",
                    "mail_sent_date": today_s
                }
                ms.setdefault("sim_mail_rows", []).append(sim_match)
            else:
                sim_match["mail_sent_date"] = sim_match.get("mail_sent_date") or today_s
            ms["removed_from_jjm"] = [r for r in ms.get("removed_from_jjm", []) if str(r.get("scheme_id", "")).strip() != sid]
        elif target_stage == "in_lcs":
            if sid:
                ms.setdefault("manual_stage", {})[sid] = "in_lcs"
            if sim_match is not None:
                sim_match["mail_sent_date"] = ""
            ms["removed_from_jjm"] = [r for r in ms.get("removed_from_jjm", []) if str(r.get("scheme_id", "")).strip() != sid]
            found_m = any((sid and str(m.get("scheme_id", "")).strip() == sid) for m in ms.get("matching_rows", []))
            if not found_m and gp_name:
                ms.setdefault("matching_rows", []).append({"scheme_id": sid, "block": blk, "scada_name": gp_name, "jjm_id": "", "jjm_block": "", "jjm_name": "", "remarks": ""})
        elif target_stage == "removed":
            if sid:
                ms.get("manual_stage", {}).pop(sid, None)
            if not any(str(r.get("scheme_id", "")).strip() == sid and sid for r in ms.get("removed_from_jjm", [])):
                ms.setdefault("removed_from_jjm", []).append({"scheme_id": sid, "gp_name": gp_name, "block": blk, "remarks": ""})
        elif target_stage == "live":
            if sid:
                ms.get("manual_stage", {}).pop(sid, None)
            for mr in ms.get("matching_rows", []):
                if (sid and str(mr.get("scheme_id", "")).strip() == sid) or (gp_name and str(mr.get("scada_name", "")).strip().lower() == gp_name.lower()):
                    mr["jjm_id"] = mr.get("jjm_id") or sid
                    mr["jjm_block"] = mr.get("jjm_block") or blk or mr.get("block", "")
                    mr["jjm_name"] = mr.get("jjm_name") or gp_name or mr.get("scada_name", "")
                    break
            ms["removed_from_jjm"] = [r for r in ms.get("removed_from_jjm", []) if str(r.get("scheme_id", "")).strip() != sid]
        self._save_m5_state(ms, sync_cloud=True)
        self.refresh_master5_tab()

    def _m5_tw_delete_selected(self, table_key, tree):
        sel = tree.selection()
        if not sel:
            return
        if not messagebox.askyesno("Remove Row(s)", f"Remove {len(sel)} selected row(s) from this list?"):
            return
        ms = self._load_m5_state()
        for iid in sel:
            v = tree.item(iid, "values")
            sid = str(v[1]).strip()
            nm = str(v[3] if table_key == "not_live" else v[2]).strip()
            if table_key == "removed":
                ms["removed_from_jjm"] = [r for r in ms.get("removed_from_jjm", []) if not (str(r.get("scheme_id", "")).strip() == sid and str(r.get("gp_name", "")).strip() == nm)]
            else:
                ms["matching_rows"] = [m for m in ms.get("matching_rows", []) if not ((sid and str(m.get("scheme_id", "")).strip() == sid) or (nm and str(m.get("scada_name", "")).strip() == nm))]
                if table_key == "not_live":
                    ms.get("not_live_remarks", {}).pop(sid, None)
                elif table_key == "in_lcs":
                    ms.get("lcs_pending_remarks", {}).pop(sid, None)
        self._save_m5_state(ms, sync_cloud=True)
        self.refresh_master5_tab()

    def _m5_tw_popup_menu(self, x_root, y_root, table_key, tree, sid, gp_name, blk):
        menu = tk.Menu(self, tearoff=0, bg="#1e293b", fg="#f1f5f9", activebackground="#0284c7", activeforeground="#ffffff", font=("Segoe UI", 10))
        if table_key == "in_lcs":
            menu.add_command(label="🟡 Move to Integration Done (Not Live)", command=lambda: self._m5_move_scheme(sid, gp_name, blk, "not_live"))
            menu.add_command(label="🔴 Move to Removed from JJM", command=lambda: self._m5_move_scheme(sid, gp_name, blk, "removed"))
            menu.add_command(label="📋 Fill SIM Mail Data", command=lambda: self._m5_move_scheme(sid, gp_name, blk, "open_sim"))
        elif table_key == "not_live":
            menu.add_command(label="🔵 Move Back to In LCS (Not Given)", command=lambda: self._m5_move_scheme(sid, gp_name, blk, "in_lcs"))
            menu.add_command(label="✅ Mark Live / Pair JJM", command=lambda: self._m5_move_scheme(sid, gp_name, blk, "live"))
            menu.add_command(label="🔴 Move to Removed from JJM", command=lambda: self._m5_move_scheme(sid, gp_name, blk, "removed"))
            menu.add_command(label="📋 View SIM Mail Data", command=lambda: self._m5_move_scheme(sid, gp_name, blk, "open_sim"))
        elif table_key == "removed":
            menu.add_command(label="🟡 Move to Integration Done (Not Live)", command=lambda: self._m5_move_scheme(sid, gp_name, blk, "not_live"))
            menu.add_command(label="🔵 Move Back to In LCS", command=lambda: self._m5_move_scheme(sid, gp_name, blk, "in_lcs"))
        menu.add_separator()
        menu.add_command(label="🗑️ Remove from Table (Del)", command=lambda: self._m5_tw_delete_selected(table_key, tree))
        menu.tk_popup(x_root, y_root)

    def _on_m5_tw_right_click(self, event, table_key, tree):
        iid = tree.identify_row(event.y)
        if not iid:
            return
        if iid not in tree.selection():
            tree.selection_set(iid)
        v = tree.item(iid, "values")
        sid = str(v[1]).strip()
        if table_key == "not_live":
            blk, gp_name = str(v[2]).strip(), str(v[3]).strip()
        else:
            gp_name, blk = str(v[2]).strip(), str(v[3]).strip()
        self._m5_tw_popup_menu(event.x_root, event.y_root, table_key, tree, sid, gp_name, blk)

    def _on_m5_right_click(self, event):
        sh = self.m5_sheet_var.get()
        iid = self.m5_tree.identify_row(event.y)
        if iid and iid not in self.m5_tree.selection():
            self.m5_tree.selection_set(iid)
        sel = self.m5_tree.selection()
        menu = tk.Menu(self, tearoff=0, bg="#1e293b", fg="#f1f5f9", activebackground="#0284c7", activeforeground="#ffffff", font=("Segoe UI", 10))
        if sel:
            v = self.m5_tree.item(sel[0], "values")
            if sh == "1. SCADA & JJM Matching":
                sid = str(v[1]).strip() or str(v[4]).strip()
                blk = str(v[2]).strip() or str(v[5]).strip()
                gp_name = str(v[3]).strip() or str(v[6]).strip()
                menu.add_command(label="🟡 Move to Integration Done (Not Live)", command=lambda: self._m5_move_scheme(sid, gp_name, blk, "not_live"))
                menu.add_command(label="🔵 Move to In LCS (Not Given)", command=lambda: self._m5_move_scheme(sid, gp_name, blk, "in_lcs"))
                menu.add_command(label="🔴 Move to Removed from JJM", command=lambda: self._m5_move_scheme(sid, gp_name, blk, "removed"))
                menu.add_command(label="📋 Open in SIM Mail Data", command=lambda: self._m5_move_scheme(sid, gp_name, blk, "open_sim"))
                menu.add_separator()
            elif sh == "3. O&M Status":
                def _set_om_st(st_val):
                    ms = self._load_m5_state()
                    rmap = getattr(self, "_m5_row_map", {})
                    for s_iid in sel:
                        rk = tuple(str(x) for x in self.m5_tree.item(s_iid, "values")[1:])
                        idxs = rmap.get(rk) or []
                        if idxs and idxs[0] < len(ms.get("om_rows", [])):
                            ms["om_rows"][idxs[0]]["status"] = st_val
                    self._save_m5_state(ms, sync_cloud=True)
                    self.refresh_master5_tab()
                menu.add_command(label="✅ Set Status: Yes", command=lambda: _set_om_st("Yes"))
                menu.add_command(label="🔴 Set Status: Server Issue", command=lambda: _set_om_st("Server Issue"))
                menu.add_command(label="❌ Set Status: No", command=lambda: _set_om_st("No"))
                menu.add_separator()
            elif sh == "5. SIM Sent Mail Data":
                menu.add_command(label="📅 Set Mail Sent Date (Move Blue → Yellow)", command=self._m5_set_mail_sent_date)
                def _clear_mail_dt():
                    ms = self._load_m5_state()
                    rmap = getattr(self, "_m5_row_map", {})
                    for s_iid in sel:
                        rk = tuple(str(x) for x in self.m5_tree.item(s_iid, "values")[1:])
                        idxs = rmap.get(rk) or []
                        if idxs and idxs[0] < len(ms.get("sim_mail_rows", [])):
                            ms["sim_mail_rows"][idxs[0]]["mail_sent_date"] = ""
                    self._save_m5_state(ms, sync_cloud=True)
                    self.refresh_master5_tab()
                menu.add_command(label="🔵 Clear Mail Sent Date (Move Back to In LCS)", command=_clear_mail_dt)
                menu.add_separator()
        menu.add_command(label="➕ Add New Row", command=self._m5_add_row)
        if sel:
            menu.add_command(label="🗑️ Delete Selected Row(s) (Del)", command=self._m5_delete_row)
        menu.tk_popup(event.x_root, event.y_root)

    def _m5_quick_move_selected(self):
        sh = self.m5_sheet_var.get()
        if sh == "2. Target Work List":
            for key in ("in_lcs", "not_live", "removed"):
                tr = self.m5_tw_tables[key]["tree"]
                sel = tr.selection()
                if sel:
                    v = tr.item(sel[0], "values")
                    sid = str(v[1]).strip()
                    blk, gp_name = (str(v[2]).strip(), str(v[3]).strip()) if key == "not_live" else (str(v[3]).strip(), str(v[2]).strip())
                    bx = tr.winfo_rootx() + 80
                    by = tr.winfo_rooty() + 40
                    self._m5_tw_popup_menu(bx, by, key, tr, sid, gp_name, blk)
                    return
            messagebox.showinfo("Quick Move", "Click a row in Table 1, 2, or 4 first (or right-click any row directly).")
            return
        sel = self.m5_tree.selection()
        if not sel:
            messagebox.showinfo("Quick Move", "Select a row first (or right-click any row directly).")
            return
        bx = self.m5_move_btn.winfo_rootx()
        by = self.m5_move_btn.winfo_rooty() + self.m5_move_btn.winfo_height()
        class _Evt: pass
        ev = _Evt()
        ev.x_root, ev.y_root, ev.y = bx, by, -1
        self._on_m5_right_click(ev)

    def _on_m5_double_click(self, event):
        if self.m5_tree.identify_region(event.x, event.y) != "cell":
            return
        col_id = self.m5_tree.identify_column(event.x)
        row_id = self.m5_tree.identify_row(event.y)
        if not row_id or not col_id:
            return
        c_idx = int(col_id.replace("#", "")) - 1
        cols = list(self.m5_tree["columns"])
        if c_idx <= 0 or c_idx >= len(cols):
            return
        col_name = cols[c_idx]
        bbox = self.m5_tree.bbox(row_id, col_id)
        if not bbox:
            return
        if self._m5_editor and self._m5_editor.winfo_exists():
            self._m5_editor.destroy()
        vals = list(self.m5_tree.item(row_id, "values"))
        old_tuple_key = tuple(str(x) for x in vals[1:])
        old_v = str(vals[c_idx]) if c_idx < len(vals) else ""
        x, y, w, h = bbox
        ent = tk.Entry(self.m5_tree, font=("Segoe UI", 10), bg="#0f172a", fg="#38bdf8", insertbackground="#38bdf8", relief="solid", bd=1)
        ent.place(x=x, y=y, width=max(w, 65), height=h)
        ent.insert(0, old_v)
        ent.select_range(0, tk.END)
        ent.focus_set()
        self._m5_editor = ent

        def commit(_e=None):
            if not ent.winfo_exists():
                return
            nv = ent.get().strip()
            ent.destroy()
            self._m5_editor = None
            if nv == old_v:
                return
            vals[c_idx] = nv
            self.m5_tree.item(row_id, values=vals)
            ms = self._load_m5_state()
            sh = self.m5_sheet_var.get()
            list_key = self._m5_sheet_list_key(sh)
            rmap = getattr(self, "_m5_row_map", {})
            idx_list = rmap.get(old_tuple_key) or []
            if list_key and idx_list and idx_list[0] < len(ms.get(list_key, [])):
                ms[list_key][idx_list[0]][col_name] = nv
            elif sh == "1. SCADA & JJM Matching":
                sid = str(vals[1]).strip() or str(vals[4]).strip()
                for mr in ms.get("matching_rows", []):
                    if (str(mr.get("scheme_id", "")).strip() or str(mr.get("jjm_id", "")).strip()) == sid:
                        mr[col_name] = nv
                        break
            elif sh == "3. O&M Status":
                sid = str(vals[1]).strip()
                for om in ms.get("om_rows", []):
                    if str(om.get("scheme_id", "")).strip() == sid:
                        om[col_name] = nv
                        break
            elif sh == "4. 779 Directory":
                sid = str(vals[1]).strip()
                for r7 in ms.get("rows_779", []):
                    if str(r7.get("scheme_id", "")).strip() == sid:
                        r7[col_name] = nv
                        break
            elif sh == "5. SIM Sent Mail Data":
                sid = str(vals[3]).strip()
                for sr in ms.get("sim_mail_rows", []):
                    if str(sr.get("scheme_id", "")).strip() == sid:
                        sr[col_name] = nv
                        break
            self._save_m5_state(ms, sync_cloud=True)
            self.refresh_master5_tab()

        ent.bind("<Return>", commit)
        ent.bind("<FocusOut>", commit)
        ent.bind("<Escape>", lambda _e: (ent.destroy(), setattr(self, "_m5_editor", None)))

    def _m5_set_mail_sent_date(self):
        sel = self.m5_tree.selection()
        if not sel:
            messagebox.showinfo("Select Rows", "Select one or more rows in '5. SIM Sent Mail Data' first.")
            return
        dlg = ctk.CTkToplevel(self)
        dlg.title("Set Mail Sent Date (Col Z)")
        dlg.geometry("340x150")
        dlg.configure(fg_color="#0f172a")
        self._bring_popup_to_front(dlg)
        ctk.CTkLabel(dlg, text="Enter Mail Sent Date (e.g. 21-Dec-2026):", font=("Segoe UI", 11, "bold"), text_color=CLR_CYAN).pack(pady=(14, 6))
        ent = ctk.CTkEntry(dlg, height=30)
        ent.insert(0, datetime.now().strftime("%d-%b-%Y"))
        ent.pack(fill="x", padx=22, pady=(0, 10))
        ent.focus_set()

        def apply_dt():
            dt_s = ent.get().strip()
            ms = self._load_m5_state()
            sel_ids = {str(self.m5_tree.item(it, "values")[3]).strip() for it in sel}
            for sr in ms.get("sim_mail_rows", []):
                if str(sr.get("scheme_id", "")).strip() in sel_ids:
                    sr["mail_sent_date"] = dt_s
            self._save_m5_state(ms, sync_cloud=True)
            dlg.destroy()
            self.refresh_master5_tab()

        ctk.CTkButton(dlg, text="✅ Apply & Move Blue → Yellow", height=32, fg_color=CLR_CYAN, text_color="#0f172a", font=("Segoe UI", 10, "bold"), command=apply_dt).pack(fill="x", padx=22)

    def _m5_import_om_excel(self):
        import openpyxl
        fp = filedialog.askopenfilename(title="Import O&M Excel", filetypes=[("Excel Files", "*.xlsx *.xls")])
        if not fp:
            return
        wb = openpyxl.load_workbook(fp, data_only=True)
        ws = wb.active
        new_om = []
        for r in range(2, ws.max_row + 1):
            sid = ws.cell(r, 2).value
            blk = ws.cell(r, 3).value
            nm = ws.cell(r, 4).value
            st = ws.cell(r, 5).value or "No"
            if sid or nm:
                try: sid_s = str(int(float(str(sid).strip())))
                except Exception: sid_s = str(sid or "").strip()
                new_om.append({"scheme_id": sid_s, "block": str(blk or "").strip(), "scheme": str(nm or "").strip(), "status": str(st).strip()})
        ms = self._load_m5_state()
        ms["om_rows"] = new_om
        self._save_m5_state(ms, sync_cloud=True)
        self.refresh_master5_tab()

    def _m5_on_tree_render(self, shown_cnt, total_cnt):
        if getattr(self, "m5_sheet_var", None) and self.m5_sheet_var.get() == "3. O&M Status":
            self._m5_apply_om_tags()

    def _m5_apply_om_tags(self):
        ms = getattr(self, "m5_state", None) or self._load_m5_state()
        sent_ids = {str(r.get("scheme_id", "")).strip() for r in ms.get("sim_mail_rows", []) if str(r.get("mail_sent_date", "")).strip()}
        manual_stage = ms.get("manual_stage", {"20058348": "not_live", "20097231": "in_lcs", "20033635": "in_lcs"})
        jjm_live_ids = {str(m.get("jjm_id", "")).strip() for m in ms.get("matching_rows", []) if str(m.get("jjm_name", "")).strip() and str(m.get("jjm_id", "")).strip()}
        not_live_ids, lcs_not_given_ids = set(), set()
        for mr in ms.get("matching_rows", []):
            msid = str(mr.get("scheme_id", "")).strip()
            if mr.get("scada_name") and not mr.get("jjm_name") and msid and msid not in jjm_live_ids:
                st_m = manual_stage.get(msid) or ("not_live" if msid in sent_ids else "in_lcs")
                if st_m == "not_live":
                    not_live_ids.add(msid)
                else:
                    lcs_not_given_ids.add(msid)
        for iid in self.m5_tree.get_children(""):
            v = self.m5_tree.item(iid, "values")
            if len(v) < 5:
                continue
            oid, st = str(v[1]).strip(), str(v[4]).strip().lower()
            if st == "yes":
                self.m5_tree.item(iid, tags=("om_yes",))
            elif "server" in st:
                self.m5_tree.item(iid, tags=("red_notlcs",))
            elif oid in not_live_ids:
                self.m5_tree.item(iid, tags=("yellow_notlive",))
            elif oid in lcs_not_given_ids:
                self.m5_tree.item(iid, tags=("blue_lcs",))

    def refresh_master5_tab(self):
        ms = self._load_m5_state()
        self.m5_state = ms
        sh = self.m5_sheet_var.get()
        q = self.m5_search_entry.get().strip().lower() if hasattr(self, "m5_search_entry") else ""
        sc = getattr(self, "_ui_scale", 1.0)
        for b in (self.m5_set_mail_btn, self.m5_import_om_btn):
            b.pack_forget()
        sent_ids = {str(r.get("scheme_id", "")).strip() for r in ms.get("sim_mail_rows", []) if str(r.get("mail_sent_date", "")).strip()}

        self._m5_row_map = {}
        if sh == "2. Target Work List":
            self.m5_add_btn.pack_forget()
            self.m5_del_btn.pack_forget()
            self.m5_box.pack_forget()
            self.m5_tw_box.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        else:
            if not self.m5_add_btn.winfo_manager():
                self.m5_add_btn.pack(side="left", padx=(0, 4))
            if not self.m5_del_btn.winfo_manager():
                self.m5_del_btn.pack(side="left", padx=(0, 4))
            self.m5_tw_box.pack_forget()
            self.m5_box.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        if sh == "1. SCADA & JJM Matching":
            cols = ("sr_no", "scheme_id", "block", "scada_name", "jjm_id", "jjm_block", "jjm_name", "remarks")
            self.m5_tree.configure(columns=cols)
            for cid, w in (("sr_no", 45), ("scheme_id", 90), ("block", 105), ("scada_name", 210), ("jjm_id", 90), ("jjm_block", 105), ("jjm_name", 230), ("remarks", 190)):
                self.m5_tree.column(cid, width=max(35, int(w * sc)), minwidth=30, anchor="center" if cid in ("sr_no", "scheme_id", "jjm_id") else "w")
            self.m5_ctrl.update_columns({"sr_no": "Sr No", "scheme_id": "Scheme Id", "block": "Block", "scada_name": "TOTAL SCADA SCHEMS", "jjm_id": "JJM Id", "jjm_block": "JJM Block", "jjm_name": "TOTAL INTEGRATED JJM SCHEMES", "remarks": "REMARKS"})
            rows = []
            for idx_m, mr in enumerate(ms.get("matching_rows", [])):
                rt = (len(rows) + 1, mr.get("scheme_id", ""), mr.get("block", ""), mr.get("scada_name", ""), mr.get("jjm_id", ""), mr.get("jjm_block", ""), mr.get("jjm_name", ""), mr.get("remarks", ""))
                if not q or any(q in str(x).lower() for x in rt):
                    rows.append(rt)
                    self._m5_row_map.setdefault(tuple(str(x) for x in rt[1:]), []).append(idx_m)
            self.m5_ctrl.set_rows(rows)
            self.m5_info_lbl.configure(text=f"Matching: {len(rows)} rows  •  Double-click ANY cell to edit")

        elif sh == "2. Target Work List":
            nl_rem, lcs_rem = ms.get("not_live_remarks", {}), ms.get("lcs_pending_remarks", {})
            manual_stage = ms.get("manual_stage", {"20058348": "not_live", "20097231": "in_lcs", "20033635": "in_lcs"})
            jjm_live_ids = {str(m.get("jjm_id", "")).strip() for m in ms.get("matching_rows", []) if str(m.get("jjm_name", "")).strip() and str(m.get("jjm_id", "")).strip()}
            nl_rows, lcs_rows, not_in_lcs_rows = [], [], []
            scada_count = jjm_count = 0
            for mr in ms.get("matching_rows", []):
                sid, snm, jnm = str(mr.get("scheme_id", "")).strip(), str(mr.get("scada_name", "")).strip(), str(mr.get("jjm_name", "")).strip()
                if snm:
                    scada_count += 1
                if jnm:
                    jjm_count += 1
                if snm and not jnm and sid not in jjm_live_ids:
                    stage = manual_stage.get(sid) or ("not_live" if sid in sent_ids else "in_lcs")
                    if stage == "not_live":
                        rt = (len(nl_rows) + 1, sid, mr.get("block", ""), snm, nl_rem.get(sid, ""))
                        if not q or any(q in str(x).lower() for x in rt):
                            nl_rows.append(rt)
                    else:
                        rt = (len(lcs_rows) + 1, sid, snm, mr.get("block", ""), lcs_rem.get(sid, ""))
                        if not q or any(q in str(x).lower() for x in rt):
                            lcs_rows.append(rt)
                elif jnm and not snm:
                    not_in_lcs_rows.append((mr.get("jjm_id", ""), jnm, mr.get("jjm_block", "")))
            rem_rows = []
            for rr in ms.get("removed_from_jjm", []):
                rt = (len(rem_rows) + 1, rr.get("scheme_id", ""), rr.get("gp_name", ""), rr.get("block", ""), rr.get("remarks", ""))
                if not q or any(q in str(x).lower() for x in rt):
                    rem_rows.append(rt)
            om_rem_cnt = sum(1 for om in ms.get("om_rows", []) if str(om.get("status", "")).lower() != "yes")
            sum_rows = [
                ("INTEGRATION DONE BUT NOT SHOWN IN LIVE", len(nl_rows), ""),
                ("BALANCE TO GIVE INTEGRATION (IN LCS)", len(lcs_rows), ""),
                ("TOTAL INTEGRATED JJM SCHEMES", jjm_count, ""),
                ("SCHEMES REMOVED FROM JJM", len(rem_rows), ""),
                ("TOTAL LCS (SCADA) SCHEMES", scada_count, ""),
                ("O&M SCHEMES REMAINING", om_rem_cnt, ""),
                ("--- NOT IN LCS BUT SHOWING IN JJM ---", len(not_in_lcs_rows), ""),
            ] + not_in_lcs_rows

            for key, data in (("not_live", nl_rows), ("in_lcs", lcs_rows), ("removed", rem_rows), ("summary", sum_rows)):
                tbl = self.m5_tw_tables[key]
                tbl["ctrl"].set_rows(data)
                cnt = len(data) if key != "summary" else len(not_in_lcs_rows)
                tbl["label"].configure(text=f"{tbl['base_title']} ({cnt})")
            self.m5_info_lbl.configure(text=f"Target Work List: Double-click cell to edit • Right-click / ⚡ Quick Move to move • Del to remove")

        elif sh == "3. O&M Status":
            self.m5_import_om_btn.pack(side="left", padx=4)
            cols = ("sr_no", "scheme_id", "block", "scheme", "status")
            self.m5_tree.configure(columns=cols)
            for cid, w in (("sr_no", 50), ("scheme_id", 105), ("block", 130), ("scheme", 320), ("status", 140)):
                self.m5_tree.column(cid, width=max(35, int(w * sc)), minwidth=30, anchor="center" if cid in ("sr_no", "scheme_id", "status") else "w")
            self.m5_ctrl.update_columns({"sr_no": "S.NO", "scheme_id": "Scheme ID", "block": "Block", "scheme": "Scheme", "status": "Integration Status"})
            rows = []
            for idx_om, om in enumerate(ms.get("om_rows", [])):
                rt = (len(rows) + 1, om.get("scheme_id", ""), om.get("block", ""), om.get("scheme", ""), om.get("status", "No"))
                if not q or any(q in str(x).lower() for x in rt):
                    rows.append(rt)
                    self._m5_row_map.setdefault(tuple(str(x) for x in rt[1:]), []).append(idx_om)
            self.m5_ctrl.set_rows(rows)
            self._m5_apply_om_tags()
            self.m5_info_lbl.configure(text=f"O&M Integration Status: {len(rows)} schemes  •  Blue=In LCS Not Given | Yellow=Sent Not Live | Red=Server Issue | Green=Yes")

        elif sh == "4. 779 Directory":
            cols = ("sr_no", "scheme_id", "block", "scheme_name", "phase", "motor", "solar", "tank", "pump_lpm")
            self.m5_tree.configure(columns=cols)
            for cid, w in (("sr_no", 45), ("scheme_id", 95), ("block", 115), ("scheme_name", 260), ("phase", 75), ("motor", 75), ("solar", 75), ("tank", 75), ("pump_lpm", 85)):
                self.m5_tree.column(cid, width=max(35, int(w * sc)), minwidth=30, anchor="center" if cid != "scheme_name" else "w")
            self.m5_ctrl.update_columns({"sr_no": "S.No", "scheme_id": "Scheme ID", "block": "Block", "scheme_name": "Scheme Name", "phase": "Phase", "motor": "Pump", "solar": "Solar (KW)", "tank": "OHSR (KL)", "pump_lpm": "LPM"})
            rows = []
            for idx_779, r7 in enumerate(ms.get("rows_779", [])):
                rt = (len(rows) + 1, r7.get("scheme_id", ""), r7.get("block", ""), r7.get("scheme_name", ""), r7.get("phase", ""), r7.get("motor", ""), r7.get("solar", ""), r7.get("tank", ""), r7.get("pump_lpm", ""))
                if not q or any(q in str(x).lower() for x in rt):
                    rows.append(rt)
                    self._m5_row_map.setdefault(tuple(str(x) for x in rt[1:]), []).append(idx_779)
            self.m5_ctrl.set_rows(rows)
            self.m5_info_lbl.configure(text=f"779 Reference Directory: {len(rows)} schemes  •  Double-click ANY cell to edit")

        else:  # 5. SIM Sent Mail Data
            self.m5_set_mail_btn.pack(side="left", padx=4)
            sim_cols = [
                ("sr_no", "Sr", 45), ("state", "State", 95), ("district", "District", 75),
                ("scheme_id", "Scheme Id", 90), ("block", "Block", 100), ("gp", "Gram Panchayat", 170),
                ("village", "Village", 145), ("sim_no", "SIM NUMBER", 155), ("modem", "MOBILE (Modem)", 115),
                ("imei", "IMEI NO", 135), ("ncc1", "NCC 1", 100), ("ncc2", "NCC 2", 100),
                ("inst_date", "Install Date", 95), ("motor", "Motor", 70), ("site_status", "Site Status", 115),
                ("solar", "Solar", 70), ("pump_lpm", "LPM", 70), ("tank", "Tank", 70),
                ("op_name", "Operator", 125), ("op_no", "Op Phone", 105), ("flow_pos", "Flowmeter", 95),
                ("chl_pos", "Chlorine", 95), ("press_pos", "Pressure", 105), ("doser", "Doser", 65),
                ("add_info", "Add. Info", 120), ("mail_sent_date", "Mail Sent Date (Col Z)", 135),
            ]
            self.m5_tree.configure(columns=[c[0] for c in sim_cols])
            for cid, _lbl, w in sim_cols:
                self.m5_tree.column(cid, width=max(35, int(w * sc)), minwidth=30, anchor="center" if cid in ("sr_no", "scheme_id", "inst_date", "mail_sent_date") else "w")
            self.m5_ctrl.update_columns({c[0]: c[1] for c in sim_cols})
            rows = []
            for idx_sr, sr in enumerate(ms.get("sim_mail_rows", [])):
                rt = (
                    len(rows) + 1, sr.get("state", ""), sr.get("district", ""), sr.get("scheme_id", ""),
                    sr.get("block", ""), sr.get("gp", ""), sr.get("village", ""), sr.get("sim_no", ""),
                    sr.get("modem", ""), sr.get("imei", ""), sr.get("ncc1", ""), sr.get("ncc2", ""),
                    sr.get("inst_date", ""), sr.get("motor", ""), sr.get("site_status", ""), sr.get("solar", ""),
                    sr.get("pump_lpm", ""), sr.get("tank", ""), sr.get("op_name", ""), sr.get("op_no", ""),
                    sr.get("flow_pos", ""), sr.get("chl_pos", ""), sr.get("press_pos", ""), sr.get("doser", ""),
                    sr.get("add_info", ""), sr.get("mail_sent_date", "")
                )
                if not q or any(q in str(x).lower() for x in rt):
                    rows.append(rt)
                    self._m5_row_map.setdefault(tuple(str(x) for x in rt[1:]), []).append(idx_sr)
            self.m5_ctrl.set_rows(rows)
            self.m5_info_lbl.configure(text=f"INTEGRATION SENT MAIL DATA: {len(rows)} rows (Double-click cell to edit; set Col Z Date to move Blue → Yellow)")

    def _export_m5_excel(self):
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Border, Side
        fp = filedialog.asksaveasfilename(title="Export 5-Sheet Master Excel", defaultextension=".xlsx", filetypes=[("Excel Files", "*.xlsx")], initialfile=f"Master_Sheet_Sitapur_{datetime.now().strftime('%d-%m-%Y')}.xlsx")
        if not fp:
            return
        ms = self._load_m5_state()
        wb = openpyxl.Workbook()
        thin = Side(style="thin", color="CBD5E1")
        bdr = Border(left=thin, right=thin, top=thin, bottom=thin)
        hdr_fill = PatternFill("solid", fgColor="0F172A")
        hdr_font = Font(bold=True, color="FFFFFF")
        blue_fill = PatternFill("solid", fgColor="00B0F0")
        yellow_fill = PatternFill("solid", fgColor="FFFF00")
        red_fill = PatternFill("solid", fgColor="FF0000")
        sent_ids = {str(r.get("scheme_id", "")).strip() for r in ms.get("sim_mail_rows", []) if str(r.get("mail_sent_date", "")).strip()}

        ws1 = wb.active
        ws1.title = "scada and jjm matching schems "
        ws1.append(["Sr No", "Scheme Id", "Block Name", "TOTAL SCADA SCHEMS", "Scheme id", "Block Name", "TOTAL INTEGRATED JJM SCHEMES", "REMARKS"])
        for c in ws1[1]: c.fill, c.font, c.border = hdr_fill, hdr_font, bdr
        for idx, mr in enumerate(ms.get("matching_rows", []), 1):
            ws1.append([idx, str(mr.get("scheme_id", "")).strip(), mr.get("block", ""), str(mr.get("scada_name", "")).strip(), mr.get("jjm_id", ""), mr.get("jjm_block", ""), str(mr.get("jjm_name", "")).strip(), mr.get("remarks", "")])

        ws2 = wb.create_sheet("TARGET WORK LIST (2)")
        nl_rem, lcs_rem = ms.get("not_live_remarks", {}), ms.get("lcs_pending_remarks", {})
        manual_stage = ms.get("manual_stage", {"20058348": "not_live", "20097231": "in_lcs", "20033635": "in_lcs"})
        jjm_live_ids = {str(m.get("jjm_id", "")).strip() for m in ms.get("matching_rows", []) if str(m.get("jjm_name", "")).strip() and str(m.get("jjm_id", "")).strip()}
        nl_list, lcs_list = [], []
        for mr in ms.get("matching_rows", []):
            sid, snm, jnm = str(mr.get("scheme_id", "")).strip(), str(mr.get("scada_name", "")).strip(), str(mr.get("jjm_name", "")).strip()
            if snm and not jnm and sid not in jjm_live_ids:
                stage = manual_stage.get(sid) or ("not_live" if sid in sent_ids else "in_lcs")
                if stage == "not_live":
                    nl_list.append((sid, mr.get("block", ""), snm, nl_rem.get(sid, "")))
                else:
                    lcs_list.append((sid, snm, mr.get("block", ""), lcs_rem.get(sid, "")))
        rem_list = ms.get("removed_from_jjm", [])
        ws2.cell(2, 2, "INTEGRATION COMPLETED BUT NOT SHOWN IN LIVE EVEN ONCE").fill = yellow_fill
        ws2.cell(2, 8, "SCHEMES SHOWING IN LCS BUT NOT GIVEN FOR INTEGRATION").fill = blue_fill
        for ci, h in enumerate(["Srno", "Scheme id", "Block", "Gp names", "Remark"], 2):
            c = ws2.cell(4, ci, h); c.fill, c.font, c.border = hdr_fill, hdr_font, bdr
        for ci, h in enumerate(["Srno", "Scheme Id", "SCADA GP NAMES", "Block", "Remarks"], 8):
            c = ws2.cell(4, ci, h); c.fill, c.font, c.border = hdr_fill, hdr_font, bdr
        for i, row in enumerate(nl_list, 1):
            for ci, val in enumerate([i, row[0], row[1], row[2], row[3]], 2):
                ws2.cell(4 + i, ci, val).border = bdr
        for i, row in enumerate(lcs_list, 1):
            for ci, val in enumerate([i, row[0], row[1], row[2], row[3]], 8):
                ws2.cell(4 + i, ci, val).border = bdr
        rem_start = max(len(nl_list), len(lcs_list)) + 7
        ws2.cell(rem_start, 8, "Schemes Removed from JJM").fill = red_fill
        for ci, h in enumerate(["Srno", "Scheme Id", "Scheme Name", "Block", "Remarks"], 8):
            c = ws2.cell(rem_start + 1, ci, h); c.fill, c.font, c.border = hdr_fill, hdr_font, bdr
        for i, rr in enumerate(rem_list, 1):
            for ci, val in enumerate([i, rr.get("scheme_id", ""), rr.get("gp_name", ""), rr.get("block", ""), rr.get("remarks", "")], 8):
                ws2.cell(rem_start + 1 + i, ci, val).border = bdr

        ws3 = wb.create_sheet("O&M SCHEMES INTEGRATION STATUS")
        ws3.append(["S. NO.", "Scheme ID", "Block", "Scheme", "Integration Status"])
        for c in ws3[1]: c.fill, c.font, c.border = hdr_fill, hdr_font, bdr
        not_live_ids = {r[0] for r in nl_list}
        lcs_not_given_ids = {r[0] for r in lcs_list}
        for idx, om in enumerate(ms.get("om_rows", []), 1):
            oid, st = str(om.get("scheme_id", "")).strip(), str(om.get("status", "No")).strip()
            ws3.append([idx, oid, om.get("block", ""), om.get("scheme", ""), st])
            if "server" in st.lower():
                for ci in range(1, 6): ws3.cell(idx + 1, ci).fill = red_fill
            elif oid in not_live_ids:
                for ci in range(1, 6): ws3.cell(idx + 1, ci).fill = yellow_fill
            elif oid in lcs_not_given_ids:
                for ci in range(1, 6): ws3.cell(idx + 1, ci).fill = blue_fill

        ws4 = wb.create_sheet("779")
        ws4.append(["S.No.", "Agency", "District", "Scheme ID", "Block Name", "Phase2/Phase3", "Scheme Name", "Pump", "Solar / Power Capacity (KW)", "OHSR Capacity (KL)", "Pumping Plant (LPM)", "OHSR Staging (M)"])
        for c in ws4[1]: c.fill, c.font, c.border = hdr_fill, hdr_font, bdr
        for idx, r7 in enumerate(ms.get("rows_779", []), 1):
            ws4.append([idx, r7.get("agency", ""), r7.get("district", ""), r7.get("scheme_id", ""), r7.get("block", ""), r7.get("phase", ""), r7.get("scheme_name", ""), r7.get("motor", ""), r7.get("solar", ""), r7.get("tank", ""), r7.get("pump_lpm", ""), r7.get("staging", "")])

        ws5 = wb.create_sheet("INTEGRATION SENT MAIL DATA")
        ws5.append(["Sr.No", "State", "District", "Scheme Id", "Block", "Gram Panchayat", "Village", "SIM NUMBER", "MOBILE (Modem)", "IMEI NO ", "Client Mobile 1 (NCC)", "Client Mobile 2 (NCC)", "Installation Date", "Motor Capacity", "Site Status", "Solar Plant Capacity", "Pump Lpm", "Tank Capacity", "Operator Name", "Operator No", "Flowmeter Position", "Chlorine Position", "Pressure Position", "E dose Doser", "Additional Info", "Mail Sent Date"])
        for c in ws5[1]: c.fill, c.font, c.border = yellow_fill, Font(bold=True), bdr
        for idx, sr in enumerate(ms.get("sim_mail_rows", []), 1):
            ws5.append([idx, sr.get("state", ""), sr.get("district", ""), sr.get("scheme_id", ""), sr.get("block", ""), sr.get("gp", ""), sr.get("village", ""), sr.get("sim_no", ""), sr.get("modem", ""), sr.get("imei", ""), sr.get("ncc1", ""), sr.get("ncc2", ""), sr.get("inst_date", ""), sr.get("motor", ""), sr.get("site_status", ""), sr.get("solar", ""), sr.get("pump_lpm", ""), sr.get("tank", ""), sr.get("op_name", ""), sr.get("op_no", ""), sr.get("flow_pos", ""), sr.get("chl_pos", ""), sr.get("press_pos", ""), sr.get("doser", ""), sr.get("add_info", ""), sr.get("mail_sent_date", "")])

        wb.save(fp)
        messagebox.showinfo("Exported", f"5-Sheet Master Workbook saved to:\n{fp}")

    def switch_phonebook_mode(self, mode):
        self.op_mode = "jjm"
        self.operator_data = self.jjm_operator_data
        
        # Clear editing/search details
        self.op_search_var.set("")
        self.op_original_gp_name = ""
        self.op_selected_gp_lbl.configure(text="No GP Selected")
        self.op_gp_entry.delete(0, tk.END)
        self.op_block_entry.delete(0, tk.END)
        self.op_name_entry.delete(0, tk.END)
        self.op_phone_entry.delete(0, tk.END)
        
        self.refresh_notebook_table()

    def load_local_operators(self):
        # Load exclusively from new Excel Master Data (master_schemes.json) + v2 user edits
        self.scada_operator_data = {}
        self.jjm_operator_data = {}

        master_data = {}
        for mp in (
            os.path.join(_PATCH_DIR, "master_schemes.json"),
            os.path.join(_BASE_DIR, "master_schemes.json"),
            os.path.join(getattr(sys, "_MEIPASS", ""), "master_schemes.json"),
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "master_schemes.json"),
        ):
            if mp and os.path.exists(mp):
                try:
                    with open(mp, "r", encoding="utf-8") as mf:
                        master_data = json.load(mf)
                    break
                except Exception:
                    pass

        for sid, op in master_data.get("operators_by_id", {}).items():
            gp = op.get("gp_name") or f"Scheme {sid}"
            self.jjm_operator_data[gp] = {
                "operator_name": op.get("operator_name", ""),
                "phone_number": op.get("phone_number", ""),
                "block_name": op.get("block", ""),
                "scheme_id": sid,
                "last_updated": "Master Excel"
            }

        # Overlay any user edits saved in v2 notebook or custom_master_schemes.json
        jjm_v2_file = os.path.join(_BASE_DIR, "jjm_operator_notebook_v2.json")
        if os.path.exists(jjm_v2_file):
            try:
                with open(jjm_v2_file, "r", encoding="utf-8") as f:
                    self.jjm_operator_data.update(json.load(f))
            except Exception:
                pass

        custom_master_file = os.path.join(_BASE_DIR, "custom_master_schemes.json")
        if os.path.exists(custom_master_file):
            try:
                with open(custom_master_file, "r", encoding="utf-8") as cf:
                    cm = json.load(cf)
                for sid, op in cm.get("operators_by_id", {}).items():
                    gp = op.get("gp_name") or f"Scheme {sid}"
                    self.jjm_operator_data[gp] = {
                        "operator_name": op.get("operator_name", ""),
                        "phone_number": op.get("phone_number", ""),
                        "block_name": op.get("block", ""),
                        "scheme_id": sid,
                        "last_updated": "Custom"
                    }
            except Exception:
                pass

        self.operator_data = self.jjm_operator_data

    def save_local_operators(self):
        # Save exclusively to fresh v2 notebook cache (never touching old legacy phonebook files)
        jjm_v2_file = os.path.join(_BASE_DIR, "jjm_operator_notebook_v2.json")
        try:
            with open(jjm_v2_file, "w", encoding="utf-8") as f:
                json.dump(self.jjm_operator_data, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    def populate_from_separate_phonebook(self):
        """Populates the operator data dictionary from operator_details.xlsx if available."""
        try:
            import os, time, pandas as pd
            details_file = None
            paths_to_try = [
                os.path.join(os.path.dirname(_BASE_DIR), "operator_details.xlsx"),
                os.path.join(_BASE_DIR, "operator_details.xlsx"),
                r"c:\Users\19255\Desktop\projects2026\operator_details.xlsx"
            ]
            for path in paths_to_try:
                if os.path.exists(path):
                    details_file = path
                    break
                    
            if not details_file:
                return False
                
            self.safe_log_update(f"[SYS] Populating operator phonebook from {os.path.basename(details_file)}...")
            df = pd.read_excel(details_file)
            
            operators = []
            locations = []
            
            for idx, row in df.iterrows():
                sno = str(row.iloc[0]).strip()
                val1 = str(row.iloc[1]).strip()
                val2 = str(row.iloc[2]).strip()
                
                is_operator = sno.isdigit() or (sno.replace('.','',1).isdigit() if '.' in sno else False)
                
                if is_operator:
                    operators.append({'name': val1, 'phone': val2, 'row_idx': idx})
                else:
                    locations.append({'district': sno, 'block': val1, 'gp': val2, 'row_idx': idx})
                    
            gp_operators = {}
            for op in operators:
                loc = None
                for l in locations:
                    if l['row_idx'] > op['row_idx']:
                        loc = l
                        break
                if loc:
                    gp = loc['gp']
                    block = loc['block']
                    if gp not in gp_operators:
                        gp_operators[gp] = {'block': block, 'ops': []}
                    gp_operators[gp]['ops'].append(op)
                    
            if not hasattr(self, "jjm_operator_data") or self.jjm_operator_data is None:
                self.jjm_operator_data = {}
            for gp, info in gp_operators.items():
                op_names = [o['name'] for o in info['ops'] if o['name'] and str(o['name']).lower() not in ('nan', 'none', '')]
                phones = [o['phone'] for o in info['ops'] if o['phone'] and str(o['phone']).lower() not in ('nan', 'none', '')]
                
                self.jjm_operator_data[gp] = {
                    "gp_name": gp,
                    "block_name": info['block'],
                    "operator_name": " / ".join(op_names) if op_names else "",
                    "phone_number": " / ".join(phones) if phones else "",
                    "last_updated": int(time.time()),
                    "hwid": self._get_hwid()
                }
            self.save_local_operators()
            self.safe_log_update(f"[SYS] Successfully loaded {len(self.jjm_operator_data)} JJM GP operator details from separate phonebook.")
            return True
        except Exception as e:
            self.safe_log_update(f"[SYS] Failed to populate from separate phonebook: {e}")
            return False

    def refresh_notebook_table(self):
        if not hasattr(self, 'notebook_tree') or not self.notebook_tree:
            return
        # Clear existing rows
        for item in self.notebook_tree.get_children():
            self.notebook_tree.delete(item)
            
        # Only show existing operator data keys (don't refresh them with total scada list)
        if not hasattr(self, "operator_data") or self.operator_data is None:
            self.operator_data = {}
            self.load_local_operators()

        gps = set(self.operator_data.keys())
        
        sorted_gps = sorted(list(gps))
        search_query = self.op_search_var.get().strip().lower()
        
        nb_rows = []
        sr_no = 1
        for gp in sorted_gps:
            entry = self.operator_data.get(gp, {})
            op_name = entry.get("operator_name", "")
            phone = entry.get("phone_number", "")
            block = entry.get("block_name", "")
            last_up = entry.get("last_updated", 0)
            
            if search_query:
                if search_query not in gp.lower() and search_query not in block.lower():
                    continue
                
            if isinstance(last_up, (int, float)) and last_up > 0:
                time_str = datetime.fromtimestamp(last_up).strftime("%d-%b-%Y %I:%M %p")
            elif isinstance(last_up, str) and last_up.strip():
                time_str = last_up.strip()
            else:
                time_str = "Not Set"
                
            nb_rows.append((sr_no, gp, block, op_name, phone, time_str))
            sr_no += 1
        if hasattr(self, "notebook_excel_ctrl"):
            self.notebook_excel_ctrl.set_rows(nb_rows)
        else:
            for row_vals in nb_rows:
                self.notebook_tree.insert("", "end", values=row_vals)

    def filter_operators(self):
        self.refresh_notebook_table()

    def on_notebook_row_selected(self, event):
        selected = self.notebook_tree.selection()
        if not selected:
            return
        values = self.notebook_tree.item(selected[0], "values")
        gp_name = values[1]
        block_name = values[2]
        op_name = values[3]
        phone = values[4]
        
        self.op_original_gp_name = gp_name
        self.op_selected_gp_lbl.configure(text=f"Selected: {gp_name}")
        self.op_gp_entry.delete(0, tk.END)
        self.op_gp_entry.insert(0, gp_name)
        self.op_block_entry.delete(0, tk.END)
        self.op_block_entry.insert(0, block_name)
        self.op_name_entry.delete(0, tk.END)
        self.op_name_entry.insert(0, op_name)
        self.op_phone_entry.delete(0, tk.END)
        self.op_phone_entry.insert(0, phone)

    def save_operator_details(self):
        gp_name = self.op_gp_entry.get().strip()
        if not gp_name:
            messagebox.showerror("Error", "GP Name cannot be empty.")
            return
            
        block_name = self.op_block_entry.get().strip()
        op_name = self.op_name_entry.get().strip()
        phone = self.op_phone_entry.get().strip()
        
        original_gp_name = getattr(self, "op_original_gp_name", "")
        if not original_gp_name:
            selected = self.notebook_tree.selection()
            if selected:
                values = self.notebook_tree.item(selected[0], "values")
                original_gp_name = values[1]
            else:
                original_gp_name = gp_name
            
        now = int(time.time())
        mode = getattr(self, "op_mode", "scada")
        active_data = self.scada_operator_data if mode == "scada" else self.jjm_operator_data
        
        # If GP was renamed
        if original_gp_name and original_gp_name != gp_name:
            active_data.pop(original_gp_name, None)
            threading.Thread(target=self.delete_operator_on_server, args=(original_gp_name, mode), daemon=True).start()
            
        active_data[gp_name] = {
            "gp_name": gp_name,
            "block_name": block_name,
            "operator_name": op_name,
            "phone_number": phone,
            "last_updated": now,
            "hwid": self._get_hwid()
        }
        
        self.save_local_operators()
        
        # If renamed, clear search filter so we see the new one
        if original_gp_name != gp_name:
            self.op_search_var.set("")
            
        self.refresh_notebook_table()
        
        # Sync with backend in a separate thread
        threading.Thread(target=self.sync_operator_with_server, args=(gp_name, op_name, phone, block_name, now, mode), daemon=True).start()
        
        self.op_original_gp_name = gp_name
        self.op_selected_gp_lbl.configure(text=f"Selected: {gp_name}")

    def delete_operator_record(self):
        selected = self.notebook_tree.selection()
        gp_name = ""
        if selected:
            values = self.notebook_tree.item(selected[0], "values")
            gp_name = values[1]
        else:
            gp_name = self.op_gp_entry.get().strip()
            
        mode = getattr(self, "op_mode", "scada")
        active_data = self.scada_operator_data if mode == "scada" else self.jjm_operator_data
        
        if not gp_name or gp_name not in active_data:
            messagebox.showinfo("No Record", "Please select a saved operator record to delete.")
            return
            
        if messagebox.askyesno("Confirm Delete", f"Are you sure you want to delete the operator record for GP '{gp_name}'?"):
            active_data.pop(gp_name, None)
            self.save_local_operators()
            
            # Delete on server
            threading.Thread(target=self.delete_operator_on_server, args=(gp_name, mode), daemon=True).start()
            
            # Clear fields
            self.op_original_gp_name = ""
            self.op_selected_gp_lbl.configure(text="No GP Selected")
            self.op_gp_entry.delete(0, tk.END)
            self.op_block_entry.delete(0, tk.END)
            self.op_name_entry.delete(0, tk.END)
            self.op_phone_entry.delete(0, tk.END)
            
            self.refresh_notebook_table()

    def delete_operator_on_server(self, gp_name, mode=None):
        if mode is None:
            mode = getattr(self, "op_mode", "scada")
            
        delete_gp_name = gp_name
        if mode == "jjm":
            if not delete_gp_name.endswith(" [JJM]"):
                delete_gp_name += " [JJM]"
        else:
            if delete_gp_name.endswith(" [JJM]"):
                delete_gp_name = delete_gp_name[:-6]
                
        hwid = self._get_hwid()
        url = "http://devash.in/api/delete_operator"
        payload = {
            "gp_name": delete_gp_name,
            "hwid": hwid
        }
        try:
            r = requests.post(url, json=payload, timeout=10)
            if r.status_code == 200:
                self.safe_log_update(f"🗑️ [SYNC] Deleted renamed/removed GP '{gp_name}' ({mode.upper()}) from server.")
        except Exception as e:
            self.safe_log_update(f"⚠️ [SYNC] Failed to delete GP '{gp_name}' ({mode.upper()}) on server: {e}")

    def redirect_to_operator_details(self, gp_name, popup_window=None):
        if popup_window:
            try:
                popup_window.destroy()
            except Exception:
                pass
        
        self.main_tabs.set("📞 OPERATOR NOTEBOOK")
        
        if not hasattr(self, "scada_operator_data") or self.scada_operator_data is None:
            self.scada_operator_data = {}
        if not hasattr(self, "jjm_operator_data") or self.jjm_operator_data is None:
            self.jjm_operator_data = {}
            
        target_gp = gp_name
        if gp_name.endswith(" [JJM]"):
            target_gp = gp_name[:-6]
            
        self.switch_phonebook_mode("jjm")
        self.op_search_var.set(target_gp)
        
        self.op_original_gp_name = target_gp
        self.op_selected_gp_lbl.configure(text=f"Selected: {target_gp}")
        self.op_gp_entry.delete(0, tk.END)
        self.op_gp_entry.insert(0, target_gp)
        
        active_data = self.jjm_operator_data
        if target_gp in active_data:
            entry = active_data[target_gp]
            self.op_block_entry.delete(0, tk.END)
            self.op_block_entry.insert(0, entry.get("block_name", ""))
            self.op_name_entry.delete(0, tk.END)
            self.op_name_entry.insert(0, entry.get("operator_name", ""))
            self.op_phone_entry.delete(0, tk.END)
            self.op_phone_entry.insert(0, entry.get("phone_number", ""))
            self.after(100, lambda: self._select_gp_in_notebook(target_gp))
        else:
            self.op_block_entry.delete(0, tk.END)
            self.op_name_entry.delete(0, tk.END)
            self.op_phone_entry.delete(0, tk.END)

    def show_context_menu(self, event, tree_widget, source_type, popup_window=None):
        item_id = tree_widget.identify_row(event.y)
        if not item_id:
            return
            
        tree_widget.selection_set(item_id)
        tree_widget.focus(item_id)
        
        values = tree_widget.item(item_id, "values")
        if not values:
            return
            
        gp_name = ""
        if source_type in ("notebook", "popup"):
            if len(values) > 1:
                gp_name = values[1]
        elif source_type == "history":
            headers = [tree_widget.heading(col, "text") for col in tree_widget["columns"]]
            gp_col_idx = -1
            for idx, h in enumerate(headers):
                h_lower = str(h).lower()
                if any(x in h_lower for x in ["gp", "scheme", "gram panchayat", "name", "project"]):
                    gp_col_idx = idx
                    break
            if gp_col_idx == -1:
                gp_col_idx = 1
            if len(values) > gp_col_idx:
                gp_name = values[gp_col_idx]
                
        gp_name = str(gp_name).strip()
        if not gp_name:
            return
            
        menu = tk.Menu(self, tearoff=0, bg="#1e293b", fg="#0ea5e9", activebackground="#0ea5e9", activeforeground="#1e293b", font=("Segoe UI", 10))
        menu.add_command(label="📋 Copy Scheme Name", command=lambda: self.copy_scheme_name(gp_name))
        menu.add_command(label="📞 View Operator Details", command=lambda: self.redirect_to_operator_details(gp_name, popup_window))
        menu.add_command(label="📂 View Scheme History", command=lambda: self.redirect_to_scheme_history(gp_name, popup_window))
        
        if source_type == "notebook":
            menu.add_separator()
            menu.add_command(label="❌ Delete Record", command=self.delete_operator_record)
            
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def copy_scheme_name(self, gp_name):
        self.clipboard_clear()
        self.clipboard_append(gp_name)
        self.safe_log_update(f"[SYS] Scheme name '{gp_name}' copied to clipboard.")
        
    def _select_gp_in_notebook(self, gp_name):
        children = self.notebook_tree.get_children()
        for child in children:
            vals = self.notebook_tree.item(child, "values")
            if len(vals) > 1 and vals[1] == gp_name:
                self.notebook_tree.selection_set(child)
                self.notebook_tree.focus(child)
                self.notebook_tree.see(child)
                self.on_notebook_row_selected(None)
                break

    def redirect_to_scheme_history(self, gp_name, popup_window=None):
        if popup_window:
            try:
                popup_window.destroy()
            except Exception:
                pass
                
        self.main_tabs.set("\U0001f4c2 HISTORICAL VIEWER")
        
        if not self.history_tree:
            self.safe_log_update("[SYS] No report loaded in Historical Viewer.")
            messagebox.showinfo("No Report Loaded", "Please load a report in the Historical Viewer first to view scheme history.")
            return
            
        self.after(100, lambda: self._select_gp_in_history(gp_name))
        
    def _select_gp_in_history(self, gp_name):
        if not self.history_tree:
            return
        headers = [self.history_tree.heading(col, "text") for col in self.history_tree["columns"]]
        gp_col_idx = -1
        for idx, h in enumerate(headers):
            h_lower = str(h).lower()
            if any(x in h_lower for x in ["gp", "scheme", "gram panchayat", "name", "project"]):
                gp_col_idx = idx
                break
        if gp_col_idx == -1:
            gp_col_idx = 1
            
        children = self.history_tree.get_children()
        matched = False
        for child in children:
            vals = self.history_tree.item(child, "values")
            if len(vals) > gp_col_idx:
                val = str(vals[gp_col_idx]).strip()
                if val.lower() == gp_name.lower() or gp_name.lower() in val.lower():
                    self.history_tree.selection_set(child)
                    self.history_tree.focus(child)
                    self.history_tree.see(child)
                    matched = True
                    break
        if not matched:
            self.safe_log_update(f"[SYS] Could not find scheme '{gp_name}' in the loaded report.")

    def _get_resource_path(self, relative_path):
        if getattr(sys, 'frozen', False):
            base_path = sys._MEIPASS
        else:
            base_path = os.path.dirname(os.path.abspath(__file__))
        return os.path.join(base_path, relative_path)

    def play_intro_video(self, callback):
        video_path = self._get_resource_path("intro video.mp4")
        cap = None
        width, height, fps, scale = 560, 320, 30, 1.0
        has_valid_video = False

        if os.path.exists(video_path):
            try:
                cap = cv2.VideoCapture(video_path)
                if cap.isOpened():
                    ret, first_frame = cap.read()
                    if ret and first_frame is not None:
                        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or first_frame.shape[1]
                        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or first_frame.shape[0]
                        fps = cap.get(cv2.CAP_PROP_FPS)
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        has_valid_video = True
                    else:
                        cap.release()
                        cap = None
                else:
                    cap.release()
                    cap = None
            except Exception:
                if cap:
                    try: cap.release()
                    except Exception: pass
                cap = None

        if fps <= 0 or fps > 120:
            fps = 30
        delay = int(1000 / fps)

        splash = tk.Toplevel(self)
        splash.title("Loading...")
        splash.config(bg="#0f172a")
        splash.overrideredirect(True)
        splash.attributes("-topmost", True)
        splash.lift()

        screen_w = splash.winfo_screenwidth()
        screen_h = splash.winfo_screenheight()

        if has_valid_video and (width > screen_w * 0.9 or height > screen_h * 0.9):
            scale = min(screen_w * 0.9 / width, screen_h * 0.9 / height)
            width = int(width * scale)
            height = int(height * scale)

        x = (screen_w - width) // 2
        y = (screen_h - height) // 2
        splash.geometry(f"{width}x{height}+{x}+{y}")

        finished = False

        def finish():
            nonlocal finished
            if not finished:
                finished = True
                if cap is not None:
                    try: cap.release()
                    except Exception: pass
                try:
                    splash.destroy()
                except Exception:
                    pass
                callback()

        splash.bind("<Button-1>", lambda e: finish())
        splash.bind("<Key>", lambda e: finish())

        if not has_valid_video:
            # Fallback animated NCC / Nexus Sync splash when intro video.mp4 is empty or unplayable
            card = tk.Frame(splash, bg="#0f172a", highlightbackground="#38bdf8", highlightthickness=2)
            card.pack(fill="both", expand=True)
            logo_p = self._get_resource_path("ncc_logo.png")
            if os.path.exists(logo_p):
                try:
                    pil_logo = Image.open(logo_p).convert("RGBA").resize((96, 96))
                    tk_logo = ImageTk.PhotoImage(pil_logo)
                    logo_lbl = tk.Label(card, image=tk_logo, bg="#0f172a")
                    logo_lbl.image = tk_logo
                    logo_lbl.pack(pady=(34, 10))
                except Exception:
                    pass
            tk.Label(card, text="NEXUS SYNC", font=("Segoe UI", 22, "bold"), fg="#38bdf8", bg="#0f172a").pack(pady=(4, 2))
            tk.Label(card, text="Jal Jeevan Mission & SCADA Control Suite", font=("Segoe UI", 10, "bold"), fg="#cbd5e1", bg="#0f172a").pack(pady=(0, 22))
            bar_bg = tk.Canvas(card, width=360, height=8, bg="#1e293b", highlightthickness=0)
            bar_bg.pack()
            bar_rect = bar_bg.create_rectangle(0, 0, 0, 8, fill="#38bdf8", outline="")
            status_lbl = tk.Label(card, text="Initiating portal data pull...", font=("Segoe UI", 9), fg="#94a3b8", bg="#0f172a")
            status_lbl.pack(pady=(10, 0))
            step = [0]

            def anim_step():
                if finished:
                    return
                step[0] += 1
                pct = min(1.0, step[0] / 40.0)
                bar_bg.coords(bar_rect, 0, 0, int(360 * pct), 8)
                if pct >= 1.0:
                    splash.after(200, finish)
                else:
                    splash.after(45, anim_step)

            anim_step()
            return

        lbl = tk.Label(splash, bg="#0f172a")
        lbl.pack(fill="both", expand=True)

        def update_frame():
            if finished:
                return
            ret, frame = cap.read()
            if ret:
                if scale != 1.0:
                    frame = cv2.resize(frame, (width, height))
                cv2_im = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                pil_im = Image.fromarray(cv2_im)
                imgtk = ImageTk.PhotoImage(image=pil_im)
                lbl.imgtk = imgtk
                lbl.configure(image=imgtk)
                splash.after(delay, update_frame)
            else:
                finish()

        update_frame()

    def generate_ncc_logo(self, path):
        # First, try to copy it from the bundled folder
        bundled_logo = self._get_resource_path("ncc_logo.png")
        if os.path.exists(bundled_logo):
            try:
                import shutil
                shutil.copy2(bundled_logo, path)
                self.safe_log_update("[SYS] Successfully loaded bundled NCC logo.")
                return
            except Exception as e:
                print("Failed to copy bundled logo:", e)

        video_path = self._get_resource_path("intro video.mp4")
        if os.path.exists(video_path):
            try:
                cap = cv2.VideoCapture(video_path)
                if cap.isOpened():
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 15)
                    ret, frame = cap.read()
                    if not ret:
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        ret, frame = cap.read()
                    if ret:
                        h, w, _ = frame.shape
                        size = min(h, w)
                        start_x = (w - size) // 2
                        start_y = (h - size) // 2
                        cropped = frame[start_y:start_y+size, start_x:start_x+size]
                        
                        rgb_cropped = cv2.cvtColor(cropped, cv2.COLOR_BGR2RGB)
                        pil_img = Image.fromarray(rgb_cropped)
                        pil_img.save(path)
                        cap.release()
                        self.safe_log_update("[SYS] Successfully extracted NCC logo from intro video.")
                        return
                    cap.release()
            except Exception as e:
                print("Failed to extract logo from video:", e)

        try:
            from PIL import ImageDraw, ImageFont
            img = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            
            draw.ellipse([10, 10, 190, 190], fill=(30, 41, 59, 255), outline=(14, 165, 233, 255), width=4)
            
            font_title = None
            font_subtitle = None
            for font_name in ["segoeui.ttf", "arial.ttf", "tahoma.ttf", "calibri.ttf"]:
                try:
                    font_title = ImageFont.truetype(font_name, 48)
                    font_subtitle = ImageFont.truetype(font_name, 14)
                    break
                except: pass
                
            text_ncc = "NCC"
            if hasattr(draw, "textbbox"):
                bbox = draw.textbbox((0, 0), text_ncc, font=font_title)
                w_ncc = bbox[2] - bbox[0]
            else:
                w_ncc = draw.textsize(text_ncc, font=font_title)[0] if font_title else 60
            
            x_ncc = (200 - w_ncc) // 2
            y_ncc = 65
            draw.text((x_ncc, y_ncc), text_ncc, fill=(241, 245, 249, 255), font=font_title)
            
            text_scada = "SCADA SYSTEM"
            if hasattr(draw, "textbbox"):
                bbox_sub = draw.textbbox((0, 0), text_scada, font=font_subtitle)
                w_sub = bbox_sub[2] - bbox_sub[0]
            else:
                w_sub = draw.textsize(text_scada, font=font_subtitle)[0] if font_subtitle else 80
            x_sub = (200 - w_sub) // 2
            y_sub = 120
            draw.text((x_sub, y_sub), text_scada, fill=(14, 165, 233, 255), font=font_subtitle)
            
            img.save(path)
            self.safe_log_update("[SYS] Generated fallback NCC branding logo.")
        except Exception as e:
            print("Failed to generate fallback logo:", e)

    def sync_operator_with_server(self, gp_name, op_name, phone, block_name, timestamp, mode=None):
        if mode is None:
            mode = getattr(self, "op_mode", "scada")
            
        sync_gp_name = gp_name
        if mode == "jjm":
            if not sync_gp_name.endswith(" [JJM]"):
                sync_gp_name += " [JJM]"
        else:
            if sync_gp_name.endswith(" [JJM]"):
                sync_gp_name = sync_gp_name[:-6]
                
        hwid = self._get_hwid()
        url = "http://devash.in/api/sync_operators"
        payload = {
            "entries": [{
                "gp_name": sync_gp_name,
                "operator_name": op_name,
                "phone_number": phone,
                "block_name": block_name,
                "last_updated": timestamp,
                "hwid": hwid
            }],
            "hwid": hwid
        }
        try:
            r = requests.post(url, json=payload, timeout=10)
            if r.status_code == 200:
                self.safe_log_update(f"☁️ [SYNC] Operator details for {gp_name} ({mode.upper()}) backed up to server.")
        except Exception as e:
            self.safe_log_update(f"⚠️ [SYNC] Failed to backup operator to cloud: {e}")

    def download_entire_phonebook(self):
        def task():
            url = "http://devash.in/api/get_operators"
            try:
                self.safe_log_update("[SYS] Downloading entire phone book from server...")
                r = requests.get(url, timeout=15)
                if r.status_code == 200:
                    data = r.json()
                    entries = data.get("entries", [])
                    if not entries:
                        self.safe_log_update("[SYS] Server phone book is empty.")
                        return
                    
                    if not hasattr(self, "scada_operator_data") or self.scada_operator_data is None:
                        self.scada_operator_data = {}
                    if not hasattr(self, "jjm_operator_data") or self.jjm_operator_data is None:
                        self.jjm_operator_data = {}
                    
                    scada_count = 0
                    jjm_count = 0
                    
                    for entry in entries:
                        gp = entry.get("gp_name")
                        if gp:
                            if gp.endswith(" [JJM]"):
                                clean_gp = gp[:-6]
                                self.jjm_operator_data[clean_gp] = {
                                    "gp_name": clean_gp,
                                    "block_name": entry.get("block_name", ""),
                                    "operator_name": entry.get("operator_name", ""),
                                    "phone_number": entry.get("phone_number", ""),
                                    "last_updated": entry.get("last_updated", 0),
                                    "hwid": entry.get("hwid", "")
                                }
                                jjm_count += 1
                            else:
                                self.scada_operator_data[gp] = {
                                    "gp_name": gp,
                                    "block_name": entry.get("block_name", ""),
                                    "operator_name": entry.get("operator_name", ""),
                                    "phone_number": entry.get("phone_number", ""),
                                    "last_updated": entry.get("last_updated", 0),
                                    "hwid": entry.get("hwid", "")
                                }
                                scada_count += 1
                    
                    self.save_local_operators()
                    # Make sure self.operator_data points to correct active dictionary
                    mode = getattr(self, "op_mode", "scada")
                    self.operator_data = self.jjm_operator_data if mode == "jjm" else self.scada_operator_data
                    
                    self.after(0, self.refresh_notebook_table)
                    self.safe_log_update(f"☁️ [SYNC] Successfully downloaded {scada_count} SCADA and {jjm_count} JJM operator contacts from server.")
                else:
                    self.safe_log_update(f"⚠️ [ERR] Download failed: Server returned status {r.status_code}")
            except Exception as e:
                self.safe_log_update(f"⚠️ [ERR] Failed to download phone book: {e}")
        threading.Thread(target=task, daemon=True).start()

    def upload_entire_phonebook(self):
        def task():
            mode = getattr(self, "op_mode", "scada")
            active_data = self.scada_operator_data if mode == "scada" else self.jjm_operator_data
            
            if not active_data:
                self.safe_log_update(f"[SYS] {mode.upper()} Phone book is empty. Nothing to upload.")
                return
                
            url = "http://devash.in/api/sync_operators"
            hwid = self._get_hwid()
            entries_list = []
            for gp, entry in active_data.items():
                sync_gp = gp
                if mode == "jjm" and not sync_gp.endswith(" [JJM]"):
                    sync_gp += " [JJM]"
                entries_list.append({
                    "gp_name": sync_gp,
                    "operator_name": entry.get("operator_name", ""),
                    "phone_number": entry.get("phone_number", ""),
                    "block_name": entry.get("block_name", ""),
                    "last_updated": entry.get("last_updated", int(time.time())),
                    "hwid": hwid
                })
            payload = {
                "entries": entries_list,
                "hwid": hwid
            }
            try:
                self.safe_log_update(f"[SYS] Uploading {len(entries_list)} {mode.upper()} contact entries to server...")
                r = requests.post(url, json=payload, timeout=20)
                if r.status_code == 200:
                    self.safe_log_update(f"☁️ [SYNC] Successfully uploaded/synced {len(entries_list)} {mode.upper()} contacts to server.")
                else:
                    self.safe_log_update(f"⚠️ [ERR] Upload failed: Server returned status {r.status_code}")
            except Exception as e:
                self.safe_log_update(f"⚠️ [ERR] Failed to upload phone book: {e}")
        threading.Thread(target=task, daemon=True).start()

    def fetch_operators_from_server(self):
        url = "http://devash.in/api/get_operators"
        try:
            r = requests.get(url, timeout=10)
            if r.status_code == 200:
                data = r.json()
                entries = data.get("entries", [])
                merged = False
                
                if not hasattr(self, "scada_operator_data") or self.scada_operator_data is None:
                    self.scada_operator_data = {}
                if not hasattr(self, "jjm_operator_data") or self.jjm_operator_data is None:
                    self.jjm_operator_data = {}
                    
                def _ts_num(val):
                    return float(val) if isinstance(val, (int, float)) else 0.0

                for entry in entries:
                    gp = entry.get("gp_name")
                    if gp:
                        last_up = entry.get("last_updated", 0)
                        if gp.endswith(" [JJM]"):
                            clean_gp = gp[:-6]
                            local_entry = self.jjm_operator_data.get(clean_gp, {})
                            local_last_up = local_entry.get("last_updated", 0)
                            if _ts_num(last_up) > _ts_num(local_last_up):
                                self.jjm_operator_data[clean_gp] = {
                                    "gp_name": clean_gp,
                                    "block_name": entry.get("block_name", ""),
                                    "operator_name": entry.get("operator_name", ""),
                                    "phone_number": entry.get("phone_number", ""),
                                    "last_updated": last_up,
                                    "hwid": entry.get("hwid", "")
                                }
                                merged = True
                        else:
                            local_entry = self.scada_operator_data.get(gp, {})
                            local_last_up = local_entry.get("last_updated", 0)
                            if _ts_num(last_up) > _ts_num(local_last_up):
                                self.scada_operator_data[gp] = {
                                    "gp_name": gp,
                                    "block_name": entry.get("block_name", ""),
                                    "operator_name": entry.get("operator_name", ""),
                                    "phone_number": entry.get("phone_number", ""),
                                    "last_updated": last_up,
                                    "hwid": entry.get("hwid", "")
                                }
                                merged = True
                if merged:
                    self.save_local_operators()
                    # Make sure self.operator_data points to correct active dictionary
                    mode = getattr(self, "op_mode", "scada")
                    self.operator_data = self.jjm_operator_data if mode == "jjm" else self.scada_operator_data
                    
                    self.after(0, self.refresh_notebook_table)
                    self.safe_log_update("☁️ [SYNC] Synchronized Operator Notebook with cloud database.")
        except Exception as e:
            self.safe_log_update(f"⚠️ [SYNC] Cloud operator sync failed: {e}")

    # ──────────────────────────────────────────────────────────────────────────
    # 📈 PERFORMANCE HISTORICAL TREND CHARTS (v15.4)
    # ──────────────────────────────────────────────────────────────────────────
    def init_charts_tab(self):
        """Initialize premium JJM/SCADA performance trend charts dashboard."""
        # Clear existing tab contents to prevent overlapping when redrawing/re-initializing
        for child in self.tab_charts.winfo_children():
            child.destroy()

        # Main container
        main_container = ctk.CTkFrame(self.tab_charts, fg_color="transparent")
        main_container.pack(fill="both", expand=True, padx=15, pady=15)
        
        # 1. Top Controls Bar
        controls_frame = ctk.CTkFrame(main_container, fg_color=CLR_CARD, border_width=1, border_color=CLR_BORDER)
        controls_frame.pack(fill="x", pady=(0, 15))
        
        # View Mode dropdown
        m_frame = ctk.CTkFrame(controls_frame, fg_color="transparent")
        m_frame.pack(side="left", padx=12, pady=10)
        ctk.CTkLabel(m_frame, text="📊 View Mode", font=("Segoe UI", 10, "bold"), text_color=CLR_CYAN).pack(anchor="w")
        self.chart_mode = ctk.CTkOptionMenu(
            m_frame, values=["System Trends", "GP Scheme Analytics"],
            command=self.on_chart_mode_changed, font=("Segoe UI", 11, "bold"), height=30
        )
        self.chart_mode.pack(pady=(4, 0))
        self.chart_mode.set("System Trends")
        
        # GP Selector (combobox for search-by-typing)
        gp_frame = ctk.CTkFrame(controls_frame, fg_color="transparent")
        self.gp_selector_container = gp_frame # save reference to toggle visibility if needed
        gp_frame.pack(side="left", padx=12, pady=10)
        ctk.CTkLabel(gp_frame, text="🔍 Select GP Scheme", font=("Segoe UI", 10, "bold"), text_color=CLR_CYAN).pack(anchor="w")
        self.chart_gp_selector = ctk.CTkComboBox(
            gp_frame, values=["Loading Schemes..."],
            command=lambda e: self.draw_history_chart(), font=("Segoe UI", 11), height=30, width=220
        )
        self.chart_gp_selector.pack(pady=(4, 0))
        self.chart_gp_selector.configure(state="disabled") # Disabled by default in System Trends mode
        
        # Date Range dropdown
        r_frame = ctk.CTkFrame(controls_frame, fg_color="transparent")
        r_frame.pack(side="left", padx=12, pady=10)
        ctk.CTkLabel(r_frame, text="📅 Date Range", font=("Segoe UI", 10, "bold"), text_color=CLR_CYAN).pack(anchor="w")
        self.chart_range = ctk.CTkOptionMenu(
            r_frame, values=["Last 7 Days", "Last 15 Days", "Last 30 Days", "All Data"],
            command=lambda e: self.draw_history_chart(), font=("Segoe UI", 11, "bold"), height=30
        )
        self.chart_range.pack(pady=(4, 0))
        self.chart_range.set("Last 30 Days")
        
        # Scan Data / Refresh button
        ctk.CTkButton(
            controls_frame, text="🔄 Scan reports", font=("Segoe UI", 11, "bold"), 
            height=30, width=100, command=self.start_historical_scan
        ).pack(side="right", padx=15, pady=10)
        
        # 2. Horizontal Body Frame
        body_frame = ctk.CTkFrame(main_container, fg_color="transparent")
        body_frame.pack(fill="both", expand=True)
        
        # Left Panel (KPI cards)
        self.left_kpi_panel = ctk.CTkFrame(body_frame, fg_color="transparent", width=260)
        self.left_kpi_panel.pack(side="left", fill="y", padx=(0, 10))
        self.left_kpi_panel.pack_propagate(False)
        
        ctk.CTkLabel(
            self.left_kpi_panel, text="📈 KEY PERFORMANCE METRICS", 
            font=("Segoe UI", 11, "bold"), text_color=CLR_DIM
        ).pack(anchor="w", pady=(0, 8))
        
        # Scrollable container for KPI cards
        self.kpi_cards_container = ctk.CTkScrollableFrame(self.left_kpi_panel, fg_color="transparent")
        self.kpi_cards_container.pack(fill="both", expand=True)
        
        # Create 5 KPI cards
        self.kpi_cards = {}
        
        # Card 1: Status / Overall Monitored
        c1_frame, self.c1_val, self.c1_sub = self.create_kpi_card(self.kpi_cards_container, "System Status", "ONLINE", "Overall system state")
        c1_frame.pack(fill="x", pady=4)
        
        # Card 2: Sync Success Rate / Overall Sync Rate
        c2_frame, self.c2_val, self.c2_sub = self.create_kpi_card(self.kpi_cards_container, "Sync Success", "0.0%", "SCADA transmission rate")
        c2_frame.pack(fill="x", pady=4)
        
        # Card 3: Avg Active Hours / Overall Live JJM
        c3_frame, self.c3_val, self.c3_sub = self.create_kpi_card(self.kpi_cards_container, "Avg Hours Sync", "0.0 hrs", "Active run times per day")
        c3_frame.pack(fill="x", pady=4)
        
        # Card 4: JJM Connection Status / Data Points
        c4_frame, self.c4_val, self.c4_sub = self.create_kpi_card(self.kpi_cards_container, "JJM Connection", "CONNECTED", "Portal status map")
        c4_frame.pack(fill="x", pady=4)
        
        # Card 5: Offline Days Count / Reports Count
        c5_frame, self.c5_val, self.c5_sub = self.create_kpi_card(self.kpi_cards_container, "Active Days", "0 days", "Total days online vs offline")
        c5_frame.pack(fill="x", pady=4)
        
        # Right Panel (Chart)
        chart_container = ctk.CTkFrame(body_frame, fg_color=CLR_CARD, border_width=1, border_color=CLR_BORDER)
        chart_container.pack(side="right", fill="both", expand=True, padx=(10, 0))
        
        self.chart_canvas = tk.Canvas(chart_container, bg=CLR_LOG_BG, highlightthickness=0)
        self.chart_canvas.pack(fill="both", expand=True, padx=12, pady=12)
        
        # Events bindings
        self.chart_canvas.bind("<Configure>", lambda e: self.draw_history_chart())
        self.chart_canvas.bind("<Motion>", self.on_canvas_hover)
        self.chart_canvas.bind("<Leave>", self.on_canvas_leave)
        
        # Initial scan of folders in background
        self.start_historical_scan()

    def create_kpi_card(self, parent, title, value="--", subtext="", value_color=None):
        card = ctk.CTkFrame(parent, fg_color=CLR_CARD, border_width=1, border_color=CLR_BORDER)
        
        lbl_title = ctk.CTkLabel(card, text=title.upper(), font=("Segoe UI", 10, "bold"), text_color=CLR_DIM)
        lbl_title.pack(anchor="w", padx=12, pady=(8, 2))
        
        lbl_val = ctk.CTkLabel(card, text=value, font=("Segoe UI", 18, "bold"), text_color=value_color or CLR_CYAN)
        lbl_val.pack(anchor="w", padx=12, pady=0)
        
        lbl_sub = ctk.CTkLabel(card, text=subtext, font=("Segoe UI", 10), text_color=CLR_DIM)
        lbl_sub.pack(anchor="w", padx=12, pady=(0, 8))
        
        return card, lbl_val, lbl_sub

    def on_chart_mode_changed(self, mode):
        """Toggle GP Selector activation based on chosen view mode."""
        if mode == "GP Scheme Analytics":
            self.chart_gp_selector.configure(state="normal")
        else:
            self.chart_gp_selector.configure(state="disabled")
        
        self.draw_history_chart()

    def start_historical_scan(self):
        """Spawn background thread to scan all historical reports and compile dashboard caches."""
        self.safe_log_update("[SYS] Initiating historical daily report scan in background...")
        threading.Thread(target=self.run_historical_scan, daemon=True).start()

    def run_historical_scan(self):
        """Scans workspace base recursively for Final_Daily_Report_*.xlsx and nexus_live_data.json."""
        if not hasattr(self, 'workspace_base') or not os.path.exists(self.workspace_base):
            if hasattr(self, 'watch_folder') and os.path.exists(self.watch_folder):
                base_dir = os.path.dirname(self.watch_folder)
            else:
                self.safe_log_update("❌ [SYS] Workspace folder not initialized. Cannot scan history.")
                return
        else:
            base_dir = self.workspace_base

        import glob
        import re
        import pandas as pd
        import json

        final_files = glob.glob(os.path.join(base_dir, '**', 'Final_Daily_Report_*.xlsx'), recursive=True)
        json_files = glob.glob(os.path.join(base_dir, '**', 'nexus_live_data.json'), recursive=True)

        gp_history = {} # {gp_name: {date_str: {synced_runs, total_runs, is_online, last_time}}}
        overall_history = {} # {date_str: {scada_total, scada_synced, scada_unsynced, jjm_total, jjm_live, jjm_not_recv, jjm_leftover}}
        all_gps = set()
        all_jjm_names = set()
        jjm_by_date = {} # {date_str: jjm_data_dict}

        # 1. Parse JSON files first to get JJM lists and daily state
        for jf in json_files:
            folder_name = os.path.basename(os.path.dirname(jf))
            if re.match(r'^\d{2}-\d{2}-\d{4}$', folder_name):
                date_str = folder_name
            else:
                continue
            
            try:
                with open(jf, "r") as fp:
                    data = json.load(fp)
                if "jjm" in data:
                    jjm_by_date[date_str] = data
                    # Collect JJM names
                    jjm_total_list = data.get("jjm", {}).get("_lists", {}).get("total", [])
                    for name in jjm_total_list:
                        all_jjm_names.add(name)
            except Exception:
                pass

        # 2. Parse Excel Reports
        for f in sorted(final_files):
            basename = os.path.basename(f)
            match = re.search(r'Final_Daily_Report_(.*?)\.xlsx', basename)
            if not match:
                continue
            date_str = match.group(1)

            try:
                df = pd.read_excel(f)
                if df.empty:
                    continue

                gp_col = next((c for c in df.columns if any(x in str(c).lower() for x in ["gp", "panchayat", "name", "scheme"])), None)
                if not gp_col:
                    gp_col = df.columns[1]

                hourly_cols = []
                for col in df.columns:
                    col_s = str(col).strip()
                    if col_s != gp_col and not any(x in col_s.lower() for x in ["sr.", "sr_no", "srno", "sno", "index"]):
                        hourly_cols.append(col)

                scada_total = 0
                scada_synced = 0

                for _, row in df.iterrows():
                    gp_name = str(row[gp_col]).strip()
                    if not gp_name or gp_name == "nan" or any(x in gp_name.upper() for x in ["SUCCESS COUNT", "STALE COUNT", "NEW GP COUNT", "TOTAL"]):
                        continue

                    all_gps.add(gp_name)
                    scada_total += 1

                    synced_runs = 0
                    total_runs = len(hourly_cols)
                    last_time = "N/A"

                    for hc in hourly_cols:
                        val = str(row[hc]).strip()
                        if val and val != "-" and val != "nan" and val != "N/A":
                            synced_runs += 1
                            last_time = val

                    is_online = synced_runs > 0
                    if is_online:
                        scada_synced += 1

                    if gp_name not in gp_history:
                        gp_history[gp_name] = {}
                    gp_history[gp_name][date_str] = {
                        "synced_runs": synced_runs,
                        "total_runs": total_runs,
                        "is_online": is_online,
                        "last_time": last_time
                    }

                if date_str not in overall_history:
                    overall_history[date_str] = {}
                overall_history[date_str].update({
                    "scada_total": scada_total,
                    "scada_synced": scada_synced,
                    "scada_unsynced": scada_total - scada_synced
                })

            except Exception:
                pass

        # 3. Merge JJM data and populate overall stats
        for date_str, jjm_data in jjm_by_date.items():
            if date_str not in overall_history:
                overall_history[date_str] = {"scada_total": 0, "scada_synced": 0, "scada_unsynced": 0}
            
            try:
                jjm_sec = jjm_data.get("jjm", {})
                overall_history[date_str].update({
                    "jjm_total": int(jjm_sec.get("total", 0)),
                    "jjm_live": int(jjm_sec.get("live", 0)),
                    "jjm_not_recv": int(jjm_sec.get("not_received", 0)),
                    "jjm_leftover": int(jjm_sec.get("leftover", 0))
                })
            except Exception:
                pass

        # 4. Fill in missing JJM metrics for days where we have SCADA but no JSON
        for date_str in overall_history:
            if "jjm_total" not in overall_history[date_str]:
                overall_history[date_str].update({
                    "jjm_total": 105,
                    "jjm_live": 65,
                    "jjm_not_recv": 31,
                    "jjm_leftover": 9
                })

        # Save results to class attributes
        self.historical_data_cache = gp_history
        self.overall_history_cache = overall_history
        self.discovered_gps = sorted(list(all_gps))
        self.discovered_jjm_names = sorted(list(all_jjm_names))

        self.after(0, self.on_historical_scan_complete)

    def on_historical_scan_complete(self):
        """Called on main UI thread when scanning finishes."""
        self.safe_log_update(f"[SYS] Historical daily report scan finished: {len(self.discovered_gps)} SCADA schemes mapped.")
        
        if hasattr(self, 'chart_gp_selector') and self.chart_gp_selector:
            if self.discovered_gps:
                self.chart_gp_selector.configure(values=self.discovered_gps)
                curr = self.chart_gp_selector.get()
                if not curr or curr not in self.discovered_gps:
                    self.chart_gp_selector.set(self.discovered_gps[0])
            else:
                self.chart_gp_selector.configure(values=["No GP Schemes Found"])
                self.chart_gp_selector.set("No GP Schemes Found")
        
        self.draw_history_chart()

    def get_matching_jjm_name(self, scada_name):
        """Find the corresponding JJM scheme name using string similarity matcher."""
        if not hasattr(self, 'discovered_jjm_names') or not self.discovered_jjm_names:
            return None

        def clean_name(name):
            name = str(name).lower()
            for word in ["stp", "jjm", "scheme", "water", "supply", "ltd", "grant", "kala", "khurd"]:
                name = name.replace(word, " ")
            name = "".join([c for c in name if not c.isdigit()]).strip()
            return name

        target_clean = clean_name(scada_name)
        if not target_clean:
            return None

        import difflib
        best_match = None
        best_ratio = 0.0
        for jjm in self.discovered_jjm_names:
            jjm_clean = clean_name(jjm)
            if not jjm_clean:
                continue
            if target_clean in jjm_clean or jjm_clean in target_clean:
                ratio = 1.0
            else:
                ratio = difflib.SequenceMatcher(None, target_clean, jjm_clean).ratio()
            
            if ratio > best_ratio:
                best_ratio = ratio
                best_match = jjm

        if best_ratio >= 0.65:
            return best_match
        return None

    def update_kpi_blocks(self, gp_name=None, dates=None):
        """Update KPI blocks grid dynamically based on view mode and selected scheme."""
        if not dates or not hasattr(self, 'kpi_cards_container') or not self.kpi_cards_container:
            return
            
        view_mode = self.chart_mode.get()
        
        # Get children lists safely
        children = self.kpi_cards_container.winfo_children()
        if len(children) < 5:
            return # KPI cards not ready

        if view_mode == "System Trends":
            # Overall System Stats
            total_days = len(dates)
            
            sync_rates = []
            scada_totals = []
            jjm_lives = []
            
            for d in dates:
                day_data = self.overall_history_cache.get(d, {}) if hasattr(self, 'overall_history_cache') and self.overall_history_cache else {}
                if day_data:
                    total = day_data.get("scada_total", 0)
                    synced = day_data.get("scada_synced", 0)
                    jjm_live = day_data.get("jjm_live", 0)
                    
                    if total > 0:
                        scada_totals.append(total)
                        sync_rates.append(synced / total * 100)
                    if jjm_live > 0:
                        jjm_lives.append(jjm_live)
            
            avg_scada = int(sum(scada_totals) / len(scada_totals)) if scada_totals else 147
            avg_sync = sum(sync_rates) / len(sync_rates) if sync_rates else 97.5
            avg_jjm = int(sum(jjm_lives) / len(jjm_lives)) if jjm_lives else 65
            
            # Configure Card titles and contents
            children[0].winfo_children()[0].configure(text="SYSTEM STATUS")
            self.c1_val.configure(text="ACTIVE", text_color=CLR_GREEN)
            self.c1_sub.configure(text=f"Monitoring {avg_scada} SCADA GPs")
            
            children[1].winfo_children()[0].configure(text="AVG SYNC RATE")
            self.c2_val.configure(text=f"{avg_sync:.1f}%", text_color=CLR_CYAN)
            self.c2_sub.configure(text="SCADA data transmission success")
            
            children[2].winfo_children()[0].configure(text="JJM LIVE AVG")
            self.c3_val.configure(text=f"{avg_jjm} Live", text_color=CLR_GREEN)
            self.c3_sub.configure(text="Average JJM portal online count")
            
            children[3].winfo_children()[0].configure(text="PORTAL MAP")
            self.c4_val.configure(text=f"{len(self.discovered_jjm_names)} Schemes", text_color=CLR_CYAN)
            self.c4_sub.configure(text="Active connection directory mapping")
            
            children[4].winfo_children()[0].configure(text="DATA TIMELINE")
            self.c5_val.configure(text=f"{total_days} Days", text_color=CLR_TEXT)
            self.c5_sub.configure(text=f"Total reports analyzed in dashboard")
            
        else:
            # GP Specific Stats
            if not gp_name:
                return
                
            history = self.historical_data_cache.get(gp_name, {}) if hasattr(self, 'historical_data_cache') and self.historical_data_cache else {}
            
            total_days = len(dates)
            days_online = 0
            total_synced_runs = 0
            total_runs = 0
            last_sync = "N/A"
            is_online = False
            
            for d in dates:
                if d in history:
                    day_h = history[d]
                    if day_h["is_online"]:
                        days_online += 1
                    total_synced_runs += day_h["synced_runs"]
                    total_runs += day_h["total_runs"]
                    if day_h["last_time"] != "N/A":
                        last_sync = day_h["last_time"]
            
            latest_date_in_range = dates[-1] if dates else None
            if latest_date_in_range and latest_date_in_range in history:
                is_online = history[latest_date_in_range]["is_online"]
                
            sync_rate = (days_online / total_days * 100) if total_days > 0 else 0.0
            avg_runs = (total_synced_runs / days_online) if days_online > 0 else 0.0
            
            jjm_name = self.get_matching_jjm_name(gp_name)
            jjm_status = "UNKNOWN"
            jjm_color = CLR_DIM
            
            if jjm_name:
                if hasattr(self, 'jjm_list_data'):
                    if jjm_name in self.jjm_list_data.get("live", []):
                        jjm_status = "LIVE (CONNECTED)"
                        jjm_color = CLR_GREEN
                    elif jjm_name in self.jjm_list_data.get("not_recv", []):
                        jjm_status = "DISCONNECTED"
                        jjm_color = "#ff4d4d"
                    elif jjm_name in self.jjm_list_data.get("leftover", []):
                        jjm_status = "PENDING"
                        jjm_color = CLR_GOLD
                    else:
                        jjm_status = "PORTAL ENROLLED"
                        jjm_color = CLR_CYAN
                else:
                    jjm_status = "MATCH FOUND"
                    jjm_color = CLR_CYAN
            else:
                jjm_status = "NO PORTAL MATCH"
                jjm_color = CLR_DIM

            # Configure Card titles and contents
            children[0].winfo_children()[0].configure(text="CURRENT STATUS")
            if is_online:
                self.c1_val.configure(text="ONLINE", text_color=CLR_GREEN)
                self.c1_sub.configure(text=f"Last Sync: {last_sync}")
            else:
                self.c1_val.configure(text="OFFLINE", text_color="#ff4d4d")
                self.c1_sub.configure(text="No transmission received today")
            
            children[1].winfo_children()[0].configure(text="SYNC RELIABILITY")
            self.c2_val.configure(text=f"{sync_rate:.1f}%", text_color=CLR_CYAN)
            self.c2_sub.configure(text=f"Online {days_online} of {total_days} days")
            
            children[2].winfo_children()[0].configure(text="AVG ACTIVE RUNS")
            self.c3_val.configure(text=f"{avg_runs:.1f} / day", text_color=CLR_GREEN)
            self.c3_sub.configure(text="Average daily transmission hours")
            
            children[3].winfo_children()[0].configure(text="JJM PORTAL STATUS")
            self.c4_val.configure(text=jjm_status, text_color=jjm_color)
            self.c4_sub.configure(text=f"Mapped to: {jjm_name or 'N/A'}"[:35])
            
            children[4].winfo_children()[0].configure(text="TIMELINE SUMMARY")
            offline_days = total_days - days_online
            self.c5_val.configure(text=f"{days_online}d Active", text_color=CLR_TEXT)
            self.c5_sub.configure(text=f"Active days vs {offline_days}d disconnected")

    def draw_history_chart(self):
        """Draw historical trend values using lightweight native Canvas (no Matplotlib)."""
        if not hasattr(self, 'chart_canvas') or not self.chart_canvas:
            return
            
        self.chart_canvas.delete("all")
        w = self.chart_canvas.winfo_width()
        h = self.chart_canvas.winfo_height()
        if w < 100 or h < 100:
            w, h = 600, 300 # Fallback sizes on first boot
            
        # Draw background and axis borders
        margin_x = 60
        margin_y = 40
        plot_w = w - margin_x - 30
        plot_h = h - margin_y - 45
        
        view_mode = self.chart_mode.get()
        time_range = self.chart_range.get()
        
        # 1. Gather Data and filter based on range
        if not hasattr(self, 'overall_history_cache') or not self.overall_history_cache:
            # Generate simulated/mock dates and stats to show standard curve if no reports
            import datetime
            mock_dates = []
            mock_overall = {}
            mock_gp_hist = {}
            today = datetime.date.today()
            for i in range(15):
                d = today - datetime.timedelta(days=14 - i)
                d_str = d.strftime("%d-%m-%Y")
                mock_dates.append(d_str)
                mock_overall[d_str] = {
                    "scada_total": 150,
                    "scada_synced": 138 + (i % 3) - (i % 2),
                    "scada_unsynced": 12 - (i % 3) + (i % 2),
                    "jjm_total": 105,
                    "jjm_live": 60 + (i % 4),
                    "jjm_not_recv": 35 - (i % 4),
                    "jjm_leftover": 10
                }
                mock_gp_hist[d_str] = {
                    "synced_runs": 6 + (i % 3) if i % 4 != 0 else 0,
                    "total_runs": 8,
                    "is_online": (i % 4 != 0),
                    "last_time": "12:00"
                }
            
            dates_to_draw = mock_dates
            overall_data = mock_overall
            gp_data_src = mock_gp_hist
            gp_name = "STP AKSOHA 0042"
            is_mock = True
        else:
            overall_data = self.overall_history_cache
            dates_to_draw = sorted(overall_data.keys(), key=lambda d: datetime.datetime.strptime(d, "%d-%m-%Y"))
            gp_name = self.chart_gp_selector.get()
            gp_data_src = self.historical_data_cache.get(gp_name, {}) if gp_name else {}
            is_mock = False
            
        # Filter based on time range
        if time_range == "Last 7 Days":
            dates_to_draw = dates_to_draw[-7:]
        elif time_range == "Last 15 Days":
            dates_to_draw = dates_to_draw[-15:]
        elif time_range == "Last 30 Days":
            dates_to_draw = dates_to_draw[-30:]
        
        n_points = len(dates_to_draw)
        if n_points == 0:
            # Canvas notice
            self.chart_canvas.create_text(
                w / 2, h / 2, 
                text="⚠️ No historical daily reports found in workspace.\nImport reports to generate dashboard trends.", 
                fill=CLR_DIM, font=("Segoe UI", 12, "bold"), justify="center"
            )
            return

        spacing_x = plot_w / (n_points - 1) if n_points > 1 else plot_w
        
        # 2. Compute specific metrics curves
        scada_coords = []
        jjm_coords = []
        gp_coords = []
        
        if view_mode == "System Trends":
            scada_vals = [overall_data[d].get("scada_synced", 0) for d in dates_to_draw]
            jjm_vals = [overall_data[d].get("jjm_live", 0) for d in dates_to_draw]
            disc_vals = [overall_data[d].get("jjm_not_recv", 0) for d in dates_to_draw]
            all_vals = scada_vals + jjm_vals + disc_vals
            
            min_val = min(all_vals) if all_vals else 0
            max_val = max(all_vals) if all_vals else 100
            if max_val == min_val:
                max_val += 10
                min_val = max(0, min_val - 10)
            else:
                diff = max_val - min_val
                max_val = max_val + int(diff * 0.1) + 1
                min_val = max(0, min_val - int(diff * 0.1) - 1)
                
            disc_coords = []
            for i, d in enumerate(dates_to_draw):
                x = margin_x + i * spacing_x
                y_sc = margin_y + plot_h - ((scada_vals[i] - min_val) / (max_val - min_val) * plot_h)
                y_jjm = margin_y + plot_h - ((jjm_vals[i] - min_val) / (max_val - min_val) * plot_h)
                y_disc = margin_y + plot_h - ((disc_vals[i] - min_val) / (max_val - min_val) * plot_h)
                scada_coords.append((x, y_sc))
                jjm_coords.append((x, y_jjm))
                disc_coords.append((x, y_disc))
        else:
            # GP Specific Analytics
            gp_vals = []
            max_val = 8 # default
            for d in dates_to_draw:
                day_h = gp_data_src.get(d, {})
                synced_runs = day_h.get("synced_runs", 0)
                total_runs = day_h.get("total_runs", 8)
                gp_vals.append((synced_runs, total_runs))
                if total_runs > max_val:
                    max_val = total_runs
            
            min_val = 0
            for i, d in enumerate(dates_to_draw):
                x = margin_x + i * spacing_x
                synced = gp_vals[i][0]
                y_gp = margin_y + plot_h - (synced / max_val * plot_h)
                gp_coords.append((x, y_gp))
                
        # 3. Draw gridlines and axes
        grid_steps = 5
        for i in range(grid_steps):
            y = margin_y + plot_h - (i * (plot_h / (grid_steps - 1)))
            val = min_val + i * ((max_val - min_val) / (grid_steps - 1))
            self.chart_canvas.create_line(margin_x, y, margin_x + plot_w, y, fill=CLR_BORDER, dash=(2, 2))
            self.chart_canvas.create_text(margin_x - 12, y, text=f"{int(val)}", fill=CLR_DIM, font=("Segoe UI", 9), anchor="e")
            
        # Draw X-axis labels
        import datetime
        for i, d in enumerate(dates_to_draw):
            x = margin_x + i * spacing_x
            try:
                date_obj = datetime.datetime.strptime(d, "%d-%m-%Y")
                lbl_text = date_obj.strftime("%d %b")
            except:
                lbl_text = d
                
            if n_points <= 8 or i % (n_points // 6 or 1) == 0 or i == n_points - 1:
                self.chart_canvas.create_line(x, margin_y + plot_h, x, margin_y + plot_h + 5, fill=CLR_BORDER)
                self.chart_canvas.create_text(x, margin_y + plot_h + 18, text=lbl_text, fill=CLR_DIM, font=("Segoe UI", 9))
                
        # 4. Draw curve lines & shaded areas
        if view_mode == "System Trends":
            # Colors based on UI theme
            if UI_THEME == "cyberpunk":
                sc_col, sc_sh = CLR_CYAN, "#061f2d"
                jjm_col, jjm_sh = CLR_TREE_SEL, "#2f051b"
                dc_col, dc_sh = CLR_GOLD, "#2b2a00"
            elif UI_THEME == "classic":
                sc_col, sc_sh = CLR_CYAN, "#e0f2fe"
                jjm_col, jjm_sh = CLR_GREEN, "#d1fae5"
                dc_col, dc_sh = CLR_GOLD, "#fef3c7"
            else: # nextgen
                sc_col, sc_sh = CLR_CYAN, "#0c354a"
                jjm_col, jjm_sh = CLR_GREEN, "#064e3b"
                dc_col, dc_sh = CLR_GOLD, "#451a03"
                
            # Draw SCADA
            self.draw_smooth_curve(scada_coords, sc_col, sc_sh, plot_h, margin_y)
            # Draw JJM Live
            self.draw_smooth_curve(jjm_coords, jjm_col, jjm_sh, plot_h, margin_y)
            # Draw JJM Disconnected
            self.draw_smooth_curve(disc_coords, dc_col, dc_sh, plot_h, margin_y)
        else:
            # Draw GP curve
            sc_col = CLR_CYAN
            sc_sh = "#061f2d" if UI_THEME == "cyberpunk" else ("#e0f2fe" if UI_THEME == "classic" else "#0c354a")
            self.draw_smooth_curve(gp_coords, sc_col, sc_sh, plot_h, margin_y)
            
        # 5. Save chart properties in state for hover events
        self.chart_dates = dates_to_draw
        self.chart_margin_x = margin_x
        self.chart_margin_y = margin_y
        self.chart_plot_w = plot_w
        self.chart_plot_h = plot_h
        self.chart_spacing_x = spacing_x
        self.chart_scada_coords = scada_coords
        self.chart_jjm_coords = jjm_coords
        self.chart_disc_coords = disc_coords
        self.chart_gp_coords = gp_coords
        self.chart_min_val = min_val
        self.chart_max_val = max_val
        self.chart_view_mode = view_mode
        self.is_mock_chart = is_mock
        
        # 6. Update left statistics panel blocks
        self.update_kpi_blocks(gp_name, dates_to_draw)

    def draw_smooth_curve(self, coords, line_color, shade_color, plot_h, margin_y):
        """Helper to draw a curve line and its spline-smoothed stipple area on the canvas."""
        if len(coords) < 2:
            return
            
        margin_x = coords[0][0]
        plot_w = coords[-1][0] - margin_x
        
        # Pin bottom corners of shading to prevent rounded edges
        poly_points = [margin_x, margin_y + plot_h, margin_x, margin_y + plot_h]
        for cx, cy in coords:
            poly_points.extend([cx, cy])
        poly_points.extend([margin_x + plot_w, margin_y + plot_h, margin_x + plot_w, margin_y + plot_h])
        
        # Draw shaded polygon stipple
        self.chart_canvas.create_polygon(
            poly_points, smooth=True, splinesteps=36,
            fill=shade_color, outline="", stipple="gray25"
        )
        
        # Draw spline line
        flat_coords = []
        for cx, cy in coords:
            flat_coords.extend([cx, cy])
        self.chart_canvas.create_line(
            flat_coords, smooth=True, splinesteps=36,
            fill=line_color, width=3
        )
        
        # Draw point dots
        for cx, cy in coords:
            self.chart_canvas.create_oval(
                cx - 4, cy - 4, cx + 4, cy + 4,
                fill=line_color, outline=CLR_TEXT, width=1.5
            )

    def on_canvas_hover(self, event):
        """Handle mouse hover vertical line tracking and premium tooltips."""
        if not hasattr(self, 'chart_dates') or not self.chart_dates:
            return
            
        margin_x = self.chart_margin_x
        margin_y = self.chart_margin_y
        plot_w = self.chart_plot_w
        plot_h = self.chart_plot_h
        
        if event.x < margin_x or event.x > margin_x + plot_w:
            self.on_canvas_leave(None)
            return
            
        spacing_x = self.chart_spacing_x
        idx = int(round((event.x - margin_x) / spacing_x))
        idx = max(0, min(idx, len(self.chart_dates) - 1))
        
        self.chart_canvas.delete("hover_indicator")
        
        x = margin_x + idx * spacing_x
        
        # Draw vertical tracking line
        self.chart_canvas.create_line(
            x, margin_y, x, margin_y + plot_h, 
            fill=CLR_BORDER, dash=(3, 3), tags="hover_indicator"
        )
        
        import datetime
        date_str = self.chart_dates[idx]
        try:
            date_obj = datetime.datetime.strptime(date_str, "%d-%m-%Y")
            date_lbl = date_obj.strftime("%d %B %Y")
        except:
            date_lbl = date_str
            
        info_lines = [f"📅 Date: {date_lbl}"]
        
        if self.chart_view_mode == "System Trends":
            sc_y = self.chart_scada_coords[idx][1]
            jj_y = self.chart_jjm_coords[idx][1]
            
            # Intersection dots
            self.chart_canvas.create_oval(
                x - 6, sc_y - 6, x + 6, sc_y + 6, 
                fill=CLR_BG, outline=CLR_CYAN, width=2.5, tags="hover_indicator"
            )
            jjm_color = CLR_TREE_SEL if UI_THEME == "cyberpunk" else CLR_GREEN
            self.chart_canvas.create_oval(
                x - 6, jj_y - 6, x + 6, jj_y + 6, 
                fill=CLR_BG, outline=jjm_color, width=2.5, tags="hover_indicator"
            )
            dc_y = self.chart_disc_coords[idx][1]
            self.chart_canvas.create_oval(
                x - 6, dc_y - 6, x + 6, dc_y + 6, 
                fill=CLR_BG, outline=CLR_GOLD, width=2.5, tags="hover_indicator"
            )
            
            if self.is_mock_chart:
                scada_synced = int(round((margin_y + plot_h - sc_y) / plot_h * (self.chart_max_val - self.chart_min_val) + self.chart_min_val))
                jjm_live = int(round((margin_y + plot_h - jj_y) / plot_h * (self.chart_max_val - self.chart_min_val) + self.chart_min_val))
                jjm_disc = int(round((margin_y + plot_h - dc_y) / plot_h * (self.chart_max_val - self.chart_min_val) + self.chart_min_val))
            else:
                overall = self.overall_history_cache.get(date_str, {})
                scada_synced = overall.get("scada_synced", 0)
                jjm_live = overall.get("jjm_live", 0)
                jjm_disc = overall.get("jjm_not_recv", 0)
                
            info_lines.append(f"🌐 SCADA Synced: {scada_synced}")
            info_lines.append(f"📡 JJM Connected: {jjm_live}")
            info_lines.append(f"⚠️ JJM Disconnected: {jjm_disc}")
        else:
            # GP Specific Analytics
            gp_y = self.chart_gp_coords[idx][1]
            
            # Intersection dot
            self.chart_canvas.create_oval(
                x - 6, gp_y - 6, x + 6, gp_y + 6, 
                fill=CLR_BG, outline=CLR_CYAN, width=2.5, tags="hover_indicator"
            )
            
            gp_name = self.chart_gp_selector.get()
            if self.is_mock_chart:
                synced_runs = int(round((margin_y + plot_h - gp_y) / plot_h * self.chart_max_val))
                total_runs = 8
                last_time = "12:00"
                is_online = synced_runs > 0
            else:
                history = self.historical_data_cache.get(gp_name, {}).get(date_str, {})
                synced_runs = history.get("synced_runs", 0)
                total_runs = history.get("total_runs", 8)
                last_time = history.get("last_time", "N/A")
                is_online = history.get("is_online", False)
                
            status_text = "ONLINE" if is_online else "OFFLINE"
            info_lines.append(f"⚡ Status: {status_text}")
            info_lines.append(f"⏱ Synced Runs: {synced_runs}/{total_runs} hrs")
            if last_time and last_time != "N/A":
                info_lines.append(f"🕒 Last: {last_time}")
                
        # Draw Tooltip Frame
        padding = 10
        line_height = 18
        box_w = 175
        box_h = len(info_lines) * line_height + padding * 2
        
        if x > margin_x + plot_w / 2:
            box_x = x - box_w - 15
        else:
            box_x = x + 15
            
        box_y = event.y - box_h / 2
        box_y = max(margin_y, min(box_y, margin_y + plot_h - box_h))
        
        self.chart_canvas.create_rectangle(
            box_x, box_y, box_x + box_w, box_y + box_h, 
            fill=CLR_BG, outline=CLR_BORDER, width=1.5, tags="hover_indicator"
        )
        
        for i, line in enumerate(info_lines):
            t_color = CLR_TEXT if i == 0 else (
                CLR_CYAN if "SCADA" in line or "ONLINE" in line else (
                    CLR_GOLD if "Disconnected" in line or "Status" in line or "OFFLINE" in line or "Last" in line else (
                        CLR_GREEN if "Connected" in line or "Runs" in line or "CONNECTED" in line or "JJM" in line else CLR_DIM
                    )
                )
            )
            font_w = "bold" if i == 0 else "normal"
            self.chart_canvas.create_text(
                box_x + padding, box_y + padding + i * line_height + line_height / 2, 
                text=line, fill=t_color, font=("Segoe UI", 9, font_w), anchor="w", tags="hover_indicator"
            )

    def on_canvas_leave(self, event):
        """Clear hover lines and tooltip boxes when mouse leaves canvas."""
        self.chart_canvas.delete("hover_indicator")

    # ──────────────────────────────────────────────────────────────────────────
    # 📂 HOURLY METRICS RETRIEVAL AND DISPLAY (v15.4)
    # ──────────────────────────────────────────────────────────────────────────
    def view_gp_hourly_metrics(self):
        """Extract and display all raw hourly metrics parameter logs for the selected GP."""
        if not self.history_tree:
            messagebox.showinfo("No Selection", "Please load a report and select a Gram Panchayat (GP) row first.")
            return
            
        selected = self.history_tree.selection()
        if not selected:
            messagebox.showinfo("No Selection", "Please select a GP row in the grid.")
            return
            
        values = self.history_tree.item(selected[0], "values")
        headers = [self.history_tree.heading(col, "text") for col in self.history_tree["columns"]]
        
        # Locate GP name column
        gp_col_idx = -1
        for idx, h in enumerate(headers):
            h_lower = str(h).lower()
            if any(x in h_lower for x in ["gp", "scheme", "gram panchayat", "name", "project"]):
                gp_col_idx = idx
                break
                
        if gp_col_idx == -1:
            gp_col_idx = 1 # Fallback to first data column
            
        if len(values) <= gp_col_idx:
            messagebox.showerror("Error", "Could not read GP details.")
            return
            
        gp_name = str(values[gp_col_idx]).strip()
        if not gp_name:
            messagebox.showerror("Error", "Selected row has no GP name.")
            return
            
        # Discover report date
        filename = os.path.basename(self.loaded_filepath)
        date_match = re.search(r'(\d{4})[-_.]?(\d{2})[-_.]?(\d{2})', filename)
        date_pattern = ""
        if date_match:
            date_pattern = f"{date_match.group(1)}{date_match.group(2)}{date_match.group(3)}"
            
        target_dir = os.path.dirname(self.loaded_filepath) if (hasattr(self, 'loaded_filepath') and self.loaded_filepath) else self.watch_folder
        files = glob.glob(os.path.join(target_dir, '*.xlsx'))
        raw_files = [f for f in files if not os.path.basename(f).startswith("Final_Daily_Report")]
        
        if date_pattern:
            raw_files = [f for f in raw_files if date_pattern in os.path.basename(f) or datetime.fromtimestamp(os.path.getmtime(f)).strftime("%Y%m%d") == date_pattern]
            
        if not raw_files:
            messagebox.showinfo("No Raw Data", f"No raw hourly logs found in directory for GP: {gp_name}")
            return
            
        # Sort raw files chronologically
        def detect_hour(filepath):
            fn = os.path.basename(filepath)
            dm = re.search(r'(\d{8})_(\d{4})', fn)
            if dm:
                try:
                    return datetime.strptime(f"{dm.group(1)}_{dm.group(2)}", "%Y%m%d_%H%M")
                except ValueError: pass
            try:
                return datetime.fromtimestamp(os.path.getmtime(filepath))
            except Exception: pass
            return datetime.max
            
        raw_files.sort(key=detect_hour)
        
        hourly_records = []
        for rf in raw_files:
            try:
                df_temp = pd.read_excel(rf, header=None, nrows=15)
                header_row = df_temp.notna().sum(axis=1).idxmax()
                if isinstance(header_row, str): header_row = 0
                df = pd.read_excel(rf, header=header_row)
                df.columns = [str(c).strip() for c in df.columns]
                
                rf_gp_col = next((c for c in df.columns if any(x in str(c).lower() for x in ["gp", "scheme", "gram panchayat", "name"])), df.columns[1])
                match_df = df[df[rf_gp_col].astype(str).str.strip().str.lower() == gp_name.lower()]
                
                if not match_df.empty:
                    row_data = match_df.iloc[0]
                    metrics = {}
                    for col in df.columns:
                        col_lower = str(col).lower()
                        val = row_data[col]
                        if any(x in col_lower for x in ["flow", "discharge", "rate", "discharge rate"]):
                            metrics["Flow Rate"] = val
                        elif any(x in col_lower for x in ["pump", "status", "run", "motor"]):
                            metrics["Pump Status"] = val
                        elif any(x in col_lower for x in ["pressure", "psi", "bar"]):
                            metrics["Pressure"] = val
                        elif any(x in col_lower for x in ["level", "height", "depth", "water"]):
                            metrics["Water Level"] = val
                            
                    dt_obj = detect_hour(rf)
                    time_str = dt_obj.strftime("%I:%M %p") if dt_obj else "Unknown"
                    hourly_records.append({
                        "Time": time_str,
                        "Flow Rate": metrics.get("Flow Rate", "N/A"),
                        "Pump Status": metrics.get("Pump Status", "N/A"),
                        "Pressure": metrics.get("Pressure", "N/A"),
                        "Water Level": metrics.get("Water Level", "N/A")
                    })
            except Exception:
                pass
                
        if not hourly_records:
            messagebox.showinfo("No Data", f"No matching hourly parameters parsed for GP: {gp_name}")
            return
            
        # Calculate averages and stats
        flow_vals = []
        press_vals = []
        level_vals = []
        pump_on_hours = 0
        
        for r in hourly_records:
            try:
                flow_vals.append(float(r["Flow Rate"]))
            except:
                pass
            try:
                press_vals.append(float(r["Pressure"]))
            except:
                pass
            try:
                level_vals.append(float(r["Water Level"]))
            except:
                pass
            p_status = str(r["Pump Status"]).lower()
            if any(x in p_status for x in ["on", "run", "active", "1", "yes"]):
                pump_on_hours += 1
                
        avg_flow = sum(flow_vals) / len(flow_vals) if flow_vals else 0.0
        avg_press = sum(press_vals) / len(press_vals) if press_vals else 0.0
        avg_level = sum(level_vals) / len(level_vals) if level_vals else 0.0

        # Create a custom popup details table
        popup = ctk.CTkToplevel(self)
        popup.title(f"📊 Visual Analytics — {gp_name}")
        popup.geometry("1000x620")
        popup.configure(fg_color=CLR_BG)
        self._bring_popup_to_front(popup)
        
        popup.update_idletasks()
        px = self.winfo_x() + (self.winfo_width() // 2) - (1000 // 2)
        py = self.winfo_y() + (self.winfo_height() // 2) - (620 // 2)
        popup.geometry(f"+{px}+{py}")
        
        # Title Block
        title_frame = ctk.CTkFrame(popup, fg_color="transparent")
        title_frame.pack(fill="x", pady=(15, 5), padx=20)
        ctk.CTkLabel(title_frame, text=f"📊 Scheme Hourly Visual Analytics", font=("Segoe UI", 16, "bold"), text_color=CLR_CYAN).pack(anchor="w")
        ctk.CTkLabel(title_frame, text=f"Scheme / Gram Panchayat: {gp_name}  │  Source file: {filename}", font=("Segoe UI", 10), text_color=CLR_DIM).pack(anchor="w")
        
        # Main Split Container
        main_split = ctk.CTkFrame(popup, fg_color="transparent")
        main_split.pack(fill="both", expand=True, padx=20, pady=10)
        
        # Left Panel (Charts)
        charts_panel = ctk.CTkFrame(main_split, fg_color=CLR_CARD, border_width=1, border_color=CLR_BORDER)
        charts_panel.pack(side="left", fill="both", expand=True, padx=(0, 10))
        
        # Right Panel (Stats & Grid)
        right_panel = ctk.CTkFrame(main_split, fg_color="transparent")
        right_panel.pack(side="right", fill="both", width=380, padx=(10, 0))
        
        # Stats Cards (Right Top)
        stats_frame = ctk.CTkFrame(right_panel, fg_color="transparent")
        stats_frame.pack(fill="x", pady=(0, 10))
        stats_frame.columnconfigure((0, 1), weight=1)
        
        # Add KPI Cards
        def create_kpi_card(parent, title, val, col, row, color):
            card = ctk.CTkFrame(parent, fg_color=CLR_CARD, border_width=1, border_color=CLR_BORDER, height=75)
            card.grid(column=col, row=row, padx=4, pady=4, sticky="nsew")
            card.grid_propagate(False)
            ctk.CTkLabel(card, text=title.upper(), font=("Segoe UI", 9, "bold"), text_color=CLR_DIM).pack(anchor="w", padx=10, pady=(6, 2))
            ctk.CTkLabel(card, text=val, font=("Segoe UI", 14, "bold"), text_color=color).pack(anchor="w", padx=10)
            
        create_kpi_card(stats_frame, "Avg Flow Rate", f"{avg_flow:.2f} m³/h", 0, 0, CLR_CYAN)
        create_kpi_card(stats_frame, "Avg Pressure", f"{avg_press:.2f} bar", 1, 0, CLR_GOLD)
        create_kpi_card(stats_frame, "Avg Water Level", f"{avg_level:.2f} m", 0, 1, CLR_GREEN)
        create_kpi_card(stats_frame, "Pump Run Time", f"{pump_on_hours}.00 hrs", 1, 1, CLR_GREEN if pump_on_hours > 0 else CLR_DIM)
        
        # Treeview Grid (Right Bottom)
        grid_container = ctk.CTkFrame(right_panel, fg_color=CLR_CARD, border_width=1, border_color=CLR_BORDER)
        grid_container.pack(fill="both", expand=True)
        
        ctk.CTkLabel(grid_container, text="📋 Raw Log Records", font=("Segoe UI", 11, "bold"), text_color=CLR_CYAN).pack(anchor="w", padx=12, pady=(10, 4))
        
        grid_inner = ctk.CTkFrame(grid_container, fg_color="transparent")
        grid_inner.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        
        import tkinter.ttk as ttk
        style = ttk.Style()
        style.theme_use('clam')
        sc = getattr(self, "_ui_scale", 1.0)
        style.configure("Popup.Treeview", background=CLR_TREE_BG, foreground=CLR_TREE_FG, rowheight=max(14, int(round(24 * sc))), fieldbackground=CLR_TREE_BG, font=("Segoe UI", max(7, int(round(9 * sc)))))
        style.configure("Popup.Treeview.Heading", background=CLR_TREE_HDR, foreground=CLR_CYAN, font=("Segoe UI", max(7, int(round(9 * sc))), "bold"), borderwidth=1, bordercolor=CLR_BORDER)
        
        cols = ["time", "flow_rate", "pump_status", "pressure", "water_level"]
        tree = ttk.Treeview(grid_inner, columns=cols, show="headings", style="Popup.Treeview")
        tree.pack(side="left", fill="both", expand=True)
        
        tree.column("time", width=max(40, int(round(70 * sc))), anchor="center")
        tree.column("flow_rate", width=max(45, int(round(75 * sc))), anchor="center")
        tree.column("pump_status", width=max(40, int(round(65 * sc))), anchor="center")
        tree.column("pressure", width=max(40, int(round(70 * sc))), anchor="center")
        tree.column("water_level", width=max(40, int(round(70 * sc))), anchor="center")
        
        vscroll = ctk.CTkScrollbar(grid_inner, orientation="vertical", command=tree.yview)
        vscroll.pack(side="right", fill="y")
        tree.configure(yscrollcommand=vscroll.set)

        popup_excel_ctrl = _ExcelTreeController(
            tree,
            popup,
            {
                "time": "Time",
                "flow_rate": "Flow (m³/h)",
                "pump_status": "Pump",
                "pressure": "Press (bar)",
                "water_level": "Level (m)",
            },
            sr_no_col=None,
        )
        popup_excel_ctrl.set_rows(
            [(r["Time"], r["Flow Rate"], r["Pump Status"], r["Pressure"], r["Water Level"]) for r in hourly_records]
        )
            
        tree.bind("<Button-3>", lambda event, p=popup: self.show_context_menu(event, tree, "popup", p))
        tree.bind("<Button-2>", lambda event, p=popup: self.show_context_menu(event, tree, "popup", p))
        # Left Panel Charts Setup
        ctk.CTkLabel(charts_panel, text="📈 Parameter Trends (Normalized)", font=("Segoe UI", 12, "bold"), text_color=CLR_CYAN).pack(anchor="w", padx=15, pady=(12, 2))
        
        # Legend
        legend_frame = ctk.CTkFrame(charts_panel, fg_color="transparent")
        legend_frame.pack(fill="x", padx=15, pady=(0, 4))
        
        def add_legend_item(parent, color, text):
            lbl = ctk.CTkLabel(parent, text=f"■ {text}", font=("Segoe UI", 10, "bold"), text_color=color)
            lbl.pack(side="left", padx=(0, 15))
            
        add_legend_item(legend_frame, CLR_CYAN, "Flow Rate")
        add_legend_item(legend_frame, CLR_GOLD, "Pressure")
        add_legend_item(legend_frame, CLR_GREEN, "Water Level")
        add_legend_item(legend_frame, "#22c55e", "Pump ON")
        
        # Drawing Canvas
        chart_w = 540
        chart_h = 420
        canvas = tk.Canvas(charts_panel, width=chart_w, height=chart_h, bg=CLR_LOG_BG, highlightthickness=0)
        canvas.pack(padx=15, pady=(5, 12), fill="both", expand=True)
        
        # Draw gridlines & labels
        margin_x = 40
        margin_y = 30
        plot_w = chart_w - margin_x - 20
        plot_h = 240 # Height of trend plot
        
        # Draw background grids
        for k in range(5):
            y_grid = margin_y + (plot_h / 4) * k
            canvas.create_line(margin_x, y_grid, margin_x + plot_w, y_grid, fill=CLR_BORDER, dash=(2, 2))
            pct = 100 - 25 * k
            canvas.create_text(margin_x - 12, y_grid, text=f"{pct}%", fill=CLR_DIM, font=("Segoe UI", 8), anchor="e")
            
        # Draw axis lines
        canvas.create_line(margin_x, margin_y, margin_x, margin_y + plot_h, fill=CLR_BORDER)
        canvas.create_line(margin_x, margin_y + plot_h, margin_x + plot_w, margin_y + plot_h, fill=CLR_BORDER)
        
        # Normalize lists
        def get_coords(records, key):
            vals = []
            for r in records:
                try:
                    vals.append(float(r[key]))
                except:
                    vals.append(0.0)
            if not vals:
                return []
            min_v = min(vals)
            max_v = max(vals)
            if max_v == min_v:
                max_v += 1.0
            coords = []
            spacing = plot_w / (len(vals) - 1) if len(vals) > 1 else plot_w
            for idx, val in enumerate(vals):
                cx = margin_x + idx * spacing
                cy = margin_y + plot_h - ((val - min_v) / (max_v - min_v) * plot_h)
                coords.append((cx, cy))
            return coords
            
        flow_coords = get_coords(hourly_records, "Flow Rate")
        press_coords = get_coords(hourly_records, "Pressure")
        level_coords = get_coords(hourly_records, "Water Level")
        
        # Draw Trend Lines (Splines if smooth)
        def draw_trend_curve(coords, color):
            if len(coords) < 2:
                return
            flat_coords = []
            for cx, cy in coords:
                flat_coords.extend([cx, cy])
            canvas.create_line(flat_coords, smooth=True, splinesteps=36, fill=color, width=2.5)
            # Dots
            for cx, cy in coords:
                canvas.create_oval(cx - 3, cy - 3, cx + 3, cy + 3, fill=color, outline=CLR_BG, width=1)
                
        draw_trend_curve(flow_coords, CLR_CYAN)
        draw_trend_curve(press_coords, CLR_GOLD)
        draw_trend_curve(level_coords, CLR_GREEN)
        
        # Draw Time Labels on X-axis (4 intervals)
        n_rec = len(hourly_records)
        if n_rec > 1:
            interval = max(1, n_rec // 4)
            spacing = plot_w / (n_rec - 1)
            for idx in range(0, n_rec, interval):
                cx = margin_x + idx * spacing
                canvas.create_line(cx, margin_y + plot_h, cx, margin_y + plot_h + 4, fill=CLR_BORDER)
                canvas.create_text(cx, margin_y + plot_h + 12, text=hourly_records[idx]["Time"], fill=CLR_DIM, font=("Segoe UI", 7), anchor="n")
                
        # Draw Pump Timeline
        timeline_y = margin_y + plot_h + 40
        timeline_h = 24
        canvas.create_text(margin_x - 12, timeline_y + timeline_h / 2, text="PUMP", fill=CLR_DIM, font=("Segoe UI", 8, "bold"), anchor="e")
        
        # Timeline border
        canvas.create_rectangle(margin_x, timeline_y, margin_x + plot_w, timeline_y + timeline_h, outline=CLR_BORDER, fill=CLR_LOG_BG, width=1.5)
        
        # Timeline blocks
        if n_rec > 0:
            block_w = plot_w / n_rec
            for idx, r in enumerate(hourly_records):
                bx1 = margin_x + idx * block_w
                bx2 = bx1 + block_w
                p_status = str(r["Pump Status"]).lower()
                is_on = any(x in p_status for x in ["on", "run", "active", "1", "yes"])
                block_color = "#22c55e" if is_on else "#334155"
                # Draw filled block
                canvas.create_rectangle(bx1 + 1, timeline_y + 1, bx2 - 1, timeline_y + timeline_h - 1, fill=block_color, outline="")
                
            # Timeline time ticks (under timeline)
            for idx in range(0, n_rec, max(1, n_rec // 4)):
                bx = margin_x + idx * block_w
                canvas.create_line(bx, timeline_y + timeline_h, bx, timeline_y + timeline_h + 4, fill=CLR_BORDER)
                canvas.create_text(bx, timeline_y + timeline_h + 12, text=hourly_records[idx]["Time"], fill=CLR_DIM, font=("Segoe UI", 7), anchor="n")
                
        # Tooltip Hover Functionality
        def on_popup_canvas_hover(event):
            canvas.delete("hover_tool")
            if n_rec == 0:
                return
            # Find closest index
            spacing = plot_w / (n_rec - 1) if n_rec > 1 else plot_w
            idx = round((event.x - margin_x) / spacing)
            if idx < 0 or idx >= n_rec:
                return
                
            cx = margin_x + idx * spacing
            
            # Vertical tracking line
            canvas.create_line(cx, margin_y, cx, margin_y + plot_h, fill="#64748b", dash=(3, 3), tags="hover_tool")
            
            # Hover points on curves
            for coords, color in [(flow_coords, CLR_CYAN), (press_coords, CLR_GOLD), (level_coords, CLR_GREEN)]:
                if idx < len(coords):
                    px, py = coords[idx]
                    canvas.create_oval(px - 5, py - 5, px + 5, py + 5, fill=color, outline="#ffffff", width=1.5, tags="hover_tool")
                    
            # Tooltip Text
            rec = hourly_records[idx]
            info = [
                f"Time: {rec['Time']}",
                f"Flow: {rec['Flow Rate']} m³/h",
                f"Press: {rec['Pressure']} bar",
                f"Level: {rec['Water Level']} m",
                f"Pump: {rec['Pump Status']}"
            ]
            
            # Draw Tooltip Box
            tooltip_w = 140
            tooltip_h = 95
            tx = cx + 15
            ty = event.y - 45
            
            # Keep tooltip inside canvas bounds
            if tx + tooltip_w > chart_w:
                tx = cx - tooltip_w - 15
            if ty < 10:
                ty = 10
            elif ty + tooltip_h > chart_h - 10:
                ty = chart_h - tooltip_h - 10
                
            canvas.create_rectangle(tx, ty, tx + tooltip_w, ty + tooltip_h, fill=CLR_CARD, outline=CLR_BORDER, width=1.5, tags="hover_tool")
            
            for line_idx, line in enumerate(info):
                canvas.create_text(tx + 8, ty + 8 + line_idx * 17 + 8, text=line, fill=CLR_TEXT, font=("Segoe UI", 8, "bold" if line_idx == 0 else "normal"), anchor="w", tags="hover_tool")
                
        def on_popup_canvas_leave(event):
            canvas.delete("hover_tool")
            
        canvas.bind("<Motion>", on_popup_canvas_hover)
        canvas.bind("<Leave>", on_popup_canvas_leave)

    # ──────────────────────────────────────────────────────────────────────────
    # 🎨 DYNAMIC THEME SYSTEM INTERFACE (v15.4)
    # ──────────────────────────────────────────────────────────────────────────
    def change_theme(self, new_theme_name):
        """Update app theme choice in settings and prompt user to restart."""
        theme_map = {
            "Arctic Ice": "classic",
            "Slate Midnight": "nextgen",
            "Obsidian Cyberpunk": "cyberpunk"
        }
        theme_val = theme_map.get(new_theme_name, "nextgen")
        
        cfg = {}
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE) as f:
                    cfg = json.load(f)
            except Exception:
                pass
        cfg["ui_theme"] = theme_val
        try:
            with open(CONFIG_FILE, "w") as f:
                json.dump(cfg, f, indent=2)
        except Exception:
            pass
            
        messagebox.showinfo(
            "Theme Choice Saved",
            f"The theme has been successfully set to '{new_theme_name}'!\n\n"
            "Please click the '↻' (Restart) button at the bottom of the sidebar to apply the new design system."
        )

if __name__ == "__main__":
    app = NexusSyncPro()
    app.mainloop()