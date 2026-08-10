#!/usr/bin/env python3
"""Tests for the garage CLI's discovery and date logic.

    python3 test_garage.py

Pure functions only — no subprocesses, no builds. The end-to-end property
(build --all --check leaves the tree clean) is a property of the whole repo
state, not of this file, and running it belongs to a human or a hook, not to
a suite that other work runs constantly.

Nothing here pins a committed date's value — pages get rebuilt with new dates
on purpose; what must hold is the shape and that the extractor finds a stamp
in every generated page directory.

No framework. Failures raise.
"""
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import garage

ROOT = pathlib.Path(__file__).parent

ok = 0


def check(label, got, want=True):
    global ok
    if got != want:
        raise AssertionError(f"{label}\n  got  {got!r}\n  want {want!r}")
    ok += 1


# ------------------------------------------------------------------ discovery
names = [c.name for c in garage.discover_cars()]
check("both cars discovered", set(names) >= {"m3", "z4"})
check("discovery is sorted", names, sorted(names))

try:
    garage.car_dir("nope")
    raise AssertionError("an unknown car must fail loudly")
except SystemExit as e:
    check("unknown car names the known ones", "m3" in str(e) and "z4" in str(e))

# ------------------------------------------------------------------- builders
labels = [l for l, _ in garage.builders_for(garage.car_dir("m3"))]
check("M3 builds schematic and ecu, no docs render (none opted in)",
      labels, ["m3/schematic", "m3/ecu"])
labels = [l for l, _ in garage.builders_for(garage.car_dir("z4"))]
check("Z4 builds schematic, ecu, then docs (order is a dependency)",
      labels, ["z4/schematic", "z4/ecu", "z4/docs"])

# a car with no build.py of its own gets the generic default page
import tempfile, json
with tempfile.TemporaryDirectory() as td:
    fake = pathlib.Path(td)
    (fake / "car.json").write_text("{}", encoding="utf-8")
    labels = [l for l, _ in garage.builders_for(fake)]
    check("a builder-less car falls back to the default page",
          any("default page" in l for l in labels))

# ---------------------------------------------------------------------- dates
DATE_SHAPE = re.compile(r"^\d{1,2} \w{3} \d{4}$")
for sub in ("cars/m3/schematic", "cars/m3/ecu", "cars/z4/schematic", "cars/z4/ecu"):
    d = garage.embedded_date(ROOT / sub)
    check(f"{sub} page carries a date stamp", bool(d and DATE_SHAPE.match(d)))

check("stamp casing: the M3's", bool(garage.DATE_RE.search("Generated 2 Aug 2026")))
check("stamp casing: the Z4's", bool(garage.DATE_RE.search("generated 9 Aug 2026")))
check("no stamp reads as none", garage.embedded_date(ROOT / "cars/m3/source"), None)

# ------------------------------------------------------------------- suites
suites = {p.name for p in ROOT.rglob("test_*.py") if "__pycache__" not in p.parts}
check("test discovery finds every suite CONVENTIONS names",
      suites >= {"test_model.py", "test_apply_ecu.py", "test_m1pkg.py",
                 "test_e35.py", "test_registry.py", "test_generic.py",
                 "test_garage.py"})

print(f"{ok} checks passed")
