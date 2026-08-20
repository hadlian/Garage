#!/usr/bin/env python3
"""Log report — one window. Pick a log, get a page.

    python3 analysis/log_app.py

Or double-click `Log Report.cmd` at the repo root.

Takes a MoTeC `.ld` or an AiM `.xrk`, runs the diagnostics, writes a
self-contained HTML report and opens it.

This window contains no decoding, no thresholds and no judgement. It runs
`analysis/log_report.py` as a subprocess and prints the exact command line above
the output, so anything it does you can also do from a terminal and a bug in the
window cannot produce a wrong report. Same rule as `garage_app.py` and
`cars/m3/tools/ravin_app.py`, for the same reason.

What it is not: a tune analysis. Comparing logged lambda against the table that
produced it needs that table. `garage.py compare` does it for the M800, whose
calibration is readable; an M1 car's is encrypted; and an `.xrk` has no tune at
all, because AiM is a logger and not an ECU. The window says so on screen rather
than quietly producing less than the name promises.
"""
import pathlib
import queue
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, ttk

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPORT = ROOT / "analysis" / "log_report.py"
PY = sys.executable or "python"


def out_for(path):
    """Where the report for a log goes: beside it, same name, .report.html."""
    return pathlib.Path(path).with_suffix(".report.html")


def argv_report(path, out=None):
    """The command line this window runs, as a list.

    Pure, and separate from the widget that calls it, for the reason the window
    over garage.py keeps its argv builders separate: what a window RUNS is the
    part worth testing, and it cannot be tested through a button. A list and not
    a string, so a path with spaces in it needs no quoting and cannot acquire
    any - the quoting in the log line above is for the reader, not the shell.
    """
    return [PY, str(REPORT), str(path), "--out", str(out or out_for(path))]


class App:
    def __init__(self, root):
        root.title("Log report")
        root.geometry("880x560")
        self.root = root
        self.q = queue.Queue()
        self.out_path = None

        top = ttk.Frame(root, padding=12)
        top.pack(fill="x")
        ttk.Button(top, text="Choose log…", command=self.choose).pack(side="left")
        self.open_btn = ttk.Button(top, text="Open report", command=self.open,
                                   state="disabled")
        self.open_btn.pack(side="left", padx=(8, 0))
        self.status = ttk.Label(top, text="MoTeC .ld or AiM .xrk")
        self.status.pack(side="left", padx=12)

        note = ttk.Label(
            root, padding=(12, 0, 12, 8), foreground="#52514e", wraplength=840,
            justify="left",
            text=("Log-side diagnostics: what the log contains, what it says, and — "
                  "as importantly — which checks could not run and why. This does not "
                  "read a tune. Per-cell fuel correction needs the ECU's own table: "
                  "use garage.py compare for the M800. An .xrk has no tune at all."))
        note.pack(fill="x")

        self.text = tk.Text(root, wrap="word", height=22,
                            font=("Consolas", 9), background="#1a1a19",
                            foreground="#c3c2b7", insertbackground="#c3c2b7")
        self.text.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.root.after(80, self.drain)

    def log(self, line):
        self.text.insert("end", line + "\n")
        self.text.see("end")

    def choose(self):
        f = filedialog.askopenfilename(
            title="Choose a log",
            filetypes=[("Log files", "*.ld *.xrk"),
                       ("MoTeC logged data", "*.ld"),
                       ("AiM RaceStudio data", "*.xrk"),
                       ("All files", "*.*")])
        if f:
            self.run(pathlib.Path(f))

    def run(self, path):
        self.open_btn.config(state="disabled")
        self.status.config(text="working…")
        self.out_path = out_for(path)
        argv = argv_report(path, self.out_path)
        self.log("> " + " ".join(f'"{a}"' if " " in a else a for a in argv))

        def work():
            try:
                pr = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True)
                for line in (pr.stdout or "").splitlines():
                    self.q.put(("line", line))
                for line in (pr.stderr or "").splitlines():
                    self.q.put(("line", line))
                self.q.put(("done", pr.returncode))
            except Exception as exc:                      # pragma: no cover - UI
                self.q.put(("line", f"failed to run: {exc}"))
                self.q.put(("done", 1))
        threading.Thread(target=work, daemon=True).start()

    def drain(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "line":
                    self.log(payload)
                else:
                    ok = payload == 0 and self.out_path and self.out_path.exists()
                    self.status.config(text="done" if ok else "failed")
                    self.open_btn.config(state="normal" if ok else "disabled")
                    if ok:
                        self.log(f"report: {self.out_path}")
                    self.log("")
        except queue.Empty:
            pass
        self.root.after(80, self.drain)

    def open(self):
        if self.out_path and self.out_path.exists():
            webbrowser.open(self.out_path.as_uri())


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
