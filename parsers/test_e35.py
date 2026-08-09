#!/usr/bin/env python3
"""Tests for the M800 .e35 reader and writer.

    python3 parsers/test_e35.py

Unlike the M1 test this one reads real files, because for this format the
samples ARE the point: every tune the car has ever run is committed under
cars/z4/source, and "the parser works" means it works on each of them. The
sweep below is that claim made checkable — every committed .e35 must parse
without an exception, and must land exactly where the matrix says: full
8/8 tables for the Z4 lineage, a clean refusal (3/8 plus a warning) for the
two files that store their load axis elsewhere. A new tune dropped into
m800-tunes/ is swept automatically and held to the 8/8 standard until it is
deliberately listed as an outlier.

Content values are pinned from the screenshot-anchored session of 2026-08-09
(see cars/z4/docs/05-e35-terrain.md); they are what "correct" means here.

No framework. Failures raise.
"""
import pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
from parsers import motec_e35 as e35

ROOT = pathlib.Path(__file__).parents[1]
SOURCE = ROOT / "cars" / "z4" / "source"
BASELINE = SOURCE / "Z4 config 12_19_25test.e35"

ok = 0


def check(label, got, want):
    global ok
    if got != want:
        raise AssertionError(f"{label}\n  got  {got!r}\n  want {want!r}")
    ok += 1


def rounded(rows, nd=3):
    return [[round(v, nd) for v in r] for r in rows]


# ------------------------------------------------------------------ the sweep
# Files that do NOT read fully, and why. Start.e35 is the factory calibration
# and the Behrman file is a 4.0-litre tune: both store the Effcy % load axis
# at a different address than the Z4 lineage (see e35_map.json open_questions)
# and the parser must refuse them with a warning, not size their tables by a
# guess. If step 2 ever locates those axes, move them out of this dict.
OUTLIERS = {
    "Start.e35": 3,
    "Mike Behrman....4.0....QUIET MODE....FINAL.e35 R1.e35": 3,
}

# The corpus as of 2026-08-09. A subset check, not equality: new tunes may
# arrive, but none of these may go missing without this test noticing.
KNOWN = {
    "DigTest.e35", "Frank.e35", "IgnComps.e35", "SensorTest.e35",
    "save4.e35", "Start.e35",
    "Mike Behrman....4.0....QUIET MODE....FINAL.e35 R1.e35",
    "Z4 config 12_19_25test.e35", "Z4 config 2_1_25.e35",
    "Z4 config 2_1_25test.e35", "Z4 LambdaChange.e35",
    "Z4-3.4Stroker404whp.e35TC.e35", "Z4QRW23.e35",
    "Z4QRW23.e35AFTERCLASS.e35", "Z4QRWTune.e35",
    "z4_2019_TE_gears-TC dyno LSC 2016-01.e35",
}

corpus = sorted(SOURCE.rglob("*.e35"))
check("no committed tune has gone missing",
      KNOWN - {p.name for p in corpus}, set())

for p in corpus:
    data = p.read_bytes()
    check(f"{p.name}: fixed 72 KB", len(data), 73728)
    ecu = e35.parse_ecu(p)          # any exception here is itself the failure
    check(f"{p.name}: parse_ecu returns a name", isinstance(ecu["name"], str), True)
    tables = e35.read_tables(data)
    check(f"{p.name}: all eight tables attempted", len(tables), 8)
    read = sum(1 for t in tables.values() if t["rows"])
    if p.name in OUTLIERS:
        check(f"{p.name}: known outlier reads exactly its safe tables",
              read, OUTLIERS[p.name])
        warned = [n for n, t in tables.items() if t["warnings"]]
        check(f"{p.name}: the unread tables carry warnings, not silence",
              len(warned), 8 - OUTLIERS[p.name])
        check(f"{p.name}: the warning names the missing axis run",
              all("no ascending run" in w
                  for t in tables.values() for w in t["warnings"]), True)
    else:
        check(f"{p.name}: reads 8/8 tables", read, 8)
        check(f"{p.name}: with no warnings",
              [w for t in tables.values() for w in t["warnings"]], [])

# --------------------------------------------------------- baseline content
# The working tune, against values read off ECU Manager's own screens.
data = BASELINE.read_bytes()
ecu = e35.parse_ecu(BASELINE)
check("config name", ecu["name"], "Z4 config 12_19_25test")
check("the QRW notes block is found",
      any("8300 Revlimit" in n for n in ecu["notes"]), True)
check("channel selections", len(ecu["channels"]), 79)

tables = e35.read_tables(data)
check("table names", list(tables),
      ["Fuel Main", "Lambda Table", "Fuel AT Comp", "Fuel ET Comp",
       "Ign AT Comp", "Ign ET Comp", "Ign MAP Comp", "Ign Main"])

fuel = tables["Fuel Main"]
check("Fuel Main RPM axis — 19 sites, 0-9000 (save 8 confirmed this)",
      fuel["x"]["values"], list(range(0, 9001, 500)))
check("Fuel Main load axis — 14 sites",
      fuel["y"]["values"],
      [0.0, 2.0, 5.0, 10.0, 15.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0,
       80.0, 90.0, 100.0])
check("Fuel Main unit", fuel["unit"], "% IJPU")
check("Fuel Main bottom-left cell (load 0, RPM 0)",
      round(fuel["rows"][0][0], 3), 16.5)
check("Fuel Main top-right cell (load 100, RPM 9000)",
      round(fuel["rows"][-1][-1], 3), 54.4)
check("Ign Main is 21 load rows by 20 RPM columns",
      (len(tables["Ign Main"]["rows"]), len(tables["Ign Main"]["x"]["values"])),
      (21, 20))

# ----------------------------------------------------------------- the writer
# One cell changed, addressed by axis values; everything else must survive.
new, old = e35.write_table_cell(data, "Fuel Main", 0.0, 500, 15.3)
check("the old value comes back", old, 14.0)
check("the input bytes are untouched", data, BASELINE.read_bytes())
check("the output is the same size", len(new), len(data))
after = e35.read_tables(new)
check("the cell reads back", round(after["Fuel Main"]["rows"][0][1], 3), 15.3)
patched = rounded(after["Fuel Main"]["rows"])
patched[0][1] = round(fuel["rows"][0][1], 3)
check("no other Fuel Main cell moved", patched, rounded(fuel["rows"]))
for name in list(tables)[1:]:
    check(f"{name} is untouched by the write",
          rounded(after[name]["rows"]), rounded(tables[name]["rows"]))

# a near miss must refuse, not tune the neighbouring cell
try:
    e35.write_table_cell(data, "Fuel Main", 0.0, 501, 15.3)
    raise AssertionError("a non-site RPM value should raise")
except ValueError as e:
    check("the refusal lists the real sites", "9000" in str(e), True)

# and an outlier file must refuse the write outright — its axes are unread
try:
    e35.write_table_cell((SOURCE / "m800-tunes" / "Start.e35").read_bytes(),
                         "Ign Main", 0.0, 500, 15.3)
    raise AssertionError("writing an axis-unresolved file should raise")
except ValueError:
    ok += 1

# ------------------------------------------------------------ config renaming
renamed = e35.set_config_name(data, "TEST COPY")
name_field = e35.read_mapped(renamed)["Config name string"]
check("the new name reads back", name_field["values"], ["TEST COPY"])
check("renaming changes nothing else",
      rounded(e35.read_tables(renamed)["Fuel Main"]["rows"]),
      rounded(fuel["rows"]))

# ------------------------------------------------------------------- triage
check("all zero", e35.block_state([[0, 0], [0, 0]]), "zero")
check("one value everywhere", e35.block_state([[5, 5], [5, 5]]), "uniform")
check("identical rows", e35.block_state([[1, 2], [1, 2]]), "flat-rows")
check("real data", e35.block_state([[1, 2], [3, 4]]), "shaped")

print(f"{ok} checks passed")
