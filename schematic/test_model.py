#!/usr/bin/env python3
"""Tests for the merge-and-report step.

    python3 schematic/test_model.py

No test framework — the repo has no dependencies and this is not the place to
acquire one. Failures raise.

The last group is the one that matters. It takes a reconciliation from the OTHER
car, where both sides are machine-parsed and neither is a harness drawing, and
runs it through the same primitive. If the generalisation only ever worked for
the M3's one hard-wired pair it would not be a generalisation.
"""
import json, pathlib, sys

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))

import model
import build

ok = 0


def check(label, got, want):
    global ok
    if got != want:
        raise AssertionError(f"{label}\n  got  {got!r}\n  want {want!r}")
    ok += 1


# ------------------------------------------------------------ reconcile basics
def claims(*specs):
    return [model.Claim("a.b.c.d.e", v, p, source=s) for v, p, s in specs]

value, prov, found = model.reconcile(claims(("IAT plenum", "entered/confirmed", "harness")))
check("single claim wins", (value, prov, found), ("IAT plenum", ("entered", "confirmed"), []))

value, prov, found = model.reconcile(claims(
    ("IAT plenum", "entered/confirmed", "harness"),
    ("IAT plenum", "parsed/confirmed", "calibration")))
check("agreement raises nothing", (value, len(found)), ("IAT plenum", 0))

value, prov, found = model.reconcile(claims(
    ("IAT plenum", "entered/confirmed", "harness"),
    ("Oil pressure", "parsed/confirmed", "calibration")))
check("disagreement is a finding", [f.kind for f in found], ["conflict"])
check("disagreement still yields a value to draw", bool(value), True)

value, prov, found = model.reconcile(claims(
    ("IAT plenum", "entered/confirmed", "harness"),
    ("Oil pressure", "parsed/confirmed", "calibration")), comparable=False)
check("incomparable vocabularies are not compared", found, [])

# presence asymmetry, both directions — this is what the M3 verdicts are made of
_, _, found = model.reconcile(claims(
    ("IAT plenum", "entered/confirmed", "harness"),
    ("", "parsed/confirmed", "calibration")), comparable=False)
check("wired but not assigned", (found[0].kind, found[0].have.source, found[0].lack.source),
      ("unmatched", "harness", "calibration"))

_, _, found = model.reconcile(claims(
    ("", "entered/confirmed", "harness"),
    ("Oil pressure", "parsed/confirmed", "calibration")), comparable=False)
check("assigned but not wired", (found[0].kind, found[0].have.source),
      ("unmatched", "calibration"))

_, _, found = model.reconcile(claims(
    ("", "entered/confirmed", "harness"),
    ("", "parsed/confirmed", "calibration")), comparable=False)
check("both blank is not a finding", found, [])

check("silence reconciles with anything", model.reconcile([])[2], [])

# ------------------------------------------------------- precedence and parsing
value, prov, _ = model.reconcile(claims(
    ("from a guessed offset", "parsed/candidate", "binary"),
    ("off the drawing", "entered/confirmed", "harness")), comparable=False)
check("confidence outranks origin", value, "off the drawing")

value, _, _ = model.reconcile(claims(
    ("machine read", "parsed/confirmed", "binary"),
    ("typed", "entered/confirmed", "harness")), comparable=False)
check("origin breaks a confidence tie", value, "machine read")

check("provenance parses either order", model.parse_provenance("confirmed/parsed"),
      ("parsed", "confirmed"))
check("half a provenance keeps the default", model.parse_provenance("inferred"),
      ("inferred", "candidate"))
check("junk keeps the default", model.parse_provenance("nonsense"),
      ("entered", "candidate"))

check("sparse override wins", model.field_provenance(
    {"prov": {"wire": "inferred/candidate"}}, "wire", "entered/confirmed"),
    "inferred/candidate")
check("absent override falls through", model.field_provenance(
    {}, "wire", "entered/confirmed"), "entered/confirmed")

# ------------------------------------------- apply_ecu against a real data file
m150 = json.loads((HERE / "data" / "m150.json").read_text(encoding="utf-8"))
ecu = json.loads((HERE / "data" / "ecu_resources.json").read_text(encoding="utf-8"))

has, found = build.apply_ecu(m150, ecu)
check("no calibration loaded means nothing to reconcile", (has, found), (False, []))

# Synthesise a calibration: assign every resource, then break three pins in the
# three ways that matter. The real file is a blank template until the ECU is
# read over Ethernet, so this is the only way to exercise the loaded path.
m150 = json.loads((HERE / "data" / "m150.json").read_text(encoding="utf-8"))
pins = [(c, p) for c in m150["connectors"] for p in c["pins"] if p.get("resource")]
# Mirror the harness exactly, so the baseline reconciles clean and the only
# findings are the ones deliberately introduced below. Assigning a function to
# every resource instead would correctly report all 38 resourced-but-unwired
# pins, which is right but drowns the three cases under test.
assign = {p["resource"]: (p.get("function") or "").strip() for _, p in pins}

wired_unassigned = next(p for _, p in pins if (p.get("function") or "").strip())
assign[wired_unassigned["resource"]] = ""                    # calibration blank
unwired_assigned = next(p for _, p in pins if not (p.get("function") or "").strip())
assign[unwired_assigned["resource"]] = "Fuel pump relay"     # harness blank

has, found = build.apply_ecu(m150, {"assignments": assign})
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

# names differing between the two sides must NOT be reported
m150b = json.loads((HERE / "data" / "m150.json").read_text(encoding="utf-8"))
pinsb = [p for c in m150b["connectors"] for p in c["pins"] if p.get("resource")]
assign_b = {p["resource"]: "MoTeC's own wording for " + p["resource"] for p in pinsb}
wired_b = [p for p in pinsb if (p.get("function") or "").strip()]
_, found_b = build.apply_ecu(m150b, {"assignments": assign_b})
# Every side is populated and no two strings match, so a naive equality test
# would report all 77 wired pins as conflicts. None may be reported.
check("differing vocabularies raise nothing when both sides are populated",
      {f["pin"] for f in found_b} & {p["pin"] and f'{p["pin"]:02d}' for p in wired_b},
      set())
check("those pins are all ok", {p["verdict"] for p in wired_b}, {"ok"})
check("only the genuinely unwired pins remain", {f["verdict"] for f in found_b},
      {"unwired"})

# --------------------------------------- the other car: parsed against parsed
# From ravin-z4, both sides machine-read from different formats. The PDM's XML
# says it reads CAN 0x118 as four channels at bytes 0, 2, 4 and 6; the dash
# binary binds channels to bytes 0, 2 and 4 of the template it transmits on that
# id. Values inline rather than imported — the two repos do not depend on each
# other yet, and the point here is the shape.
pdm_reads = {0: "CDL3.RPM", 2: "CDL3.Engine temp", 4: "CDL3.Diff temp",
             6: "CDL3.Reverse Gear"}
dash_writes = {0: "RPM", 2: "Engine Temp", 4: "Diff Oil Temp"}

by_path, z4_found = {}, []
for byte in sorted(set(pdm_reads) | set(dash_writes)):
    path = f"z4.can.0x118.byte{byte}.channel"
    by_path[path] = [
        model.Claim(path, dash_writes.get(byte, ""), "parsed/confirmed", source="dash"),
        model.Claim(path, pdm_reads.get(byte, ""), "parsed/confirmed", source="pdm"),
    ]
resolved, z4_found = model.reconcile_all(by_path, comparable=lambda p: False)

check("the Z4 cross-check yields exactly one finding", len(z4_found), 1)
check("and it is the byte the PDM reads and the dash never writes",
      (z4_found[0].path, z4_found[0].have.value, z4_found[0].lack.source),
      ("z4.can.0x118.byte6.channel", "CDL3.Reverse Gear", "dash"))
check("the three agreed bytes resolve and raise nothing",
      sorted(p.rsplit(".", 2)[1] for p in resolved
             if resolved[p][0] and p not in {f.path for f in z4_found}),
      ["byte0", "byte2", "byte4"])

print(f"{ok} checks passed")
