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
check("28 CAN templates", len(d["can"]), 28)
check("63 pins across 2 devices",
      (sum(len(x["pins"]) for x in d["devices"]), len(d["devices"])), (63, 2))

# The reader is SHORT on four templates and must say so rather than look
# complete. 48 records is exactly three 16-record sub-arrays; see the map.
check("truncation is reported, not hidden",
      sorted(m["name"] for m in d["can"] if m.get("truncated")),
      ["MoTeC M800 (V3.3+) Set 1", "PDM Output Status", "Tire Pressure",
       "VCS TransmitCompound full"])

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
check("+0x1FB8 takes only six values across 28 templates",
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
      (len(bound), len(bound) - len(bare), len(bare)), (148, 83, 65))
check("distinct bare built-in ids", len({(e["src"] or e["dst"]) for e in bare}), 64)

print(f"{ok} checks passed")
