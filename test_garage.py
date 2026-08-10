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

# -------------------------------------------------------------------- intake
# A real committed export is the fixture, as in test_registry.py; everything
# lands in a temp cars/ so the repo is never touched.
PDM = next((ROOT / "cars/z4/source").glob("*.pdm"))

with tempfile.TemporaryDirectory() as td:
    cars_root = pathlib.Path(td) / "cars"

    try:
        garage.scaffold(cars_root, "E90", "x")
        raise AssertionError("an uppercase id must be refused")
    except SystemExit as e:
        check("id rules are stated on refusal", "lowercase" in str(e))

    car = garage.scaffold(cars_root, "e90", "BMW E90 335i")
    m = json.loads((car / "car.json").read_text(encoding="utf-8"))
    check("scaffold writes an empty manifest", m["devices"], {})
    check("scaffold names the car", m["car"], "BMW E90 335i")
    check("scaffold states what is not established",
          "flashing date" in m["not_established"])
    check("scaffold makes the folders",
          all((car / s).is_dir() for s in ("source", "data", "docs")))
    try:
        garage.scaffold(cars_root, "e90", "again")
        raise AssertionError("a second scaffold must be refused")
    except SystemExit:
        check("an existing car is not re-scaffolded", True)

    # first export: parsed, recorded
    r = garage.add_source(car, PDM, "pdm", device_name="MoTeC PDM")
    m = json.loads((car / "car.json").read_text(encoding="utf-8"))
    check("first export lands under source/", (car / "source" / PDM.name).is_file())
    check("manifest records the detected format",
          m["devices"]["pdm"]["format"], "motec_pdm")
    check("manifest records origin parsed", m["devices"]["pdm"]["origin"], "parsed")
    check("intake reports parsed facts", len(r["items"]) > 0)

    # the same name again: refused, conventions quoted
    try:
        garage.add_source(car, PDM, "pdm", mode="current")
        raise AssertionError("a name collision must be refused")
    except SystemExit as e:
        check("collision refusal points at the dating convention",
              "never overwritten" in str(e))

    # a second export for a known device needs an explicit decision
    renamed = pathlib.Path(td) / "BMW_E90_2026_08_10.pdm"
    renamed.write_bytes(PDM.read_bytes())
    try:
        garage.add_source(car, renamed, "pdm")
        raise AssertionError("a second export without a flag must be refused")
    except SystemExit as e:
        check("the two choices are offered", "--as-current" in str(e)
              and "--sibling" in str(e))

    r = garage.add_source(car, renamed, "pdm", mode="current")
    m = json.loads((car / "car.json").read_text(encoding="utf-8"))
    check("--as-current repoints the manifest",
          m["devices"]["pdm"]["file"], renamed.name)
    check("--as-current keeps the old export",
          (car / "source" / PDM.name).is_file())
    check("--as-current says the commit must carry the date",
          "commit message" in r["action"])

    # --sibling without a declared dir is refused; with one, it files there
    third = pathlib.Path(td) / "BMW_E90_2026_08_11.pdm"
    third.write_bytes(PDM.read_bytes())
    try:
        garage.add_source(car, third, "pdm", mode="sibling")
        raise AssertionError("--sibling without a siblings dir must be refused")
    except SystemExit as e:
        check("missing siblings dir is named", "siblings" in str(e))
    m["devices"]["pdm"]["siblings"] = "pdm-configs"
    garage._write_manifest(car, m)
    garage.add_source(car, third, "pdm", mode="sibling")
    check("--sibling files beside the others",
          (car / "source" / "pdm-configs" / third.name).is_file())
    check("--sibling leaves the manifest alone",
          json.loads((car / "car.json").read_text(encoding="utf-8"))
          ["devices"]["pdm"]["file"], renamed.name)

    # an unknown format is kept, marked, and honest about the cost
    odd = pathlib.Path(td) / "dashcam.xyz"
    odd.write_bytes(b"\x00\x01")
    r = garage.add_source(car, odd, "camera", device_name="Dashcam")
    m = json.loads((car / "car.json").read_text(encoding="utf-8"))
    check("unknown format lands with format null",
          m["devices"]["camera"]["format"], None)
    check("unknown format carries the honest note",
          "controlled edits" in m["devices"]["camera"]["note"])

    # a file that claims a format and fails its parse is rolled back whole
    junk = pathlib.Path(td) / "junk.pdm"
    junk.write_bytes(b"this is not xml")
    try:
        garage.add_source(car, junk, "pdm2", device_name="?")
        raise AssertionError("a failed parse must roll back")
    except SystemExit as e:
        check("failed parse says nothing was changed", "Nothing was changed" in str(e))
    check("failed parse leaves no file behind",
          not (car / "source" / "junk.pdm").exists())
    check("failed parse leaves the manifest alone",
          "pdm2" not in json.loads((car / "car.json").read_text(encoding="utf-8"))["devices"])

    # the scaffolded car builds: the default page, from what parsed
    sys.path.insert(0, str(ROOT))
    from render.generic import build_default
    page = build_default(car, date_str="10 Aug 2026",
                         out=pathlib.Path(td) / "e90.html").read_text(encoding="utf-8")
    check("the new car's default page renders its parsed device",
          "MoTeC PDM configuration" in page)
    check("...and its unreadable one", "No parser reads" in page)

print(f"{ok} checks passed")
