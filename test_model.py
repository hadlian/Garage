#!/usr/bin/env python3
"""Tests for the merge-and-report step.

    python3 test_model.py

No test framework — the repo has no dependencies and this is not the place to
acquire one. Failures raise.

Nothing here reads a car. That is the point of the file living at the root
alongside `model.py`: the model must work without any car existing, or it is not
the shared join it claims to be. The tests that exercise a car's own
reconciliation live with that car — see `cars/m3/schematic/test_apply_ecu.py`.

The last group is the one that matters. It is a reconciliation from the Z4,
where both sides are machine-parsed and neither is a harness drawing, run
through the same primitive as the M3's harness-against-calibration join. Its
values are inline rather than parsed out of `cars/z4/` — deliberately, now that
both cars are in one repo and importing them would be easy. A shared model that
imports a car to test itself has the dependency backwards.
"""
import pathlib, sys

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))

import model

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

# --------------------------------------- a second car: parsed against parsed
# The Z4's PDM XML says it reads CAN 0x118 as four channels at bytes 0, 2, 4 and
# 6; the dash binary binds channels to bytes 0, 2 and 4 of the template it
# transmits on that id. Byte 6 is the fault the cross-check found on the real
# files, and it falls out of the same primitive the M3 uses.
pdm_reads = {0: "CDL3.RPM", 2: "CDL3.Engine temp", 4: "CDL3.Diff temp",
             6: "CDL3.Reverse Gear"}
dash_writes = {0: "RPM", 2: "Engine Temp", 4: "Diff Oil Temp"}

by_path = {}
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

# ---------------------------------------------------------- display_name
# A source export may be named after a person, and the pages are public. The
# file is not renamed — CONVENTIONS.md keeps source/ as the record of what was
# true before — so the DATA goes on naming it exactly and only the page label
# changes. The resolution is by filename, not by role, so a builder printing a
# provenance string it read out of a derived data file lands on the same label
# as one printing car.json's own field; anything else and the override would
# hold on one page and not another.
devices = {
    "ecu": {"file": "Pkg T1 , A PERSON.m1pkg-archive",
            "display": "Pkg T1 - M3.m1pkg-archive"},
    "pdm": {"file": "PDM32.zconf2"},
}
check("a device with a display name renders as that name",
      model.display_name(devices, "Pkg T1 , A PERSON.m1pkg-archive"),
      "Pkg T1 - M3.m1pkg-archive")
check("a device without one renders as itself",
      model.display_name(devices, "PDM32.zconf2"), "PDM32.zconf2")
check("an unknown file is returned unchanged, never blanked",
      model.display_name(devices, "something-else.pdf"), "something-else.pdf")
check("no manifest at all is not an error",
      model.display_name(None, "x.ld"), "x.ld")
check("the real filename stays in the data, which is what provenance needs",
      devices["ecu"]["file"], "Pkg T1 , A PERSON.m1pkg-archive")

print(f"{ok} checks passed")
