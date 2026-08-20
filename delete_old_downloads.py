#!/usr/bin/env python3
"""
delete_old_downloads.py

GUI tool for Windows that, at user login, asks whether to delete files in ~/Downloads
older than selected thresholds (7, 15, 40 days or a custom value). Deletion is permanent.

Usage (CLI):
  python delete_old_downloads.py [--dry-run] [--no-gui]
Options:
  --dry-run : list matched files without deleting.
  --no-gui  : run non-interactive CLI scan (requires --days <n>).
  --days N  : used with --no-gui to specify age in days.
"""

import os
import sys
import time
import argparse
import traceback
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox

APPNAME = "DeleteOldDownloads"
LOG_DIR = Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / APPNAME
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOG_DIR / "run.log"


def log(msg: str):
    ts = datetime.now().isoformat(sep=" ", timespec="seconds")
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"{ts}  {msg}\n")
    except Exception:
        pass


def get_downloads_dir() -> Path:
    return Path(os.path.expanduser("~/Downloads")).expanduser()


def find_old_files(base_dir: Path, days_thresholds: list[int], recursive: bool = True) -> list[Path]:
    now = time.time()
    thresholds = [(now - (d * 86400)) for d in days_thresholds if d > 0]
    if not thresholds:
        return []
    matched = []
    try:
        if recursive:
            for p in base_dir.rglob("*"):
                if p.is_file():
                    try:
                        mtime = p.stat().st_mtime
                    except Exception:
                        continue
                    if any(mtime < t for t in thresholds):
                        matched.append(p)
        else:
            for p in base_dir.iterdir():
                if p.is_file():
                    try:
                        mtime = p.stat().st_mtime
                    except Exception:
                        continue
                    if any(mtime < t for t in thresholds):
                        matched.append(p)
    except Exception as e:
        log(f"Error scanning files: {e}\n{traceback.format_exc()}")
    matched.sort(key=lambda p: p.stat().st_mtime)
    return matched


def human_mtime(p: Path) -> str:
    return datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M")


def confirm_and_delete(paths: list[Path], dry_run: bool = False) -> tuple[int, int]:
    deleted = 0
    errors = 0
    if dry_run:
        log(f"DRY-RUN would delete {len(paths)} files.")
        return 0, 0
    for p in paths:
        try:
            p.unlink()
            deleted += 1
        except Exception as e:
            errors += 1
            log(f"Failed to delete {p}: {e}")
    log(f"Deleted {deleted} files, {errors} errors.")
    return deleted, errors


class App(tk.Tk):
    def __init__(self, downloads_dir: Path, dry_run_cli=False):
        super().__init__()
        self.title("Delete old files in Downloads")
        self.geometry("800x520")
        self.resizable(True, True)
        self.downloads_dir = downloads_dir
        self.dry_run_cli = dry_run_cli

        self.days_7 = tk.BooleanVar(value=False)
        self.days_15 = tk.BooleanVar(value=False)
        self.days_40 = tk.BooleanVar(value=False)
        self.custom_days = tk.StringVar(value="")
        self.recursive = tk.BooleanVar(value=True)
        self.dry_run = tk.BooleanVar(value=dry_run_cli)

        self.file_list = []
        self.build_ui()
        self.scan_and_populate()

    def build_ui(self):
        frm_top = ttk.Frame(self)
        frm_top.pack(fill="x", padx=10, pady=8)

        ttk.Label(frm_top, text=f"Target: {str(self.downloads_dir)}").grid(row=0, column=0, columnspan=6, sticky="w")

        ttk.Checkbutton(frm_top, text="Older than 7 days", variable=self.days_7).grid(row=1, column=0, sticky="w", padx=(0,8))
        ttk.Checkbutton(frm_top, text="Older than 15 days", variable=self.days_15).grid(row=1, column=1, sticky="w", padx=(0,8))
        ttk.Checkbutton(frm_top, text="Older than 40 days", variable=self.days_40).grid(row=1, column=2, sticky="w", padx=(0,8))
        ttk.Label(frm_top, text="Custom days:").grid(row=1, column=3, sticky="e")
        ttk.Entry(frm_top, width=6, textvariable=self.custom_days).grid(row=1, column=4, sticky="w", padx=(4,8))
        ttk.Checkbutton(frm_top, text="Recursive", variable=self.recursive).grid(row=1, column=5, sticky="w")

        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill="x", padx=10)
        ttk.Button(btn_frame, text="Refresh list", command=self.scan_and_populate).pack(side="left")
        ttk.Button(btn_frame, text="Select All", command=self.select_all).pack(side="left", padx=6)
        ttk.Button(btn_frame, text="Deselect All", command=self.deselect_all).pack(side="left")
        ttk.Checkbutton(btn_frame, text="Dry-run (no deletes)", variable=self.dry_run).pack(side="right")

        list_frame = ttk.Frame(self)
        list_frame.pack(fill="both", expand=True, padx=10, pady=8)

        self.lb = tk.Listbox(list_frame, selectmode="extended")
        self.lb.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.lb.yview)
        scrollbar.pack(side="right", fill="y")
        self.lb.config(yscrollcommand=scrollbar.set)

        bottom = ttk.Frame(self)
        bottom.pack(fill="x", padx=10, pady=(0,10))
        self.count_label = ttk.Label(bottom, text="0 files")
        self.count_label.pack(side="left")

        ttk.Button(bottom, text="Delete selected", command=self.on_delete).pack(side="right")
        ttk.Button(bottom, text="Open log", command=self.open_log).pack(side="right", padx=6)

    def parse_thresholds(self):
        ds = []
        if self.days_7.get():
            ds.append(7)
        if self.days_15.get():
            ds.append(15)
        if self.days_40.get():
            ds.append(40)
        try:
            if self.custom_days.get().strip():
                val = int(self.custom_days.get().strip())
                if val > 0:
                    ds.append(val)
        except Exception:
            messagebox.showwarning("Invalid input", "Custom days must be a positive integer.")
        ds = sorted(set(ds))
        return ds

    def scan_and_populate(self):
        days = self.parse_thresholds()
        if not days:
            days = [7]
            self.days_7.set(True)
        self.lb.delete(0, tk.END)
        self.file_list = find_old_files(self.downloads_dir, days, recursive=self.recursive.get())
        for p in self.file_list:
            display = f"{human_mtime(p)}  {p.name}  —  {p}"
            self.lb.insert(tk.END, display)
        self.count_label.config(text=f"{len(self.file_list)} files")
        log(f"Scanned with thresholds {days}, found {len(self.file_list)} files.")

    def select_all(self):
        if not self.file_list:
            return
        self.lb.select_set(0, tk.END)

    def deselect_all(self):
        self.lb.select_clear(0, tk.END)

    def on_delete(self):
        sel = list(self.lb.curselection())
        if not sel:
            messagebox.showinfo("No selection", "No files selected to delete.")
            return
        selected_paths = [self.file_list[i] for i in sel]
        count = len(selected_paths)
        if self.dry_run.get():
            txt = "\n".join(str(p) for p in selected_paths[:1000])
            messagebox.showinfo("Dry-run", f"DRY-RUN: {count} files would be deleted.\n\nFirst items:\n{txt[:4000]}")
            log(f"DRY-RUN selected {count} files.")
            return

        answer = messagebox.askyesno(
            "Confirm permanent delete",
            f"Delete {count} files permanently? This cannot be undone.\n\nProceed?"
        )
        if not answer:
            return
        deleted, errors = confirm_and_delete(selected_paths, dry_run=False)
        messagebox.showinfo("Result", f"Deleted: {deleted}\nErrors: {errors}")
        self.scan_and_populate()

    def open_log(self):
        try:
            os.startfile(str(LOG_FILE))
        except Exception as e:
            messagebox.showerror("Open log", f"Cannot open log: {e}")


def run_cli_noninteractive(downloads_dir: Path, days: int, recursive: bool, dry_run: bool):
    thresholds = [days]
    log(f"Non-interactive CLI run thresholds={thresholds}, recursive={recursive}, dry_run={dry_run}")
    files = find_old_files(downloads_dir, thresholds, recursive=recursive)
    print(f"Found {len(files)} files older than {days} days in {downloads_dir}")
    for p in files:
        print(f"{human_mtime(p)} {p}")
    if dry_run:
        print("Dry-run: no files deleted.")
        return
    if files:
        confirm = input(f"Delete {len(files)} files permanently? Type YES to confirm: ")
        if confirm.strip() == "YES":
            deleted, errors = confirm_and_delete(files, dry_run=False)
            print(f"Deleted: {deleted}, errors: {errors}")
        else:
            print("Cancelled.")


def main():
    parser = argparse.ArgumentParser(description="Delete old files in Downloads")
    parser.add_argument("--dry-run", action="store_true", help="List files without deleting")
    parser.add_argument("--no-gui", action="store_true", help="Run non-interactive CLI mode")
    parser.add_argument("--days", type=int, help="Days threshold for --no-gui")
    parser.add_argument("--no-recursive", action="store_true", help="Do not scan subfolders")
    args = parser.parse_args()

    downloads_dir = get_downloads_dir()
    if not downloads_dir.exists():
        print(f"Downloads folder not found at {downloads_dir}")
        sys.exit(1)

    if args.no_gui:
        if not args.days:
            print("When using --no-gui you must provide --days N")
            sys.exit(2)
        run_cli_noninteractive(downloads_dir, args.days, recursive=not args.no_recursive, dry_run=args.dry_run)
        return

    try:
        app = App(downloads_dir, dry_run_cli=args.dry_run)
        app.mainloop()
    except Exception as e:
        log(f"Unhandled exception: {e}\n{traceback.format_exc()}")
        print("Fatal error:", e)
        sys.exit(3)


if __name__ == "__main__":
    main()
