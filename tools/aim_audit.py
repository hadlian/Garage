#!/usr/bin/env python3
"""
Ravin M3 — AiM RaceStudio 3 configuration audit.

Reads an AiM configuration archive (.zconfig / .zconf2) straight from source/,
decodes it, and reports what is configured, what is missing, and what a race
engineer should add before the car runs.

    python3 tools/aim_audit.py "source/M3 PDM32.zconf2"
    python3 tools/aim_audit.py source/*.zconf* --md docs/04-config-audit.md
    python3 tools/aim_audit.py "source/M3 PDM32.zconf2" --html audit.html
    python3 tools/aim_audit.py "source/M3 PDM32.zconf2" --json audit.json
    python3 tools/aim_audit.py "source/M3 PDM32.zconf2" --check   # exit 1 on CRIT

Nothing here is car-specific. Everything the audit compares against — redline,
which loads must be alarmed, which channels the car is expected to have — lives
in tools/audit_profile.json. Edit the profile, not this file.

WHAT IT DECODES
  .aimcfg    config identity, version history, flash state, full channel table
  .aimdev2   device type and which features are active
  pwrout     the 32 power outputs: load, current limit, protection, trigger logic
  mathchans  the trigger expressions themselves (AiM postfix formula -> infix)
  overlay    display pages and every channel bound to a field
  trmsgs     text alarms          tricons  warning icons
  troutcmds  triggered commands   trleds   triggered LEDs
  shlights   shift light and predictive-time LED thresholds
  can*       bus bitrates, 120R termination flags, transmitted frames
  smarty     which SmartyCam overlay functions are mapped

WHAT IT WILL NOT DO
  Guess. Anything it cannot decode is reported as "not decoded" with the raw
  expression, never as a conclusion. Findings say what is in the file; they do
  not claim anything about what is on the car.
"""
import argparse
import collections
import datetime
import html as _html
import json
import pathlib
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

HERE = pathlib.Path(__file__).parent
REPO = HERE.parent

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
        for n in self.names:
            if n.endswith(suffix) and all(x in n for x in needles):
                return n
        return None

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
    """

    def __init__(self, *roots):
        roots = [r for r in roots if r is not None]
        elems = [e for r in roots for e in r.iter("e")]
        self.by_key, self.all, self.uiv, self.thr = {}, [], {}, {}
        for e in elems:
            if e.get("c") != "Canale":
                continue
            d = _p(e)
            d["_name"] = d.get("LabelLongName") or d.get("LongName") or d.get("ShortName") or "?"
            self.by_key[(d.get("FID"), d.get("IDFis"))] = d
            self.uiv[d["_name"]] = d.get("UIV", "")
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

    def get(self, fid, idf):
        c = self.by_key.get((fid, idf))
        if c:
            return c
        for (f, i), c in self.by_key.items():   # fall back on IDFis alone
            if i == idf:
                return c
        return None

    def name(self, fid, idf):
        c = self.get(fid, idf)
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
            stack.append(chans.name(m.group(1), m.group(2)))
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
    sent = [_date(h["date"]) for h in cfg["history"]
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

    exp = a.xml("expansions")
    cfg["expansions"] = [_p(e) for e in a.each(exp, "ElExpHWRel") if _p(e)]

    cfg["outputs"] = _outputs(a, chans)
    cfg["alarms"] = _alarms(a, chans)
    cfg["pages"] = _pages(a)
    cfg["shift"] = _shift(a, chans)
    cfg["can"] = _can(a)
    cfg["smartycam"] = _smartycam(a)
    cfg["keypad"] = _keypad(chans)
    cfg["logged"] = _logged(a)
    return cfg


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


def _alarms(a, chans):
    out = []
    for feature, cls, kind, label in ALARM_KINDS:
        root = a.xml(feature)
        for e in a.each(root, cls):
            d = _p(e)
            fid, idf = d.get("MCFid"), d.get("MCIdf")
            ch = chans.get(fid, idf)
            formula = ch.get("Formula", "") if ch else ""
            text, tkind = decode_formula(formula, chans)
            out.append({
                "kind": kind,
                "uid": d.get("UIDAlarm", ""),   # stable across a rename
                "label": (d.get(label) or d.get("MCDescr") or "").strip(),
                "sources": sources(formula, chans),
                "units": [chans.uiv.get(s, "") for s in sources(formula, chans)],
                "enabled": d.get("AlarmAbilitato") == "1",
                "priority": int(d.get("AlarmPriority") or 0),
                "latched": d.get("AlarmIsToMemorize") == "1",
                "channel": chans.name(fid, idf),
                "condition": text,
                "condition_kind": tkind,
                "formula": formula,
            })
    return out


def sources(formula, chans):
    """Every channel a formula reads, in order of first appearance."""
    out = []
    for t in (formula or "").split(";"):
        m = CH_REF.match(t)
        if m:
            n = chans.name(m.group(1), m.group(2))
            if n not in out:
                out.append(n)
    return out


def _words(s, profile=None):
    stop = set((profile or {}).get("generic_words", []))
    return {w for w in re.split(r"[^A-Za-z]+", (s or "").lower())
            if len(w) >= 3 and w not in stop}


def related(label, channel, profile):
    """True if a label and a channel name plausibly describe the same thing.

    Word overlap first, then the profile's synonym groups — 'ALT OVER CHARGING'
    and 'ECU V BATT' share no letters but are obviously the same subject.
    """
    la, lb = _words(label, profile), _words(channel, profile)
    for a in la:
        for b in lb:
            if a.startswith(b[:4]) or b.startswith(a[:4]):
                return True
    groups = profile.get("synonyms", [])
    ga = {i for i, g in enumerate(groups) for w in la if any(w.startswith(x) for x in g)}
    gb = {i for i, g in enumerate(groups) for w in lb if any(w.startswith(x) for x in g)}
    return bool(ga & gb)


def unit_conflict(label, unit, profile):
    """The unit a label implies, when the channel behind it carries another."""
    for rule in profile.get("label_units", []):
        if re.search(rule["match"], label, re.I) and unit and unit not in rule["units"]:
            return rule["units"]
    return None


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
    ids = []
    for n in a.names:
        if "CAN Output" not in n or not n.endswith(".xml"):
            continue
        root = ET.fromstring(a.zip.read(n))
        for e in root.iter("e"):
            if e.get("c") == "CANP":
                d = _p(e)
                ids.append({"feature": n.split("/")[-2], "id": d.get("CID"),
                            "dlc": d.get("DLC"), "start_bit": d.get("sBit"),
                            "length": d.get("bLen")})
    return {"buses": buses, "transmitted": ids}


def _smartycam(a):
    root = a.xml("SmartyCam Stream")
    total = mapped = 0
    for e in a.each(root, "ChStSm"):
        total += 1
        if _p(e).get("SmChFid"):
            mapped += 1
    return {"slots": total, "mapped": mapped}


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


# -------------------------------------------------------------------- findings
def audit(cfg, profile):
    """Findings, most severe first. Every one cites what in the file caused it."""
    f = []

    def add(sev, title, detail, fix=""):
        f.append({"severity": sev, "title": title, "detail": detail, "fix": fix})

    # -- flash state
    mod = _date(cfg.get("modified"))
    last_tx = max((_date(h["date"]) for h in cfg["history"]
                   if (h.get("op") or "").lower().startswith("transmit") and _date(h["date"])),
                  default=_date(cfg.get("transmitted")))
    if mod and last_tx and mod > last_tx:
        add("WARN", "Config has been edited since it was last sent to the device",
            f'Last modified {mod:%d %b %Y}, last transmitted {last_tx:%d %b %Y}. '
            f"What is in this file is not what is running.",
            "Transmit in RaceStudio, or treat the device as the master record.")

    # -- power outputs
    on = [o for o in cfg["outputs"] if o["enabled"]]
    for o in on:
        if o["trigger_kind"] == "const" and "never" in o["trigger"]:
            add("CRIT", f'Output {o["id"]} "{o["name"]}" can never switch on',
                f'Enabled at {o["limit_a"]:.0f} A but its trigger is the constant 0 '
                f'({o["formula"]}), and nothing else drives it.',
                "Bind a trigger, or disable the output so it stops reading as live.")
    always = [o for o in on if o["trigger_kind"] == "const" and "always" in o["trigger"]]
    if always:
        add("WARN", f'{len(always)} output(s) are permanently on',
            ", ".join(f'{o["id"]} {o["name"]} ({o["limit_a"]:.0f} A)' for o in always)
            + ". Each is triggered by the constant 1, so it is live whenever the PDM has "
              "battery — ignition off, car parked, trailer.",
            "Correct for a true always-on circuit; a parasitic drain otherwise. Decide "
            "per circuit and move the rest onto the ignition feed.")

    ign = profile.get("ignition_channel", "IGNITION")
    inv = [o for o in on if re.search(rf"\b{re.escape(ign)}\b\s*==\s*OFF", o["trigger"])]
    ref = [o for o in on if re.search(rf"\b{re.escape(ign)}\b\s*==\s*ON", o["trigger"])]
    for o in inv:
        add("CRIT", f'Output {o["id"]} "{o["name"]}" switches on with ignition OFF',
            f'Trigger: {o["trigger"]}. '
            + (f'Sister feeds {", ".join(x["name"] for x in ref[:4])} use {ign} == ON.'
               if ref else "No other output uses the inverse sense."),
            f"Set the trigger to {ign} == ON unless this really is a key-out circuit.")

    ind = [o for o in on
           if o["name"].lower() in profile.get("inductive_loads", []) and not o["inductive"]]
    if ind:
        add("WARN", f'{len(ind)} motor/solenoid output(s) not flagged as inductive',
            ", ".join(f'{o["id"]} {o["name"]}' for o in ind)
            + ". Motors, pumps, fans and solenoids kick back when switched off; without "
              "the flag the PDM does not clamp the transient, and the spike goes onto a "
              "rail shared with the ECU.",
            "Tick 'inductive load' on each in RaceStudio.")

    nolatch = [o for o in on if o["ovc_retries"] == 0]
    if nolatch:
        add("INFO", f'{len(nolatch)} output(s) latch off on the first overcurrent',
            ", ".join(f'{o["id"]} {o["name"]}' for o in nolatch)
            + ". No retry is configured, so one nuisance trip kills the circuit until "
              "the key is cycled.",
            "Set 1–3 retries on anything whose loss ends the session; leave a latch on "
            "circuits where a repeat attempt is the more dangerous option.")

    undecoded = [o for o in on if o["trigger_kind"] == "partial"]
    if undecoded:
        add("INFO", f"{len(undecoded)} output triggers were not decoded",
            "They use arithmetic or state machinery this tool does not linearise: "
            + ", ".join(f'{o["id"]} {o["name"]}' for o in undecoded[:8]),
            "Read these in RaceStudio before trusting the trigger column.")

    # -- alarms
    have = [al for al in cfg["alarms"] if al["enabled"]]
    if not have:
        add("CRIT", "No alarms are enabled",
            "Nothing warns the driver about anything.",
            "See the recommended alarm set below.")
    for al in cfg["alarms"]:
        if al["enabled"] and not al["condition"]:
            add("WARN", f'Alarm "{al["label"]}" has no decodable condition',
                f'Bound to {al["channel"]} but no trigger expression was found.',
                "Open it in RaceStudio and confirm the condition survived the last edit.")
        if not (al["enabled"] and al["sources"]
                and al["kind"] in ("text message", "warning icon", "popup")):
            continue
        # A warning whose name promises volts and whose channel is in degrees is
        # not a naming quibble — it is the wrong row picked from a long list.
        want = unit_conflict(al["label"], al["units"][0] if al["units"] else "", profile)
        if want:
            add("CRIT", f'{al["kind"].capitalize()} "{al["label"]}" measures the wrong quantity',
                f'It is driven by {al["sources"][0]}, which is in {al["units"][0]}, '
                f'while the name says {"/".join(want)}. Condition: {al["condition"]}.',
                f'Rebind to a {"/".join(want)} channel. The threshold will be meaningless '
                f'against the present source, so the warning is effectively stuck.')
        elif not any(related(al["label"], s, profile) for s in al["sources"]):
            add("WARN", f'{al["kind"].capitalize()} "{al["label"]}" may watch the wrong channel',
                f'It is driven by {", ".join(al["sources"])} — {al["condition"]}. '
                f'Nothing in the source name relates to what the warning is called.',
                f'Confirm the binding, or rename the warning to match what it watches.')

    # -- display pages bound to channels nothing provides
    if not cfg["expansions"]:
        dead = collections.Counter()
        for pg in cfg["pages"]:
            for fld in pg["fields"]:
                for pat in profile.get("expansion_channels", []):
                    if re.search(pat["match"], fld["channel"]):
                        dead[(fld["channel"], pat["needs"])] += 1
        by_need = collections.defaultdict(list)
        for (chan, needs), n in sorted(dead.items()):
            by_need[needs].append(chan)
        for needs, chs in by_need.items():
            add("WARN", f"{len(chs)} display field(s) show channels no hardware supplies",
                f'{", ".join(chs)} — this configuration declares no expansions, and those '
                f"channels come from {needs}. The fields render empty.",
                f"Fit {needs}, or put a channel the car actually has in those positions. "
                f"Empty fields on a driver page are worse than no field: they read as a "
                f"failed sensor.")

    # An alarm tells the driver something is wrong. Without the number on a page
    # nobody can tell how wrong, how fast it got there, or whether it recovered.
    # Icons are excluded: an icon is itself the display for a state channel.
    # This is about numbers the driver is warned on and cannot read.
    shown = displayed(cfg)
    blind = sorted({s for al in cfg["alarms"] if al["enabled"]
                    and al["kind"] in ("text message", "popup")
                    for s in al["sources"]} - shown)
    if blind:
        add("WARN", f"{len(blind)} alarmed measurement(s) appear on no display page",
            ", ".join(blind) + ". The warning fires and the driver has no number to "
            "report, and no way to see whether it is drifting or recovering.",
            "Put each on the page that is up when it would fire — the race page for "
            "anything that ends a lap early, the in/out-lap page for the rest.")

    for pg in cfg["pages"]:
        blank = [x for x in pg["fields"] if x["unset"]]
        if blank:
            add("WARN", f'Page "{pg["name"]}" has {len(blank)} unbound field(s)',
                "Fields exist on the page with no channel assigned.",
                "Assign a channel or delete the field.")

    # -- shift lights
    sh = cfg.get("shift") or {}
    rpm_lists = [l for l in sh.get("lists", []) if l["kind"] == "ElencoShiftLights"]
    redline = profile.get("redline_rpm")
    if rpm_lists and redline:
        leds = rpm_lists[0]["leds"]
        first, last = leds[0]["on"], leds[-1]["on"]
        if first > redline:
            add("CRIT", "No shift light ever lights below the rev limit",
                f'First LED is at {first:.0f} rpm; the profile puts the limit at '
                f'{redline:.0f} rpm. The whole sequence sits above what the engine turns.',
                f"Rescale the sequence — a usual spread is {redline*0.88:.0f}–{redline:.0f} rpm.")
        elif last > redline * 1.05:
            add("WARN", "Shift light sequence runs past the rev limit",
                f'LEDs span {first:.0f}–{last:.0f} rpm against a {redline:.0f} rpm limit; '
                f"the top of the bar is unreachable.",
                f"Bring the last LED back to about {redline:.0f} rpm.")
    if sh and not sh.get("rpm_channel"):
        add("WARN", "Shift lights have no RPM channel bound", "", "Assign the ECU RPM channel.")

    # -- keypad
    for k in cfg["keypad"]["functions"]:
        if not k["used"]:
            add("WARN", f'Keypad button "{k["name"]}" does nothing',
                "The button is named, so the driver will expect it to work, but no "
                "output, alarm or command references it.",
                "Wire it to an output, or clear the label.")

    # -- CAN
    for b in cfg["can"]["buses"]:
        if b["terminated"] is False:
            add("INFO", f'{b["feature"]}: 120 Ω termination is off in the config',
                f'{b["bitrate"]/1000:.0f} kbit/s. Correct only if the bus is terminated '
                f"at both ends by other devices.",
                "Confirm against the physical bus — a bus terminated at one end passes "
                "on the bench and fails hot.")

    # -- SmartyCam
    sc = cfg["smartycam"]
    if sc["slots"] and sc["mapped"] < sc["slots"]:
        add("INFO", f'SmartyCam overlay: {sc["mapped"]} of {sc["slots"]} functions mapped',
            f'{sc["slots"] - sc["mapped"]} overlay slots have no channel behind them.',
            "Map the ones you review video for; leave the rest.")

    order = {"CRIT": 0, "WARN": 1, "INFO": 2}
    f.sort(key=lambda x: order[x["severity"]])
    return f


def _date(s):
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


# ------------------------------------------------------------- recommendations
def recommend_alarms(cfg, profile):
    """Which of the profile's alarm set can be built today, and which cannot.

    An alarm counts as covered when an enabled alarm's decoded condition already
    names one of the channels it would be built on.
    """
    have = in_use(cfg)
    watched = {s for a in cfg["alarms"] if a["enabled"]
               and a["kind"] in ("text message", "warning icon", "popup")
               for s in a["sources"]}

    out = []
    for spec in profile.get("alarms", []):
        rx = re.compile(spec["channel_match"], re.I)
        src = next((c for c in sorted(have) if rx.search(c)), None)
        covered = any(rx.search(c) for c in watched)
        out.append({
            "name": spec["name"], "why": spec["why"], "priority": spec["priority"],
            "suggested": spec["suggested"],
            "channel": src or "",
            "status": "covered" if covered else ("buildable" if src else "needs channel"),
            "needs": spec.get("needs", ""),
        })
    rank = {"needs channel": 0, "buildable": 1, "covered": 2}
    out.sort(key=lambda x: (rank[x["status"]], x["priority"]))
    return out


def in_use(cfg):
    """Channels this configuration actually touches.

    The device's channel table lists every measurement AiM supports, so its
    presence there proves nothing. A channel someone has put on a page, built a
    trigger from, or set the device to log is one the car plausibly has.
    """
    have = {fl["channel"] for pg in cfg["pages"] for fl in pg["fields"]}
    for item in cfg["outputs"] + cfg["alarms"]:
        have |= set(item.get("sources") or [])
    have |= {c["name"].replace("_", " ") for c in cfg["logged"]}
    return {c for c in have if c}


def displayed(cfg):
    return {fl["channel"] for pg in cfg["pages"] for fl in pg["fields"]}


def pretty(rx):
    """A profile field pattern, made readable for a report."""
    return re.sub(r"\s+", " ", rx.replace(".?", " ").replace("\\b", "")
                  .replace("|", " / ").replace("(", "").replace(")", "")).strip()


def recommend_screens(cfg, profile):
    shown = displayed(cfg)
    out = []
    for scr in profile.get("screens", []):
        missing = [pretty(c) for c in scr["fields"]
                   if not any(re.search(c, s, re.I) for s in shown)]
        out.append({"name": scr["name"], "when": scr["when"], "why": scr["why"],
                    "fields": [pretty(c) for c in scr["fields"]], "missing": missing})
    return out


# ----------------------------------------------------------------- text report
def render_text(cfg, findings, alarms, screens, profile):
    L = []
    w = L.append

    def rule(t):
        w("")
        w(t)
        w("─" * max(28, len(t)))

    w(f'AiM configuration audit — {cfg["config_name"] or cfg["name"]}')
    w(f'{cfg["device"]}  ·  {cfg["channel_count"]} channels  ·  {cfg["name"]}')

    rule("Provenance")
    w(f'  created      {cfg["created"]}')
    w(f'  modified     {cfg["modified"]}')
    w(f'  transmitted  {cfg["last_tx"]}')
    for h in cfg["history"][-4:]:
        w(f'    {h["op"]:<14} {h["date"]:<22} RaceStudio {h["app"]}')

    rule("Completeness")
    for row in scorecard(cfg, alarms, screens):
        bar = "█" * int(row["pct"] / 10) + "·" * (10 - int(row["pct"] / 10))
        w(f'  {row["area"]:<22} {bar} {row["pct"]:>3.0f}%   {row["note"]}')

    if cfg["outputs"]:
        rule(f'Power outputs — {sum(1 for o in cfg["outputs"] if o["enabled"])} '
             f'of {len(cfg["outputs"])} enabled')
        w(f'  {"#":>3} {"load":<18} {"limit":>7} {"prot":<6} trigger')
        for o in cfg["outputs"]:
            if not o["enabled"]:
                continue
            prot = ("I" if o["inductive"] else "-") + ("R" if o["inrush"] else "-") + \
                   ("S" if o["soft_start"] else "-") + ("P" if o["pwm"] else "-")
            w(f'  {o["id"]:>3} {o["name"][:18]:<18} {o["limit_a"]:>5.0f} A {prot:<6} '
              f'{o["trigger"][:74]}')
        off = [o for o in cfg["outputs"] if not o["enabled"]]
        if off:
            w("  disabled: " + ", ".join(f'{o["id"]} {o["name"]}' for o in off))
        w("  prot: I inductive · R inrush · S soft-start · P PWM")

    rule(f'Alarms — {sum(1 for a in cfg["alarms"] if a["enabled"])} enabled')
    if not cfg["alarms"]:
        w("  none configured — see the recommended set below")
    for a in cfg["alarms"]:
        flag = " " if a["enabled"] else "×"
        w(f'  {flag} {a["kind"]:<13} {a["label"][:26]:<26} p{a["priority"]}  {a["condition"][:60]}')

    rule("Display pages")
    for pg in cfg["pages"]:
        w(f'  {pg["name"]:<16} {pg["size"]:<10} {len(pg["fields"])} channels · '
          + ", ".join(f"{k}×{v}" for k, v in sorted(pg["elements"].items())))
        for fl in pg["fields"]:
            w(f'      {fl["channel"]:<26} {fl["unit"]}')

    sh = cfg.get("shift") or {}
    if sh.get("lists"):
        rule("Shift lights")
        w(f'  source: {sh["rpm_channel"] or "— none —"}   '
          f'{sh["lists_used"]} of {sh["lists_available"]} sequences used')
        for l in sh["lists"]:
            label = {"ElencoShiftLights": "RPM", "ElencoLedPredTime": "predictive",
                     "ElencoSLAllBlink": "all-blink"}.get(l["kind"], l["kind"])
            vals = ", ".join(f'{x["on"]:.0f}' for x in l["leds"])
            w(f'  {label:<11} {vals}')

    rule("CAN")
    for b in cfg["can"]["buses"]:
        t = {True: "120 Ω on", False: "120 Ω off", None: "—"}[b["terminated"]]
        w(f'  {b["feature"][:36]:<36} {b["bitrate"]/1000:>6.0f} kbit/s  {t:<10} {b["frames"]} frame(s)')
    for t in cfg["can"]["transmitted"][:1]:
        ids = sorted({x["id"] for x in cfg["can"]["transmitted"]})
        w(f'  transmits CAN ID(s): {", ".join(ids)}')

    rule(f'Findings — {sum(1 for x in findings if x["severity"] == "CRIT")} critical, '
         f'{sum(1 for x in findings if x["severity"] == "WARN")} warnings')
    for x in findings:
        w(f'  [{x["severity"]}] {x["title"]}')
        if x["detail"]:
            for line in _wrap(x["detail"], 92):
                w(f'         {line}')
        if x["fix"]:
            for line in _wrap("→ " + x["fix"], 92):
                w(f'         {line}')
        w("")

    rule("Recommended alarms")
    w(f'  {"status":<13} {"alarm":<32}  {"source":<28}  suggested trigger')
    for a in alarms:
        w(f'  {a["status"]:<13} {a["name"][:32]:<32}  '
          f'{(a["channel"] or a["needs"])[:28]:<28}  {a["suggested"]}')
    w("")
    w("  needs channel = the measurement is not in this configuration yet.")
    w("  buildable     = the channel is here; the alarm is not.")
    w("  covered       = an enabled alarm already watches this channel.")

    rule("Recommended screens")
    for s in screens:
        w(f'  {s["name"]} — {s["when"]}')
        w(f'      {s["why"]}')
        w(f'      fields: {", ".join(s["fields"])}')
        if s["missing"]:
            w(f'      not currently displayed anywhere: {", ".join(s["missing"])}')
        w("")
    return "\n".join(L)


def _wrap(s, n):
    out, line = [], ""
    for word in s.split():
        if len(line) + len(word) + 1 > n:
            out.append(line)
            line = word
        else:
            line = (line + " " + word).strip()
    if line:
        out.append(line)
    return out


def scorecard(cfg, alarms, screens):
    """One row per subsystem. Anything the device does not have is left out
    rather than scored zero — a camera has no power outputs to get wrong."""
    rows = []

    def row(area, have, total, note):
        if total:
            rows.append({"area": area, "pct": 100 * have / total, "note": note})

    on = [o for o in cfg["outputs"] if o["enabled"]]
    good = [o for o in on if o["trigger_kind"] in ("simple", "latch")]
    row("Power outputs", len(good), len(on),
        f"{len(good)}/{len(on)} enabled outputs have a decodable trigger")

    cov = [a for a in alarms if a["status"] == "covered"]
    row("Alarm coverage", len(cov), len(alarms),
        f'{len(cov)}/{len(alarms)} of the recommended set exists')

    fields = sum(len(p["fields"]) for p in cfg["pages"])
    want = sum(len(s["fields"]) for s in screens)
    miss = sum(len(s["missing"]) for s in screens)
    row("Driver display", want - miss, want,
        f"{fields} bound fields on {len(cfg['pages'])} page(s); "
        f"{miss} recommended measurement(s) shown nowhere")

    kp = cfg["keypad"]["functions"]
    used = [k for k in kp if k["used"]]
    row("Keypad", len(used), len(kp), f"{len(used)}/{len(kp)} named buttons drive something")

    sc = cfg["smartycam"]
    row("SmartyCam feed", sc["mapped"], sc["slots"],
        f'{sc["mapped"]}/{sc["slots"]} overlay functions mapped')

    sh = cfg.get("shift") or {}
    if sh.get("lists"):
        row("Shift lights", 1 if sh.get("rpm_channel") else 0, 1,
            sh.get("rpm_channel") or "no RPM channel bound")
    return rows


# ------------------------------------------------------------ markdown / html
def render_md(cfg, findings, alarms, screens, profile, date_str):
    L = []
    w = L.append
    w(f'# AiM configuration audit — {cfg["config_name"] or cfg["name"]}')
    w("")
    w(f'`{cfg["name"]}` · {cfg["device"]} · {cfg["channel_count"]} channels · '
      f'last transmitted {cfg["last_tx"]} · generated {date_str}')
    w("")
    w("Produced by `tools/aim_audit.py` straight from the archive in `source/`. "
      "Findings describe the configuration file, not the car — a fault here is only "
      "on the car if this config is what was flashed.")
    w("")
    w("## Completeness")
    w("")
    w("| Area | Score | |")
    w("|---|---:|---|")
    for r in scorecard(cfg, alarms, screens):
        w(f'| {r["area"]} | {r["pct"]:.0f}% | {r["note"]} |')
    w("")
    w("## Findings")
    w("")
    for x in findings:
        w(f'### {x["severity"]} — {x["title"]}')
        w("")
        if x["detail"]:
            w(x["detail"])
            w("")
        if x["fix"]:
            w(f'**Fix:** {x["fix"]}')
            w("")
    w("## Power outputs")
    w("")
    w("| # | Load | Limit | Protection | Trigger |")
    w("|---:|---|---:|---|---|")
    for o in cfg["outputs"]:
        prot = " ".join(k for k, v in (("ind", o["inductive"]), ("inrush", o["inrush"]),
                                       ("soft", o["soft_start"]), ("pwm", o["pwm"])) if v) or "—"
        state = o["trigger"] if o["enabled"] else "_disabled_"
        w(f'| {o["id"]} | {o["name"]} | {o["limit_a"]:.0f} A | {prot} | {state} |')
    w("")
    w("## Alarms as configured")
    w("")
    w("| | Kind | Label | Priority | Condition |")
    w("|---|---|---|---:|---|")
    for a in cfg["alarms"]:
        w(f'| {"on" if a["enabled"] else "off"} | {a["kind"]} | {a["label"]} | '
          f'{a["priority"]} | {a["condition"]} |')
    w("")
    w("## Recommended alarms")
    w("")
    w("| Status | Alarm | Source | Suggested trigger | Why |")
    w("|---|---|---|---|---|")
    for a in alarms:
        w(f'| {a["status"]} | {a["name"]} | {a["channel"] or a["needs"]} | '
          f'{a["suggested"]} | {a["why"]} |')
    w("")
    w("## Recommended screens")
    w("")
    for s in screens:
        w(f'### {s["name"]}')
        w("")
        w(f'*{s["when"]}* — {s["why"]}')
        w("")
        w(f'Fields: {", ".join(s["fields"])}')
        w("")
        if s["missing"]:
            w(f'Not displayed anywhere today: **{", ".join(s["missing"])}**')
            w("")
    w("## Display pages as configured")
    w("")
    for pg in cfg["pages"]:
        w(f'**{pg["name"]}** ({pg["size"]}) — ' +
          ", ".join(f'{fl["channel"]}' + (f' [{fl["unit"]}]' if fl["unit"] else "")
                    for fl in pg["fields"]))
        w("")
    return "\n".join(L)


def render_html(cfg, findings, alarms, screens, profile, date_str):
    e = _html.escape
    sev = {"CRIT": "crit", "WARN": "warn", "INFO": "info"}
    rows = "".join(
        f'<tr><td>{r["area"]}</td><td class=n>{r["pct"]:.0f}%</td>'
        f'<td><i style="width:{r["pct"]:.0f}%"></i></td><td class=m>{e(r["note"])}</td></tr>'
        for r in scorecard(cfg, alarms, screens))
    find = "".join(
        f'<div class="f {sev[x["severity"]]}"><b>{x["severity"]} · {e(x["title"])}</b>'
        f'<p>{e(x["detail"])}</p>' + (f'<p class=fix>→ {e(x["fix"])}</p>' if x["fix"] else "")
        + "</div>" for x in findings)
    outs = "".join(
        f'<tr class="{"" if o["enabled"] else "off"}"><td class=n>{o["id"]}</td><td><b>{e(o["name"])}</b></td>'
        f'<td class=n>{o["limit_a"]:.0f} A</td><td class=m>{e(o["trigger"] if o["enabled"] else "disabled")}</td></tr>'
        for o in cfg["outputs"])
    recs = "".join(
        f'<tr><td class="s-{a["status"].split()[0]}">{e(a["status"])}</td><td><b>{e(a["name"])}</b></td>'
        f'<td class=m>{e(a["channel"] or a["needs"])}</td><td><code>{e(a["suggested"])}</code></td>'
        f'<td class=m>{e(a["why"])}</td></tr>' for a in alarms)
    scr = "".join(
        f'<div class=card><b>{e(s["name"])}</b><p class=m>{e(s["when"])} — {e(s["why"])}</p>'
        f'<p>{"".join(f"<span class=chip>{e(x)}</span>" for x in s["fields"])}</p>'
        + (f'<p class=fix>missing: {e(", ".join(s["missing"]))}</p>' if s["missing"] else "")
        + "</div>" for s in screens)
    def chips(items):
        return "".join(f"<span class=chip>{e(x)}</span>" for x in items)

    pages = "".join(
        f'<div class=card><b>{e(pg["name"])}</b> <span class=m>{e(pg["size"])}</span>'
        f'<p>{chips(fl["channel"] for fl in pg["fields"])}</p></div>'
        for pg in cfg["pages"])

    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ravin M3 — AiM configuration audit</title><style>
:root{{color-scheme:light;--s1:#fcfcfb;--pg:#f9f9f7;--tp:#0b0b0b;--ts:#52514e;--tm:#898781;
--gl:#e1e0d9;--bd:rgba(11,11,11,.10);--crit:#d03b3b;--warn:#fab219;--good:#0ca30c}}
@media(prefers-color-scheme:dark){{:root{{color-scheme:dark;--s1:#1a1a19;--pg:#0d0d0d;--tp:#fff;
--ts:#c3c2b7;--tm:#898781;--gl:#2c2c2a;--bd:rgba(255,255,255,.10)}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--pg);color:var(--tp);
font:14px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}}
.wrap{{max-width:1100px;margin:0 auto;padding:32px 24px 64px}}
h1{{font-size:24px;margin:0 0 4px}}h2{{font-size:16px;margin:36px 0 12px;padding-bottom:6px;
border-bottom:1px solid var(--gl)}}.meta{{color:var(--tm);font-size:12px;margin:0 0 8px}}
table{{width:100%;border-collapse:collapse;background:var(--s1);border:1px solid var(--bd);
border-radius:8px;overflow:hidden;font-size:12.5px}}
th{{text-align:left;font-size:10.5px;letter-spacing:.05em;text-transform:uppercase;color:var(--tm);
padding:8px 12px;background:var(--pg);border-bottom:1px solid var(--gl)}}
td{{padding:6px 12px;border-bottom:1px solid var(--gl);color:var(--ts);vertical-align:top}}
td.n{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}
td.m{{color:var(--tm);font-size:11.5px}}tr.off td{{opacity:.45}}
i{{display:block;height:7px;border-radius:4px;background:var(--good);min-width:2px}}
.f{{background:var(--s1);border:1px solid var(--bd);border-left:3px solid var(--tm);
border-radius:8px;padding:11px 14px;margin:0 0 10px}}
.f.crit{{border-left-color:var(--crit)}}.f.warn{{border-left-color:var(--warn)}}
.f p{{margin:4px 0 0;color:var(--ts);font-size:12.5px}}.fix{{color:var(--tm)!important}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:10px}}
.card{{background:var(--s1);border:1px solid var(--bd);border-radius:8px;padding:11px 14px}}
.card p{{margin:6px 0 0}}.m{{color:var(--tm);font-size:11.5px}}
.chip{{display:inline-block;background:var(--pg);border:1px solid var(--gl);border-radius:4px;
padding:1px 7px;margin:2px 3px 2px 0;font-size:11.5px;color:var(--ts)}}
.s-needs{{color:var(--crit);font-weight:600}}.s-buildable{{color:var(--warn);font-weight:600}}
.s-covered{{color:var(--good)}}code{{font:11.5px ui-monospace,Menlo,monospace}}
@media print{{body{{background:#fff}}.wrap{{padding:0}}}}
</style></head><body><div class=wrap>
<h1>AiM configuration audit</h1>
<p class=meta>{e(cfg["config_name"] or cfg["name"])} · {e(cfg["device"])} ·
{cfg["channel_count"]} channels · modified {e(cfg["modified"])} · last transmitted
{e(cfg["last_tx"])} · generated {e(date_str)}</p>
<h2>Completeness</h2><table><thead><tr><th>Area</th><th>Score</th><th style="width:22%"></th>
<th>Detail</th></tr></thead><tbody>{rows}</tbody></table>
<h2>Findings</h2>{find}
<h2>Power outputs</h2><table><thead><tr><th>#</th><th>Load</th><th>Limit</th>
<th>Trigger as configured</th></tr></thead><tbody>{outs}</tbody></table>
<h2>Recommended alarms</h2><table><thead><tr><th>Status</th><th>Alarm</th><th>Source</th>
<th>Suggested trigger</th><th>Why</th></tr></thead><tbody>{recs}</tbody></table>
<h2>Recommended screens</h2><div class=cards>{scr}</div>
<h2>Display pages as configured</h2><div class=cards>{pages}</div>
</div></body></html>"""


# ------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description="Audit an AiM RaceStudio configuration.")
    ap.add_argument("archive", nargs="+", help=".zconfig / .zconf2 file(s)")
    ap.add_argument("--profile", default=str(HERE / "audit_profile.json"))
    ap.add_argument("--md", help="write a Markdown report here")
    ap.add_argument("--html", help="write an HTML report here")
    ap.add_argument("--json", dest="js", help="write the decoded configuration here")
    ap.add_argument("--quiet", action="store_true", help="suppress the text report")
    ap.add_argument("--check", action="store_true", help="exit 1 if any CRIT finding")
    ap.add_argument("--date", help='date stamp, e.g. "14 Sep 2026"')
    a = ap.parse_args()

    for stream in (sys.stdout, sys.stderr):   # Windows consoles default to cp1252
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    profile = json.loads(pathlib.Path(a.profile).read_text(encoding="utf-8"))
    date_str = a.date or datetime.date.today().strftime("%d %b %Y").lstrip("0")

    texts, mds, htmls, blobs, crits = [], [], [], [], 0
    for path in a.archive:
        cfg = parse(path)
        findings = audit(cfg, profile)
        alarms = recommend_alarms(cfg, profile)
        screens = recommend_screens(cfg, profile)
        crits += sum(1 for f in findings if f["severity"] == "CRIT")
        texts.append(render_text(cfg, findings, alarms, screens, profile))
        mds.append(render_md(cfg, findings, alarms, screens, profile, date_str))
        htmls.append(render_html(cfg, findings, alarms, screens, profile, date_str))
        blobs.append({"config": cfg, "findings": findings,
                      "recommended_alarms": alarms, "recommended_screens": screens})

    if not a.quiet:
        print("\n\n".join(texts))
    for target, body in ((a.md, "\n\n---\n\n".join(mds)),
                         (a.html, "\n".join(htmls)),
                         (a.js, json.dumps(blobs if len(blobs) > 1 else blobs[0], indent=2))):
        if target:
            p = pathlib.Path(target)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8", newline="\n")
            print(f"wrote {p}", file=sys.stderr)

    if a.check and crits:
        print(f"{crits} critical finding(s)", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
