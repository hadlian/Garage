#!/usr/bin/env python3
"""Tests for the M800 .e35 reader and writer.

    python3 parsers/test_e35.py

Unlike the M1 test this one reads real files, because for this format the
samples ARE the point: every tune the car has ever run is committed under
cars/z4/source, and "the parser works" means it works on each of them. The
sweep below is that claim made checkable — every committed .e35, all three
lineages (Z4, factory, the 4.0-litre tune), must read all 8 tables with no
exception and no warning. A new tune dropped into m800-tunes/ is swept
automatically and held to the same standard. The factory and 4.0 files are
additionally pinned in detail, because they are the evidence for the axis
semantics (stored run / default-on-empty / single-site-on-empty) and the
first place a regression in those semantics would show.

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
# Every file reads 8/8 since the axis semantics were completed (2026-08-09):
# a stored axis is the ascending run, an all-zero allocation is the default
# axis where the map declares one (ign load) and a single-site axis where it
# does not (the comp tables). The factory file and the 4.0-litre tune, which
# used to refuse 5 tables each, are what proved those semantics.

# The corpus as of 2026-08-09. A subset check, not equality: new tunes may
# arrive, but none of these may go missing without this test noticing.
KNOWN = {
    "AxisAttrib.e35", "AuxTest.e35", "CommsTest.e35", "DigTest.e35", "Frank.e35",
    "IgnComps.e35", "SensorTest.e35",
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
    check(f"{p.name}: reads 8/8 tables",
          sum(1 for t in tables.values() if t["rows"]), 8)
    check(f"{p.name}: with no warnings",
          [w for t in tables.values() for w in t["warnings"]], [])

# ------------------------------------------------- the non-lineage lineages
# The factory calibration and the 4.0-litre tune are what proved the axis
# semantics; their reads are pinned so the semantics cannot regress silently.
start = e35.read_tables((SOURCE / "m800-tunes" / "Start.e35").read_bytes())
check("factory ign load axis is the 11-site default",
      (start["Ign Main"]["y"]["source"], len(start["Ign Main"]["y"]["values"])),
      ("default", 11))
check("factory ign table is flat 10.0 deg throughout — a uniform default fill, "
      "which is why it never could have fixed the site count either way",
      sorted({v for r in start["Ign Main"]["rows"] for v in r}), [10.0])
check("factory ign RPM axis — 11 stored sites 0-10000",
      start["Ign Main"]["x"]["values"], list(range(0, 10001, 1000)))
for name in ("Fuel AT Comp", "Fuel ET Comp", "Ign AT Comp",
             "Ign ET Comp", "Ign MAP Comp"):
    check(f"factory {name} is a single-site one-row table",
          (start[name]["y"]["source"], len(start[name]["rows"])),
          ("single-site", 1))
check("factory Fuel AT Comp row 0 carries the real curve",
      start["Fuel AT Comp"]["rows"][0][:6], [10.0, 8.0, 4.0, 0.0, -4.0, -8.0])

BEHRMAN = SOURCE / "m800-tunes" / "Mike Behrman....4.0....QUIET MODE....FINAL.e35 R1.e35"
beh = e35.read_tables(BEHRMAN.read_bytes())
check("the 4.0 tune STORES its ign load axis — 8 sites at 0x0AF84",
      (beh["Ign Main"]["y"]["source"], beh["Ign Main"]["y"]["values"]),
      ("stored", [0.0, 20.0, 40.0, 60.0, 70.0, 80.0, 90.0, 100.0]))
check("the 4.0 tune's ign table is 8 rows by 11 RPM columns",
      (len(beh["Ign Main"]["rows"]), len(beh["Ign Main"]["x"]["values"])),
      (8, 11))
check("the 4.0 tune's Ign ET Comp load axis fills its 11-slot allocation",
      (beh["Ign ET Comp"]["y"]["source"], len(beh["Ign ET Comp"]["y"]["values"])),
      ("stored", 11))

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
check("Ign Main is 11 load rows by 20 RPM columns",
      (len(tables["Ign Main"]["rows"]), len(tables["Ign Main"]["x"]["values"])),
      (11, 20))
check("Ign Main's load axis is the default (all-zero 11-slot allocation), "
      "eleven sites 0-100 — pinned from the ECU Manager screenshot of "
      "2026-08-11, which had been read as 21 sites 0-200",
      (tables["Ign Main"]["y"]["source"], tables["Ign Main"]["y"]["values"][:3],
       tables["Ign Main"]["y"]["values"][-1]),
      ("default", [0.0, 10.0, 20.0], 100.0))
# The row after the table is what the 21-site reading was rendering as
# calibration at loads 110-200. Pin it as OUTSIDE the table so the mistake
# cannot come back: it is stale content, and it does not resemble row 10.
import struct as _struct2
_ign_row11 = [_struct2.unpack_from("<h", data, 0x01072 + 11 * 0x6E + c * 2)[0] / 10
              for c in range(8)]
check("the row past Ign Main's last load site is stale, not calibration",
      _ign_row11, [20.0, 20.0, 20.0, 20.0, 20.0, 22.0, 22.0, 22.0])
check("Ign Main anchor cell — 11.0 deg at (load 0, RPM 0)",
      round(tables["Ign Main"]["rows"][0][0], 3), 11.0)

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

# a default-axis table is writable — its rows are as addressable as stored ones
sdata = (SOURCE / "m800-tunes" / "Start.e35").read_bytes()
snew, sold = e35.write_table_cell(sdata, "Ign Main", 50.0, 3000, 12.5)
check("the factory table's default-axis cell reads its flat 10.0", sold, 10.0)
check("and the write lands on the addressed cell",
      round(e35.read_tables(snew)["Ign Main"]["rows"][5]
            [e35.read_tables(snew)["Ign Main"]["x"]["values"].index(3000)], 3),
      12.5)

# an axis allocation holding garbage (nonzero, no ascending run) must refuse
# the whole table — read empty with a warning, write raises
garbled = bytearray(data)
import struct as _struct
_struct.pack_into("<HH", garbled, 0x0AC74, 5000, 100)   # fuel RPM axis: 5000, 100
gt = e35.read_tables(bytes(garbled))["Fuel Main"]
check("a garbled axis empties the table", gt["rows"], [])
check("and says why", "no ascending run" in gt["warnings"][0], True)
try:
    e35.write_table_cell(bytes(garbled), "Fuel Main", 0.0, 500, 15.3)
    raise AssertionError("writing a garbled-axis table should raise")
except ValueError:
    ok += 1

# ------------------------------------------------------------ config renaming
renamed = e35.set_config_name(data, "TEST COPY")
name_field = e35.read_mapped(renamed)["Config name string"]
check("the new name reads back", name_field["values"], ["TEST COPY"])
check("renaming changes nothing else",
      rounded(e35.read_tables(renamed)["Fuel Main"]["rows"]),
      rounded(fuel["rows"]))

# ------------------------------------- the comp axis attributions, save 10
# 0x0AFD8 is Fuel AT Comp's, proven by moving one breakpoint and watching one
# byte move. The other three copies must stay put, because "only one moved" IS
# the evidence — if a future edit to the reader made them move together, the
# attribution would be worthless and this is what would say so.
_axis = (SOURCE / "m800-tunes" / "AxisAttrib.e35").read_bytes()
_base = data
_moved = [c for c in (0x0AFD8, 0x0B022, 0x0B92C, 0x0B976)
          if _base[c:c + 52] != _axis[c:c + 52]]
check("save 10 moved exactly one temperature-axis copy", _moved, [0x0AFD8])
check("and it moved the first site, -50 -> -45",
      _struct.unpack_from("<h", _axis, 0x0AFD8)[0], -450)
check("the four copies have the site counts that separated them",
      [len(e35.read_tables(_base)[n]["x"]["values"])
       for n in ("Fuel AT Comp", "Fuel ET Comp", "Ign AT Comp", "Ign ET Comp")],
      [26, 26, 18, 20])
check("AxisAttrib still reads all eight tables clean",
      (len(e35.read_tables(_axis)),
       [w for x in e35.read_tables(_axis).values() for w in x.get("warnings", [])]),
      (8, []))

# ------------------------------------ digital input functions, and their limits
_dig = e35.digital_input_functions(data)
check("ten slots, Dig In 1-4 then Sw In 1-6",
      [n for n, _, _ in _dig],
      ["Dig In 1", "Dig In 2", "Dig In 3", "Dig In 4",
       "Sw In 1", "Sw In 2", "Sw In 3", "Sw In 4", "Sw In 5", "Sw In 6"])
check("the four digital inputs are Speed Measure, unflagged — the pin array "
      "independently puts the wheel speeds on Dig1-Dig4",
      [f for _, _, f in _dig[:4]], ["Speed Measure"] * 4)
# The flag is the point. Speed Limit is read off a list by position, which is
# exactly what was wrong for the aux table, so it must NOT render as fact.
check("Sw In 5 is flagged, not asserted", _dig[8][2], "Speed Limit?")
check("Sw In 5's raw byte", _dig[8][1], 0x10)
check("Off is unflagged — the factory file has all ten slots zero",
      _dig[4][2], "Off")
_fac = e35.digital_input_functions((SOURCE / "m800-tunes" / "Start.e35").read_bytes())
check("the factory calibration configures no digital input at all",
      {f for _, _, f in _fac}, {"Off"})
_40 = e35.digital_input_functions(
    (SOURCE / "m800-tunes" / "Mike Behrman....4.0....QUIET MODE....FINAL.e35 R1.e35").read_bytes())
check("the 4.0 litre shares the speed inputs and not the switch",
      [f for _, _, f in _40[:4]] + [_40[8][2]], ["Speed Measure"] * 4 + ["Off"])

check("firing order reads the BMW straight-six order on every Z4 tune",
      list(data[0x02CB9:0x02CBF]), [1, 5, 3, 6, 2, 4])

# ------------------------------------------------- channel naming is 0-based
# The .e35's ids index ECU Manager's own list from ZERO. This was 1-based
# master.chl until 2026-08-11 — the DASH's list — which is off by one AND
# diverges past id 16. Both faults hid because the two lists share a head, so
# these checks deliberately pin ids on BOTH sides of the divergence.
check("id 0 is RPM, and is a real channel rather than 'not established'",
      e35.channel_name(0), "RPM")
check("id 1 is Throttle Position, NOT RPM — this is the off-by-one",
      e35.channel_name(1), "Throttle Position")
check("id 16 is Vertical G Force — the entry master.chl does not have here",
      e35.channel_name(16), "Vertical G Force")
check("id 21 is Exhaust Gas Temp 1, past the divergence",
      e35.channel_name(21), "Exhaust Gas Temp 1")
check("ids past the extracted run stay unnamed rather than guessed",
      e35.channel_name(391), None)
check("the dash's space is kept separate and still 1-based",
      e35.ANCHORS.get(1), "RPM")
_named = sum(1 for s in e35.parse_datasets(data) for i in s["ids"]
             if e35.channel_name(i))
check("78 of the 79 selected channels resolve", _named, 78)

# ------------------------------------------- the name vocabulary stays unbound
# formats/e35_names.json is ECU Manager's own name strings, and the one thing
# it must never grow is an offset. Binding the Nth name to the Nth parameter
# record was tried on 2026-08-10: it matched three controlled-edit anchors and
# then contradicted four, and one wrong name reached the map before it was
# caught (see e35_map.json, winemp_name_list). Prose saying "do not join this
# to an offset" does not stop anyone; this does.
import json as _json
_names = _json.loads((ROOT / "formats" / "e35_names.json").read_text(encoding="utf-8"))
check("the vocabulary carries a warning", "WARNING" in _names, True)
# Pin the shape exactly rather than grepping for the word "offset" — several
# real names contain "Offset" ("Fuel Second Offset"), so a substring scan would
# pass or fail on capitalisation. An exact key set fails on ANY new key.
check("top-level shape is pinned", sorted(_names),
      sorted(["format", "source", "WARNING", "channels_caveat", "blob_note",
              "runs", "vocabulary"]))
for _r in _names["runs"]:
    check(f"run {_r['exe_span']} is names only",
          sorted(_r), sorted(["exe_span", "also_at", "count", "names", "landmarks"]))
    check(f"run {_r['exe_span']} count matches", _r["count"], len(_r["names"]))
    check(f"run {_r['exe_span']} holds only strings",
          all(isinstance(n, str) for n in _r["names"]), True)
check("both known table names survive as DISTINCT entries",
      {"Fuel FT Comp", "Fuel FP Comp"} <= set(_names["vocabulary"]), True)

# ------------------------------------------------------------------- triage
check("all zero", e35.block_state([[0, 0], [0, 0]]), "zero")
check("one value everywhere", e35.block_state([[5, 5], [5, 5]]), "uniform")
check("identical rows", e35.block_state([[1, 2], [1, 2]]), "flat-rows")
check("real data", e35.block_state([[1, 2], [3, 4]]), "shaped")

print(f"{ok} checks passed")
