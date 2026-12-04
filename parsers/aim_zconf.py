#!/usr/bin/env python3
"""AiM RaceStudio 3 configuration archive (.zconf2, .zconfig).

Structured, unlike the MoTeC binaries: the archive is a zip of XML plus the
firmware-side .cff files RaceStudio compiles for the device. Both are read —
XML for structure, .cff for the things only the compiled form records, such as
CAN bitrate and the 120 ohm termination flag.

The one part that needs decoding rather than reading is the trigger logic, and
this format stores it two different ways. Which one a file uses is the device's
choice, not the reader's, so both are read.

**As a postfix expression** hung off the channel, which is what the PDM32 does:

    g15,0,9,0;c50;o40;zv5515,1091,4,0;zcON;o54;o31;

decode_formula resolves the channel references, substitutes the threshold the
engineer typed in display units, and returns readable text. It recognises four
shapes — simple, const, latch and partial — and anything it will not linearise
comes back tagged `partial` with the raw expression, never guessed at.

**As a condition tree**, which is what the MXG does: the channel's Formula is
empty and each alarm points by `MCUid` at an `ElemEv` carrying `ElemCond`
children — an operator code, a threshold, and the channel it watches. _events
reads those and returns `condition_kind` "condition tree".

Reading only the first route is a bug this file had until 19 Aug 2026, and the
shape of it is worth remembering: nothing raised an error and no field was
missing. Ten alarms came back with `condition` empty, which reads exactly like a
device configured with alarms that can never fire — a serious finding, and a
false one. The thresholds were in the file the whole time, on oil pressure, oil
temperature, water temperature, fuel pressure and battery volts. A parser that
returns a confident empty answer is worse than one that raises.

One thing is deliberately NOT decoded: the condition tree's thresholds are
stored in SI base units while the channel's UIV names the display unit, so Oil
Temp reads 121.111 where the dash shows F. 121.111 C is 250 F exactly, 2.06842
bar is 30.0 psi, 1.72369 bar is 25.0 psi and 12000 mV is 12 V — four exact round
numbers, which is a strong reading and still only one file. The threshold is
reported as stored, without a unit, until a second device's tree confirms it.

Nothing here judges a configuration. Whether a threshold is sensible, whether a
warning is on the right channel, whether an alarm is missing: that is an audit,
it needs to know what a particular car should have, and it lives with that car.
"""
import collections
import datetime
import pathlib
import re
import xml.etree.ElementTree as ET
import zipfile

from . import aim_xc1


# ---------------------------------------------------------------- AiM decoding

# Operator codes in AiM's postfix trigger language, verified against this
# config's own condition tree (CondCodeOp / CondSoglia pairs agree with these).
FORMULA_OPS = {
    "30": ("AND", 2), "31": ("OR", 2),
    "40": (">", 2), "41": (">=", 2), "42": ("<", 2), "43": ("<=", 2),
    "44": ("==", 2), "45": ("!=", 2),
    "54": ("==", 2),          # state / text compare
    "5": ("+", 2), "6": ("-", 2), "7": ("+", 2),
    "51": ("*", 2), "52": ("/", 2),
}
# The condition TREE numbers its operators differently from the postfix
# language above, and the two must never be read against each other: o40 is ">"
# in a formula, CondCodeOp 1 is ">" in a tree. Conflating two numberings that
# share a head is the exact mistake the M800 aux encoding cost this repo once
# (see parsers/README.md), so they are separate tables on purpose.
#
# Anchored on the MXG's five alarms, three instances of each code, and forced by
# what an alarm is FOR rather than by position: code 1 carries Water Temp 110,
# Oil Temp 121.1 and RPM 500/1500/2500 - the hot and the running cases, which
# alarm above a threshold. Code 2 carries Fuel Pressure 2.07, Oil Pressure 1.72
# and Battery 12000 - the starved and the flat cases, which alarm below one.
# Read the other way round every one of the six inverts into nonsense: a
# water-temperature warning that lights when the engine is cold.
CONDITION_OPS = {"1": ">", "2": "<"}

# How an event's conditions combine. Only relation 1 has been seen, on all six
# events in the one file that has a condition tree, and every multi-condition
# event there reads as AND: "oil pressure below 25 psi AND engine above 2500
# rpm" is the standard low-pressure alarm and would be meaningless as OR.
# Probable, not confirmed - one value observed is not a decoded field, and what
# 2 means is unknown rather than assumed.
CONDITION_RELATIONS = {"1": "AND"}

# Tokens that mark logic this decoder deliberately does not linearise.
LATCH_TOKENS = ("ton", "tof", "vp", "sts", "stl", "tsh", "tsl", "nop", "vin", "vout", "tv")

OUTPUT_CLASS = {350: "Half bridge 35 A", 200: "High power 20 A",
                150: "Mid power 15 A", 100: "Low power 10 A"}


def _p(e):
    """Property dict of an AiM <e> element."""
    return {p.get("n"): (p.text or "") for p in e.findall("p")}


class Archive:
    """An AiM .zconfig / .zconf2 — a zip of XML plus firmware-side .cff files."""

    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.zip = zipfile.ZipFile(self.path)
        self.names = self.zip.namelist()

    def find(self, *needles, suffix=".xml"):
        # The device's own files first, an expansion module's only if the
        # device has none. Expansion modules carry their own features/Channels,
        # MathChannels and the rest under expansions/, and zip order put them
        # FIRST on the porsche-914 MXP: its EPM08's eleven channels were read as
        # the dash's logged list until 27 Oct 2026. Archives with no modules
        # (the M3's PDM32, the E46's MXG) resolve exactly as before.
        hits = [n for n in self.names
                if n.endswith(suffix) and all(x in n for x in needles)]
        own = [n for n in hits if "/expansions/" not in n]
        return (own or hits or [None])[0]

    def xml(self, *needles, suffix=".xml"):
        n = self.find(*needles, suffix=suffix)
        if not n:
            return None
        try:
            return ET.fromstring(self.zip.read(n))
        except ET.ParseError:
            return None

    def text(self, *needles, suffix=".cff"):
        n = self.find(*needles, suffix=suffix)
        return self.zip.read(n).decode("latin-1") if n else ""

    def each(self, root, cls):
        if root is None:
            return
        for e in root.iter("e"):
            if e.get("c") == cls:
                yield e


# ------------------------------------------------------------- channel catalog
class Channels:
    """Every channel the configuration knows about, keyed by (FID, IDFis).

    Trigger formulas reference channels as `g<fid>,<idf>,<typ>,<dev>`, so the
    pair is the lookup key — IDFis alone collides across feature types.

    The pair collides too, across expansion modules: two modules of different
    kinds can number a channel the same way. On the 914 the EPM08's FP Trigger
    and the K8 keypad's button 1 ("IGN") are both FID 9355 / IDFis 0, and the
    coils output's trigger, which reads the K8's, was printed as "FP Trigger".
    `<dev>` is the module's serial, the channel's LogHWSerialID, so a reference
    that carries one is resolved by it first. 0 is the device itself.
    """

    def __init__(self, *roots):
        roots = [r for r in roots if r is not None]
        elems = [e for r in roots for e in r.iter("e")]
        self.by_key, self.all, self.uiv, self.thr = {}, [], {}, {}
        self.by_serial = {}
        self.uiv_short = {}
        for e in elems:
            if e.get("c") != "Canale":
                continue
            d = _p(e)
            d["_name"] = d.get("LabelLongName") or d.get("LongName") or d.get("ShortName") or "?"
            self.by_key[(d.get("FID"), d.get("IDFis"))] = d
            if d.get("LogHWSerialID") not in (None, "", "0"):
                self.by_serial[(d.get("FID"), d.get("IDFis"), d["LogHWSerialID"])] = d
            self.uiv[d["_name"]] = d.get("UIV", "")
            # Also by short name, which is the only key that joins the XML
            # catalog to the firmware-side logged table: the catalog calls a
            # channel "Fuel Pressure" and the .cff calls the same one
            # "Fuel_Pressure", and both call it Ch01.
            if d.get("ShortName"):
                self.uiv_short[d["ShortName"]] = d.get("UIV", "")
            self.all.append(d)

        # Formulas store thresholds raw; the condition tree stores the same
        # threshold as the engineer typed it, in display units. Index the pairs
        # so a decoded trigger can be shown in the units on the dash.
        for e in elems:
            if e.get("c") != "CondizBool":
                continue
            d = _p(e)
            src = next((_p(x).get("LabelLongName") for x in e.iter("e")
                        if x.get("c") == "CondCanale"), None)
            shown = d.get("CondSogliaTesto1", "")
            if src and shown and d.get("CondSoglia1"):
                self.thr[(src, _num(d["CondSoglia1"]))] = shown

    def get(self, fid, idf, dev=None):
        c = self.by_serial.get((fid, idf, dev))
        if c:
            return c
        c = self.by_key.get((fid, idf))
        if c:
            return c
        for (f, i), c in self.by_key.items():   # fall back on IDFis alone
            if i == idf:
                return c
        return None

    def name(self, fid, idf, dev=None):
        c = self.get(fid, idf, dev)
        return c["_name"] if c else f"ch:{fid}/{idf}"

    def formulas(self):
        return {(d.get("FID"), d.get("IDFis")): d["Formula"]
                for d in self.all if d.get("Formula")}


# ---------------------------------------------------------- formula -> English
# `g…` numeric channel, `zv…` state/text channel, `v…` value channel
CH_REF = re.compile(r"^(?:g|zv|v)(\d+),(-?\d+),(-?\d+),(-?\d+)$")


def decode_formula(f, chans):
    """Render an AiM postfix trigger as infix text.

    Returns (text, kind) where kind is one of:
      simple   fully decoded boolean expression
      const    a constant — the output is hard on or hard off
      latch    set/reset pair, both halves decoded
      partial  contains arithmetic or state machinery this does not linearise
    """
    if not f:
        return "", "none"
    f = f.strip()

    if re.fullmatch(r"c(-?[\d.]+);", f):
        v = f[1:-1]
        return (f"always ON (constant {v})" if float(v) else f"never ON (constant {v})"), "const"

    # set/reset latch: <set expr>;ton<n>;<reset expr>;tof<n>;o59;
    m = re.match(r"^(.*?);ton(\d+);(.*?);tof(\d+);o59;$", f)
    if m:
        a, _, b, _ = m.groups()
        ta, ka = _infix(a + ";", chans)
        tb, kb = _infix(b + ";", chans)
        if ka == kb == "simple":
            return f"latched — ON when {ta}; OFF when {tb}", "latch"

    # two-state selector, as used by warning icons: c1;c0;<expr>;c1;nop2;o61;
    # Which state shows the icon is set by the icon's own value map, not here,
    # so this reports the selector and makes no claim about polarity.
    m = re.match(r"^c1;c0;(.*);c1;nop2;o61;$", f)
    if m:
        t, k = _infix(m.group(1) + ";", chans)
        if k == "simple":
            return f"state selector: {t}", "selector"

    return _infix(f, chans)


def _infix(f, chans):
    stack, tokens = [], [t for t in f.split(";") if t]
    for t in tokens:
        if any(t.startswith(x) for x in LATCH_TOKENS):
            return f, "partial"
        m = CH_REF.match(t)
        if m:
            stack.append(chans.name(m.group(1), m.group(2), m.group(4)))
            continue
        if t.startswith("zc"):
            stack.append(t[2:])
            continue
        if t.startswith("c"):
            stack.append(_num(t[1:]))
            continue
        if t.startswith("o"):
            op = FORMULA_OPS.get(t[1:])
            if not op or len(stack) < op[1]:
                return f, "partial"
            sym, n = op
            args = [stack.pop() for _ in range(n)][::-1]
            if sym in ("AND", "OR"):
                stack.append(f"({args[0]} {sym} {args[1]})")
            else:
                stack.append(f"{args[0]} {sym} {_display(args[0], args[1], chans)}")
            continue
        return f, "partial"
    if len(stack) != 1:
        return f, "partial"
    out = stack[0]
    return (out[1:-1] if out.startswith("(") and out.endswith(")") else out), "simple"


def _display(left, right, chans):
    """Show a threshold the way RaceStudio shows it: user units, with the unit."""
    shown = chans.thr.get((left, right))
    if shown is None:
        return right
    unit = chans.uiv.get(left, "")
    return f"{shown} {unit}".strip() if unit not in ("", "#") else shown


def _num(s):
    try:
        v = float(s)
        return str(int(v)) if v == int(v) else f"{v:g}"
    except ValueError:
        return s


# -------------------------------------------------------------------- extract
def parse(path):
    a = Archive(path)
    cfg = {"file": str(path), "name": pathlib.Path(path).name}

    root = a.xml(suffix=".aimcfg")
    meta = _p(next(a.each(root, "Cfg"), ET.Element("e"))) if root is not None else {}
    cfg["config_name"] = meta.get("Name", "")
    cfg["created"] = meta.get("Creation", "")
    cfg["modified"] = meta.get("LastModDate", "")
    cfg["transmitted"] = meta.get("LastTx", "")
    cfg["history"] = [
        {"op": d.get("OpLabel"), "date": d.get("Date"), "app": d.get("AppVerLabel")}
        for d in (_p(e) for e in a.each(root, "CfgAppVer"))
    ]
    # The Cfg header's LastTx goes stale; the version history is the real record.
    sent = [parse_date(h["date"]) for h in cfg["history"]
            if (h.get("op") or "").lower().startswith("transmit")]
    sent = [d for d in sent if d]
    cfg["last_tx"] = max(sent).strftime("%d %b %Y") if sent else (cfg["transmitted"] or "never")
    # Big configs carry the whole channel table in the .aimcfg; smaller devices
    # keep it in the Channels / MathChannels features instead.
    chans = Channels(root, a.xml("features/Channels"), a.xml("MathChannels"))
    cfg["channel_count"] = len(chans.all)

    dev = a.xml(suffix=".aimdev2")
    dp = _p(next(a.each(dev, "Device"), ET.Element("e"))) if dev is not None else {}
    cfg["device"] = dp.get("Type", "unknown")
    cfg["features"] = [
        {"type": d.get("Type"), "active": d.get("IsSelected") == "1"}
        for d in (_p(e) for e in a.each(dev, "Feature"))
    ]

    # Every stream definition in the archive, now READ rather than sized.
    #
    # `features` above says IsSelected for all of them, empty ones included, so
    # it cannot tell a configured stream from an absent one. Until 24 Aug 2026
    # the only discriminator here was SIZE - a loaded .xc1 is 233 KB where an
    # empty one is about 1.2 KB - because the .xc1 was believed unreadable.
    # It is not: see parsers/aim_xc1.py, which decrypts it. The size heuristic
    # is kept as a cross-check and no longer as the answer, and every stream in
    # both archives agrees with it, which is the reason to keep both.
    #
    # The retraction that made this matter is still worth the comment: this
    # repo once published "there is no ECU on this car" from an absence in a
    # different file, and what was needed was never in the ciphertext then
    # either.
    cfg["streams"] = sorted(
        (_stream(a, n, i) for n, i in ((x.filename, x) for x in a.zip.infolist())
         if "stream" in n.lower() and (n.endswith(".xc1") or n.endswith(".xml"))),
        key=lambda s: -s["bytes"])

    cfg["expansions"] = _expansions(a)

    cfg["outputs"] = _outputs(a, chans)
    cfg["alarms"] = _alarms(a, chans)
    cfg["pages"] = _pages(a)
    cfg["shift"] = _shift(a, chans)
    cfg["can"] = _can(a)
    cfg["smartycam"] = _smartycam(a)
    cfg["keypad"] = _keypad(chans)
    cfg["parameters"] = _parameters(a)
    cfg["math"] = _math(a, chans)
    cfg["logged"] = _logged(a)
    # The unit the CONFIGURATION displays a channel in. It is not necessarily
    # the unit the .xrk stores — see parsers/aim_xrk.STORED_UNIT — but it does
    # say which MEASURE a channel is, which is what a log reader needs and
    # cannot get from the log: an .xrk carries no unit anywhere.
    for c in cfg["logged"]:
        c["unit"] = chans.uiv_short.get(c["short"]) or chans.uiv.get(c["name"], "")
    cfg["units"] = {c["name"]: c["unit"] for c in cfg["logged"] if c["unit"]}
    # Expansion-module channels are not in the device's logged list, so they had
    # no unit, and the 914's module oil and fuel pressures - stored in bar - were
    # compared against psi floors. The configuration's own record of each module
    # channel carries its unit; it is told apart by the module's serial. The
    # device's own channels win where a name is in both.
    for d in chans.all:
        if (d.get("LogHWSerialID") not in (None, "", "0") and d.get("LongName")
                and (d.get("UIV") or "").strip()):
            cfg["units"].setdefault(d["LongName"], d["UIV"])
    return cfg


def _stream(a, name, info):
    """One stream definition: what it is called, how big, and what it holds.

    An .xc1 is decrypted by parsers/aim_xc1. A stream that will not decode is
    reported as such and never as empty - "I could not read it" and "there is
    nothing in it" are different claims, and conflating them is the specific
    mistake this car's file has cost the repo three times.
    """
    s = {"name": re.sub(r"_\d{8}_\d{6}$", "",
                        name.rsplit("/", 2)[-2] if "/" in name else name),
         "file": name.rsplit("/", 1)[-1],
         "bytes": info.file_size,
         "readable": name.endswith(".xml"),
         # The old size heuristic, kept as a cross-check against the decode.
         "looks_loaded": info.file_size > 2048,
         "decoded": None, "error": ""}
    if name.endswith(".xc1"):
        try:
            s["decoded"] = aim_xc1.parse_bytes(a.zip.read(name), s["name"])
            s["readable"] = True
        except Exception as exc:                 # noqa: BLE001 - reported, not raised
            s["error"] = str(exc)
    return s


def _expansions(a):
    """The expansion modules the configuration declares, from exptable.et.xml.

    One ExpHWRel per module, under ElencoExpHWRel > ElExpHWRel. Until 27 Oct
    2026 this read the first XML whose path merely CONTAINED "expansions" -
    on an MXP that is a channel expander's own file - and took ElExpHWRel's
    properties, which are always empty. The M3's PDM32 and the E46's MXG
    declare no modules, so they could not show it; the porsche-914 MXP declares
    eleven and read as none.

    The module type is the leading word of its own folder name
    (EPM08_20260906_213019 -> EPM08); the archive states it nowhere else in
    words, only as ExpFWTypeCode.
    """
    root = a.xml("exptable")
    out = []
    for e in a.each(root, "ExpHWRel"):
        p = _p(e)
        folder = (p.get("SWRelPathExpFile") or "").split("/")[0]
        out.append({"Type": folder.split("_")[0] or "?", "folder": folder,
                    "fw_type": p.get("ExpFWTypeCode", ""),
                    "serial": p.get("hwSerialID", ""),
                    "slot": p.get("ExpSWUniqueID", ""),
                    "channels": _module_channels(a, folder)})
    return out


def _module_channels(a, folder):
    """A module's own channels, from the .ch.xml in its folder (not its math
    channels). index is IDFis, the module's input number counted from 0 -
    0C01..0C04 on a channel expander are IDFis 0..3. A name that is the
    module's default ("0Ch02", "0K8_Btn_2", "0E08_Ch03") means nothing was
    configured on that input; the name is kept as written and nothing here
    decides which are defaults."""
    out = []
    if not folder:
        return out
    for n in a.names:
        if (f"/expansions/{folder}/" in n and n.endswith(".ch.xml")
                and "mathchannels" not in n.lower()):
            root = ET.fromstring(a.zip.read(n))
            for e in a.each(root, "ChPlcHldr"):
                q = _p(e)
                out.append({"short": q.get("ShortName", ""),
                            "name": q.get("LongName", ""),
                            "index": int(q.get("IDFis") or -1)})
    return out


def _outputs(a, chans):
    root = a.xml("Triggered Power Outputs")
    out = []
    for e in a.each(root, "FullPowerOutputAlarm"):
        d = _p(e)
        act = next((_p(x) for x in e.iter("e")
                    if x.get("c") == "PowerOutputSingleAction"), {})
        fid, idf = act.get("MCFid"), act.get("MCIdf")
        formula = chans.get(fid, idf).get("Formula", "") if chans.get(fid, idf) else ""
        text, kind = decode_formula(formula, chans)
        limit = int(d.get("OutputMaxLoadVal") or 0)
        out.append({
            "id": int(d.get("OutputID") or 0),
            "name": d.get("AlarmDescr", "").strip(),
            "enabled": d.get("AlarmAbilitato") == "1",
            "limit_a": limit / 10.0,
            "class": OUTPUT_CLASS.get(limit, f"{limit/10:.1f} A"),
            "inductive": d.get("OutputInductiveLoad") == "1",
            "inrush": d.get("OutputInrushCurrUsable") == "1",
            "ovc_retries": int(d.get("OutputOVCRetriesNum") or 0),
            "ovc_latch_s": int(d.get("OutputOVCLatchOffTime") or 0),
            "soft_start": d.get("OutputSoftStart") == "1",
            "pwm": d.get("OutputSpecifyPWMValues") == "1",
            "pwm_hz": int(d.get("OutputPWMFreq") or 0),
            "open_load": d.get("OutputOpenLoadInOffState") == "1",
            "trigger_channel": chans.name(fid, idf),
            "sources": sources(formula, chans),
            "trigger": text,
            "trigger_kind": kind,
            "formula": formula,
        })
    return sorted(out, key=lambda o: o["id"])


ALARM_KINDS = [
    ("Triggered Msgs", "TextAlarm", "text message", "AlarmText"),
    ("Triggered PopupMsgs", "PopupAlarm", "popup", "AlarmText"),
    ("Triggered Icons Manager", "FullIconCmdAlarm", "warning icon", "MCDescr"),
    ("Triggered LEDs", "LedAlarm", "LED", "MCDescr"),
    ("Triggered Output Commands", "OutputCmdAlarm", "command", "MCDescr"),
]


def _events(root):
    """{EvUIDEvento: event} for a feature that stores its triggers as a
    condition tree rather than as a channel formula.

    Two ways of saying the same thing exist in this format, and which one a
    device uses is the device's choice, not the reader's. The PDM32 hangs the
    trigger off the channel as a postfix `Formula`; the MXG leaves that empty
    and builds an `ElemEv` per alarm with `ElemCond` children. Reading only the
    first is why every MXG alarm came back with an empty condition - five
    thresholds that are plainly in the file, on the channels an engine is
    protected by, reported as no condition at all.
    """
    out = {}
    for ev in _each(root, "ElemEv"):
        d = _p(ev)
        conds = []
        for c in ev.iter("e"):
            if c.get("c") != "ElemCond":
                continue
            cd = _p(c)
            ch = next((_p(x) for x in c.iter("e")
                       if x.get("c") == "CondCanale"), {})
            name = (ch.get("LabelLongName") or ch.get("LongName")
                    or ch.get("ShortName") or ch.get("CHID") or "?")
            op = CONDITION_OPS.get(cd.get("CondCodeOp", ""))
            if op is None:                     # an unknown code is reported,
                conds = None                   # never rendered as some other
                break                          # comparison
            conds.append({
                "channel": name,
                "op": op,
                # The threshold is shown as stored. It is NOT in the channel's
                # display unit: Oil Temp reads 121.111 where the dash shows F,
                # and 121.111 C is 250 F exactly, as 2.06842 bar is 30.0 psi,
                # 1.72369 bar is 25.0 psi and 12000 mV is 12 V. Four exact
                # round numbers is a strong reading of "stored in SI base
                # units, displayed in UIV" - and it is still one file, which is
                # how this repo has been wrong before. Converting on that would
                # print a number nobody has checked, so the unit is omitted
                # rather than guessed at, and this stays a stated open question.
                "threshold": _num(cd.get("CondSoglia1", "")),
                "unit_shown": ch.get("UIV", ""),
            })
        if conds is None or not conds:
            continue
        rel = CONDITION_RELATIONS.get(d.get("EvRelCond", ""), "AND?")
        out[d.get("EvUIDEvento")] = {
            "name": d.get("EvNome", ""),
            "conditions": conds,
            "relation": rel,
            "text": f" {rel} ".join(f'{c["channel"]} {c["op"]} {c["threshold"]}'
                                    for c in conds),
            "sources": list(dict.fromkeys(c["channel"] for c in conds)),
            "fid": d.get("EvMcFid"), "idf": d.get("EvMcIdf"),
        }
    return out


def _each(root, cls):
    if root is None:
        return
    for e in root.iter("e"):
        if e.get("c") == cls:
            yield e


def _alarms(a, chans):
    out = []
    for feature, cls, kind, label in ALARM_KINDS:
        root = a.xml(feature)
        events = _events(root)
        for e in a.each(root, cls):
            d = _p(e)
            fid, idf = d.get("MCFid"), d.get("MCIdf")
            ch = chans.get(fid, idf)
            formula = ch.get("Formula", "") if ch else ""
            text, tkind = decode_formula(formula, chans)
            srcs = sources(formula, chans)
            channel = chans.name(fid, idf)

            # No formula on this channel: the trigger is in the event tree, and
            # the alarm points at it by MCUid. The (fid, idf) pair is carried on
            # both sides, so require it to agree - the uid alone is a small
            # integer and repeats across features.
            ev = events.get(d.get("MCUid")) if tkind == "none" else None
            if ev and (ev["fid"], ev["idf"]) == (fid, idf):
                text, tkind = ev["text"], "condition tree"
                srcs = ev["sources"]
                # chans.name() cannot resolve an alarm's own event id (fid 11 is
                # the event feature, not a measure), and returned "ch:11/1013".
                # The channel the alarm actually watches is its first condition's.
                channel = ev["conditions"][0]["channel"]

            out.append({
                "kind": kind,
                "uid": d.get("UIDAlarm", ""),   # stable across a rename
                "label": (d.get(label) or d.get("MCDescr") or "").strip(),
                "sources": srcs,
                "units": [chans.uiv.get(s, "") for s in srcs],
                "enabled": d.get("AlarmAbilitato") == "1",
                "priority": int(d.get("AlarmPriority") or 0),
                "latched": d.get("AlarmIsToMemorize") == "1",
                "channel": channel,
                "condition": text,
                "condition_kind": tkind,
                "conditions": ev["conditions"] if ev else [],
                "formula": formula,
            })
    return out


def sources(formula, chans):
    """Every channel a formula reads, in order of first appearance."""
    out = []
    for t in (formula or "").split(";"):
        m = CH_REF.match(t)
        if m:
            n = chans.name(m.group(1), m.group(2), m.group(4))
            if n not in out:
                out.append(n)
    return out



def _pages(a):
    """Display pages and every channel bound to a field on them."""
    pages = []
    for n in a.names:
        if not n.endswith("ov3.xml"):
            continue
        root = ET.fromstring(a.zip.read(n))
        for g in root.iter("e"):
            if g.get("c") != "GPageParam":
                continue
            d = _p(g)
            fields, seen = [], set()
            for ax in g.iter("e"):
                if ax.get("c") != "Axis":
                    continue
                p = _p(ax)
                nm = p.get("lnm") or p.get("shn") or ""
                key = (nm, p.get("fid"), p.get("idf"))
                if not nm or key in seen:
                    continue
                seen.add(key)
                fields.append({"channel": nm, "unit": p.get("UDM", ""),
                               "fid": p.get("fid"), "idf": p.get("idf"),
                               "unset": p.get("CHANNEL_NOT_SET") == "1"})
            kinds = collections.Counter(
                e.get("c") for e in g.iter("e")
                if e.get("c") in ("Digit", "Bargraph", "BargraphTrapezio",
                                  "Analog", "Ring", "AiM_Icona", "GPSTrack", "VideoIn"))
            pages.append({
                "source": n.split("/")[-2],
                "name": d.get("PAGE_NAME", ""),
                "order": d.get("ORDINE", ""),
                "size": f'{d.get("WIDTH", "?")}x{d.get("HEIGHT", "?")}',
                "fields": fields,
                "elements": dict(kinds),
            })
    return pages


def _shift(a, chans):
    root = a.xml("ShiftLights")
    if root is None:
        return {}
    g = _p(next(a.each(root, "GConfParam"), ET.Element("e")))
    rpm_ch = next((_p(e) for e in a.each(root, "SLRpmCh")), {})
    lists = []
    for lst in root.iter("e"):
        if lst.get("c") not in ("ElencoShiftLights", "ElencoLedPredTime", "ElencoSLAllBlink"):
            continue
        leds = []
        for e in lst.iter("e"):
            if e.get("c") not in ("ShiftLight", "SLAllBlink"):
                continue
            d = _p(e)
            c = int(d.get("LEDColor") or 0)
            leds.append({"led": int(d.get("LEDNum") or 0),
                         "on": float(d.get("SLSogliaOn") or 0),
                         # AiM stores LED colour BGR-ordered
                         "colour": f"#{c & 255:02x}{(c >> 8) & 255:02x}{(c >> 16) & 255:02x}"})
        if leds:
            lists.append({"kind": lst.get("c"), "leds": sorted(leds, key=lambda x: x["led"])})
    return {
        "rpm_channel": rpm_ch.get("LabelLongName") or rpm_ch.get("LongName") or "",
        "lists_available": int(g.get("MaxElenchiShiftLights") or 0),
        "lists_used": int(g.get("MaxElenchiShiftLightsUsed") or 0),
        "pred_time_step_ms": int(g.get("IncrPredTime") or 0),
        "lists": lists,
    }


def _can(a):
    """Bus bitrate and 120R termination, read from the firmware-side .cff."""
    buses = []
    for n in a.names:
        if not n.endswith(".cff"):
            continue
        body = a.zip.read(n).decode("latin-1")
        m_rate = re.search(r"brate=(\d+)\|", body)
        if not m_rate:
            continue
        m_term = re.search(r"r120=(\d+)\|", body)
        frames = sorted(set(re.findall(r"cid=(\d+)\|", body)))
        buses.append({
            "feature": n.split("/")[-2],
            "bitrate": int(m_rate.group(1)),
            "terminated": (m_term.group(1) == "1") if m_term else None,
            "frames": len(frames),
        })
    # Transmitted streams. Selected by what the file IS — a root tag of
    # can_output_cli — and not by what it is called: matching the filename on
    # "CAN Output" missed the MXG's CanO_S3S_Build, a SmartyCam 3 CAN output
    # added the day of the Watkins Glen session, which is the one CAN output on
    # that car that matters.
    # The firmware-side .cff beside each stream holds what is actually sent:
    # per signal, its scaling (mult/offs), flags and the frame's interval (ius,
    # microseconds). A slot the XML has but the .cff lacks is not sent.
    fw = {}
    for n in a.names:
        if not n.endswith(".cff"):
            continue
        body = a.zip.read(n).decode("latin-1")
        for fr in body.split("<hCFRM")[1:]:
            m_cid = re.search(r"cid=(\d+)\|", fr)
            if not m_cid:
                continue
            m_ius = re.search(r"ius=(\d+)\|", fr)
            for sg in fr.split("<hCSIG")[1:]:
                kv = dict(re.findall(r"(\w+)=([^|]*)\|", sg))
                if "sbit" in kv:
                    fw[(n.split("/")[-2], int(m_cid.group(1)), int(kv["sbit"]))] = dict(
                        kv, ius=int(m_ius.group(1)) if m_ius else 0)
    ids, outputs = [], []
    for n in a.names:
        if not n.endswith(".ss.xml"):
            continue
        try:
            root = ET.fromstring(a.zip.read(n))
        except ET.ParseError:
            continue
        if root.tag != "can_output_cli":
            continue
        g = _p(next(_each(root, "GConfParam"), ET.Element("e")))
        bus = _p(next(_each(root, "BusConfiguration"), ET.Element("e")))
        frames = [e for e in root.iter("e") if e.get("c") == "CANP"]
        outputs.append({
            "feature": n.split("/")[-2],
            "name": g.get("UserNameAll", ""),
            "date": g.get("DATE_TIME", ""),
            "bitrate": int(bus.get("bitrate") or 0),
            "r120": g.get("R120abil") == "1",
            "heading_package": g.get("USA_HEADING_PACKAGE") == "1",
            "frames": len(frames),
        })
        feat = n.split("/")[-2]
        for mc in _each(root, "MetaCanale"):
            on = _p(mc).get("Enabled") == "1"
            for ch in mc.iter("e"):
                if ch.get("c") != "Canale":
                    continue
                c = _p(ch)
                cp = next((e for e in ch.iter("e") if e.get("c") == "CANP"), None)
                if cp is None:
                    continue
                d = _p(cp)
                try:
                    key = (feat, int(d.get("CID") or "0", 16), int(d.get("sBit") or 0))
                except ValueError:
                    key = None
                f = fw.get(key)
                ius = f["ius"] if f else 0
                ids.append({"feature": feat, "id": d.get("CID"),
                            "dlc": d.get("DLC"), "start_bit": d.get("sBit"),
                            "length": d.get("bLen"), "cflg": d.get("CFlg"),
                            "channel": c.get("LongName", ""), "unit": c.get("UIV", ""),
                            "enabled": on, "sent": f is not None,
                            "mult": float(f["mult"]) if f else None,
                            "offs": float(f["offs"]) if f else None,
                            "hz": round(1e6 / ius, 1) if ius else None})
    return {"buses": buses, "transmitted": ids, "outputs": outputs}


def _smartycam(a):
    """Which channel feeds each SmartyCam overlay function.

    A slot's channel is the ChStSm's embedded SmFunzCanale element. The old
    read counted a slot as mapped when it carried an SmChFid property, and
    that was wrong on both committed devices at once: the MXG's mapped slots
    have no such property (0 of 12 counted), while the PDM32 carries
    SmChFid=0 exactly on its UNMAPPED slots, and "0" is a truthy string
    (unmapped counted as mapped). An empty slot is either that property or an
    embedded channel named "--- Not set ---"; both read as unmapped here.
    """
    root = a.xml("SmartyCam Stream")
    slots = []
    for e in a.each(root, "ChStSm"):
        d = _p(e)
        ch = next((_p(x) for x in e.iter("e")
                   if x.get("c") == "SmFunzCanale"), {})
        name = (ch.get("LabelLongName") or ch.get("LongName")
                or ch.get("ShortName") or "").strip()
        if re.fullmatch(r"-*\s*Not set\s*-*", name):
            name = ""
        slots.append({
            "slot": int(d.get("SmFunzIdx") or 0),
            "function": d.get("SmFunzOldId", ""),
            "channel": name,
        })
    slots.sort(key=lambda s: s["slot"])
    return {"slots": len(slots),
            "mapped": sum(1 for s in slots if s["channel"]),
            "functions": slots}


def _keypad(chans):
    """Keypad functions, and whether anything actually consumes each one.

    Every keypad channel is referenced a fixed number of times by the keypad's
    own internal state machine. Buttons left at their factory names (K01, K44…)
    establish that baseline; a *renamed* button sitting at the baseline has a
    label on the dash and no consumer behind it.
    """
    refs = collections.Counter()
    for f in chans.formulas().values():
        for m in re.findall(r"z?v?(\d+),(-?\d+),(-?\d+),(-?\d+)", f):
            refs[(m[0], m[1])] += 1

    keys = [d for d in chans.all if d.get("IsFromCAN2KeyPad") == "1"]
    counts = [refs.get((d.get("FID"), d.get("IDFis")), 0) for d in keys
              if re.fullmatch(r"K\d+", d["_name"])]
    baseline = collections.Counter(counts).most_common(1)[0][0] if counts else 0

    out = []
    for d in keys:
        named = not re.fullmatch(r"K\d+", d["_name"])
        n = refs.get((d.get("FID"), d.get("IDFis")), 0)
        if named:
            out.append({"name": d["_name"], "refs": n, "used": n > baseline})
    return {"baseline_refs": baseline, "functions": out}


def _parameters(a):
    """The Parameters feature: lap/beacon detection, start-record, reference
    speed. Settings are reported under the file's own property names and as
    stored — what BeaconDetGpsTh's unit is, nothing here states, so nothing
    here converts it. The one decoded part is the start-record trigger, which
    is an ElemEv condition tree exactly like an alarm's: the MXG's reads
    "RPM > 1500", and StrtRec is a logged channel on that device, so the
    trigger names a marker the car's own logs carry.
    """
    root = a.xml("Parameters", suffix=".cgp.xml")
    if root is None:
        return {}
    g = _p(next(_each(root, "GConfParam"), ET.Element("e")))
    skip = {"CONF_NAME", "DATE_TIME", "lkn", "lku", "nlc"}
    return {
        "date": g.get("DATE_TIME", ""),
        "settings": {k: v for k, v in sorted(g.items()) if k not in skip},
        "events": [{"name": ev["name"], "condition": ev["text"]}
                   for ev in _events(root).values()],
    }


def _math(a, chans):
    """Math channels and status variables, from the MathChannels feature.

    The feature's XML allocates SLOTS — MetaCanale elements, each naming the
    IDFis its first channel starts at — while the channels themselves live in
    the ordinary catalog and carry the trigger as a postfix Formula. The join
    is IDFisicoStart -> IDFis, and on both committed archives it resolves
    uniquely: 138 of 138 slots on the PDM32, and the MXG's single slot to
    nothing at all, because its list is an empty scaffold. A slot with no
    catalog channel is counted, not invented.

    What a slot IS comes from its own SceltaDUsoMetaCanale string —
    MCMVarMultiStatoDefault, MCMCalcGearDefault, MCMLinCorrDefault… — read
    with the MCM prefix and Default suffix stripped rather than through a
    hand-kept code table. VarMultiStato slots are RaceStudio's status
    variables; the rest (gear calculation, linearisation, total output
    current) are its math channels.
    """
    root = a.xml("MathChannels")
    if root is None:
        return {}
    by_idf = {}
    for d in chans.all:
        by_idf.setdefault(d.get("IDFis"), []).append(d)
    out, unconfigured = [], 0
    for e in root.iter("e"):
        if not (e.get("c") or "").startswith("MetaCanale"):
            continue
        d = _p(e)
        use = d.get("SceltaDUsoMetaCanale", "")
        kind = re.sub(r"^MCM|Default$", "", use)
        cands = by_idf.get(d.get("IDFisicoStart"), [])
        if len(cands) != 1:
            unconfigured += 1
            continue
        ch = cands[0]
        text, tkind = decode_formula(ch.get("Formula", ""), chans)
        out.append({
            "name": ch["_name"],
            "kind": kind,
            "status_var": "VarMultiStato" in use or "DiStato" in use,
            "keypad": ch.get("IsFromCAN2KeyPad") == "1",
            "trigger": text,
            "trigger_kind": tkind,
            "sources": sources(ch.get("Formula", ""), chans),
            "formula": ch.get("Formula", ""),
        })
    return {"channels": out, "unconfigured": unconfigured}


def _logged(a):
    """Channels the device records, from the firmware-side channel table."""
    out = []
    for blob in (a.text("features/Channels", suffix="chs.cff"),
                 a.text("MathChannels", suffix="mchs.cff")):
        for b in re.findall(r"<hCHD.*?<CHD", blob, re.S):
            kv = dict(re.findall(r"(\w+)=([^|]*)\|", b))
            ius = int(kv.get("ius") or 0)
            out.append({"name": kv.get("lnm", "?"), "short": kv.get("shn", ""),
                        "hz": round(1e6 / ius, 1) if ius else 0})
    return out



def parse_date(s):
    for fmt in ("%d-%m-%Y %H:%M:%S", "%Y/%m/%d %H:%M:%S", "%d-%m-%Y %H:%M:%f"):
        try:
            return datetime.datetime.strptime((s or "").strip(), fmt)
        except ValueError:
            continue
    m = re.match(r"(\d+)-(\d+)-(\d+)\s+(\d+):(\d+):(\d+)", (s or "").strip())
    if m:
        d, mo, y, h, mi, se = (int(x) for x in m.groups())
        try:
            return datetime.datetime(y, mo, d, h, mi, se)
        except ValueError:
            return None
    return None

