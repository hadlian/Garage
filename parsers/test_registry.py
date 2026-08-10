#!/usr/bin/env python3
"""Tests for the format registry.

    python3 parsers/test_registry.py

Two kinds of evidence, matching how the registry will be used:

- The committed cars are the real fixtures. Every device a car.json declares
  must detect as the format the manifest says, and its bytes must pass that
  format's sniff — this is the check that keeps the registry keys and the
  manifests from drifting apart, and it sweeps real exports the way
  test_e35.py sweeps the tunes.
- The .ld path is synthetic, built here byte by byte, because no log is
  committed (run data stays local, by design).

No framework. Failures raise.
"""
import pathlib, json, struct, sys, tempfile

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
import parsers
from parsers import motec_ld

ROOT = pathlib.Path(__file__).parents[1]

ok = 0


def check(label, got, want):
    global ok
    if got != want:
        raise AssertionError(f"{label}\n  got  {got!r}\n  want {want!r}")
    ok += 1


# ---------------------------------------------------- manifests vs. registry
# (format, path) for every parseable device the committed cars declare.
fixtures = []
for car_json in sorted(ROOT.glob("cars/*/car.json")):
    car = json.loads(car_json.read_text(encoding="utf-8"))
    for role, dev in car["devices"].items():
        f = car_json.parent / "source" / dev["file"]
        if dev.get("format") is None:
            # the M3's harness PDF: hand-entered facts, correctly unreadable
            check(f"{car['car']} {role}: no format, detect agrees",
                  parsers.detect(f), None)
            continue
        check(f"{car['car']} {role}: format is registered",
              dev["format"] in parsers.REGISTRY, True)
        check(f"{car['car']} {role}: detect({f.name})",
              parsers.detect(f), dev["format"])
        fixtures.append((dev["format"], f))

check("both cars contributed fixtures", len(fixtures) >= 5, True)

# every committed export passes its own format's sniff (or the format has none)
for fmt, f in fixtures:
    check(f"sniff corroborates {f.name}", parsers.sniff(f) in (True, None), True)

# and no sniff claims another format's file — false positives are what would
# make the intake step's warning worthless
for fmt, entry in parsers.REGISTRY.items():
    if entry["sniff"] is None:
        continue
    for other_fmt, f in fixtures:
        if other_fmt == fmt:
            continue
        check(f"{fmt} sniff rejects {f.name}", parsers.sniff(f, fmt), False)

# ------------------------------------------------------------ unknown files
check("unknown extension detects as None", parsers.detect("notes.txt"), None)
try:
    parsers.parse(ROOT / "README.md")
    raise AssertionError("parse() accepted a file with no format")
except ValueError as e:
    check("parse() refuses, naming the known extensions",
          ".e35" in str(e) and ".zconf2" in str(e), True)

# ------------------------------------------------- smoke-parse the real cars
by_fmt = dict(fixtures)
smoke = {
    "motec_pdm":   lambda d: len(d["outputs"]) > 0,
    "aim_zconf":   lambda d: d["channel_count"] > 0,
    "motec_c1212": lambda d: len(d["channels"]) > 0 and d["name"] != "?",
    "motec_e35":   lambda d: bool(d["name"]) and d["name"] != "?",
    "motec_m1pkg": lambda d: len(d["summary"]) > 0,
}
for fmt, must_hold in smoke.items():
    check(f"registry parse of {fmt} returns substance",
          must_hold(parsers.parse(by_fmt[fmt], fmt=fmt)), True)

# ------------------------------------------------------- car context (e35)
# The sibling-tunes directory is the car's fact; the registry resolves it from
# the device entry rather than the parser reaching for it.
z4 = json.loads((ROOT / "cars/z4/car.json").read_text(encoding="utf-8"))
ecu_dev = z4["devices"]["ecu"]
ecu_file = ROOT / "cars/z4/source" / ecu_dev["file"]
bare = parsers.parse(ecu_file, fmt="motec_e35")
check("e35 without car context surveys no siblings", bare["peers"], [])
with_car = parsers.parse(ecu_file, fmt="motec_e35",
                         car_dir=ROOT / "cars/z4", device=ecu_dev)
check("e35 with car context surveys the sibling tunes",
      len(with_car["peers"]) > 10, True)

# ------------------------------------------------------------- synthetic .ld
# Layout per motec_ld's docstring: header pointers at +0x08/+0x0C, date/time/
# label strings, one 124-byte channel block, samples contiguous per channel.
buf = bytearray(0x240)
struct.pack_into("<II", buf, 8, 0x1A0, 0x220)        # meta_ptr, data_ptr
buf[0x5E:0x68] = b"10/08/2026"
buf[0x7E:0x86] = b"12:00:00"
buf[0x15E:0x16B] = b"registry test"
buf[0x1A0:0x1A0 + motec_ld.CHAN_LEN] = struct.pack(  # past the header strings
    motec_ld.CHAN_FMT,
    0, 0, 0x220, 4,         # prev, next, data_ptr, n
    1, 3, 2, 10,            # id (1 = RPM in the shared space), dtype, size, freq
    0, 1, 1, 0,             # shift, mul, scale, dec
    b"RPM", b"RPM", b"rpm")
struct.pack_into("<4h", buf, 0x220, 1000, 2000, 3000, -1)

with tempfile.TemporaryDirectory() as td:
    ld = pathlib.Path(td) / "synthetic.ld"
    ld.write_bytes(bytes(buf))
    check("synthetic .ld detects", parsers.detect(ld), "motec_ld")
    check("synthetic .ld passes the structural sniff", parsers.sniff(ld), True)
    log = parsers.parse(ld)
    check("log date reads", log["date"], "10/08/2026")
    check("log label reads", log["label"], "registry test")
    check("one channel, named", [c["name"] for c in log["channels"]], ["RPM"])
    ch, vals = motec_ld.channel(log, bytes(buf), "RPM")
    check("samples decode in engineering units (0xFFFF is -1, not 65535)",
          vals, [1000.0, 2000.0, 3000.0, -1.0])
    # other formats must not claim it: bytes 0-1 are zero like an .e35's, so
    # this is the case that would catch a lazy e35 sniff
    for fmt, entry in parsers.REGISTRY.items():
        if entry["sniff"] is None or fmt == "motec_ld":
            continue
        check(f"{fmt} sniff rejects the synthetic .ld",
              parsers.sniff(ld, fmt), False)

print(f"{ok} checks passed")
