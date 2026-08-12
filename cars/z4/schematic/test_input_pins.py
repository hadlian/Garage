#!/usr/bin/env python3
"""The Z4's M800 pinout, checked against the calibration it was read beside.

    python3 cars/z4/schematic/test_input_pins.py

data/m800_input_pins.json is TRANSCRIPTION — hand-entered from photographs of
ECU Manager's Input Pins Setup. Nothing parses it out of the .e35, because the
pin assignment is not in the .e35. That makes it the least trustworthy data in
this car's folder, and the 2026-08-09 version of it proves the point: it was
wrong in almost every analog assignment, off by one pin, and nothing caught
that for two days.

Two columns of those screens ARE in the file, as per-channel arrays keyed by
channel id with index = id - 1: the Filter column at 0x08973, and the Diag
Lo/Hi columns at 0x08B36 / 0x08BB6. This suite holds the transcription against
them. It cannot check a pin assignment — the arrays are keyed by channel, not
by pin — but a transcription that gets the filters and the diagnostic
thresholds right, in channel order, is one that was read off the right rows.

What it would have caught in the old file: nothing. That is the honest limit,
and it is why the pin columns carry their own warning in the JSON. What it
does catch is the next edit that renumbers a channel or mistypes a threshold.

No framework. Failures raise.
"""
import json, pathlib, struct, sys

HERE = pathlib.Path(__file__).resolve().parent
CAR = HERE.parent
ROOT = HERE.parents[2]

PINS = json.loads((CAR / "data" / "m800_input_pins.json").read_text(encoding="utf-8"))
CALIB = (CAR / "source" / json.loads(
    (CAR / "car.json").read_text(encoding="utf-8"))["devices"]["ecu"]["file"]).read_bytes()

FILTER_BASE = 0x08973
DIAG_LO_BASE, DIAG_HI_BASE = 0x08B36, 0x08BB6

ok = 0


def check(label, got, want):
    global ok
    if got != want:
        raise AssertionError(f"{label}\n  got  {got!r}\n  want {want!r}")
    ok += 1


def raw_diag(v):
    """Screen volts -> stored integer. The sentinels are already raw."""
    return int(v) if abs(v) > 100 else round(v * 1000)


# Every channel that carries an id and a measured column. The DBW, speed and
# user tabs are skipped here on purpose: their rows have no channel id in the
# JSON, because which id they occupy has not been established.
rows = [c for tab in PINS["tabs"].values() for c in tab if c.get("id")]
check("the file has ids to check against", len(rows) >= 20, True)

# ---------------------------------------------------------------- filters
checked = 0
for c in rows:
    if c.get("filter") is None:
        continue
    idx = c["id"] - 1
    stored = CALIB[FILTER_BASE + idx]
    check(f"filter for {c['short']} (id {c['id']}, array index {idx})", stored, c["filter"])
    checked += 1
check("enough configured channels carried a filter to be worth checking",
      checked >= 9, True)

# ------------------------------------------------------------ diagnostics
# Lambda 1 and 2 are the known divergence: the screen shows the sentinel pair
# and the arrays hold 100/4900. The JSON records the screen, the file records
# something stale — see cross_check.the_two_that_differ. Excluded by name so
# that if either side ever changes, this list stops matching and someone looks.
DIVERGENT = {"La1", "La2"}
checked = 0
for c in rows:
    if c.get("diag_lo") is None or c["short"] in DIVERGENT:
        continue
    idx = c["id"] - 1
    lo = struct.unpack_from("<h", CALIB, DIAG_LO_BASE + 2 * idx)[0]
    hi = struct.unpack_from("<h", CALIB, DIAG_HI_BASE + 2 * idx)[0]
    check(f"diag pair for {c['short']} (id {c['id']})",
          (lo, hi), (raw_diag(c["diag_lo"]), raw_diag(c["diag_hi"])))
    checked += 1
check("enough channels carried a diag pair", checked >= 8, True)

# The one value that is unique in the whole array, and the reason the index
# base is not in doubt: Gear Sensor Voltage's -1.000/6.000 V.
gear = [c for c in rows if c["short"] == "Gear V"][0]
check("Gear Sensor Voltage is the -1000/6000 slot, at id 18",
      (gear["id"],
       struct.unpack_from("<h", CALIB, DIAG_LO_BASE + 2 * (gear["id"] - 1))[0],
       struct.unpack_from("<h", CALIB, DIAG_HI_BASE + 2 * (gear["id"] - 1))[0]),
      (18, -1000, 6000))

# Unconfigured channels must hold the sentinel pair. This is what makes the
# blank rows on screen meaningful rather than merely unphotographed.
for c in rows:
    if c.get("pin") is not None:
        continue
    idx = c["id"] - 1
    lo = struct.unpack_from("<h", CALIB, DIAG_LO_BASE + 2 * idx)[0]
    hi = struct.unpack_from("<h", CALIB, DIAG_HI_BASE + 2 * idx)[0]
    check(f"unconfigured {c['short']} holds the sentinel pair", (lo, hi), (-32768, 32767))

# ------------------------------------------------------- internal coherence
# pin_usage is a second copy of the same facts, written pin-first. Two copies
# that can disagree is how a data file rots, so they are held together here.
assigned = {}
for tab, chans in PINS["tabs"].items():
    for c in chans:
        p = c.get("pin")
        if p and not p.startswith("<None>"):
            assigned.setdefault(p, []).append(c["short"])
for pin, users in sorted(assigned.items()):
    if pin not in PINS["pin_usage"]:
        continue
    for u in users:
        full = [c for tab in PINS["tabs"].values() for c in tab if c["short"] == u][0]["channel"]
        check(f"pin_usage[{pin}] mentions {full}", full in PINS["pin_usage"][pin], True)

doubles = {p for p, u in assigned.items() if len(u) > 1}
check("AV4 is the only pin carrying two channels", doubles, {"AV4"})

# ------------------------------------------------------ the pins are DECODED
# The whole pin column now comes out of the calibration, so it can be checked
# absolutely rather than for self-consistency. This is the assertion that would
# have caught the 2026-08-11 mistake: the screenshots were of a TEST SAVE whose
# pins DigTest had reassigned, and sixteen channels were written down wrong.
sys.path.insert(0, str(ROOT))
from parsers.motec_e35 import read_input_pins, decode_input_resource

decoded = read_input_pins(CALIB)
for tab in PINS["tabs"].values():
    for c in tab:
        if not c.get("id") or not c.get("pin") or str(c["pin"]).startswith("<None>"):
            continue
        check(f"{c['short']} pin agrees with the calibration", decoded.get(c["id"]), c["pin"])

check("the tracked tune is NOT the one the screenshots were taken from — "
      "IgnComps moved Lambda 1 to Dig1, and this file must not say that",
      decoded[5], "AT6")
check("the four wheel speeds are on the M800's own digital inputs here",
      [decoded[i] for i in (54, 55, 56, 57)], ["Dig1", "Dig2", "Dig3", "Dig4"])
check("the encoding's family boundaries",
      [decode_input_resource(v) for v in (1, 2, 16, 17, 20, 21, 24, 33)],
      ["AV1", "AT1", "AT8", "Dig1", "Dig4", "Ex D1", "Ex D4", "Ex A9"])
check("zero is not a pin", decode_input_resource(0), None)

print(f"{ok} checks passed")
