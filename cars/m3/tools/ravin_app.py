#!/usr/bin/env python3
"""
Ravin M3 — one window for the schematic and the configuration tools.

    python3 tools/ravin_app.py

Or double-click `Ravin M3.cmd` in this folder.

Pick an archive, tick what you want, press Build. The pages are written to
docs/ and schematic/ exactly as the command line writes them, then opened in
your browser. Compare mode takes two archives and reports what moved — the
tracked configuration against one you have just exported off the device.

This file deliberately contains no knowledge of the car and no decoding. It
runs `schematic/build.py`, `tools/aim_audit.py` and `tools/aim_diff.py` as
subprocesses and shows you their output, so anything it can do you can also do
from a terminal, and a bug in the window cannot produce a wrong report.

Needs nothing beyond a stock Python 3 — tkinter ships with the python.org
Windows installer.
"""
import json
import pathlib
import queue
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
SOURCE = REPO / "source"
DOCS = REPO / "docs"
SCHEMATIC = REPO / "schematic"

ARCHIVE_TYPES = [("AiM configuration", "*.zconf2 *.zconfig"), ("All files", "*.*")]
ICON = HERE / "ravin.ico"

IDLE_HINT = """  Pick an archive above, tick what you want, and press Build.

  The exact command line and everything the tools print appears here, so
  anything this window does you can also do from a terminal.
"""


def brand(root):
    """Title-bar and taskbar icon. Cosmetic — never worth failing to start over."""
    for call in (lambda: root.iconbitmap(default=str(ICON)),   # this and future windows
                 lambda: root.iconbitmap(str(ICON))):          # this window explicitly
        try:
            call()
        except Exception:
            pass
    if sys.platform == "win32":
        # Without an explicit AppUserModelID, Windows groups the window under
        # the generic Python taskbar entry and shows its icon instead of ours.
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("RavinM3.Tools")
        except Exception:
            pass


def archives():
    """Every AiM archive in source/: the one car.json names as the PDM's
    current file first, then the rest newest first. File times alone are not
    enough — a fresh clone stamps every file with the checkout time."""
    found = [p for pat in ("*.zconf2", "*.zconfig") for p in SOURCE.glob(pat)]
    found.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    try:
        current = json.loads((REPO / "car.json").read_text(encoding="utf-8")
                             )["devices"]["pdm"]["file"]
    except (OSError, ValueError, KeyError):
        return found
    return sorted(found, key=lambda p: p.name != current)


class App(ttk.Frame):
    def __init__(self, root):
        super().__init__(root, padding=12)
        self.grid(sticky="nsew")
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)

        self.q = queue.Queue()
        self.running = False
        self.produced = []

        self._build_source()
        self._build_actions()
        self._build_log()
        self._pump()

    # ---------------------------------------------------------------- widgets
    def _build_source(self):
        f = ttk.LabelFrame(self, text="Configuration", padding=10)
        f.grid(row=0, column=0, sticky="ew")
        f.columnconfigure(1, weight=1)

        found = archives()
        self.primary = tk.StringVar(value=str(found[0]) if found else "")
        ttk.Label(f, text="Archive").grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.combo = ttk.Combobox(f, textvariable=self.primary,
                                  values=[str(p) for p in found], width=64)
        self.combo.grid(row=0, column=1, sticky="ew")
        ttk.Button(f, text="Browse…", command=self._browse_primary
                   ).grid(row=0, column=2, padx=(8, 0))

        self.compare = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text="Compare against a second archive",
                        variable=self.compare, command=self._toggle_compare
                        ).grid(row=1, column=1, sticky="w", pady=(8, 0))

        self.secondary = tk.StringVar()
        self.lbl_b = ttk.Label(f, text="Against")
        self.combo_b = ttk.Combobox(f, textvariable=self.secondary,
                                    values=[str(p) for p in found], width=64)
        self.btn_b = ttk.Button(f, text="Browse…", command=self._browse_secondary)
        self.lbl_b.grid(row=2, column=0, sticky="w", padx=(0, 8), pady=(6, 0))
        self.combo_b.grid(row=2, column=1, sticky="ew", pady=(6, 0))
        self.btn_b.grid(row=2, column=2, padx=(8, 0), pady=(6, 0))
        self._toggle_compare()

        if not found:
            ttk.Label(f, text="No archives found in source/ — use Browse.",
                      foreground="#b06000").grid(row=3, column=1, sticky="w", pady=(6, 0))

    def _build_actions(self):
        f = ttk.LabelFrame(self, text="Build", padding=10)
        f.grid(row=1, column=0, sticky="ew", pady=(10, 0))

        self.do_audit = tk.BooleanVar(value=True)
        self.do_schematic = tk.BooleanVar(value=False)
        self.do_open = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text="Configuration audit  →  docs/04-config-audit.md + .html",
                        variable=self.do_audit).grid(row=0, column=0, sticky="w")
        ttk.Checkbutton(f, text="Pinout schematic  →  schematic/ravin_m3_pinout_schematic.html",
                        variable=self.do_schematic).grid(row=1, column=0, sticky="w")
        ttk.Checkbutton(f, text="Open the pages when finished",
                        variable=self.do_open).grid(row=2, column=0, sticky="w", pady=(6, 0))

        bar = ttk.Frame(self)
        bar.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        self.btn_build = ttk.Button(bar, text="Build", command=self._run)
        self.btn_build.pack(side="left")
        ttk.Button(bar, text="Open docs folder",
                   command=lambda: self._open(DOCS)).pack(side="left", padx=(8, 0))
        self.status = ttk.Label(bar, text="ready", foreground="#666")
        self.status.pack(side="right")

    def _build_log(self):
        f = ttk.LabelFrame(self, text="Output", padding=6)
        f.grid(row=3, column=0, sticky="nsew", pady=(10, 0))
        f.columnconfigure(0, weight=1)
        f.rowconfigure(0, weight=1)
        self.log = tk.Text(f, height=18, wrap="none", font=("Consolas", 9),
                           background="#111", foreground="#ddd", insertbackground="#ddd")
        self.log.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(f, orient="vertical", command=self.log.yview)
        sb.grid(row=0, column=1, sticky="ns")
        sbx = ttk.Scrollbar(f, orient="horizontal", command=self.log.xview)
        sbx.grid(row=1, column=0, sticky="ew")
        self.log.configure(yscrollcommand=sb.set, xscrollcommand=sbx.set)
        for tag, colour in (("err", "#ff8a80"), ("ok", "#a5d6a7"), ("cmd", "#82b1ff"),
                            ("hint", "#6a6a66")):
            self.log.tag_configure(tag, foreground=colour)
        self._write(IDLE_HINT, "hint")
        self.log.configure(state="disabled")

    # ---------------------------------------------------------------- helpers
    def _toggle_compare(self):
        state = "normal" if self.compare.get() else "disabled"
        for w in (self.combo_b, self.btn_b):
            w.configure(state=state)
        self.lbl_b.configure(foreground="" if self.compare.get() else "#999")

    def _browse_primary(self):
        p = filedialog.askopenfilename(title="Choose an AiM configuration",
                                       initialdir=str(SOURCE if SOURCE.exists() else REPO),
                                       filetypes=ARCHIVE_TYPES)
        if p:
            self.primary.set(p)

    def _browse_secondary(self):
        p = filedialog.askopenfilename(title="Choose the archive to compare against",
                                       initialdir=str(SOURCE if SOURCE.exists() else REPO),
                                       filetypes=ARCHIVE_TYPES)
        if p:
            self.secondary.set(p)

    def _write(self, text, tag=None):
        self.log.configure(state="normal")
        self.log.insert("end", text, tag or ())
        self.log.see("end")
        self.log.configure(state="disabled")

    def _open(self, path):
        path = pathlib.Path(path)
        if not path.exists():
            messagebox.showinfo("Not built yet", f"{path} does not exist.")
            return
        webbrowser.open(path.as_uri())

    # -------------------------------------------------------------- execution
    def _run(self):
        if self.running:
            return
        a = self.primary.get().strip()
        if not a or not pathlib.Path(a).exists():
            messagebox.showwarning("No archive", "Choose a configuration archive first.")
            return
        b = self.secondary.get().strip()
        if self.compare.get() and (not b or not pathlib.Path(b).exists()):
            messagebox.showwarning("No second archive",
                                   "Compare is ticked — choose the archive to compare against.")
            return
        if not (self.do_audit.get() or self.do_schematic.get() or self.compare.get()):
            messagebox.showwarning("Nothing to do", "Tick at least one thing to build.")
            return

        jobs = []
        if self.do_schematic.get():
            jobs.append(("Schematic", [sys.executable, str(SCHEMATIC / "build.py")],
                         SCHEMATIC / "ravin_m3_pinout_schematic.html"))
        if self.do_audit.get():
            jobs.append(("Audit", [sys.executable, str(HERE / "aim_audit.py"), a,
                                   "--quiet",
                                   "--md", str(DOCS / "04-config-audit.md"),
                                   "--html", str(DOCS / "04-config-audit.html")],
                         DOCS / "04-config-audit.html"))
        if self.compare.get():
            jobs.append(("Comparison", [sys.executable, str(HERE / "aim_diff.py"), a, b,
                                        "--quiet",
                                        "--md", str(DOCS / "05-config-diff.md"),
                                        "--html", str(DOCS / "05-config-diff.html")],
                         DOCS / "05-config-diff.html"))

        self.running = True
        self.produced = []
        self.btn_build.configure(state="disabled")
        self.status.configure(text="working…", foreground="#b06000")
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        threading.Thread(target=self._worker, args=(jobs,), daemon=True).start()

    def _worker(self, jobs):
        failed = 0
        for name, cmd, artefact in jobs:
            self.q.put(("line", f'── {name}\n', "cmd"))
            self.q.put(("line", "   " + " ".join(_quote(c) for c in cmd) + "\n\n", None))
            try:
                r = subprocess.run(cmd, cwd=str(REPO), capture_output=True,
                                   text=True, encoding="utf-8", errors="replace")
            except OSError as exc:
                self.q.put(("line", f"   could not start: {exc}\n\n", "err"))
                failed += 1
                continue
            for stream in (r.stdout, r.stderr):
                if stream:
                    self.q.put(("line", stream if stream.endswith("\n") else stream + "\n",
                                None if r.returncode == 0 else "err"))
            if r.returncode == 0:
                self.q.put(("line", f"   {name} ok\n\n", "ok"))
                self.q.put(("artefact", artefact, None))
            else:
                self.q.put(("line", f"   {name} failed (exit {r.returncode})\n\n", "err"))
                failed += 1
        self.q.put(("done", failed, None))

    def _pump(self):
        try:
            while True:
                kind, payload, tag = self.q.get_nowait()
                if kind == "line":
                    self._write(payload, tag)
                elif kind == "artefact":
                    self.produced.append(payload)
                elif kind == "done":
                    self._finish(payload)
        except queue.Empty:
            pass
        self.after(80, self._pump)

    def _finish(self, failed):
        self.running = False
        self.btn_build.configure(state="normal")
        if failed:
            self.status.configure(text=f"{failed} failed", foreground="#c62828")
            return
        self.status.configure(text="done", foreground="#2e7d32")
        if self.do_open.get():
            for p in self.produced:
                if pathlib.Path(p).exists():
                    webbrowser.open(pathlib.Path(p).as_uri())


def _quote(s):
    return f'"{s}"' if " " in str(s) else str(s)


def main():
    root = tk.Tk()
    root.title("Ravin M3 — configuration tools")
    root.minsize(820, 620)
    brand(root)
    try:
        ttk.Style().theme_use("vista")
    except tk.TclError:
        pass
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
