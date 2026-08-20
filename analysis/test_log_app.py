#!/usr/bin/env python3
"""Tests for the window over log_report.py.

    python3 analysis/test_log_app.py

The window itself is not the thing worth testing — what it will RUN is. It
builds one command line, and this suite pins that line against log_report.py's
own parser: if the positional is renamed or --out becomes something else, the
argv still builds here and argparse rejects it, and that is the failure this
catches. It is the same rule test_garage_app.py applies to the other window,
and this one had no suite at all until 19 Aug 2026 while its sibling did.

The chain is worth stating once, because it is easy to assume the wrapper is
what runs: `Log Report.cmd` starts `analysis/log_app.py` with pythonw, and the
window then runs `analysis/log_report.py` as a subprocess directly. The .cmd is
the door, not a layer the command line passes through — which is what makes
pinning the argv against the parser test the thing that actually executes.

The window is then constructed once, to prove the widgets wire up. That needs a
display; without one it is skipped rather than failed, because a GUI that cannot
open on a headless machine is not a bug.

No framework. Failures raise.
"""
import contextlib
import io
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import log_app as app  # noqa: E402
from analysis import log_report  # noqa: E402

ok = 0


def check(label, got, want=True):
    global ok
    if got != want:
        raise AssertionError(f"{label}\n  got  {got!r}\n  want {want!r}")
    ok += 1


# ----------------------------------------------------------------- the argv
LOG = "cars/e46-canada/logs/session.xrk"

argv = app.argv_report(LOG)
check("the argv runs the report module", pathlib.Path(argv[1]).name, "log_report.py")
check("...on the log it was given", argv[2], LOG)
check("...writing where --out says", argv[3], "--out")

# The point of the suite: log_report's own parser accepts what the window sends.
a = log_report.parser().parse_args(argv[2:])
check("log_report's parser accepts the window's argv", a.log, LOG)
check("...and lands the output where the window expects it",
      a.out, str(app.out_for(LOG)))


def parses(args):
    """True if log_report's own parser accepts these arguments. Parsed only —
    nothing dispatches, so no log is read and no report is written. stderr is
    caught because a parser refusing is the expected result here, and its usage
    message is not this suite's output."""
    buf = io.StringIO()
    try:
        with contextlib.redirect_stderr(buf), contextlib.redirect_stdout(buf):
            log_report.parser().parse_args(args)
    except SystemExit:
        return False
    return True


check("the window's argv parses", parses(argv[2:]))
check("a log positional that got renamed would be caught", parses([]), False)
check("an unknown flag would be caught", parses([LOG, "--destination", "x"]), False)

check("an explicit destination is honoured",
      app.argv_report(LOG, "somewhere/else.html")[-1], "somewhere/else.html")

# ------------------------------------------------------------- output paths
check("a report sits beside its log", app.out_for("/logs/a.xrk").name, "a.report.html")
check("...whatever the log format", app.out_for("/logs/a.ld").name, "a.report.html")
check("...and does not move it", app.out_for("/logs/a.ld").parent,
      pathlib.Path("/logs"))

# A path with a space is one argument and acquires no quotes. The window prints
# a quoted version into its log for the reader; that string is not what runs,
# and the two must not be confused.
spaced = app.argv_report("C:/Ravin M3/logs/a b.xrk")
check("a path with spaces stays one argument", spaced[2], "C:/Ravin M3/logs/a b.xrk")
check("...and is not quoted into the argv", '"' not in spaced[2])

# ----------------------------------------------------------------- the window
try:
    import tkinter as tk
    root = tk.Tk()
except Exception as e:                      # no display: not a bug in the app
    print(f"(window construction skipped — no display: {e})")
else:
    try:
        root.withdraw()
        w = app.App(root)
        check("the window starts with nothing to open",
              str(w.open_btn["state"]), "disabled")
        check("...and says what it takes", "ld" in str(w.status["text"]))
        check("...with no report path until one runs", w.out_path, None)
    finally:
        root.destroy()

print(f"{ok} checks passed")
