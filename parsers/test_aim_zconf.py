#!/usr/bin/env python3
"""Tests for the AiM RaceStudio archive reader, both trigger routes.

    python3 parsers/test_aim_zconf.py

The two committed AiM configs are the fixtures, and they are fixtures precisely
because they disagree about where a trigger lives: the PDM32 hangs a postfix
`Formula` off the channel, the MXG leaves that empty and builds a condition
tree. A reader that handles one and not the other passes every test written
against a single file, which is how the MXG's ten alarms came back with no
condition at all until 19 Aug 2026.

So the MXG half of this suite is not only "does it decode" but "does it decode
to the thing an engine is actually protected by" — a low-oil-pressure alarm
that reads as HIGH oil pressure would satisfy any structural check and be
exactly backwards on the car.

No framework. Failures raise.
"""
import pathlib
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
from parsers import aim_zconf

ROOT = pathlib.Path(__file__).parents[1]
MXG = ROOT / "cars/e46-canada/source/MXG 1.2.zconfig"
PDM = ROOT / "cars/m3/source/M3 PDM32.zconf2"

ok = 0


def check(label, got, want=True):
    global ok
    if got != want:
        raise AssertionError(f"{label}\n  got  {got!r}\n  want {want!r}")
    ok += 1


# ------------------------------------------------------- the condition tree
mxg = aim_zconf.parse(MXG)
alarms = mxg["alarms"]
check("the MXG's alarms are all found", len(alarms), 10)
check("every one of them decodes to a condition",
      [a["label"] for a in alarms if not a["condition"]], [])
check("and says which route it came from",
      {a["condition_kind"] for a in alarms}, {"condition tree"})

by = {(a["kind"], a["label"]): a for a in alarms}
check("both the message and the LED carry the same trigger",
      by[("text message", "Oil Pressure")]["condition"],
      by[("LED", "Oil Pressure")]["condition"])

check("a single-condition alarm",
      by[("LED", "Water Temp")]["condition"], "Water Temp > 110")
check("a two-condition alarm joins with the relation",
      by[("LED", "Oil Pressure")]["condition"],
      "Oil Pressure < 1.72369 AND RPM > 2500")

# The operator mapping, stated as the thing that would be wrong if it inverted.
# Pressure and voltage alarms fire BELOW a threshold, temperature ABOVE one, and
# the engine-running guard is always an upper bound on RPM. Read code 1 as "<"
# and every one of these flips into a warning that means the opposite.
for label, op in (("Oil Pressure", "<"), ("Fuel Pressure", "<"),
                  ("Battery", "<"), ("Water Temp", ">"),
                  ("Oil Temperature", ">")):
    a = by[("LED", label)]
    check(f"{label} alarms on the {'low' if op == '<' else 'high'} side",
          a["conditions"][0]["op"], op)
for label in ("Oil Pressure", "Fuel Pressure", "Battery", "Oil Temperature"):
    guard = by[("LED", label)]["conditions"][1]
    check(f"{label} is guarded by the engine running",
          (guard["channel"], guard["op"]), ("RPM", ">"))

check("the watched channel replaces the unresolvable event id",
      by[("LED", "Oil Pressure")]["channel"], "Oil Pressure")
check("sources list every channel the condition reads",
      by[("LED", "Oil Pressure")]["sources"], ["Oil Pressure", "RPM"])

# The threshold is reported as stored, deliberately: the tree holds SI base
# units (121.111 C) while UIV names the display unit (F). Converting on one
# file's evidence is what this repo has been burned by, so if a later change
# starts converting, this fails and the docstring has to be revisited with it.
check("thresholds are as stored, not converted to the display unit",
      by[("LED", "Oil Temperature")]["conditions"][0]["threshold"], "121.111")

# An operator code nobody has anchored must not be rendered as some other
# comparison. Every code this reader knows is in the table; the guard is that
# an unknown one drops the event rather than defaulting.
check("only anchored operator codes exist",
      sorted(aim_zconf.CONDITION_OPS), ["1", "2"])
root = ET.fromstring(
    '<r><e c="ElemEv"><p n="EvUIDEvento">9</p><p n="EvRelCond">1</p>'
    '<e c="ElemCond"><p n="CondCodeOp">77</p><p n="CondSoglia1">5</p>'
    '<e c="CondCanale"><p n="LongName">X</p></e></e></e></r>')
check("an unknown operator code yields no event, not a guess",
      aim_zconf._events(root), {})

# -------------------------------------------------- the formula route, intact
# The regression guard: the PDM32 must be read exactly as before. Its alarms
# come off channel formulas and none of them may acquire a condition tree.
pdm = aim_zconf.parse(PDM)
palarms = pdm["alarms"]
check("the PDM32's alarms are still found", len(palarms) > 0)
check("none of them is read as a condition tree",
      [a["label"] for a in palarms if a["condition_kind"] == "condition tree"], [])
check("they still decode from formulas",
      all(a["formula"] for a in palarms if a["condition"]))
check("the PDM32 has no event tree at all",
      {uid for f, _, _, _ in aim_zconf.ALARM_KINDS
       for uid in aim_zconf._events(aim_zconf.Archive(PDM).xml(f))}, set())

print(f"{ok} checks passed")
