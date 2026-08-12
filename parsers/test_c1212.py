#!/usr/bin/env python3
"""Tests for the MoTeC C1212 dash reader.

    python3 parsers/test_c1212.py

This suite exists because of what a survey on 2026-08-12 found: the Dash Manager
folder holds 226 configs of this car spanning 31 distinct file sizes, and only
the 63 at exactly 1,438,121 bytes carry the map's tagged sections where the map
says they are. (The first version of this survey said 47 configs, 21 sizes and 8
passing — it had missed the "From Dash Backups" subfolder entirely. Rescanned
recursively 2026-08-12.) On the other 39 the fixed offsets land in unrelated content
and the reader returned plausible nonsense — Demo.c1212v64 reported ZERO
channels while the display-slot offset read "LAP NUMBER". Nothing refused, and
nothing warned.

So the first thing checked here is the refusal, and the second is that the
decode still holds on the file it was derived from. Content values are pinned
from the Display Setup screenshots of 2026-08-12.

No framework. Failures raise.
"""
import pathlib, struct, sys

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
from parsers import motec_c1212 as c1212

ROOT = pathlib.Path(__file__).parents[1]
TRACKED = ROOT / "cars" / "z4" / "source" / "C1212 Alsense.c1212v64"

ok = 0


def check(label, got, want):
    global ok
    if got != want:
        raise AssertionError(f"{label}\n  got  {got!r}\n  want {want!r}")
    ok += 1


data = TRACKED.read_bytes()

# ------------------------------------------------------- the layout gate
check("the tracked config satisfies every declared section tag",
      c1212.validate_layout(data), (True, 8, 8))

# Corrupt one tag in a copy. This is the cheap stand-in for a differently-laid-
# out file: a 1.4 MB fixture is not worth committing to prove a guard fires.
broken = bytearray(data)
broken[0x154600:0x154607] = b"XXXXXXX"          # the CHANL_D tag
gate, hit, total = c1212.validate_layout(bytes(broken))
check("moving one tag fails the gate", (gate, hit, total), (False, 7, 8))

try:
    c1212.parse_dash(TRACKED)
except Exception as e:                          # noqa: BLE001 - any raise is the failure
    raise AssertionError(f"the tracked config must parse: {e}")
ok += 1

# ------------------------------------------------------- what it decodes
d = c1212.parse_dash(TRACKED)
check("113 channel records", len(d["channels"]), 113)
# 29, not 28: TWO of them are named "VCS TransmitCompound full". The reader
# used to dedupe by name and dropped the second, hiding a ten-binding compound.
check("29 CAN templates, two of which share a name", len(d["can"]), 29)
check("both VCS TransmitCompound blocks are read, at their own offsets",
      sorted((m["off"], len(m["chans"])) for m in d["can"]
             if m["name"] == "VCS TransmitCompound full"),
      [(0xCE7C, 28), (0xEECC, 10)])
check("63 pins across 2 devices",
      (sum(len(x["pins"]) for x in d["devices"]), len(d["devices"])), (63, 2))

# NOTHING is truncated any more. The cap was 48 slots — three 16-record
# sub-arrays — which cut the 0xCE7C compound off at 9 records of 28 and made it
# disagree with a Communications Setup screenshot. Raised to 160 after measuring
# the count flat at 160, 176 and 256 across every template.
check("no template is read short any more",
      sorted(m["name"] for m in d["can"] if m.get("truncated")), [])
check("the big three are now read whole",
      sorted((m["name"], len(m["chans"])) for m in d["can"]
             if m["name"] in ("MoTeC M800 (V3.3+) Set 1", "PDM Output Status")),
      [("MoTeC M800 (V3.3+) Set 1", 77), ("PDM Output Status", 32)])

# --------------------------------------------- display field slots, 0xCC
# Located by checklist save 1: label at +0x00, second entry at +0x42, entry
# count u16 at +0x9E. Six slots per page, and the counts are what the edit
# moved, so they are the thing most worth pinning.
def slot(base, i):
    o = base + i * 0xCC
    first = data[o:o + 24].split(b"\x00")[0].decode("latin1")
    return first, struct.unpack_from("<H", data, o + 0x9E)[0]


RACE, PRACTICE = 0x1137E6, 0x115262
check("RACE page Number 1-6, from the Display Setup screen",
      [slot(RACE, i) for i in range(6)],
      [("LF TIRE PRESSURE", 2), ("OIL PRESSURE", 1), ("LR TIRE PRESSURE", 2),
       ("RF TIRE PRESSURE", 2), ("ENGINE TEMP", 1), ("RR TIRE PRESSURE", 2)])
check("PRACTICE page Number 1-6, every slot a single entry",
      [slot(PRACTICE, i) for i in range(6)],
      [("ENGINE TEMP", 1), ("OIL PRESSURE", 1), ("SPEED", 1),
       ("LAMBDA 1", 1), ("ENG OIL TEMP", 1), ("BATTERY", 1)])

# The Bottom-list labels share the within-slot pitch and are NOT slots. The
# count field is what tells them apart, so pin that it stays zero there.
check("a Bottom-list label carries no entry count",
      struct.unpack_from("<H", data, 0x11259E + 0x9E)[0], 0)

# ------------------------------------------- the reverse-gear cross-check
# The dash transmits 0x118 on bytes 0/2/4 only, and the PDM reads reverse gear
# from byte 6 — so PDM pin 29 back-up lights can never fire. A real fault, and
# this is the assertion that notices if either side is ever fixed.
tx = [m for m in d["can"] if m["name"].startswith("Transmitt to PDM")][0]
check("0x118 still binds bytes 0, 2 and 4 only",
      (tx["id"], sorted(e["pos"] for e in tx["chans"])), (0x118, [0, 2, 4]))

# ------------------------------------------- the evidence for a confirmed layout
# PIN_CHANNEL_BINDING is confirmed on the strength of one controlled edit, and
# until 2026-08-12 the file that made it had never been tracked - the claim
# existed only as a paragraph. It is archived now, and this holds it to the
# claim. It is a DIFFERENT LAYOUT (3/8 tags) so the gate refuses it: reading it
# with strict=False is the intended use of that flag, not a workaround.
EVID = ROOT / "cars" / "z4" / "source" / "c1212-configs" / "Alsense NameTest1.c1212v64"
if EVID.exists():
    check("the evidence file is a layout this map does NOT fit",
          c1212.validate_layout(EVID.read_bytes())[0], False)
    ev = c1212.parse_dash(EVID, strict=False)
    check("it carries one channel more than the baseline",
          (len(ev["channels"]), len(d["channels"])), (114, 113))
    check("ZZTESTCHAN exists and Rear Right Shock Pot survives it",
          ("ZZTESTCHAN (RRSP)" in ev["channels"],
           "Rear Right Shock Pot (RRSP)" in ev["channels"]), (True, True))
    o7 = [x for x in ev["devices"][0]["pins"] if x["n"] == 7][0]["chan"]
    b7 = [x for x in d["devices"][0]["pins"] if x["n"] == 7][0]["chan"]
    check("device-1 ordinal 7 is what moved", (b7, o7),
          ("Rear Right Shock Pot", "ZZTESTCHAN"))

# ----------------------------------------------------- the CAN bus rate
# Confirmed by checklist save 2: the owner changed CAN 1 from 1M to 500K and
# this one u16 moved. The car runs 1M on both buses, so the baseline reads 1
# twice. FlagTest is the test file carrying 500K and must never reach the dash.
check("CAN 1 rate reads 1M on the tracked config",
      struct.unpack_from("<H", data, 0x111FCA)[0], 1)
check("CAN 2 reads 1M too, which the owner confirms",
      struct.unpack_from("<H", data, 0x111FCC)[0], 1)
FLAG = ROOT / "cars" / "z4" / "source" / "c1212-configs" / "Alsense FlagTest.c1212v64"
if FLAG.exists():
    check("FlagTest carries 500K on CAN 1 — the edit that confirmed the field",
          struct.unpack_from("<H", FLAG.read_bytes(), 0x111FCA)[0], 2)

# ------------------------------------- built-in names won from the ordering
# The compound-channel ordering is confirmed by four anchors bracketing the
# list, and it names eight built-in ids the file stores no text for. Pinning
# the four ANCHORS rather than the eight conclusions: the anchors are what the
# ordering rests on, so if the dash's own records ever stop naming them the
# eight names lose their footing and this is where that shows.
for cid, want in ((121, "Ground Speed"), (1, "RPM"),
                  (170, "Wheel Speed FL"), (171, "Wheel Speed FR")):
    got = next((e["label"] for m in d["can"] for e in m["chans"]
                if (e["src"] or e["dst"]) == cid and e["label"]), None)
    check(f"anchor id {cid} is still named by the dash's own records", got, want)

# ------------------------------------------------- the CAN 1 bus mode candidate
# 0x111FC8 is a CANDIDATE, not a decode: it reads 0, CAN sits at dropdown
# position 0, and it is adjacent to the confirmed rate. 0 is also what dead
# space reads, which is exactly why it is pinned - if a future save moves it,
# this check fails and the candidate becomes a decode.
check("CAN 1 mode candidate still reads 0 (CAN)",
      struct.unpack_from("<H", data, 0x111FC8)[0], 0)

# The template flag words. The guess that they held direction, rate and frame
# format is falsified on all three counts, so these values are pinned as raw
# FACTS with no interpretation - they are what a future hypothesis must explain.
flagged = {m["name"]: m["raw"] for m in d["can"] if m["raw"] > 0x7FF}
check("only five templates carry upper bits at +0x1FB4", flagged,
      {"Display buttons PDM": 0x5A180524, "ABS_M4_0x24A Receive": 0x1C7B024A,
       "MoTeC M800 (V3.3+) Set 1": 0x1C7905F0, "Expander Inputs": 0x1F8500F0,
       "Tire Pressure": 0xF433})
check("+0x1FB8 takes only six values across the 29 templates",
      sorted({m["flags"] for m in d["can"]}),
      [0, 170, 65536, 65591, 65597, 262301])
# Two templates name an id that only matches after the 11-bit mask, which is
# what rules the upper bits out of being a wider (29-bit extended) address.
import re
named = {m["name"]: (int(re.search(r"0x([0-9A-Fa-f]{3})", m["name"]).group(1), 16), m["id"])
         for m in d["can"] if m["raw"] > 0x7FF and re.search(r"0x[0-9A-Fa-f]{3}", m["name"])}
check("on every flagged template that names its id, the MASKED value is the match",
      named, {"ABS_M4_0x24A Receive": (0x24A, 0x24A)})

# ---------------------------------------------- the bare built-in id count
# These are the numbers the map's open question used to restate in prose, where
# they went stale twice - once when the width filter withdrew phantom bindings
# and once when the compound ordering named eight built-ins. Computed here so a
# change fails loudly instead of quietly contradicting the map.
bound = [e for m in d["can"] for e in m["chans"] if (e["src"] or e["dst"])]
bare = [e for e in bound if not e["label"]]
check("bound CAN entries, named and bare",
      (len(bound), len(bound) - len(bare), len(bare)), (212, 96, 116))
check("distinct bare built-in ids", len({(e["src"] or e["dst"]) for e in bare}), 101)

# ------------------------------- the compound ordering, against the dialog
# Communications Setup lists a compound's Transmitted Channels sub-array by
# sub-array, and byte position ascending within each. A screenshot of CAN 2
# section 1 on 2026-08-12 gives 16 visible names. EIGHT of the sixteen are
# channels this file names on its own, and they land INTERLEAVED through the
# list — positions 1, 2, 5, 6, 13, 14, 15, 16 — not clustered at one end. That
# interleaving is what licenses reading the bare ids between them off the same
# screenshot, and it is the check that would break first if the rule were wrong.
vcs = [m for m in d["can"] if m["off"] == 0xCE7C][0]
listed = [(e["src"] or e["dst"], e["label"]) for e in vcs["chans"]]
check("the 0xCE7C compound reads 28 records in storage order", len(listed), 28)
check("every self-named channel sits where the dialog shows it",
      {i: lbl for i, (cid, lbl) in enumerate(listed, 1) if lbl},
      {1: "Ground Speed", 2: "RPM", 5: "Brake Pres Rear",
       6: "Rear Right Shock Pot", 13: "Air Temp Inlet", 14: "Coolant Pressure",
       15: "Eng Oil Pres", 16: "Eng Oil Temp", 17: "Engine Temp",
       20: "Fuel Pres", 21: "Fuel Temp", 24: "Lambda 1",
       26: "Front Right Shock Pot", 27: "Rear Left Shock Pot",
       28: "Front Left Shock Pot"})
# All 28 positions, from two screenshots of the same template (top and scrolled
# to the bottom). The ids the PAIRING names are pinned against the position the
# dialog showed them at, so if the record order ever shifts, every derived name
# is invalidated here rather than silently drifting.
check("the thirteen ids the pairing names sit at their claimed positions",
      {i: listed[i - 1][0] for i in
       (3, 4, 7, 8, 9, 10, 11, 12, 18, 19, 22, 23, 25)},
      {3: 124, 4: 2, 7: 16, 8: 15, 9: 125, 10: 7231, 11: 7050, 12: 6022,
       18: 400, 19: 505, 22: 7087, 23: 600, 25: 7})
# The dialog shows STORAGE order, not an alphabetical sort. Positions 13-25 read
# alphabetically by coincidence of how the config was built, which would make a
# sort indistinguishable from the real thing — except for these three. Sorted
# they would be Front Left, Front Right, Rear Left.
check("the non-alphabetical tail proves it is not a sort",
      [listed[i - 1] for i in (26, 27, 28)],
      [(23001, "Front Right Shock Pot"), (23002, "Rear Left Shock Pot"),
       (23000, "Front Left Shock Pot")])
# Lambda 1 is named by the file; Lambda 2 falls out of the pairing at the next
# position, and the two ids are consecutive. Also adjacent bytes of the M800 set.
m8 = [m for m in d["can"] if m["name"].startswith("MoTeC M800")][0]
check("Lambda 1 and 2 are consecutive ids in adjacent M800 bytes",
      sorted((e["pos"], e["dst"]) for e in m8["chans"] if e["dst"] in (6, 7)),
      [(8, 6), (10, 7)])
# The OTHER compound, 0xEECC, is the one checklist save 3 edited, and it agrees
# on all eight from a shorter list — an independent second reading.
vcs2 = [m for m in d["can"] if m["off"] == 0xEECC][0]
l2 = [(e["src"] or e["dst"], e["label"]) for e in vcs2["chans"]]
check("the second compound agrees on the same eight ids, from 10 records",
      (len(l2), [l2[i - 1][0] for i in (3, 4, 5, 6, 7, 8, 9, 10)]),
      (10, [124, 2, 16, 15, 125, 7231, 7050, 6022]))

print(f"{ok} checks passed")
