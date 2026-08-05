#!/usr/bin/env python3
"""Tests for the M3's harness-against-calibration reconciliation.

    python3 cars/m3/schematic/test_apply_ecu.py

This is the car-specific half. `apply_ecu` holds no merging logic of its own —
that is `model.reconcile` at the repo root, tested by `test_model.py` without
any car present. What is tested here is the vocabulary: which source is which,
what a disagreement is called on this car, and that the two sides' differing
wording is never compared.

No test framework. Failures raise.
"""
import json, pathlib, sys

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parents[2]))     # model.py, at the repo root
sys.path.insert(0, str(HERE))                # build.py, beside this file

import build

ok = 0


def check(label, got, want):
    global ok
    if got != want:
        raise AssertionError(f"{label}\n  got  {got!r}\n  want {want!r}")
    ok += 1


def m150():
    return json.loads((HERE.parent / "data" / "m150.json").read_text(encoding="utf-8"))


# ------------------------------------------- against the real data files
ecu = json.loads((HERE.parent / "ecu" / "resources.json").read_text(encoding="utf-8"))
has, found = build.apply_ecu(m150(), ecu)
check("no calibration loaded means nothing to reconcile", (has, found), (False, []))

# Synthesise a calibration, then break two pins in the two ways that matter. The
# real file is a blank template until the ECU is read over Ethernet, so this is
# the only way to exercise the loaded path.
data = m150()
pins = [(c, p) for c in data["connectors"] for p in c["pins"] if p.get("resource")]
# Mirror the harness exactly, so the baseline reconciles clean and the only
# findings are the ones deliberately introduced below. Assigning a function to
# every resource instead would correctly report all 38 resourced-but-unwired
# pins, which is right but drowns the cases under test.
assign = {p["resource"]: (p.get("function") or "").strip() for _, p in pins}

wired_unassigned = next(p for _, p in pins if (p.get("function") or "").strip())
assign[wired_unassigned["resource"]] = ""                    # calibration blank
unwired_assigned = next(p for _, p in pins if not (p.get("function") or "").strip())
assign[unwired_assigned["resource"]] = "Fuel pump relay"     # harness blank

has, found = build.apply_ecu(data, {"assignments": assign})
check("calibration detected", has, True)
verdicts = {f["pin"]: f["verdict"] for f in found}
check("wired-but-unassigned is reported", wired_unassigned["verdict"], "unassigned")
check("assigned-but-unwired is reported", unwired_assigned["verdict"], "unwired")
check("a matched pin is ok", next(
    p["verdict"] for _, p in pins
    if (p.get("function") or "").strip() and p["resource"] in assign
    and assign[p["resource"]] and p is not wired_unassigned), "ok")
check("exactly the two broken pins are reported", len(found), 2)
check("one finding per pin", len(found), len(verdicts))
check("findings carry provenance of the shown value",
      wired_unassigned["prov"], "entered/confirmed")
check("a flagged pin is marked for the eye", wired_unassigned["flag"], "warn")

# ------------------------------ differing vocabularies must not be compared
datab = m150()
pinsb = [p for c in datab["connectors"] for p in c["pins"] if p.get("resource")]
assign_b = {p["resource"]: "MoTeC's own wording for " + p["resource"] for p in pinsb}
wired_b = [p for p in pinsb if (p.get("function") or "").strip()]
_, found_b = build.apply_ecu(datab, {"assignments": assign_b})
# Every side is populated and no two strings match, so a naive equality test
# would report all 77 wired pins as conflicts. None may be reported.
check("differing vocabularies raise nothing when both sides are populated",
      {f["pin"] for f in found_b} & {p["pin"] and f'{p["pin"]:02d}' for p in wired_b},
      set())
check("those pins are all ok", {p["verdict"] for p in wired_b}, {"ok"})
check("only the genuinely unwired pins remain", {f["verdict"] for f in found_b},
      {"unwired"})

print(f"{ok} checks passed")
