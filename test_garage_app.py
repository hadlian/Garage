#!/usr/bin/env python3
"""Tests for the window over garage.py.

    python3 test_garage_app.py

The window itself is not the thing worth testing — what it will RUN is. Every
action builds an argv through a pure function, so this suite pins those
command lines against garage.py's own parser: if a flag is renamed on one side
and not the other, the argv still builds here but argparse rejects it, and
that is the failure this catches.

The window is then constructed once, to prove the widgets wire up. That needs
a display; without one it is skipped rather than failed, because a GUI that
cannot open on a headless machine is not a bug.

No framework. Failures raise.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import garage
import garage_app as app

ROOT = pathlib.Path(__file__).parent

ok = 0


def check(label, got, want=True):
    global ok
    if got != want:
        raise AssertionError(f"{label}\n  got  {got!r}\n  want {want!r}")
    ok += 1


# --------------------------------------------------------------- the argvs
# Each is checked for shape, then handed to garage.py's parser to prove the
# flags exist — parsed, never run.
import contextlib
import io


def parses(a):
    """True if garage.py's own parser accepts these arguments. The parser is
    built and asked to parse; nothing dispatches, so no car is touched."""
    buf = io.StringIO()
    try:
        with contextlib.redirect_stderr(buf), contextlib.redirect_stdout(buf):
            garage.build_parser().parse_args(a[2:])
    except SystemExit:
        return False
    return True


check("build --all", app.argv_build(), [sys.executable, str(app.GARAGE), "build", "--all"])
check("build one car", app.argv_build("z4")[-1], "z4")
check("build --check", "--check" in app.argv_build("z4", check=True))
check("build --date passes the stamp through",
      app.argv_build("z4", date=" 14 Sep 2026 ")[-1], "14 Sep 2026")
check("build without a date says nothing about dates",
      "--date" not in app.argv_build("z4", date="   "))

check("new", app.argv_new(" e90 ", " BMW E90 ")[2:],
      ["new", "e90", "--name", "BMW E90"])
for bad in (("", "name"), ("id", "")):
    try:
        app.argv_new(*bad)
        raise AssertionError("a blank field must be refused")
    except ValueError:
        check(f"new refuses {bad!r}", True)

a = app.argv_add_source("z4", "C:/x/fresh.e35", "ecu", "MoTeC M800", "current")
check("add-source names the car, file and device",
      a[2:7], ["add-source", "z4", "C:/x/fresh.e35", "--device", "ecu"])
check("add-source passes the device name", "--name" in a and "MoTeC M800" in a)
check("add-source --as-current", a[-1], "--as-current")
check("add-source --sibling",
      app.argv_add_source("z4", "f.e35", "ecu", mode="sibling")[-1], "--sibling")
check("add-source with no mode is a first export",
      [x for x in app.argv_add_source("z4", "f.e35", "ecu") if x.startswith("--as")], [])
check("add-source omits an empty name",
      "--name" not in app.argv_add_source("z4", "f.e35", "ecu", ""))
for bad in (("", "ecu"), ("f.e35", "  ")):
    try:
        app.argv_add_source("z4", bad[0], bad[1])
        raise AssertionError("a blank field must be refused")
    except ValueError:
        check(f"add-source refuses {bad!r}", True)

check("add-log", app.argv_add_log("z4", "s.ld")[2:], ["add-log", "z4", "s.ld"])
try:
    app.argv_add_log("z4", "")
    raise AssertionError("a blank log must be refused")
except ValueError:
    check("add-log refuses a blank file", True)

check("compare with no logs takes the newest",
      app.argv_compare("z4")[2:], ["compare", "z4", "--min-n", "25"])
check("compare passes every chosen log",
      app.argv_compare("z4", ["a.ld", "b.ld"], 40)[2:],
      ["compare", "z4", "a.ld", "b.ld", "--min-n", "40"])
check("compare coerces min-n to an int",
      app.argv_compare("z4", (), "40")[-1], "40")

check("diff", app.argv_diff("z4", "fresh.e35")[2:], ["diff", "z4", "fresh.e35"])
try:
    app.argv_diff("z4", " ")
    raise AssertionError("a blank export must be refused")
except ValueError:
    check("diff refuses a blank file", True)

check("publish", app.argv_publish()[2:], ["publish"])
check("publish --to", app.argv_publish(" site2 ")[2:], ["publish", "--to", "site2"])

check("quote only quotes what needs it",
      [app.quote("a b"), app.quote("ab")], ['"a b"', "ab"])

# ------------------------------------------- the flags exist on the other side
# The real risk is drift: a flag renamed in garage.py and not here. Parsing
# each argv with garage.py's own parser is what catches it.
for a in (app.argv_build(), app.argv_build("z4", True, "1 Jan 2026"),
          app.argv_new("e90", "X"),
          app.argv_add_source("z4", "f.e35", "ecu", "M800", "current"),
          app.argv_add_source("z4", "f.e35", "ecu", "M800", "sibling"),
          app.argv_add_log("z4", "s.ld"), app.argv_compare("z4", ["a.ld"], 30),
          app.argv_diff("z4", "f.e35"), app.argv_publish("site")):
    check(f"garage.py accepts: {' '.join(a[2:4])}", parses(a))

# a flag that does NOT exist must be rejected — proof the check above can fail
check("the parser check can fail",
      parses([sys.executable, str(app.GARAGE), "build", "--nonsense"]), False)

# ------------------------------------------------------------- the discovery
check("the app sees the repo's cars", set(app.cars()) >= {"m3", "z4"})
check("manifests load", app.manifest("z4").get("car"), "BMW Z4")
check("a missing manifest is empty, not an exception", app.manifest("nope"), {})
check("an empty catalog is a list", app.catalog("z4"), [])
labels = [l for l, _ in app.pages("z4")]
check("pages are discovered for the listbox", "schematic" in labels)
check("every discovered page exists", all(p.exists() for _, p in app.pages("z4")))

# ------------------------------------------------------------ the window once
try:
    import tkinter as tk
    root = tk.Tk()
except Exception as e:                      # no display: not a bug in the app
    print(f"(window construction skipped — no display: {e})")
else:
    try:
        root.withdraw()
        a = app.App(root)
        check("the car list is populated", bool(a.car.get()))
        check("the pages listbox is filled", a.pages_box.size() > 0)
        # Name the car these two are about. They used to run against whichever
        # car sorted first, which was m3 until a third car was added whose
        # manifest has no ecu — and then a passing check started failing on a
        # change to no part of what it tests.
        a.car.set("z4")
        check("a known role disables 'first export'", (
            a.role.set("ecu"), a._on_role_change(),
            str(a.rb_new["state"]))[-1], "disabled")
        check("an unknown role forces 'first export'", (
            a.role.set("brand-new"), a._on_role_change(), a.mode.get())[-1], "new")
    finally:
        root.destroy()

print(f"{ok} checks passed")
