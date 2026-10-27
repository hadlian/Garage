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

# ----------------------------------------------- CAN outputs, found by root tag
# The regression this guards: transmitted streams used to be selected by the
# substring "CAN Output" in the filename, and the MXG's CanO_S3S_Build — a
# SmartyCam 3 output whose feature directory is stamped the day of the Watkins
# Glen session — matched nothing and silently vanished from the table.
check("the MXG's S3S build output is found",
      any(o["feature"].startswith("CanO_S3S_Build")
          for o in mxg["can"]["outputs"]))
check("and carries the name RaceStudio gave it",
      next(o["name"] for o in mxg["can"]["outputs"]
           if o["feature"].startswith("CanO_S3S_Build")), "MXG 1.2_SC3")
check("the PDM32's frame rows are unchanged by the rescan",
      len(pdm["can"]["transmitted"]), 21)
check("and its first output stream still owns 7 of them",
      next(o["frames"] for o in pdm["can"]["outputs"]
           if o["feature"].startswith("CAN Output1")), 7)

# -------------------------------------------------------- the SmartyCam stream
# A slot's channel is the embedded SmFunzCanale. The old SmChFid read was wrong
# on both devices at once — the MXG's mapped slots have no such property, and
# the PDM32 carries SmChFid=0 exactly on its UNMAPPED slots, where "0" is a
# truthy string — so these pin the counts from both directions.
sc = mxg["smartycam"]
by_fn = {s["function"]: s["channel"] for s in sc["functions"]}
check("the MXG maps 11 of its 12 SmartyCam slots", (sc["slots"], sc["mapped"]),
      (12, 11))
check("the unmapped one is GEAR, whose channel is the Not-set placeholder",
      by_fn["GEAR"], "")
check("RPM feeds the RPM overlay", by_fn["RPM_MOTORE"], "RPM")
# Worth pinning on its own: the SmartyCam corner of this archive names Lambda1
# and Throttle1 — channels the catalog does not declare anywhere else.
check("Lambda1 feeds the lambda overlay", by_fn["LAMBDA"], "Lambda1")
check("Throttle1 feeds the throttle overlay", by_fn["THROTTLE_POS"], "Throttle1")
psc = pdm["smartycam"]
check("the PDM32 maps 22 of 31 — unmapped SmChFid=0 slots no longer count",
      (psc["slots"], psc["mapped"]), (31, 22))
check("HEAD_TEMP is one of its empty slots",
      next(s["channel"] for s in psc["functions"]
           if s["function"] == "HEAD_TEMP"), "")

# ------------------------------------------------------------------ parameters
check("the MXG's start-record trigger decodes like an alarm's tree",
      mxg["parameters"]["events"],
      [{"name": "StrtRec", "condition": "RPM > 1500 AND GPS Speed > 10"}])
check("settings are as stored, under the file's own names",
      mxg["parameters"]["settings"]["StartRec"], "1")
check("the PDM32's parameters carry no event tree",
      pdm["parameters"]["events"], [])

# --------------------------------------- math channels and status variables
# The MathChannels XML allocates slots; the channels live in the catalog. The
# MXG's is an empty scaffold and must SAY so, not fall silent — a confident
# empty answer is this parser's recorded failure shape.
check("the MXG has no math channels and says so",
      (mxg["math"]["channels"], mxg["math"]["unconfigured"]), ([], 1))
pmath = {c["name"]: c for c in pdm["math"]["channels"]}
check("every PDM32 slot resolves to a catalog channel",
      (len(pdm["math"]["channels"]), pdm["math"]["unconfigured"]), (138, 0))
check("a named status variable comes back with its trigger decoded",
      (pmath["Caveman Sw"]["status_var"],
       pmath["Ign On2"]["trigger"]), (True, "IGNITION == ON"))
check("the total-current math channel is not read as a status variable",
      (pmath["POTotCurrent"]["kind"], pmath["POTotCurrent"]["status_var"]),
      ("TotCurrentPowerOutput", False))
check("keypad slots are flagged so the page can leave them to the keypad table",
      pmath["K01"]["keypad"], True)

# ------------------------------------------------- expansion modules (MXP)
# The porsche-914 MXP is the one archive here with modules, and it is the fixture
# for two bugs that both read a module's file as the device's: the expansion
# list (empty, from the wrong file and the wrong element) and the logged list
# (the EPM08's eleven channels, because zip order put the module first).
MXP = ROOT / "cars/porsche-914/source/MXP Chiquita 2026-9.zconf2"
mxp = aim_zconf.parse(MXP)
check("PDM32 and MXG declare no modules", (pdm["expansions"], mxg["expansions"]), ([], []))
check("MXP declares eleven modules", len(mxp["expansions"]), 11)
check("module types from their folders",
      sorted({e["Type"] for e in mxp["expansions"]}),
      ["ChannelsExp", "EPM08", "GSDash", "K8", "LambdaCan", "ShiftLight"])
epm = next(e for e in mxp["expansions"] if e["Type"] == "EPM08")
check("EPM08's first input", (epm["channels"][0]["short"], epm["channels"][0]["name"]),
      ("Ch01", "FP_Trigger"))
check("the MXP's logged list is its own, not the EPM08's",
      next(c["name"] for c in mxp["logged"] if c["short"] == "Ch01"), "FR_Shock")
check("module-only files still resolve: the EPM08's power outputs",
      [o["name"] for o in mxp["outputs"]][:2], ["PO FP", "PO Coils"])

# A formula reference is resolved by module serial too. The EPM08's FP Trigger
# and the K8's button 1 ("IGN") are both FID 9355 / IDFis 0, and only the
# reference's fourth field - the module's serial - tells them apart. Without it
# the coils, LCU and injector outputs all read "FP Trigger".
out = {o["name"]: o for o in mxp["outputs"]}
check("the coils trigger is the K8's IGN button, not the EPM08's input",
      (out["PO Coils"]["trigger"], out["PO Coils"]["formula"]),
      ("IGN == S1", "zv9355,0,14,1900122;zcS1;o54;"))
check("...and the fuel pump's is still the EPM08's own input",
      (out["PO FP"]["trigger"], out["PO FP"]["formula"]),
      ("FP Trigger == S1", "zv9355,0,14,3800108;zcS1;o54;"))
check("LCU and injectors follow the same button",
      (out["PO LCU"]["sources"], out["PO Injectors"]["sources"]), (["IGN"], ["IGN"]))
chans = aim_zconf.Channels(ET.fromstring(
    '<e c="Root"><e c="Canale"><p n="FID">9</p><p n="IDFis">0</p>'
    '<p n="LongName">On device</p><p n="LogHWSerialID">0</p></e></e>'))
check("serial 0 is the device itself and resolves by the pair, as before",
      chans.name("9", "0", "0"), "On device")

print(f"{ok} checks passed")
