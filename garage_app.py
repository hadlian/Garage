#!/usr/bin/env python3
"""garage — one window over the whole repo.

    python3 garage_app.py

Or double-click `Garage.cmd` beside it.

Pick a car at the top; every tab acts on it. Add an export or a log, build the
pages, compare a log against the tune the car runs, diff a fresh export against
the tracked one, publish. The pages open in your browser from here, and the
library page is one button away.

This file contains no knowledge of any car, no decoding and no policy. Every
action runs `garage.py` as a subprocess and streams its output into the log
pane with the exact command line above it, so anything this window does you
can also do from a terminal — and a bug in the window cannot produce a wrong
page or a wrong report. That is the same rule cars/m3/tools/ravin_app.py was
written to, for the same reason.

The one thing it reads directly is which cars, devices and logs exist, to fill
the menus: car.json and logs/index.json, read-only. A mistake there can only
offer you the wrong choice, never produce a wrong result — what actually ran
is on screen.

Needs nothing beyond a stock Python 3 — tkinter ships with the python.org
Windows installer.
"""
import json
import os
import pathlib
import queue
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

ROOT = pathlib.Path(__file__).resolve().parent
GARAGE = ROOT / "garage.py"
PY = sys.executable

sys.path.insert(0, str(ROOT))
import parsers                                                   # noqa: E402

# The file pickers are DERIVED from the registry, never listed by hand.
#
# LOG_TYPES was written out as ".ld" and stayed that way after add-log learned
# to read an .xrk, so the window could not offer a file the CLI behind it
# accepts — and CONFIG_TYPES had gone stale the same way, missing .xc1. That is
# the exact drift parsers.LOG_FORMATS was added to stop, reappearing one layer
# up because this file did not ask. A format added to the registry now reaches
# both pickers without anyone remembering to come here.


def _types(label, formats):
    exts = sorted({e for f in formats for e in parsers.REGISTRY[f]["ext"]})
    return [(label, " ".join("*" + e for e in exts)), ("All files", "*.*")]


CONFIG_TYPES = _types("Device configurations",
                      [f for f in parsers.REGISTRY
                       if f not in parsers.LOG_FORMATS])
LOG_TYPES = _types("Log files", parsers.LOG_FORMATS)
COMMON_ROLES = ("pdm", "ecu", "dash", "harness")

IDLE_HINT = """  Pick a car above, choose a tab, and press its button.

  The exact command line and everything garage.py prints appears here, so
  anything this window does you can also do from a terminal.
"""


# ------------------------------------------------------------ command building
# Pure: these take the fields and return an argv. Kept apart from the widgets
# so what the window will run can be tested without opening a window.

def argv(*args):
    return [PY, str(GARAGE), *[str(a) for a in args]]


def argv_build(car=None, check=False, date=""):
    a = argv("build", car if car else "--all")
    if check:
        a.append("--check")
    if date.strip():
        a += ["--date", date.strip()]
    return a


def argv_new(car_id, name):
    if not car_id.strip() or not name.strip():
        raise ValueError("a new car needs an id and a name")
    return argv("new", car_id.strip(), "--name", name.strip())


def argv_add_source(car, path, role, name="", mode=""):
    if not path.strip():
        raise ValueError("choose the exported configuration file")
    if not role.strip():
        raise ValueError("say which device this is — pdm, ecu, dash, ...")
    a = argv("add-source", car, path.strip(), "--device", role.strip())
    if name.strip():
        a += ["--name", name.strip()]
    if mode == "current":
        a.append("--as-current")
    elif mode == "sibling":
        a.append("--sibling")
    return a


def argv_add_log(car, path):
    if not path.strip():
        raise ValueError("choose the .ld log to catalog")
    return argv("add-log", car, path.strip())


def argv_compare(car, logs=(), min_n=25):
    return argv("compare", car, *logs, "--min-n", int(min_n))


def argv_diff(car, path):
    if not path.strip():
        raise ValueError("choose the freshly exported configuration to compare")
    return argv("diff", car, path.strip())


def argv_publish(to=""):
    a = argv("publish")
    if to.strip():
        a += ["--to", to.strip()]
    return a


def quote(s):
    s = str(s)
    return f'"{s}"' if " " in s else s


# ----------------------------------------------------------------- discovery
def cars():
    return sorted((p.parent.name for p in (ROOT / "cars").glob("*/car.json")))


def manifest(car):
    try:
        return json.loads((ROOT / "cars" / car / "car.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def catalog(car):
    f = ROOT / "cars" / car / "logs" / "index.json"
    try:
        return json.loads(f.read_text(encoding="utf-8")).get("logs", [])
    except (OSError, ValueError):
        return []


def pages(car):
    """Every page this car has on disk, label -> path, in reading order."""
    car_dir = ROOT / "cars" / car
    found = []
    for pat, label in (("schematic/*.html", "schematic"),
                       ("ecu/*.html", "ECU resources"),
                       ("docs/html/index.html", "docs")):
        for f in sorted(car_dir.glob(pat)):
            found.append((label, f))
    seen = {f for _, f in found}
    for f in sorted(car_dir.glob("docs/*.html")):
        if f not in seen:
            found.append((f.stem, f))
    return found


class App(ttk.Frame):
    def __init__(self, root):
        super().__init__(root, padding=10)
        self.grid(sticky="nsew")
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        self.q = queue.Queue()
        self.running = False

        self._build_top()
        self._build_tabs()
        self._build_log()
        self._pump()
        self._on_car_change()

    # ---------------------------------------------------------------- widgets
    def _build_top(self):
        f = ttk.Frame(self)
        f.grid(row=0, column=0, sticky="ew")
        f.columnconfigure(1, weight=1)

        ttk.Label(f, text="Car").grid(row=0, column=0, padx=(0, 8))
        found = cars()
        self.car = tk.StringVar(value=found[0] if found else "")
        self.car_combo = ttk.Combobox(f, textvariable=self.car, values=found,
                                      state="readonly", width=18)
        self.car_combo.grid(row=0, column=1, sticky="w")
        self.car_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_car_change())

        ttk.Button(f, text="Rescan", command=self._rescan).grid(row=0, column=2, padx=6)
        ttk.Button(f, text="Open library", command=self._open_index
                   ).grid(row=0, column=3)
        self.summary = ttk.Label(f, text="", foreground="#666")
        self.summary.grid(row=1, column=1, columnspan=3, sticky="w", pady=(6, 0))

    def _build_tabs(self):
        nb = ttk.Notebook(self)
        nb.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        self._tab_build(nb)
        self._tab_add(nb)
        self._tab_logs(nb)
        self._tab_tools(nb)

    def _tab_build(self, nb):
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="Build & pages")
        f.columnconfigure(2, weight=1)

        self.check = tk.BooleanVar(value=False)
        self.date = tk.StringVar()
        ttk.Button(f, text="Build this car",
                   command=lambda: self._go(argv_build(self.car.get(),
                                                       self.check.get(),
                                                       self.date.get()))
                   ).grid(row=0, column=0, sticky="w")
        ttk.Button(f, text="Build every car",
                   command=lambda: self._go(argv_build(None, self.check.get(),
                                                       self.date.get()))
                   ).grid(row=0, column=1, sticky="w", padx=6)
        ttk.Checkbutton(f, text="--check (fail if the rebuild changes anything)",
                        variable=self.check).grid(row=1, column=0, columnspan=3,
                                                  sticky="w", pady=(8, 0))
        ttk.Label(f, text="Date stamp").grid(row=2, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(f, textvariable=self.date, width=16).grid(row=2, column=1,
                                                            sticky="w", pady=(8, 0))
        ttk.Label(f, text='blank keeps each page\'s own date — a rebuild is then '
                          'only a change when an input changed',
                  foreground="#666").grid(row=2, column=2, sticky="w", padx=(8, 0),
                                          pady=(8, 0))

        ttk.Separator(f, orient="horizontal").grid(row=3, column=0, columnspan=3,
                                                   sticky="ew", pady=10)
        ttk.Label(f, text="Pages").grid(row=4, column=0, sticky="nw")
        self.pages_box = tk.Listbox(f, height=5, exportselection=False)
        self.pages_box.grid(row=4, column=1, columnspan=2, sticky="ew")
        self.pages_box.bind("<Double-Button-1>", lambda _e: self._open_page())
        bar = ttk.Frame(f)
        bar.grid(row=5, column=1, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Button(bar, text="Open selected", command=self._open_page).pack(side="left")
        ttk.Button(bar, text="Status", command=lambda: self._go(argv("status"))
                   ).pack(side="left", padx=6)
        ttk.Button(bar, text="Run all tests", command=lambda: self._go(argv("test"))
                   ).pack(side="left")

    def _tab_add(self, nb):
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="Add a config")
        f.columnconfigure(1, weight=1)

        ttk.Label(f, text="File").grid(row=0, column=0, sticky="w")
        self.src = tk.StringVar()
        ttk.Entry(f, textvariable=self.src).grid(row=0, column=1, sticky="ew")
        ttk.Button(f, text="Browse…",
                   command=lambda: self._pick(self.src, "Choose an exported configuration",
                                              CONFIG_TYPES)).grid(row=0, column=2, padx=(6, 0))

        ttk.Label(f, text="Device").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.role = tk.StringVar()
        self.role_combo = ttk.Combobox(f, textvariable=self.role, width=18)
        self.role_combo.grid(row=1, column=1, sticky="w", pady=(8, 0))
        self.role_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_role_change())
        self.role_combo.bind("<KeyRelease>", lambda _e: self._on_role_change())

        ttk.Label(f, text="Name").grid(row=2, column=0, sticky="w", pady=(8, 0))
        self.dev_name = tk.StringVar()
        ttk.Entry(f, textvariable=self.dev_name, width=32).grid(row=2, column=1,
                                                                sticky="w", pady=(8, 0))
        ttk.Label(f, text="for a new device, e.g. “MoTeC M800”", foreground="#666"
                  ).grid(row=2, column=2, sticky="w", padx=(6, 0), pady=(8, 0))

        self.mode = tk.StringVar(value="new")
        box = ttk.LabelFrame(f, text="What this export is", padding=8)
        box.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        self.rb_new = ttk.Radiobutton(box, text="A device the manifest does not name yet",
                                      variable=self.mode, value="new")
        self.rb_cur = ttk.Radiobutton(
            box, text="The car now runs on it — repoint car.json "
                      "(say the date it reached the device in the commit)",
            variable=self.mode, value="current")
        self.rb_sib = ttk.Radiobutton(box, text="File it beside the device's other exports",
                                      variable=self.mode, value="sibling")
        for i, rb in enumerate((self.rb_new, self.rb_cur, self.rb_sib)):
            rb.grid(row=i, column=0, sticky="w")

        ttk.Button(f, text="Add config", command=self._add_source
                   ).grid(row=4, column=0, sticky="w", pady=(10, 0))
        ttk.Label(f, text="validated by parsing before car.json may name it; "
                          "nothing is overwritten", foreground="#666"
                  ).grid(row=4, column=1, columnspan=2, sticky="w", pady=(10, 0))

        ttk.Separator(f, orient="horizontal").grid(row=5, column=0, columnspan=3,
                                                   sticky="ew", pady=12)
        nf = ttk.LabelFrame(f, text="A car that is not here yet", padding=8)
        nf.grid(row=6, column=0, columnspan=3, sticky="ew")
        nf.columnconfigure(3, weight=1)
        ttk.Label(nf, text="Id").grid(row=0, column=0, sticky="w")
        self.new_id = tk.StringVar()
        ttk.Entry(nf, textvariable=self.new_id, width=12).grid(row=0, column=1, padx=(6, 12))
        ttk.Label(nf, text="Name").grid(row=0, column=2, sticky="w")
        self.new_name = tk.StringVar()
        ttk.Entry(nf, textvariable=self.new_name, width=28).grid(row=0, column=3,
                                                                 sticky="w", padx=6)
        ttk.Button(nf, text="Scaffold", command=self._new_car).grid(row=0, column=4)
        ttk.Label(nf, text="folder and tag prefix (e90), then its display name; "
                          "no devices are guessed", foreground="#666"
                  ).grid(row=1, column=1, columnspan=4, sticky="w", pady=(4, 0))

    def _tab_logs(self, nb):
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="Run data")
        f.columnconfigure(1, weight=1)

        ttk.Label(f, text="Log").grid(row=0, column=0, sticky="w")
        self.log_src = tk.StringVar()
        ttk.Entry(f, textvariable=self.log_src).grid(row=0, column=1, sticky="ew")
        ttk.Button(f, text="Browse…",
                   command=lambda: self._pick(self.log_src, "Choose a MoTeC .ld log",
                                              LOG_TYPES)).grid(row=0, column=2, padx=(6, 0))
        ttk.Button(f, text="Catalog it", command=self._add_log
                   ).grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Label(f, text="the data stays on this machine; logs/index.json travels",
                  foreground="#666").grid(row=1, column=1, columnspan=2, sticky="w",
                                          pady=(8, 0))

        ttk.Separator(f, orient="horizontal").grid(row=2, column=0, columnspan=3,
                                                   sticky="ew", pady=12)
        ttk.Label(f, text="Cataloged").grid(row=3, column=0, sticky="nw")
        self.logs_box = tk.Listbox(f, height=6, selectmode="extended",
                                   exportselection=False)
        self.logs_box.grid(row=3, column=1, columnspan=2, sticky="ew")
        ttk.Label(f, text="select none to use the newest", foreground="#666"
                  ).grid(row=4, column=1, sticky="w", pady=(4, 0))

        bar = ttk.Frame(f)
        bar.grid(row=5, column=0, columnspan=3, sticky="w", pady=(10, 0))
        ttk.Button(bar, text="Compare against the tune the car runs",
                   command=self._compare).pack(side="left")
        ttk.Label(bar, text="   min samples per cell").pack(side="left")
        self.min_n = tk.StringVar(value="25")
        ttk.Spinbox(bar, from_=1, to=999, textvariable=self.min_n, width=6
                    ).pack(side="left", padx=6)

    def _tab_tools(self, nb):
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="Diff & publish")
        f.columnconfigure(1, weight=1)

        ttk.Label(f, text="Fresh export").grid(row=0, column=0, sticky="w")
        self.diff_src = tk.StringVar()
        ttk.Entry(f, textvariable=self.diff_src).grid(row=0, column=1, sticky="ew")
        ttk.Button(f, text="Browse…",
                   command=lambda: self._pick(self.diff_src,
                                              "Choose the freshly exported configuration",
                                              CONFIG_TYPES)).grid(row=0, column=2, padx=(6, 0))
        ttk.Button(f, text="Diff against the tracked config", command=self._diff
                   ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Label(f, text="what is on the device that is not in the tracked file",
                  foreground="#666").grid(row=2, column=0, columnspan=3, sticky="w")

        ttk.Separator(f, orient="horizontal").grid(row=3, column=0, columnspan=3,
                                                   sticky="ew", pady=12)
        ttk.Button(f, text="Publish the pages", command=self._publish
                   ).grid(row=4, column=0, sticky="w")
        ttk.Label(f, text="refuses a dirty tree, re-proves the rebuild, then stages "
                          "generated pages only —\nsources, data and run data never leave",
                  foreground="#666").grid(row=4, column=1, columnspan=2, sticky="w",
                                          padx=(8, 0))

    def _build_log(self):
        f = ttk.LabelFrame(self, text="Output", padding=6)
        f.grid(row=2, column=0, sticky="nsew", pady=(10, 0))
        f.columnconfigure(0, weight=1)
        f.rowconfigure(0, weight=1)
        self.log = tk.Text(f, height=16, wrap="none", font=("Consolas", 9),
                           background="#111", foreground="#ddd", insertbackground="#ddd")
        self.log.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(f, orient="vertical", command=self.log.yview)
        sb.grid(row=0, column=1, sticky="ns")
        sbx = ttk.Scrollbar(f, orient="horizontal", command=self.log.xview)
        sbx.grid(row=1, column=0, sticky="ew")
        self.log.configure(yscrollcommand=sb.set, xscrollcommand=sbx.set)
        for tag, colour in (("err", "#ff8a80"), ("ok", "#a5d6a7"),
                            ("cmd", "#82b1ff"), ("hint", "#6a6a66")):
            self.log.tag_configure(tag, foreground=colour)
        self._write(IDLE_HINT, "hint")
        self.log.configure(state="disabled")

        bar = ttk.Frame(self)
        bar.grid(row=3, column=0, sticky="ew", pady=(6, 0))
        ttk.Button(bar, text="Clear", command=self._clear).pack(side="left")
        self.status = ttk.Label(bar, text="ready", foreground="#666")
        self.status.pack(side="right")

    # ---------------------------------------------------------------- helpers
    def _rescan(self):
        found = cars()
        self.car_combo.configure(values=found)
        if self.car.get() not in found:
            self.car.set(found[0] if found else "")
        self._on_car_change()

    def _on_car_change(self):
        car = self.car.get()
        m = manifest(car) if car else {}
        devices = m.get("devices", {})
        logs = catalog(car) if car else []
        self.summary.configure(
            text=f'{m.get("car", "no car selected")} — {len(devices)} device(s), '
                 f'{len(logs)} log(s) cataloged' if car else "no cars in this repo yet")

        roles = sorted(devices)
        self.role_combo.configure(values=roles + [r for r in COMMON_ROLES
                                                  if r not in roles])
        self.pages_box.delete(0, "end")
        for label, f in pages(car) if car else []:
            self.pages_box.insert("end", f"{label}  —  {f.relative_to(ROOT).as_posix()}")
        self.logs_box.delete(0, "end")
        for e in logs:
            local = "" if (ROOT / "cars" / car / "logs" / e["file"]).exists() \
                else "   (not on this machine)"
            self.logs_box.insert("end", f'{e["file"]}   {e.get("date", "")}{local}')
        self._on_role_change()

    def _on_role_change(self):
        """The manifest decides which choices are real: a role it already names
        cannot be a first export, and one it does not cannot be anything else."""
        devices = manifest(self.car.get()).get("devices", {})
        known = self.role.get().strip() in devices
        self.rb_new.configure(state="disabled" if known else "normal")
        for rb in (self.rb_cur, self.rb_sib):
            rb.configure(state="normal" if known else "disabled")
        if known and self.mode.get() == "new":
            self.mode.set("current")
        elif not known:
            self.mode.set("new")

    def _pick(self, var, title, types):
        p = filedialog.askopenfilename(title=title, filetypes=types,
                                       initialdir=str(pathlib.Path.home()))
        if p:
            var.set(p)

    def _write(self, text, tag=None):
        self.log.configure(state="normal")
        self.log.insert("end", text, tag or ())
        self.log.see("end")
        self.log.configure(state="disabled")

    def _clear(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def _open_index(self):
        idx = ROOT / "index.html"
        if not idx.exists():
            messagebox.showinfo("Not built yet",
                                "index.html does not exist — build a car first.")
            return
        webbrowser.open(idx.as_uri())

    def _open_page(self):
        sel = self.pages_box.curselection()
        if not sel:
            messagebox.showinfo("Nothing selected", "Pick a page in the list first.")
            return
        rel = self.pages_box.get(sel[0]).split("—", 1)[1].strip()
        p = ROOT / rel
        if p.exists():
            webbrowser.open(p.as_uri())

    def _need_car(self):
        if not self.car.get():
            messagebox.showwarning("No car", "There is no car selected.")
            return False
        return True

    # --------------------------------------------------------------- actions
    def _guarded(self, make):
        """Build an argv, turning a missing field into a dialog rather than a
        traceback, then run it."""
        try:
            a = make()
        except ValueError as e:
            messagebox.showwarning("Not enough to go on", str(e))
            return
        self._go(a)

    def _add_source(self):
        if self._need_car():
            self._guarded(lambda: argv_add_source(
                self.car.get(), self.src.get(), self.role.get(),
                self.dev_name.get(), self.mode.get()))

    def _new_car(self):
        self._guarded(lambda: argv_new(self.new_id.get(), self.new_name.get()))

    def _add_log(self):
        if self._need_car():
            self._guarded(lambda: argv_add_log(self.car.get(), self.log_src.get()))

    def _compare(self):
        if not self._need_car():
            return
        chosen = [self.logs_box.get(i).split()[0] for i in self.logs_box.curselection()]
        self._go(argv_compare(self.car.get(), chosen, self.min_n.get() or 25))

    def _diff(self):
        if self._need_car():
            self._guarded(lambda: argv_diff(self.car.get(), self.diff_src.get()))

    def _publish(self):
        # Outward-facing and hard to take back once pushed: ask first, and say
        # exactly what leaves and what does not.
        if not messagebox.askokcancel(
                "Publish the pages?",
                "This stages every generated page into site/ and, if site/ has a "
                "remote, commits and pushes it — publicly.\n\n"
                "Sources, data files and run data stay in this private repo.\n\n"
                "A dirty tree or a rebuild that changes anything stops it."):
            return
        self._go(argv_publish())

    # ------------------------------------------------------------- execution
    def _go(self, a):
        if self.running:
            messagebox.showinfo("Busy", "Something is already running — wait for it.")
            return
        self.running = True
        self.status.configure(text="working…", foreground="#b06000")
        self._write("\n── " + " ".join(quote(x) for x in a[1:]) + "\n", "cmd")
        self._write("   " + " ".join(quote(x) for x in a) + "\n\n")
        threading.Thread(target=self._worker, args=(a,), daemon=True).start()

    def _worker(self, a):
        # Force the child to write UTF-8. Piped, Python defaults its stdout to
        # the Windows locale encoding (cp1252 here), so every em-dash in
        # garage.py's own prose would arrive as a replacement character in the
        # pane below — which is most of this repo's punctuation.
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        try:
            p = subprocess.Popen(a, cwd=str(ROOT), stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True,
                                 encoding="utf-8", errors="replace", bufsize=1,
                                 env=env)
        except OSError as exc:
            self.q.put(("line", f"   could not start: {exc}\n", "err"))
            self.q.put(("done", 1, None))
            return
        for line in p.stdout:
            self.q.put(("line", line, None))
        p.wait()
        self.q.put(("done", p.returncode, None))

    def _pump(self):
        try:
            while True:
                kind, payload, tag = self.q.get_nowait()
                if kind == "line":
                    self._write(payload, tag)
                elif kind == "done":
                    self._finish(payload)
        except queue.Empty:
            pass
        self.after(60, self._pump)

    def _finish(self, code):
        self.running = False
        if code:
            self._write(f"\n   failed (exit {code})\n", "err")
            self.status.configure(text=f"failed ({code})", foreground="#c62828")
        else:
            self._write("\n   done\n", "ok")
            self.status.configure(text="done", foreground="#2e7d32")
        # Anything may have added a car, a device or a log — refill the menus
        # rather than leaving them describing the repo as it was.
        self._rescan()


def main():
    root = tk.Tk()
    root.title("garage")
    root.minsize(940, 720)
    try:
        ttk.Style().theme_use("vista")
    except tk.TclError:
        pass
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
