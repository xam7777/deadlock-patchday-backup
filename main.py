import ctypes
import json
import os
import re
import shutil
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox

try:
    from PIL import Image, ImageDraw, ImageTk
    HAS_PIL = True
except Exception:
    HAS_PIL = False

DEFAULT_CITADEL = Path(r"C:\Program Files (x86)\Steam\steamapps\common\Deadlock\game\citadel")

THEMES = {
    "dark": {
        "bg": "#050506",
        "surface": "#0C0C0E",
        "surface_alt": "#08080A",
        "hover": "#1B1B1F",
        "border": "#222227",
        "text": "#F2F2F5",
        "muted": "#82828B",
        "accent": "#EAEAEF",
        "accent_hover": "#FFFFFF",
        "accent_fg": "#070709",
        "ok": "#34D399",
        "warn": "#FBBF24",
        "err": "#F87171",
        "select_bg": "#24242A",
        "select_fg": "#FFFFFF",
        "titlebar_bg": 0x00060505,
        "titlebar_fg": 0x00F5F2F2,
        "dark_title": True,
    },
    "light": {
        "bg": "#F4F4F6",
        "surface": "#FFFFFF",
        "surface_alt": "#ECECEF",
        "hover": "#E2E2E7",
        "border": "#D4D4DC",
        "text": "#111114",
        "muted": "#62626B",
        "accent": "#111114",
        "accent_hover": "#25252B",
        "accent_fg": "#FFFFFF",
        "ok": "#059669",
        "warn": "#B45309",
        "err": "#DC2626",
        "select_bg": "#DFDFE6",
        "select_fg": "#111114",
        "titlebar_bg": 0x00F6F4F4,
        "titlebar_fg": 0x00141111,
        "dark_title": False,
    },
}


def enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent


def get_bundle_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


APP_DIR = get_app_dir()
BUNDLE_DIR = get_bundle_dir()
BACKUP_ROOT = APP_DIR / "backups"
SETTINGS_PATH = APP_DIR / "settings.json"
LOGO_ICO_PATH = BUNDLE_DIR / "assets" / "xam7_logo.ico"


def load_settings() -> dict:
    data = {"theme": "dark", "citadel_path": str(DEFAULT_CITADEL)}
    if SETTINGS_PATH.exists():
        try:
            loaded = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if loaded.get("theme") in THEMES:
                data["theme"] = loaded["theme"]
            if isinstance(loaded.get("citadel_path"), str) and loaded["citadel_path"].strip():
                data["citadel_path"] = loaded["citadel_path"].strip()
        except Exception:
            pass
    return data


def save_settings(data: dict) -> None:
    try:
        SETTINGS_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass


def dir_size_mb(folder: Path) -> float:
    total = 0
    if not folder.exists():
        return 0.0
    for p in folder.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                pass
    return total / (1024 * 1024)


def apply_windows_titlebar(root: tk.Tk, palette: dict) -> None:
    if sys.platform != "win32":
        return
    try:
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
        dwmapi = ctypes.windll.dwmapi
        dark_flag = ctypes.c_int(1 if palette["dark_title"] else 0)
        dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark_flag), ctypes.sizeof(dark_flag))
        dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(dark_flag), ctypes.sizeof(dark_flag))
        caption_color = ctypes.c_uint32(palette["titlebar_bg"])
        text_color = ctypes.c_uint32(palette["titlebar_fg"])
        dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(caption_color), ctypes.sizeof(caption_color))
        dwmapi.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(text_color), ctypes.sizeof(text_color))
    except Exception:
        pass


def apply_app_icon(root: tk.Tk) -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("xam7.DeadlockPatchDayBackup.1")
        except Exception:
            pass

    if LOGO_ICO_PATH.exists():
        try:
            root.iconbitmap(default=str(LOGO_ICO_PATH))
        except Exception:
            pass

        if sys.platform == "win32":
            try:
                root.update_idletasks()
                hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
                IMAGE_ICON = 1
                LR_LOADFROMFILE = 0x00000010
                WM_SETICON = 0x0080
                ICON_SMALL = 0
                ICON_BIG = 1

                hicon_big = ctypes.windll.user32.LoadImageW(
                    None, str(LOGO_ICO_PATH), IMAGE_ICON, 256, 256, LR_LOADFROMFILE
                )
                hicon_small = ctypes.windll.user32.LoadImageW(
                    None, str(LOGO_ICO_PATH), IMAGE_ICON, 32, 32, LR_LOADFROMFILE
                )
                if hicon_big:
                    ctypes.windll.user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, hicon_big)
                if hicon_small:
                    ctypes.windll.user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, hicon_small)
            except Exception:
                pass


def _hex_rgba(h: str, alpha: int = 255) -> tuple[int, int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


class CleanButton(tk.Label):
    """8x supersampled rounded button using Pillow LANCZOS, with flat fallback."""

    def __init__(self, parent, text, command, primary=False, height=36, width=None, radius=8):
        super().__init__(parent, text=text, cursor="hand2", bd=0, highlightthickness=0, padx=0, pady=0)
        self.command = command
        self.primary = primary
        self.fixed_width = width
        self.fixed_height = height
        self.radius = radius
        self._hover = False
        self._palette = THEMES["dark"]
        self._photo = None
        self._last_key = None

        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonRelease-1>", self._click)
        self.bind("<Configure>", lambda _e: self._render())

    def apply_theme(self, palette: dict):
        self._palette = palette
        self._last_key = None
        self._render()

    def _enter(self, _e):
        self._hover = True
        self._render()

    def _leave(self, _e):
        self._hover = False
        self._render()

    def _click(self, _e):
        if callable(self.command):
            self.command()

    def _render(self):
        p = self._palette
        if self.primary:
            bg_hex = p["accent_hover"] if self._hover else p["accent"]
            fg_hex = p["accent_fg"]
            bd_hex = bg_hex
        else:
            bg_hex = p["hover"] if self._hover else p["surface"]
            fg_hex = p["text"]
            bd_hex = p["border"]

        w = self.fixed_width or self.winfo_width()
        h = self.fixed_height
        parent_bg = self.master.cget("bg")
        key = (w, h, bg_hex, bd_hex, fg_hex, parent_bg, self.radius, self.primary)
        if key == self._last_key:
            return
        self._last_key = key

        if HAS_PIL and w >= 24 and h >= 18:
            scale = 8
            sw, sh = w * scale, h * scale
            sr = self.radius * scale

            img = Image.new("RGBA", (sw, sh), _hex_rgba(parent_bg, 255))
            draw = ImageDraw.Draw(img)
            outline_w = 0 if self.primary else scale
            inset = scale
            draw.rounded_rectangle(
                (inset, inset, sw - 1 - inset, sh - 1 - inset),
                radius=sr,
                fill=_hex_rgba(bg_hex, 255),
                outline=_hex_rgba(bd_hex, 255) if outline_w else None,
                width=outline_w,
            )
            smooth = img.resize((w, h), Image.Resampling.LANCZOS).convert("RGB")
            self._photo = ImageTk.PhotoImage(smooth)
            self.configure(
                image=self._photo,
                compound="center",
                padx=0,
                pady=0,
                bg=parent_bg,
                fg=fg_hex,
                font=("Segoe UI Semibold" if self.primary else "Segoe UI", 9),
            )
        else:
            self.configure(
                image="",
                padx=0,
                pady=0,
                bg=bg_hex,
                fg=fg_hex,
                font=("Segoe UI Semibold" if self.primary else "Segoe UI", 9),
            )


class ThinScrollbar(tk.Canvas):
    def __init__(self, parent, target, width=5):
        super().__init__(parent, width=width, highlightthickness=0, bd=0)
        self.target = target
        self._palette = THEMES["dark"]
        self._start = 0.0
        self._end = 1.0
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Button-1>", self._jump)
        self.bind("<B1-Motion>", self._jump)

    def set(self, first, last):
        self._start = float(first)
        self._end = float(last)
        self.target.yview_moveto(self._start)
        self._draw()

    def apply_theme(self, palette: dict):
        self._palette = palette
        self.configure(bg=palette["surface_alt"])
        self._draw()

    def _jump(self, event):
        h = max(self.winfo_height(), 1)
        frac = min(max(event.y / h, 0.0), 1.0)
        self.target.yview_moveto(frac)

    def _draw(self):
        self.delete("all")
        h = max(self.winfo_height(), 1)
        w = int(self["width"])
        y0 = int(self._start * h)
        y1 = max(int(self._end * h), y0 + 24)
        p = self._palette
        if (self._end - self._start) < 0.999:
            self.create_rectangle(1, y0, w - 1, min(y1, h), fill=p["border"], outline="")


class DeadlockBackupApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.settings = load_settings()
        self.theme_name = self.settings["theme"]
        self.citadel_dir = Path(self.settings["citadel_path"])
        self.backup_paths: list[Path] = []

        self.root.title("Deadlock Patch-Day")
        w, h = 500, 790
        self.root.minsize(460, 680)
        self._center_window(w, h)
        apply_app_icon(self.root)

        self._build_ui()
        self.apply_theme(self.theme_name)
        self.refresh_all()
        self.log("Ready.")
        self.root.after(50, self._rerender_buttons)

    def _rerender_buttons(self):
        for btn in (
            self.btn_theme,
            self.btn_browse,
            self.btn_backup,
            self.btn_fix,
            self.btn_restore,
            self.btn_open_bak,
        ):
            btn._last_key = None
            btn._render()

    def _center_window(self, w: int, h: int):
        self.root.update_idletasks()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = max((sw - w) // 2, 0)
        y = max((sh - h) // 2, 0)
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    @property
    def gameinfo_path(self) -> Path:
        return self.citadel_dir / "gameinfo.gi"

    @property
    def addons_dir(self) -> Path:
        return self.citadel_dir / "addons"

    def _build_ui(self):
        self.shell = tk.Frame(self.root)
        self.shell.pack(fill="both", expand=True)

        self.top = tk.Frame(self.shell)
        self.top.pack(fill="x", padx=18, pady=(18, 12))

        top_l = tk.Frame(self.top)
        top_l.pack(side="left", fill="x", expand=True)

        self.lbl_title = tk.Label(top_l, text="Deadlock Patch-Day", font=("Segoe UI Semibold", 15))
        self.lbl_title.pack(anchor="w")

        self.lbl_by = tk.Label(top_l, text="made by xam7", font=("Segoe UI", 9))
        self.lbl_by.pack(anchor="w")

        self.btn_theme = CleanButton(self.top, text="", command=self.toggle_theme, width=86, height=32, radius=8)
        self.btn_theme.pack(side="right")

        self.stats_card = tk.Frame(self.shell, highlightthickness=1)
        self.stats_card.pack(fill="x", padx=18, pady=(0, 12))

        stats_grid = tk.Frame(self.stats_card)
        stats_grid.pack(fill="x", padx=2, pady=2)
        stats_grid.columnconfigure((0, 1, 2), weight=1)

        self.c_gi, self.v_gi, self.s_gi = self._stat_cell(stats_grid, 0, "GAMEINFO.GI")
        self.c_mod, self.v_mod, self.s_mod = self._stat_cell(stats_grid, 1, "ADDONS")
        self.c_bak, self.v_bak, self.s_bak = self._stat_cell(stats_grid, 2, "BACKUPS")

        self.path_card = tk.Frame(self.shell, highlightthickness=1)
        self.path_card.pack(fill="x", padx=18, pady=(0, 12))

        path_in = tk.Frame(self.path_card)
        path_in.pack(fill="x", padx=12, pady=10)

        self.lbl_path = tk.Label(path_in, text="CITADEL DIRECTORY", font=("Segoe UI Semibold", 8))
        self.lbl_path.pack(anchor="w", pady=(0, 5))

        row = tk.Frame(path_in)
        row.pack(fill="x")

        self.path_var = tk.StringVar(value=str(self.citadel_dir))
        self.entry_path = tk.Entry(row, textvariable=self.path_var, relief="flat", font=("Consolas", 9))
        self.entry_path.pack(side="left", fill="x", expand=True, ipady=7, padx=(0, 8))
        self.entry_path.bind("<Return>", lambda _e: self.on_apply_path())

        self.btn_browse = CleanButton(row, text="Browse", command=self.on_browse_path, width=82, height=32, radius=8)
        self.btn_browse.pack(side="left")

        self.actions = tk.Frame(self.shell)
        self.actions.pack(fill="x", padx=18, pady=(0, 12))

        self.btn_backup = CleanButton(self.actions, text="Create Backup", command=self.on_backup, primary=True, height=38, radius=8)
        self.btn_backup.pack(fill="x", pady=(0, 8))

        act_sub = tk.Frame(self.actions)
        act_sub.pack(fill="x")
        act_sub.columnconfigure((0, 1), weight=1, uniform="act")

        self.btn_fix = CleanButton(act_sub, text="Auto-Fix gameinfo.gi", command=self.on_fix, height=36, radius=8)
        self.btn_fix.grid(row=0, column=0, sticky="ew", padx=(0, 4))

        self.btn_restore = CleanButton(act_sub, text="Restore Selected", command=self.on_restore, height=36, radius=8)
        self.btn_restore.grid(row=0, column=1, sticky="ew", padx=(4, 0))

        self.bak_card = tk.Frame(self.shell, highlightthickness=1)
        self.bak_card.pack(fill="both", expand=True, padx=18, pady=(0, 10))

        bak_hdr = tk.Frame(self.bak_card)
        bak_hdr.pack(fill="x", padx=12, pady=(10, 6))

        self.lbl_bak_hdr = tk.Label(bak_hdr, text="SNAPSHOTS", font=("Segoe UI Semibold", 8))
        self.lbl_bak_hdr.pack(side="left")

        self.btn_open_bak = CleanButton(bak_hdr, text="Folder", command=self.on_open_backups, width=70, height=26, radius=6)
        self.btn_open_bak.pack(side="right")

        bak_wrap = tk.Frame(self.bak_card)
        bak_wrap.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.bak_list = tk.Listbox(bak_wrap, relief="flat", highlightthickness=0, font=("Consolas", 9), activestyle="none")
        self.bak_list.pack(side="left", fill="both", expand=True)

        self.bak_sb = ThinScrollbar(bak_wrap, self.bak_list)
        self.bak_sb.pack(side="right", fill="y", padx=(4, 0))
        self.bak_list.configure(yscrollcommand=self.bak_sb.set)

        self.log_card = tk.Frame(self.shell, highlightthickness=1)
        self.log_card.pack(fill="x", padx=18, pady=(0, 10))

        self.lbl_log_hdr = tk.Label(self.log_card, text="LOG", font=("Segoe UI Semibold", 8))
        self.lbl_log_hdr.pack(anchor="w", padx=12, pady=(8, 4))

        log_wrap = tk.Frame(self.log_card)
        log_wrap.pack(fill="x", padx=10, pady=(0, 10))

        self.log_text = tk.Text(log_wrap, height=4, relief="flat", highlightthickness=0, font=("Consolas", 8), wrap="word", state="disabled")
        self.log_text.pack(side="left", fill="both", expand=True)

        self.log_sb = ThinScrollbar(log_wrap, self.log_text)
        self.log_sb.pack(side="right", fill="y", padx=(4, 0))
        self.log_text.configure(yscrollcommand=self.log_sb.set)

        self.footer = tk.Frame(self.shell)
        self.footer.pack(fill="x", padx=18, pady=(0, 14))
        self.lbl_foot = tk.Label(self.footer, text="Auto-saves pre_fix & pre_restore snapshots", font=("Segoe UI", 8))
        self.lbl_foot.pack(side="left")
        self.lbl_foot_sig = tk.Label(self.footer, text="made by xam7", font=("Segoe UI Semibold", 8))
        self.lbl_foot_sig.pack(side="right")

    def _stat_cell(self, parent, col: int, title: str):
        cell = tk.Frame(parent)
        cell.grid(row=0, column=col, sticky="nsew", padx=10, pady=10)
        lbl_t = tk.Label(cell, text=title, font=("Segoe UI Semibold", 7))
        lbl_t.pack(anchor="w")
        lbl_v = tk.Label(cell, text="—", font=("Segoe UI Semibold", 13))
        lbl_v.pack(anchor="w", pady=(1, 0))
        lbl_s = tk.Label(cell, text="", font=("Segoe UI", 8))
        lbl_s.pack(anchor="w")
        cell._title_lbl = lbl_t
        return cell, lbl_v, lbl_s

    def _paint_tree(self, widget, bg):
        try:
            if isinstance(widget, tk.Frame):
                widget.configure(bg=bg)
        except Exception:
            pass
        for child in widget.winfo_children():
            if isinstance(child, (CleanButton, ThinScrollbar, tk.Entry, tk.Listbox, tk.Text)):
                continue
            self._paint_tree(child, bg)

    def apply_theme(self, name: str):
        self.theme_name = name if name in THEMES else "dark"
        p = THEMES[self.theme_name]

        self.shell.configure(bg=p["bg"])
        self._paint_tree(self.top, p["bg"])
        self._paint_tree(self.actions, p["bg"])
        self._paint_tree(self.footer, p["bg"])

        for card in (self.stats_card, self.path_card, self.bak_card, self.log_card):
            card.configure(bg=p["surface"], highlightbackground=p["border"], highlightcolor=p["border"])
            self._paint_tree(card, p["surface"])

        for cell in (self.c_gi, self.c_mod, self.c_bak):
            cell._title_lbl.configure(bg=p["surface"], fg=p["muted"])

        self.lbl_title.configure(bg=p["bg"], fg=p["text"])
        self.lbl_by.configure(bg=p["bg"], fg=p["muted"])
        self.lbl_path.configure(bg=p["surface"], fg=p["muted"])
        self.lbl_bak_hdr.configure(bg=p["surface"], fg=p["muted"])
        self.lbl_log_hdr.configure(bg=p["surface"], fg=p["muted"])
        self.lbl_foot.configure(bg=p["bg"], fg=p["muted"])
        self.lbl_foot_sig.configure(bg=p["bg"], fg=p["text"])

        self.entry_path.configure(bg=p["surface_alt"], fg=p["text"], insertbackground=p["text"])
        self.bak_list.configure(bg=p["surface_alt"], fg=p["text"], selectbackground=p["select_bg"], selectforeground=p["select_fg"])
        self.log_text.configure(bg=p["surface_alt"], fg=p["text"], insertbackground=p["text"])

        self.btn_theme.configure(text="Light" if self.theme_name == "dark" else "Dark")
        for btn in (self.btn_theme, self.btn_browse, self.btn_backup, self.btn_fix, self.btn_restore, self.btn_open_bak):
            btn.apply_theme(p)

        for sb in (self.bak_sb, self.log_sb):
            sb.apply_theme(p)

        self.refresh_stat_colors()
        apply_windows_titlebar(self.root, p)

    def refresh_stat_colors(self):
        p = THEMES[self.theme_name]
        gi_ok, _ = self.check_gameinfo_addons()
        self.v_gi.configure(bg=p["surface"], fg=p["ok"] if gi_ok else p["warn"])
        self.s_gi.configure(bg=p["surface"], fg=p["muted"])
        self.v_mod.configure(bg=p["surface"], fg=p["text"])
        self.s_mod.configure(bg=p["surface"], fg=p["muted"])
        self.v_bak.configure(bg=p["surface"], fg=p["text"])
        self.s_bak.configure(bg=p["surface"], fg=p["muted"])

    def toggle_theme(self):
        next_theme = "light" if self.theme_name == "dark" else "dark"
        self.settings["theme"] = next_theme
        save_settings(self.settings)
        self.apply_theme(next_theme)
        self.log(f"Switched to {next_theme} mode.")

    def log(self, msg: str):
        self.log_text.configure(state="normal")
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_text.insert("end", f"{ts}  {msg}\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def check_gameinfo_addons(self) -> tuple[bool, str]:
        if not self.gameinfo_path.exists():
            return False, "MISSING"
        try:
            content = self.gameinfo_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return False, "ERR"
        active = bool(re.search(r"^\s*Game\s+citadel/addons\b", content, flags=re.MULTILINE))
        return active, ("ACTIVE" if active else "RESET")

    def list_backups(self) -> list[Path]:
        if not BACKUP_ROOT.exists():
            return []
        return sorted([d for d in BACKUP_ROOT.iterdir() if d.is_dir()], reverse=True)

    def refresh_all(self):
        gi_ok, gi_label = self.check_gameinfo_addons()
        self.v_gi.configure(text=gi_label)
        self.s_gi.configure(text="ready" if self.gameinfo_path.exists() else "no file")

        vpks = list(self.addons_dir.glob("*.vpk")) if self.addons_dir.exists() else []
        mod_mb = sum(f.stat().st_size for f in vpks if f.exists()) / (1024 * 1024) if vpks else 0.0
        self.v_mod.configure(text=str(len(vpks)))
        self.s_mod.configure(text=f"{mod_mb:.0f} MB")

        self.backup_paths = self.list_backups()
        bak_mb = sum(dir_size_mb(b) for b in self.backup_paths)
        self.v_bak.configure(text=str(len(self.backup_paths)))
        self.s_bak.configure(text=f"{bak_mb:.0f} MB")

        self.bak_list.delete(0, "end")
        for b in self.backup_paths:
            vpk_n = len(list((b / "addons").glob("*.vpk"))) if (b / "addons").exists() else 0
            self.bak_list.insert("end", f"{b.name}  ·  {vpk_n} vpk")

        self.refresh_stat_colors()

    def on_browse_path(self):
        chosen = filedialog.askdirectory(title="Select Deadlock 'citadel' folder", initialdir=str(self.citadel_dir))
        if chosen:
            self.path_var.set(chosen)
            self.on_apply_path()

    def on_apply_path(self):
        candidate = Path(self.path_var.get().strip())
        if not candidate.exists():
            messagebox.showwarning("Invalid Path", "That folder does not exist.")
            return
        self.citadel_dir = candidate
        self.settings["citadel_path"] = str(candidate)
        save_settings(self.settings)
        self.refresh_all()
        self.log(f"Path updated: {candidate}")

    def create_backup(self, label: str = "backup") -> Path:
        if not self.gameinfo_path.exists():
            raise FileNotFoundError(f"gameinfo.gi not found at:\n{self.gameinfo_path}")
        stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        dest = BACKUP_ROOT / f"{label}_{stamp}"
        dest_addons = dest / "addons"
        dest_addons.mkdir(parents=True, exist_ok=True)
        shutil.copy2(self.gameinfo_path, dest / "gameinfo.gi")
        if self.addons_dir.exists():
            for vpk in self.addons_dir.glob("*.vpk"):
                shutil.copy2(vpk, dest_addons / vpk.name)
        return dest

    def on_backup(self):
        try:
            dest = self.create_backup("backup")
            self.log(f"Saved {dest.name}")
            self.refresh_all()
        except Exception as exc:
            messagebox.showerror("Backup Error", str(exc))
            self.log(f"ERR backup: {exc}")

    def on_fix(self):
        if not self.gameinfo_path.exists():
            messagebox.showerror("Missing File", "gameinfo.gi was not found.")
            return
        active, _ = self.check_gameinfo_addons()
        if active:
            self.log("gameinfo.gi already has citadel/addons.")
            return
        try:
            pre = self.create_backup("pre_fix")
            content = self.gameinfo_path.read_text(encoding="utf-8", errors="ignore")
            pattern = re.compile(r"(SearchPaths\s*\{.*?)(\n\s*\})", re.DOTALL)
            match = pattern.search(content)
            if not match:
                raise RuntimeError("Could not locate SearchPaths block.")
            updated = f"{match.group(1)}\n\t\t\tGame\t\t\t\tcitadel/addons{match.group(2)}"
            self.gameinfo_path.write_text(content[: match.start()] + updated + content[match.end() :], encoding="utf-8")
            self.log(f"Auto-fixed gameinfo.gi (pre: {pre.name})")
            self.refresh_all()
            messagebox.showinfo("Auto-Fix", "Restored 'Game citadel/addons'.")
        except Exception as exc:
            messagebox.showerror("Auto-Fix Error", str(exc))
            self.log(f"ERR fix: {exc}")

    def on_restore(self):
        sel = self.bak_list.curselection()
        if not sel:
            messagebox.showwarning("No Selection", "Select a snapshot first.")
            return
        target = self.backup_paths[sel[0]]
        if not messagebox.askyesno("Restore Snapshot", f"Restore '{target.name}'?\nA pre_restore backup will be created first."):
            return
        try:
            pre = self.create_backup("pre_restore")
            src_gi = target / "gameinfo.gi"
            if src_gi.exists():
                shutil.copy2(src_gi, self.gameinfo_path)
            src_addons = target / "addons"
            count = 0
            if src_addons.exists():
                self.addons_dir.mkdir(parents=True, exist_ok=True)
                for vpk in src_addons.glob("*.vpk"):
                    shutil.copy2(vpk, self.addons_dir / vpk.name)
                    count += 1
            self.log(f"Restored {target.name} ({count} vpk, pre: {pre.name})")
            self.refresh_all()
            messagebox.showinfo("Restore", f"Restored '{target.name}'.")
        except Exception as exc:
            messagebox.showerror("Restore Error", str(exc))
            self.log(f"ERR restore: {exc}")

    def on_open_backups(self):
        BACKUP_ROOT.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(BACKUP_ROOT))
        except Exception as exc:
            self.log(f"ERR folder: {exc}")


if __name__ == "__main__":
    enable_dpi_awareness()
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("xam7.DeadlockPatchDayBackup.1")
        except Exception:
            pass
    root = tk.Tk()
    app = DeadlockBackupApp(root)
    root.mainloop()