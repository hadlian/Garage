#!/usr/bin/env python3
"""Tests for the garage CLI's discovery and date logic.

    python3 test_garage.py

No builds run here. The subprocesses are git check-ignore (verifying the
run-data rule with git's own semantics), git rev-parse, and one real run of
the e35 diff tool through the argv `diff` builds. The end-to-end property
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
import subprocess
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
# Every committed car, not a subset. This read `>= {"m3", "z4"}` and was
# labelled "both cars" from when there were two, so e46-canada was discovered
# by the code and unasserted by the test for as long as it has existed - a
# third car could have stopped being found and nothing here would have said so.
check("every committed car is discovered",
      set(names) >= {"m3", "z4", "e46-canada"})
check("discovery is sorted", names, sorted(names))

try:
    garage.car_dir("nope")
    raise AssertionError("an unknown car must fail loudly")
except SystemExit as e:
    check("unknown car names the known ones", "m3" in str(e) and "z4" in str(e))

# ------------------------------------------------------------------- builders
labels = [l for l, _ in garage.builders_for(garage.car_dir("m3"))]
check("M3 builds schematic, ecu, then docs (opted in 12 Aug 2026)",
      labels, ["m3/schematic", "m3/ecu", "m3/docs"])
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

# The docs render opts in by the directory existing, so a car with docs but no
# docs/html/ must still skip it — that is what keeps `build --check` clean for a
# car that never asked for rendered docs.
with tempfile.TemporaryDirectory() as td:
    bare = pathlib.Path(td)
    (bare / "car.json").write_text("{}", encoding="utf-8")
    (bare / "docs").mkdir()
    (bare / "docs" / "README.md").write_text("# x\n", encoding="utf-8")
    check("a docs/ folder with no html/ renders nothing",
          not any(l.endswith("/docs") for l, _ in garage.builders_for(bare)))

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

# ------------------------------------------------------------------ run data
# Synthetic .ld, as in test_registry.py — no log is committed, by design.
import struct
from parsers.motec_ld import CHAN_FMT, CHAN_LEN


def make_ld(path, n=4, freq=10):
    buf = bytearray(0x240)
    struct.pack_into("<II", buf, 8, 0x1A0, 0x220)
    buf[0x5E:0x68] = b"10/08/2026"
    buf[0x7E:0x86] = b"12:00:00"
    buf[0x15E:0x169] = b"garage test"
    buf[0x1A0:0x1A0 + CHAN_LEN] = struct.pack(
        CHAN_FMT, 0, 0, 0x220, n, 1, 3, 2, freq, 0, 1, 1, 0,
        b"RPM", b"RPM", b"rpm")
    struct.pack_into(f"<{n}h", buf, 0x220, *range(1000, 1000 + n))
    path.write_bytes(bytes(buf))


check(".gitignore keeps run data local", subprocess.run(
    ["git", "check-ignore", "-q", "cars/z4/logs/session.ld"],
    cwd=ROOT).returncode, 0)
check("...but the catalog travels", subprocess.run(
    ["git", "check-ignore", "-q", "cars/z4/logs/index.json"],
    cwd=ROOT).returncode, 1)

with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)
    car = garage.scaffold(td / "cars", "e90", "BMW E90 335i")

    ld = td / "session1.ld"
    make_ld(ld)
    e = garage.add_log(car, ld)
    check("log lands under logs/", (car / "logs" / "session1.ld").is_file())
    check("catalog entry carries the log's own date", e["date"], "10/08/2026")
    check("catalog entry counts channels", e["channels"], 1)
    check("duration comes from samples over rate", e["duration_s"], 0.4)
    cat = json.loads((car / "logs" / "index.json").read_text(encoding="utf-8"))
    check("the catalog is written", [x["file"] for x in cat["logs"]], ["session1.ld"])
    check("a file that states its own date says so", e["date_from"],
          "the file's own date and time fields")
    check("a format with no GPS records leaves the field empty", e["gps_utc"], "")

    try:
        garage.add_log(car, ld)
        raise AssertionError("the same name must be refused")
    except SystemExit as e2:
        check("same-name refusal", "never overwritten" in str(e2))
    dup = td / "session1-again.ld"
    dup.write_bytes(ld.read_bytes())
    try:
        garage.add_log(car, dup)
        raise AssertionError("the same bytes must be refused")
    except SystemExit as e2:
        check("same-bytes refusal names the original", "session1.ld" in str(e2))
    # The filename check. Not a guess at whether a name is a person's - the rule
    # is the positive one: a log is named after the car. What makes it worth a
    # check at intake rather than a habit is that the name is NOT private; it
    # reaches the public pages through the report title and the index card, which
    # is how a driver's full name got within three pages of being published.
    check("an owner-named log is warned about",
          "not named after the car" in
          (garage.log_name_warning("e46-canada", "Bob Smith_E46 M3_Watkins.xrk") or ""))
    check("...and the warning says where the name would end up",
          "PUBLIC" in garage.log_name_warning("z4", "Bob Smith.ld"))
    check("...and names the convention to use instead",
          "z4_<track>_<date>_<session>.ld" in garage.log_name_warning("z4", "Bob Smith.ld"))
    check("a car-named log is not warned about",
          garage.log_name_warning("e46-canada", "e46-canada_watkins-glen_2026-08-18.xrk"), None)
    check("matching folds case and punctuation, so a vendor's spelling passes",
          garage.log_name_warning("e46-canada", "E46 Canada session 3.xrk"), None)
    check("the check is on the car id, not on looking like a person",
          "not named after the car" in
          (garage.log_name_warning("z4", "session1.ld") or ""))

    # ---- publish's boundary check: the door guards intake, this guards the site
    # One gate, two records asked the same question: does a page about to leave
    # the private repo carry something the repo's own files say must not be
    # published? Both needles are DERIVED — from the log catalog and from the
    # display overrides — so no list of anyone's name is stored to protect them.
    site = td / "cars" / "e90" / "schematic"
    site.mkdir(parents=True, exist_ok=True)
    page = site / "e90_schematic.html"

    def leaks():
        return garage.site_leaks(root=td, cars=[car])

    # (1) a cataloged log whose name does not identify the car. A log cataloged
    # before add-log's warning existed walks past the door; this is the backstop.
    page.write_text("<p>run data: 1 log(s), latest session1.ld</p>", encoding="utf-8")
    found = leaks()
    check("a log whose name fails the rule is caught in a staged page",
          [(k, n, c) for k, n, c, _ in found], [("log name", "session1", "e90")])
    check("...and the page it would be published in is named",
          found[0][3].as_posix(), "cars/e90/schematic/e90_schematic.html")
    check("one needle on one page is one finding, not one per form of the name",
          len(found), 1)

    page.write_text("<p>nothing about run data here</p>", encoding="utf-8")
    check("a page that does not name the log is not a leak", leaks(), [])

    # A car-named log is fine even when the page prints it — the rule is about
    # the NAME, not about mentioning a log at all.
    cat = json.loads((car / "logs" / "index.json").read_text(encoding="utf-8"))
    cat["logs"][0]["file"] = "e90_sebring_2026-09-01.ld"
    (car / "logs" / "index.json").write_text(json.dumps(cat, indent=2) + chr(10),
                                             encoding="utf-8")
    page.write_text("<p>latest e90_sebring_2026-09-01.ld</p>", encoding="utf-8")
    check("a car-named log printed on a page is not a leak", leaks(), [])

    # (2) a display override that is not holding. It works only while every
    # renderer asks model.display_name; what must not appear is derived — the
    # word tokens the real filename has and the display name drops.
    dev = {"ecu": {"file": "Pkg T1 , A PERSON.m1pkg-archive",
                   "display": "Pkg T1 - M3.m1pkg-archive"}}
    manifest_before = (car / "car.json").read_text(encoding="utf-8")
    (car / "car.json").write_text(json.dumps({"car": "E90", "devices": dev}, indent=2),
                                  encoding="utf-8")

    page.write_text("<p>Read from Pkg T1 - M3.m1pkg-archive</p>", encoding="utf-8")
    check("the display name itself is not a leak", leaks(), [])
    page.write_text("<p>Read from Pkg T1 , A PERSON.m1pkg-archive</p>", encoding="utf-8")
    check("a renderer printing the raw filename is caught",
          [(k, n) for k, n, _, _ in leaks()], [("display override", "person")])
    page.write_text("<p>the owner is A PERSON, mentioned in prose</p>", encoding="utf-8")
    check("prose naming the hidden word is caught too, not just the filename",
          [n for _, n, _, _ in leaks()], ["person"])
    # Case-insensitive and on whole words: a name is a name however it is
    # capitalised, and "personal" is not "person".
    page.write_text("<p>a personal note about persons</p>", encoding="utf-8")
    check("a longer word that merely contains it is not a leak", leaks(), [])
    # Under three characters is deliberately not enforced: "a" is on every page
    # ever written, and a gate that fires constantly gets ignored.
    page.write_text("<p>a</p>", encoding="utf-8")
    check("very short tokens are not enforced", leaks(), [])

    # A name INSIDE a file (display_names) is held to the same rule: relabel
    # swaps it on the page, and the scan catches any page where that slipped.
    (car / "car.json").write_text(json.dumps({"car": "E90", "devices": {"dash": {
        "file": "e90.zconfig",
        "display_names": {"Jo Bloggs - E90 Stream": "E90 Stream", "Jo Bloggs": "(name withheld)"}}}},
        indent=2), encoding="utf-8")
    page.write_text("<p>CAN stream: E90 Stream, by (name withheld)</p>", encoding="utf-8")
    check("a display_names label on the page is not a leak", leaks(), [])
    page.write_text("<p>CAN stream: Jo Bloggs - E90 Stream</p>", encoding="utf-8")
    check("a name inside a file reaching a page is caught (display_names)",
          sorted(n for _, n, _, _ in leaks()), ["bloggs"])
    (car / "car.json").write_text(json.dumps({"car": "E90", "devices": dev}, indent=2),
                                  encoding="utf-8")

    # Both kinds at once, from one scan, each with its own remedy to print.
    cat["logs"][0]["file"] = "Someone Else_track.ld"
    (car / "logs" / "index.json").write_text(json.dumps(cat, indent=2) + chr(10),
                                             encoding="utf-8")
    page.write_text("<p>Someone Else_track.ld and A PERSON</p>", encoding="utf-8")
    check("one scan reports both kinds",
          sorted({k for k, _, _, _ in leaks()}), ["display override", "log name"])
    check("and every kind carries a remedy for the message",
          sorted(garage.LEAK_FIX), ["display override", "log name"])

    (car / "car.json").write_text(manifest_before, encoding="utf-8")
    page.unlink()

    cat["logs"][0]["file"] = "session1.ld"        # the checks below expect it back
    (car / "logs" / "index.json").write_text(json.dumps(cat, indent=2) + chr(10),
                                             encoding="utf-8")

    try:
        garage.add_log(car, PDM)
        raise AssertionError("a config is not a log")
    except SystemExit as e2:
        check("configs are pointed at add-source", "add-source" in str(e2))

    junk = td / "junk.ld"
    junk.write_bytes(b"\xff" * 64)
    try:
        garage.add_log(car, junk)
        raise AssertionError("a junk log must roll back")
    except SystemExit as e2:
        check("junk log says nothing was changed", "Nothing was changed" in str(e2))
    check("junk log leaves no file", not (car / "logs" / "junk.ld").exists())

    # ---- compare: every refusal is specific
    m = json.loads((car / "car.json").read_text(encoding="utf-8"))
    try:
        garage.compare_logs(car)
        raise AssertionError("no ecu device must be refused")
    except SystemExit as e2:
        check("compare needs an ecu device", "no ecu" in str(e2))
    m["devices"]["ecu"] = {"device": "Bosch ME7", "format": None, "file": "x.bin"}
    garage._write_manifest(car, m)
    try:
        garage.compare_logs(car)
        raise AssertionError("a non-M800 ecu must be refused")
    except SystemExit as e2:
        check("compare names its one supported format", "M800" in str(e2))
    m["devices"]["ecu"] = {"device": "MoTeC M800", "format": "motec_e35",
                           "file": "tune.e35"}
    garage._write_manifest(car, m)

    try:
        garage.compare_logs(car, ["nope.ld"])
        raise AssertionError("an uncataloged name must be refused")
    except SystemExit as e2:
        check("unknown log name lists what is cataloged", "session1.ld" in str(e2))

    good = (car / "logs" / "session1.ld").read_bytes()
    (car / "logs" / "session1.ld").unlink()
    try:
        garage.compare_logs(car)
        raise AssertionError("cataloged-but-absent data must be refused")
    except SystemExit as e2:
        check("absent data explains that run data stays local",
              "stays local" in str(e2))
    (car / "logs" / "session1.ld").write_bytes(good[:-1] + b"\x7f")
    try:
        garage.compare_logs(car)
        raise AssertionError("a hash mismatch must be refused")
    except SystemExit as e2:
        check("changed bytes are caught against the catalog", "hash" in str(e2))
    (car / "logs" / "session1.ld").write_bytes(good)
    try:
        garage.compare_logs(car)
        raise AssertionError("a missing tune must be refused")
    except SystemExit as e2:
        check("the tune the manifest names must exist", "tune.e35" in str(e2))
    # the happy path needs real run data, which stays local by design — it is
    # exercised the day a genuine .ld meets the Z4's tune, not simulated here

# ---------------------------------------------------------------------- diff
Z4 = garage.car_dir("z4")
M3 = garage.car_dir("m3")
Z4_E35 = next((ROOT / "cars/z4/source").glob("*.e35"))

with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)

    try:
        garage.diff_argv(Z4, PDM)   # MoTeC .pdm: parseable, but no diff tool
        raise AssertionError("a format without a diff tool must be refused")
    except SystemExit as e:
        check("diff names what it reads today", ".e35" in str(e) and ".zconf2" in str(e))

    fresh = td / "fresh.e35"
    fresh.write_bytes(Z4_E35.read_bytes())
    try:
        garage.diff_argv(M3, fresh)
        raise AssertionError("a car with no such device must be refused")
    except SystemExit as e:
        check("no matching device is said plainly", "no device" in str(e))

    argv, role = garage.diff_argv(Z4, fresh)
    check("diff picks the e35 tool", "diff_e35.py" in argv[1])
    check("diff compares against the tracked file",
          pathlib.Path(argv[2]).name,
          json.loads((Z4 / "car.json").read_text(encoding="utf-8"))
          ["devices"]["ecu"]["file"])
    check("diff says which role it matched", role, "ecu")
    r = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True)
    check("identical tunes diff clean", r.returncode, 0)

    # several devices of one format: the command refuses to guess. The format
    # must be one diff reads, or the format refusal fires first — the AiM
    # archive is, the MoTeC .pdm is not.
    ZC = next((ROOT / "cars/m3/source").glob("*.zconf2"))
    car = garage.scaffold(td / "cars", "twin", "Twin PDM Car")
    garage.add_source(car, ZC, "pdm-front", device_name="PDM A")
    renamed = td / "second.zconf2"
    renamed.write_bytes(ZC.read_bytes())
    garage.add_source(car, renamed, "pdm-rear", device_name="PDM B")
    twin_export = td / "export.zconf2"
    twin_export.write_bytes(ZC.read_bytes())
    try:
        garage.diff_argv(car, twin_export)
        raise AssertionError("two candidate devices must be refused")
    except SystemExit as e:
        check("ambiguity is refused, not guessed",
              "pdm-front" in str(e) and "pdm-rear" in str(e))

# ------------------------------------------------------------------- publish
with tempfile.TemporaryDirectory() as td:
    dest = pathlib.Path(td) / "site"
    staged = garage.stage_site(dest)
    check("the index is staged at the site root", (dest / "index.html").is_file())
    check("layout is preserved so links keep working",
          (dest / "cars/z4/docs/html/index.html").is_file())
    page = (dest / "index.html").read_text(encoding="utf-8")
    dangling = [h for h in re.findall(r'href="([^"]+)"', page)
                if not (dest / h).exists()]
    check("every index link resolves inside the staged site", dangling, [])
    check("staged pages are byte-identical to the repo's",
          (dest / "index.html").read_bytes(), (ROOT / "index.html").read_bytes())
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                          capture_output=True, text=True).stdout.strip()
    check("VERSION pins the commit the pages came from",
          head in (dest / "VERSION").read_text(encoding="utf-8"))
    check("nothing but pages and VERSION is staged",
          sorted({p.suffix for p in dest.rglob("*") if p.is_file()}),
          ["", ".html"])
    # stale pages are cleared on restage
    (dest / "cars/old.html").write_text("gone", encoding="utf-8")
    # ...but what belongs to the site survives it: a custom domain deleted by
    # a rebuild would take the site off that domain
    (dest / "CNAME").write_text("garage.example.com", encoding="utf-8")
    (dest / ".nojekyll").write_text("", encoding="utf-8")
    (dest / ".gitattributes").write_text("*.html text eol=lf\n", encoding="utf-8")
    (dest / "README.md").write_text("# the site\n", encoding="utf-8")
    garage.stage_site(dest)
    check("a restage clears what no longer exists",
          not (dest / "cars/old.html").exists())
    check("a restage keeps the site's own files",
          sorted(p.name for p in dest.iterdir() if p.name in garage.SITE_KEEP),
          [".gitattributes", ".nojekyll", "CNAME", "README.md"])
    check("the site's README is the site's, not this repo's",
          (dest / "README.md").read_text(encoding="utf-8"), "# the site\n")
    check("CNAME survives with its content intact",
          (dest / "CNAME").read_text(encoding="utf-8"), "garage.example.com")

# ---------------------------------------------------------------- self-dating
# An .xrk states its date twice - <hTMD and <hTMT as local time, and the GPS
# records as an absolute instant - and these fixtures carry only the second, so
# they exercise the fallback: a log that states no date of its own still gets
# one, and a log with neither states that it has neither.
#
# Its own car and its own temp dir on purpose - this adds a log, and a test
# that deletes the newest cataloged one to check a refusal is entitled to
# assume nothing newer arrived behind it.
with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)
    car = garage.scaffold(td / "cars", "e91", "BMW E91")
    from parsers.test_aim_xrk import build_xrk, gps_record, ecef_cm

    xrk = td / "watkins.xrk"
    xrk.write_bytes(build_xrk([(1, "A", "A", "", 10, 2)], samples=[(1, 5), (1, 6)])
                    + gps_record(t_ms=0, week=2432, tow_ms=222117040,
                                 ecef_cm=ecef_cm(42.33978, -76.92819, 450.0))
                    + gps_record(t_ms=40, week=2432, tow_ms=222117080,
                                 ecef_cm=ecef_cm(42.33979, -76.92818, 450.0)))
    x = garage.add_log(car, xrk)
    check("an .xrk dates itself from its GPS records", x["date"], "2026-08-18")
    check("...with the time, marked UTC because that is what it is",
          x["time"], "13:41:57 UTC")
    check("...and says where the date came from", "GPS records" in x["date_from"])
    check("...and keeps the instant it derived", x["gps_utc"], "2026-08-18T13:41:57Z")
    check("...and does not claim a local time it cannot know",
          "NOT local" in x["date_from"])

    # A name in the file must not become a name in the catalog. The catalog
    # travels and the log report is published; this car has had a name reach
    # the public pages once already, through a filename.
    named = td / "A Person_E46 M3_Some Track_0261.xrk"
    named.write_bytes(build_xrk([(1, "A", "A", "", 10, 2)], samples=[(1, 5), (1, 6)],
                                meta_blocks=[{"RCR": "A Person", "TRK": "Some Track"}]))
    try:
        garage.add_log(car, named)
        raise AssertionError("a filename repeating the recorded name must be refused")
    except SystemExit as e3:
        check("the door names the word that matched", "person" in str(e3).lower())
        check("...and says where it came from", "<hRCR" in str(e3))
    check("...and rolls back whole",
          not (car / "logs" / named.name).exists())

    # Renamed after the car, the same bytes are filable.
    ok_name = td / "e91_some-track_2026-08-18_0261.xrk"
    ok_name.write_bytes(named.read_bytes())
    r = garage.add_log(car, ok_name)
    check("a log named after the car goes in", r["file"], ok_name.name)
    check("...and the catalog carries no name", "person" not in json.dumps(r).lower())

    # No GPS, no date, and no invention.
    bare = td / "bare.xrk"
    bare.write_bytes(build_xrk([(1, "A", "A", "", 10, 2)], samples=[(1, 5), (1, 6)]))
    b = garage.add_log(car, bare)
    check("a log with neither a date nor GPS gets no date", b["date"], "")
    check("...and says that is why", "no GPS fixes" in b["date_from"])

print(f"{ok} checks passed")
