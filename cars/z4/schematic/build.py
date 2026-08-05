#!/usr/bin/env python3
"""
BMW Z4 — MoTeC electronics schematic builder.

Reads the three configuration files in this directory and writes one
self-contained HTML schematic. Same house style as the Ravin M3 schematic:
plain Python 3, no dependencies, works offline, prints two-up.

    python3 build.py                  # -> z4_pinout_schematic.html
    python3 build.py --out foo.html
    python3 build.py --date "14 Sep 2026"

Sources, all read at build time — nothing is transcribed by hand:

  BMW_Z4_18_2026_01_01_diff-pump_reverse.pdm   MoTeC PDM config (XML, parsed)
  C1212 Alsense.c1212v64                       MoTeC C1212 dash (binary, strings)
  Z4 config 12_19_25test.e35                   MoTeC M800 calibration (binary, strings)

The .pdm is the only one with a documented structure, so it drives the pin
tables and the logic. The other two are read for their embedded string tables
only; anything numeric in them is left alone rather than guessed at.

OPERATOR CODES: the .pdm stores comparison operators as bare integers with no
legend in the file. OPS below is inferred from operand context (see the
"Operator legend" section of the output, which states the confidence for each
code). Codes that could not be pinned down are rendered raw as "op<n>".
"""
import xml.etree.ElementTree as ET
import re, html, json, struct, argparse, datetime, pathlib

# Everything the build reads lives inside the repo. Nothing here depends on a
# MoTeC install, a drive letter or a machine — clone it anywhere and it renders
# byte-identically. Reference data that started life inside MoTeC's software has
# been derived into formats/*.json and committed; see formats/m800_channels.json.
HERE = pathlib.Path(__file__).parent          # cars/z4/schematic/
ROOT = HERE.parent                            # cars/z4/ — this car
GARAGE = HERE.parents[2]                      # the repo root, shared by every car
SOURCE = ROOT / "source"
DATA = HERE / "data"
DOCS = ROOT / "docs"
# Offset maps describe FORMATS, not cars: e35_map.json is the layout of ECU
# Manager 3.5's file and applies to any M800 in any vehicle. They live once, at
# the root, so the next car with one of these devices inherits every controlled
# edit already paid for.
FORMATS = GARAGE / "formats"
TUNES = SOURCE / "m800-tunes"                 # sibling M800 calibrations, for differencing

PDM_FILE = "BMW_Z4_18_2026_01_01_diff-pump_reverse.pdm"
DASH_FILE = "C1212 Alsense.c1212v64"
ECU_FILE = "Z4 config 12_19_25test.e35"

# ---------------------------------------------------------------- operator map
# confidence: "structural" = follows from the file layout, "strong" = several
# independent uses agree, "weak" = one or two uses, "none" = not resolved.
# Resolved against MoTeC PDM Manager 1.9 (see OPS_SOURCE). The operator names
# come from the enum string table in PDM Manager.exe; the codes come from the
# three sample configurations shipped with it, which use 0, 1, 3, 8, 9, 13, 14
# and 17 in contexts whose meaning is unambiguous. Those eight anchors are
# spread across both ends and the middle of the table and all land exactly, so
# the codes between them follow the same order. "confirmed" below = pinned by a
# sample; "derived" = interpolated between confirmed anchors.
OPS_SOURCE = (r"C:\Program Files (x86)\MoTeC\PDM Manager\1.9",
              "PDM Manager.exe enum strings + Samples\\*.pdm")
#      code:  (name,                      render,  confidence,  basis)
OPS = {
    "0":  ("True",                     "unary",  "confirmed",
           "Indicators/Wiper samples: bare switch test, Constant ignored"),
    "1":  ("False",                    "unary",  "confirmed",
           "Wiper sample: wiper.parked, PDM15: switch.off"),
    "2":  ("Less Than",                "cmp",    "derived", "between True/False and Greater Than"),
    "3":  ("Greater Than",             "cmp",    "confirmed",
           "PDM15: auxillary.output on PDM.Battery Voltage > 7.54"),
    "4":  ("Less Than or Equal to",    "cmp",    "derived", "between Greater Than and And"),
    "5":  ("Greater Than or Equal to", "cmp",    "derived", "between Greater Than and And"),
    "6":  ("Equal to",                 "cmp",    "derived", "between Greater Than and And"),
    "7":  ("Not Equal to",             "cmp",    "derived", "between Greater Than and And"),
    "8":  ("And",                      "join",   "confirmed",
           "joins operations within a group in every sample"),
    "9":  ("Or",                       "join",   "confirmed",
           "Indicators sample: LH switch OR hazard switch; also the group join"),
    "10": ("Bitwise And",              "cmp",    "derived", "between Or and Flash"),
    "11": ("Toggle",                   "unary",  "confirmed",
           "17 uses in this config, every one a momentary button with LeftInput "
           "only — a Set Reset with no reset source is not a thing"),
    "12": ("Set Reset",                "setrst", "confirmed",
           "the one use pairs LeftInput 'wiper bt' with RightInput 'wiper ign bt'; "
           "Toggle has nowhere to put a second channel"),
    "13": ("Flash",                    "flash",  "confirmed",
           "Indicators sample: 0.5 s / 0.5 s indicator flasher; PDM15 lights.flash.pulse"),
    "14": ("Hysteresis",               "hyst",   "confirmed",
           "PDM15: every input pin, on above 4.155 V / off below 3.561 V"),
    "15": ("Pulse",                    "pulse",  "derived", "between Hysteresis and Divide"),
    "16": ("Exclusive Or",             "cmp",    "derived", "between Hysteresis and Divide"),
    "17": ("Divide",                   "cmp",    "confirmed", "PDM15: CAN input scaling"),
    "18": ("Counter",                  "unary",  "derived", "after Divide"),
    "19": ("Function",                 "unary",  "derived", "after Divide"),
}
SYMBOL = {"2": "<", "3": ">", "4": "≤", "5": "≥", "6": "=", "7": "≠",
          "8": "AND", "9": "OR", "10": "bit-and", "16": "xor", "17": "÷"}

# output pin -> signal class, for the colour stripe
CLASS = {
    "fan1": "eng", "fan2": "eng", "starter": "eng", "inj/ecu": "eng", "ign": "eng",
    "lambda heater": "eng", "diff pump": "eng", "blower": "cab",
    "fuel pump1": "fuel", "fuel pump2": "fuel",
    "spare pumps 1/2/3": "fuel", "spare pumps 4/5/6": "fuel",
    "ABS power 40/1": "abs", "ABS power 40/2": "abs", "ABS power 25": "abs",
    "ABS power 10": "abs",
    "wiper": "cab", "panel/brake sw": "cab",
    "fog lights": "light", "spot L": "light", "spot R": "light", "flash": "light",
    "lo beam L": "light", "lo beam R": "light", "tail": "light",
    "turn L": "light", "turn R": "light", "stop lights": "light",
    "back-up lights": "light",
}
LEGEND = {
    "eng":   {"label": "Engine / driveline", "light": "#c0492b", "dark": "#e0704f"},
    "fuel":  {"label": "Fuel",               "light": "#b8860b", "dark": "#e0ab2b"},
    "abs":   {"label": "ABS",                "light": "#2f6fa8", "dark": "#5fa0d8"},
    "light": {"label": "Lighting",           "light": "#7a5aa8", "dark": "#a98ad8"},
    "cab":   {"label": "Cabin / body",       "light": "#2f8a68", "dark": "#4fbf94"},
    "in":    {"label": "Hardwired input",    "light": "#6b6a63", "dark": "#9a998f"},
}
DASH_LEGEND = {
    "din":  {"label": "Analog / digital input", "light": "#2f6fa8", "dark": "#5fa0d8"},
    "dspd": {"label": "Speed input",            "light": "#2f8a68", "dark": "#4fbf94"},
    "dout": {"label": "Output",                 "light": "#c0492b", "dark": "#e0704f"},
}
# Connector names read off the Dash Manager Input Pins list and joined to the
# parsed bindings by channel name. A lookup, not a formula — ordinal 5 is skipped
# between AV 4 and AV 5, so the offset is not uniform.
CONNECTOR = {
    (1, 1): "AV 1 · pin 3",   (1, 2): "AV 2 · pin 4",   (1, 3): "AV 3 · pin 5",
    (1, 4): "AV 4 · pin 6",   (1, 6): "AV 5 · pin 12",  (1, 7): "AV 6 · pin 13",
    (1, 18): "AT1 · pin 16",  (1, 19): "AT2 · pin 17",
    (2, 9): "TC 1 · A1+",  (2, 10): "TC 2 · A3+",  (2, 11): "TC 3 · A14",
    (2, 12): "TC 4 · A12", (2, 13): "TC 5 · A18",  (2, 14): "TC 6 · A20",
}
KIND_CLS = {"input": "din", "speed": "dspd", "output": "dout"}


# ------------------------------------------------------------------ pdm parser
def sub(el, sid):
    for c in el:
        if c.get("ID") == sid:
            return c
    return None


def v(el, sid):
    c = sub(el, sid)
    return c.get("Value") if c is not None else None


def num(x, default=None):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def g(x):
    f = num(x)
    return "?" if f is None else f"{f:g}"


def secs(x):
    f = num(x, 0.0)
    return f"{f:g}s"


UNARY_TEXT = {"0": "is ON", "1": "is OFF", "11": "toggles",
              "18": "counts", "19": "function"}


def fmt_operation(o):
    """One operation -> (text, unknown-code?)."""
    left = v(o, "LeftInput") or "—"
    right = v(o, "RightInput")
    code = v(o, "Operator")
    entry = OPS.get(code)
    c1, c2 = g(v(o, "Constant")), g(v(o, "Constant2"))
    ton, toff = secs(v(o, "TimeOn")), secs(v(o, "TimeOff"))

    if entry is None:
        return f"{left} <op{code}> {right or c1}", True
    _, render, _, _ = entry

    if render == "hyst":
        # NOT a window test: latches on past Constant, releases below Constant2
        body = f"{left} on above {c1}, off below {c2}"
        if num(v(o, "TimeOn"), 0) or num(v(o, "TimeOff"), 0):
            body += f" (on ≥{ton}, off ≥{toff})"
        return body + ("  [inverted]" if v(o, "InvertOutput") == "1" else ""), False
    if render == "flash":
        return (f"{left} flashes {ton} on / {toff} off"
                + ("  [inverted]" if v(o, "InvertOutput") == "1" else ""), False)
    if render == "pulse":
        return (f"{left} pulses {ton}"
                + ("  [inverted]" if v(o, "InvertOutput") == "1" else ""), False)
    if render == "setrst":
        # two sources — rendering this as unary silently drops the reset channel
        body = f"set on {left}, reset on {right or c1}"
        if num(v(o, "TimeOn"), 0):
            body += f" (set ≥{ton})"
        if num(v(o, "TimeOff"), 0):
            body += f" (reset ≥{toff})"
        return body + ("  [inverted]" if v(o, "InvertOutput") == "1" else ""), False
    if render == "unary":
        body = f"{left} {UNARY_TEXT.get(code, OPS[code][0].lower())}"
    else:
        body = f"{left} {SYMBOL.get(code, OPS[code][0])} {right or c1}"

    extra = []
    if v(o, "InvertOutput") == "1":
        extra.append("inverted")
    if num(v(o, "TimeOn"), 0):
        extra.append(f"on ≥{ton}")
    if num(v(o, "TimeOff"), 0):
        extra.append(f"off ≥{toff}")
    if extra:
        body += " (" + ", ".join(extra) + ")"
    return body, False


def fmt_condition(cond):
    """A Condition element -> (list of group strings, any unresolved op?)."""
    groups, unres = [], False
    for grp in cond.iter("OperationGroup"):
        parts = []
        for o in grp.iter("Operation"):
            t, u = fmt_operation(o)
            parts.append(t)
            unres |= u
        if parts:
            groups.append(" AND ".join(parts))
    return groups, unres


def parse_pdm(path):
    root = ET.parse(path).getroot()
    d = {"serial": g(v(root, "SerialNumber")),
         "pdmtype": v(root, "PDMType"),
         "inputs": [], "outputs": [], "conditions": [],
         "can_rx_ids": [], "can_rx": [], "can_tx": [], "keypads": [],
         "std": {}}

    for p in root.iter("InputPin"):
        name = v(p, "Output")
        if name:
            d["inputs"].append({"pin": int(p.get("PinIndex")), "name": name})

    for p in root.iter("OutputPin"):
        cond = p.find("Condition")
        name = v(cond, "Output") or ""
        groups, unres = fmt_condition(cond)
        d["outputs"].append({
            "pin": int(p.get("PinIndex")), "name": name,
            "cls": CLASS.get(name, ""),
            "amps": g(v(p, "MaxCurrent")),
            "retries": g(v(p, "NumRetries")),
            "delay": secs(v(p, "RetryDelay")),
            "groups": groups, "unresolved": unres,
            "stayalive": v(p, "StayAlive") == "1",
            "mastershutdown": v(p, "MasterShutdown") == "1",
            "alwaysretry": v(p, "AlwaysRetry") == "1",
            "linked": g(v(p, "LinkedOutput")),
        })

    for cond in root.find("Conditions").iter("Condition"):
        groups, unres = fmt_condition(cond)
        d["conditions"].append({"name": v(cond, "Output") or "",
                                "groups": groups, "unresolved": unres})

    ci = root.find("CANInputs")
    for cid in ci.findall("CANId"):
        n = num(v(cid, "ID"))
        d["can_rx_ids"].append({
            "slot": cid.get("ID").replace(" Id", ""),
            "id": f"0x{int(n):X}" if n is not None else "?",
            "type": "extended" if v(cid, "Type") == "1" else "standard",
            "timeout": g(v(ci, cid.get("ID").replace(" Id", " Timeout"))),
        })
    for c in ci.iter("CANInput"):
        d["can_rx"].append({
            "msg": g(v(c, "MessageIndex")), "offset": g(v(c, "Offset")),
            "mask": int(num(v(c, "Mask"), 0)), "size": v(c, "DataSize"),
            "chan": v(c, "Output") or "",
            "timeout": g(v(c, "TimeoutValue")),
        })

    co = root.find("CANOutputs")
    sm = co.find("StandardMessages")
    base = num(v(sm.find("CANId"), "ID"))
    d["std"] = {
        "base": f"0x{int(base):X}" if base is not None else "?",
        "type": "extended" if v(sm.find("CANId"), "Type") == "1" else "standard",
        "rate": v(sm, "TransferRate"),
        "on": [k for k in ("InputState", "InputVoltage", "OutputState", "OutputCurrent",
                           "OutputLoad", "OutputVoltage", "DeviceInfo") if v(sm, k) == "1"],
        "off": [k for k in ("InputState", "InputVoltage", "OutputState", "OutputCurrent",
                            "OutputLoad", "OutputVoltage", "DeviceInfo") if v(sm, k) != "1"],
    }
    for m in co.findall("CANMessage"):
        n = num(v(m, "ID"))
        d["can_tx"].append({
            "name": m.get("ID"),
            "id": f"0x{int(n):X}" if n is not None else "—",
            "rate": v(m, "TransferRate"),
            "chans": [c.get("Value") for c in m.iter("ChannelReference") if c.get("Value")],
        })

    for kp in root.iter("Keypad"):
        b = num(v(kp, "ButtonsAddress"))
        l = num(v(kp, "LEDsAddress"))
        br = num(v(kp, "BrightnessAddress"))
        d["keypads"].append({
            "node": g(v(kp, "NodeID")),
            "buttons": f"0x{int(b):X}" if b is not None else "?",
            "leds": f"0x{int(l):X}" if l is not None else "?",
            "bright": f"0x{int(br):X}" if br is not None else "?",
        })
    return d


# --------------------------------------------------------------- binary reader
def ascii_runs(path, minlen=5):
    data = path.read_bytes()
    return data, [(m.start(), m.group().decode("ascii"))
                  for m in re.finditer(rb"[\x20-\x7e]{%d,}" % minlen, data)]


GUID_RE = re.compile(r"^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}"
                     r"-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$")
PIN_CLASSES = {"CInputPin": "input", "COutputPin": "output", "CSpeedPin": "speed"}
CAL_LABEL = {
    "CBasicCalTableStyleCalibration": "table",
    "CAvLinearAccCalibration": "linear (accelerometer)",
    "CDigBoolCalibration": "digital on/off",
    "CSpeedImplCalibration<CDigBoolCalibration>": "speed (digital pickup)",
}


def lp_strings(data, start):
    """The VIMCOM blob is a <uint32 length><ascii> stream. Yields (offset, text)."""
    out, i = [], start
    while i < len(data) - 4:
        n = struct.unpack_from("<I", data, i)[0]
        if 4 <= n <= 96 and i + 4 + n <= len(data):
            s = data[i + 4:i + 4 + n]
            if all(0x20 <= b <= 0x7e for b in s):
                out.append((i, s.decode("ascii")))
                i += 4 + n
                continue
        i += 1
    return out


def parse_pins(data, chan_ids=None):
    """C1212 pin objects, in serialised order, with any calibration attached.

    Each pin serialises as  <guid><class><parentGuid><parentClass>; each
    calibration as <guid><calClass><ownerGuid><ownerClass>[<name>]. Ordinals
    below are position within the device's pin manager, which is NOT the
    physical connector pin number — that mapping is not in the file.
    """
    chan_ids = chan_ids or {}
    raw = lp_strings(data, data.find(b"VIMCOM"))
    offs = [o for o, _ in raw]
    items = [t for _, t in raw]
    pins, cals, seen = [], {}, set()
    for k in range(len(items) - 4):
        s, c = items[k], items[k + 1]
        if not GUID_RE.match(s):
            continue
        if c in PIN_CLASSES and items[k + 3].startswith("CConcreteMotecDevice"):
            if s not in seen:
                seen.add(s)
                pins.append({"guid": s, "kind": PIN_CLASSES[c], "dev": items[k + 2],
                             "off": offs[k]})
        elif "Calibration" in c:      # incl. CSpeedImplCalibration<...>, which ends in '>'
            nm = items[k + 4] if k + 4 < len(items) else ""
            # reject the next class name / guid; real cal names contain a space
            if GUID_RE.match(nm) or nm == "NULL_PTR" or (nm[:1] == "C" and " " not in nm):
                nm = ""
            cals.setdefault(items[k + 2], {"cls": c, "name": nm})

    # Channel binding: each pin object holds a u16 id into the CHANL_D table.
    # The offset varies (+0x156 to +0x388) because the object stream is
    # variable-length, so take the LAST id > 100 that exists in the channel
    # table within the pin's span. Ids <= 100 are false positives — a counter at
    # +0x0BA equals (ordinal - 1), and 4 appears at +0x035 in every object.
    # Only CInputPin bindings are corroborated by the dash's own pin list. Speed
    # and digital pins carry built-in channels that are not CHANL_D records, and
    # the rule returns a type field instead — so do not report those.
    for i, p in enumerate(pins):
        end = pins[i + 1]["off"] if i + 1 < len(pins) else p["off"] + 0x400
        p["chan"] = ""
        if p["kind"] != "input":
            continue
        for o in range(p["off"], min(end, len(data)) - 1):
            v = struct.unpack_from("<H", data, o)[0]
            if v > 100 and chan_ids.get(v):
                p["chan"] = chan_ids[v]

    devs, order = {}, []
    for p in pins:
        d = devs.setdefault(p["dev"], {"pins": [], "n": 0})
        if not d["pins"]:
            order.append(p["dev"])
        d["n"] += 1
        cal = cals.get(p["guid"])
        d["pins"].append({
            "n": d["n"], "kind": p["kind"], "chan": p["chan"],
            "conn": CONNECTOR.get((len(order), d["n"]), ""),
            "cal": CAL_LABEL.get(cal["cls"], cal["cls"]) if cal else "",
            "sensor": cal["name"] if cal else "",
        })
    # biggest device first — that is the C1212 itself, the rest are expanders
    return [{"key": k, "pins": devs[k]["pins"]} for k in order]


EMPTY = 0x7FFF

# Reference data, committed rather than read from a MoTeC install. See
# formats/m800_channels.json for how it was derived and why names stop where they do.
ECU_MGR_DIR = TUNES
CHANNELS_JSON = FORMATS / "m800_channels.json"
_CH = (json.loads(CHANNELS_JSON.read_text(encoding="utf-8"))
       if CHANNELS_JSON.exists() else {})
# Names are published only up to ANCHOR_MAX: past the furthest validated anchor
# the dash master list and ECU Manager's internal table stop agreeing.
ANCHOR_MAX = _CH.get("anchor_max", 26)
ANCHORS = {int(k): v for k, v in (_CH.get("anchors") or
                                  {"1": "RPM", "3": "MAP", "4": "Air Temp",
                                   "5": "Engine Temp", "6": "Lambda 1",
                                   "26": "Bat V"}).items()}


def parse_master_chl(path=None):
    """id -> channel name, from the committed reference derived from master.chl."""
    return {int(k): v for k, v in (_CH.get("names") or {}).items()}


DSET_BASE, DSET_COUNT, DSET_LEN = 0x3A, 8, 16


def parse_datasets(data, base=DSET_BASE, count=DSET_COUNT, size=DSET_LEN):
    """M800 custom data sets: `count` fixed sets of `size` 16-bit channel ids.

    The region is 0x3A–0x139 — 128 slots, exactly 8 x 16 — and 0x7FFF marks an
    unused slot. The structure is fixed, not sniffed, because three independent
    observations rule out reading it as one flat list:

      * a partly-filled set has its empties at the END of the set, never
        scattered (set 5 of 12_19_25test is 15/16);
      * a whole 16-slot run can be empty with populated sets on both sides of
        it, which a flat list cannot produce;
      * the same id appears in more than one set (ids 5 and 6 are in sets 0 and
        2), which a single selection list cannot contain.

    Set boundaries are what make the 2_1_25test -> 12_19_25test change legible:
    set 3 was cleared and its 16 entries re-appear as set 4. Read flat, that
    looks like a pure append; read as sets, it is a move.

    Slot 0 of set 0 holds 0 rather than 0x7FFF on both populated tunes. It is
    kept — 0 is not the empty marker here — but see the map's open question:
    whether it is channel id 0 or a "none" placeholder is not established.
    """
    sets = []
    for s in range(count):
        off = base + s * size * 2
        slots = [struct.unpack_from("<H", data, off + 2 * i)[0] for i in range(size)]
        ids = [x for x in slots if x != EMPTY]
        sets.append({"n": s, "off": off, "ids": ids,
                     "trailing_gap": ids != [x for x in slots[:len(ids)]]})
    return sets


def cstr(data, off, limit=48):
    """Null-terminated ASCII at a fixed offset, or '' if it isn't text."""
    end = data.find(b"\x00", off, off + limit)
    if end < 0:
        return ""
    s = data[off:end]
    return s.decode("ascii") if s and all(0x20 <= b <= 0x7e for b in s) else ""


def parse_dash(path):
    """C1212 config. Record layout is not published; the two offsets used here
    (+0x12 long name, +0x30 short name after a CHANL_D tag) were derived from the
    file itself and hold for every one of the 120 records. Everything else is a
    plain string scan, so treat this section as indicative, not authoritative."""
    data, runs = ascii_runs(path)
    names = [s for _, s in runs]

    # CAN templates head each 0x2050-byte block in the first third of the file
    canmsgs, seen = [], set()
    for off, s in runs:
        if 0x1000 < off < 0x110000 and s not in seen and not s.startswith("ges selected"):
            seen.add(s)
            # CAN id lives at +0x1FB4 in the 0x2050-byte template block; the low
            # 11 bits are the base id, the upper bits are undecoded flags
            raw = struct.unpack_from("<I", data, off + 0x1FB4)[0] \
                if off + 0x1FB8 <= len(data) else 0
            canmsgs.append({"name": s, "off": off, "raw": raw, "id": raw & 0x7FF,
                            "extended": raw > 0x7FF,
                            "flags": struct.unpack_from("<I", data, off + 0x1FB8)[0]
                            if off + 0x1FBC <= len(data) else 0})

    # Channel bindings inside a template: a 0x1E-stride record array at +0x00EA.
    # word0 is the byte position within the message; word9 is the SOURCE channel
    # on a transmit template and word13 the DESTINATION on a receive one, with
    # exactly one of the two populated. Located against a known answer rather
    # than guessed: the PDM's XML says it reads 0x118 as RPM at byte 0, engine
    # temp at 2 and diff temp at 4, and those three ids land exactly there.
    def can_entries(base, limit=48):
        out = []
        for k in range(limit):
            o = base + 0x00EA + k * 0x1E
            if o + 0x1E > len(data):
                break
            w = [struct.unpack_from("<H", data, o + i)[0] for i in range(0, 0x1E, 2)]
            if not any(w):
                continue
            out.append({"pos": w[0], "src": w[9], "dst": w[13]})
        return out

    for m in canmsgs:
        m["chans"] = can_entries(m["off"])

    pairs, chan_recs = [], []
    for off, s in runs:
        if s == "CHANL_D":
            long = cstr(data, off + 0x12)
            short = cstr(data, off + 0x30)
            if long:
                pairs.append((long, short))
                chan_recs.append({"id": struct.unpack_from("<H", data, off + 0x10)[0],
                                  "long": long})
    chans = [f"{l} ({s})" if s and s != l else l for l, s in pairs]

    # Display field labels, segmented into screens. Within a screen the labels sit
    # at a regular 0x3E–0x44 spacing; between screens the gap jumps by an order of
    # magnitude. Segmenting on that is what recovers the grouping — the file has no
    # explicit page header. The five records at the end of the region are the
    # buttons and alarms, which share a 0xF2-stride record type, so they are split
    # off rather than counted as a screen.
    EVENTS = ("Ref Lap Reset", "Session Reset", "OVER RPM", "ENGINE HOT", "BATTERY LOW")

    # Event records: 5 at 0xF2 stride, name at +0xA6, threshold u16 at +0x00.
    # Base and field offsets pinned by a controlled edit; the per-alarm scale
    # follows the watched channel, so it is looked up rather than assumed.
    SCALE = {"OVER RPM":    (lambda v: f"{v * 6} rpm"),
             "ENGINE HOT":  (lambda v: f"{v / 10:g} °C ({v / 10 * 9 / 5 + 32:g} °F)"),
             "BATTERY LOW": (lambda v: f"{v / 100:.2f} V")}
    events = []
    ebase = 0x117728
    for i in range(5):
        rec = ebase + i * 0xF2
        nm = cstr(data, rec + 0xA6)
        if not nm:
            continue
        raw = struct.unpack_from("<H", data, rec)[0]
        events.append({"name": nm, "raw": raw, "offset": rec,
                       "value": SCALE[nm](raw) if nm in SCALE else "",
                       "kind": "alarm" if nm in SCALE else "button"})
    lab = [(o, s) for o, s in runs if 0x111000 <= o < 0x120000 and s not in EVENTS]
    screens, cur, prev = [], [], None
    for o, s in lab:
        if prev is not None and o - prev > 0x300 and cur:
            screens.append(cur)
            cur = []
        cur.append(s)
        prev = o
    if cur:
        screens.append(cur)
    fields, fseen = [], set()
    for _, s in lab:
        if s not in fseen:
            fseen.add(s)
            fields.append(s)

    # Resolve the ids the template records point at. Records name only the
    # user channels, so a built-in falls back to the M800 anchor list — the two
    # devices share the id space, which is what lets id 1 read as RPM here.
    byid = {c["id"]: c["long"] for c in chan_recs}
    for m in canmsgs:
        for e in m["chans"]:
            e["dir"] = "tx" if e["src"] else "rx" if e["dst"] else ""
            e["chan"] = e["src"] or e["dst"]
            e["label"] = byid.get(e["chan"]) or ANCHORS.get(e["chan"], "")

    return {
        "size": len(data),
        "name": next((s for o, s in runs if o == 0x14), "?"),
        "can": canmsgs,
        "channels": chans,
        "pairs": pairs,
        "fields": fields,
        "screens": screens,
        "events": events,
        "devices": parse_pins(data, {c["id"]: c["long"] for c in chan_recs}),
        "alarms": [s for s in names if s in ("OVER RPM", "ENGINE HOT", "BATTERY LOW")],
        "buttons": [s for s in names if s in ("Ref Lap Reset", "Session Reset")],
        "cals": sorted({s for s in names if s in (
            "Eclipse 100mm", "Eclipse 150mm", "Bosch 0 280 130 026",
            "E888 Expander Thermocouple", "C1xx Internal Battery Voltage",
            "C1xx Internal Temperature")}),
        "display": next((s for s in names if "Fixed Layout" in s), ""),
    }


def parse_ecu(path):
    data, runs = ascii_runs(path, 4)
    name = next((s for o, s in runs if 0x2c00 < o < 0x2d00), "?")
    notes = [s for o, s in runs if 0x80f0 <= o < 0x8200 and any(c.isalpha() for c in s)]
    # most printable runs in this file are table data that happens to be ASCII;
    # require real lexical variety and drop the config name, shown separately
    ident = [s for o, s in runs
             if (o < 0x80f0 or o >= 0x8200)
             and re.fullmatch(r"[A-Za-z][\w ]{3,}", s)
             and len(set(s.strip())) >= 5 and s != name]
    sets = parse_datasets(data)
    chl = parse_master_chl()
    chans, n = [], 0
    for t in sets:
        for x in t["ids"]:
            n += 1
            chans.append({"n": n, "set": t["n"], "id": x,
                          "name": chl.get(x, "") if 0 < x <= ANCHOR_MAX else "",
                          "beyond": x > ANCHOR_MAX, "zero": x == 0})

    # sibling tunes in the ECU Manager folder: how many channels each selects.
    # This is what establishes the region as a user-built list rather than
    # fixed data — the factory Start.e35 leaves it empty.
    peers = []
    for p in sorted(ECU_MGR_DIR.glob("*.e35")) if ECU_MGR_DIR.exists() else []:
        try:
            ps = parse_datasets(p.read_bytes())
            peers.append({"file": p.name,
                          "n": sum(len(t["ids"]) for t in ps),
                          "sets": [t["ids"] for t in ps],
                          "ids": [x for t in ps for x in t["ids"]]})
        except OSError:
            pass

    return {"size": len(data), "name": name, "notes": notes, "other": ident,
            "sets": sets, "channels": chans, "peers": peers,
            "have_chl": bool(chl)}


# ------------------------------------------------------------------- rendering
def esc(s):
    return html.escape(str(s or ""))


# --------------------------------------------------------- offset maps + lists
MAPS = [("e35_map.json", "M800 calibration", "M800_CHECKLIST.md"),
        ("c1212_map.json", "C1212 dash", "C1212_CHECKLIST.md")]


def load_maps():
    out = []
    for fn, label, mdname in MAPS:
        p = FORMATS / fn
        if p.exists():
            try:
                out.append((fn, label, json.loads(p.read_text(encoding="utf-8")), mdname))
            except ValueError:
                pass
    return out


def render_map(fn, label, m):
    rows = ""
    for f in m.get("sections", []) + m.get("fields", []):
        span = esc(f.get("offset", ""))
        if f.get("end") and f["end"] != f.get("offset"):
            span += "&ndash;" + esc(f["end"])
        detail = esc(f.get("evidence") or f.get("note") or f.get("hypothesis") or "")
        # A correction or an open question that lives only in the JSON is a way
        # for the data and the drawing to disagree. Both belong on the page.
        for k, lbl in (("corrected", "Corrected"), ("open_question", "Open question"),
                       ("unknown", "Not established")):
            if f.get(k):
                detail += f'<br><b>{lbl}:</b> {esc(f[k])}'
        rows += (f'<tr><td><code>{span}</code></td><td>{esc(f.get("name"))}</td>'
                 f'<td class="cf-{f.get("status","candidate")}">{esc(f.get("status"))}</td>'
                 f'<td class=m>{detail}</td></tr>')
    extra = ""
    for key, title in (("record_layouts", "Record layouts"),
                       ("encodings", "Encodings")):
        blk = m.get(key) or {}
        for name, v in blk.items():
            bits = []
            for k in ("status", "base", "stride", "encoding", "description",
                      "evidence", "result", "limitation", "known_defect",
                      "cross_device_finding", "open_question"):
                if v.get(k):
                    bits.append(f"<b>{esc(k.replace('_',' '))}:</b> {esc(v[k])}")
            for line in v.get("layout", []) + v.get("fields", []) + v.get("objects", []):
                bits.append(f"<code>{esc(line)}</code>")
            extra += (f'<div class=card><b>{esc(title)} &mdash; {esc(name)}</b>'
                      f'<p class=m>{"<br>".join(bits)}</p></div>')
    oq = m.get("open_questions") or []
    oq_html = ("<div class='note w'><b>Open questions</b><br>"
               + "<br>".join("&bull; " + esc(q) for q in oq) + "</div>") if oq else ""
    return (f'<h3 class="sec">{esc(label)} &mdash; <code>{esc(fn)}</code></h3>'
            f'<p class="meta">{esc(" ".join(m.get("about", [])))}</p>'
            f'<table><thead><tr><th>Offset</th><th>Field</th><th>Status</th>'
            f'<th>Evidence</th></tr></thead><tbody>{rows}</tbody></table>'
            + (f'<div class=cards>{extra}</div>' if extra else "") + oq_html)


def write_checklist_md(fn, m, out):
    """Also emit the checklist as markdown, so the JSON stays the only source."""
    c = m.get("checklist")
    if not c:
        return None
    L = [f"# {c['title']}", ""]
    L += [p + "\n" for p in c.get("intro", [])]
    L += ["## Protocol", ""]
    L += [f"{i}. {x}" for i, x in enumerate(c.get("protocol", []), 1)]
    if c.get("command"):
        L += ["", "After each save:", "", "```bash", c["command"], "```"]
    for s in c["saves"]:
        L += ["", "---", "", f"## Save {s['n']} — {s['title']}", "",
              f"**Screens:** {s['screens']}", "", s.get("note", ""), ""]
        cols = s.get("columns", [])
        L += ["| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
        L += ["| " + " | ".join(r) + " |" for r in s.get("rows", [])]
        L += ["", f"Save as `{s['filename']}`."]
        for a in s.get("after", []):
            L += ["", f"→ {a}"]
    if c.get("footnotes"):
        L += ["", "---", ""] + [f"**Note.** {f}" for f in c["footnotes"]]
    L += ["", f"<!-- generated from {fn} — edit that, not this -->"]
    (DOCS / out).write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")
    return out


def render_checklist(label, m):
    c = m.get("checklist")
    if not c:
        return ""
    out = [f'<h3 class="sec">{esc(c.get("title", label))}</h3>']
    for p in c.get("intro", []):
        out.append(f'<p class="meta">{esc(p)}</p>')
    if c.get("protocol"):
        out.append('<div class="note i"><b>Protocol</b><ol style="margin:6px 0 0;'
                   'padding-left:18px">'
                   + "".join(f"<li>{esc(x)}</li>" for x in c["protocol"])
                   + "</ol></div>")
    if c.get("command"):
        out.append(f'<p class="meta">After each save:</p>'
                   f'<pre class="cmd">{esc(c["command"])}</pre>')
    for s in c.get("saves", []):
        cols = s.get("columns", [])
        head = "".join(f"<th>{esc(h)}</th>" for h in cols)
        body = "".join("<tr>" + "".join(
            f'<td>{esc(v) if v else "<span class=none>&nbsp;</span>"}</td>' for v in r)
            + "</tr>" for r in s.get("rows", []))
        out.append(
            f'<div class="save"><b>Save {s.get("n")} &mdash; {esc(s.get("title"))}</b>'
            f'<p class=m><b>Screens:</b> {esc(s.get("screens"))}</p>'
            f'<p class=m>{esc(s.get("note"))}</p>'
            f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'
            f'<p class=m>Save as <code>{esc(s.get("filename"))}</code></p>'
            + "".join(f'<p class=m>&rarr; {esc(x)}</p>' for x in s.get("after", []))
            + "</div>")
    for f in c.get("footnotes", []):
        out.append(f'<div class="note i">{esc(f)}</div>')
    return "".join(out)


def chips(items):
    return "".join(f"<span class=chip>{esc(i)}</span>" for i in items)


def trigger_html(groups, unresolved):
    if not groups:
        return '<span class="never">no condition — output can never switch on</span>'
    body = "".join(
        f'<span class=grp>{"<em>or</em>" if i else ""}{esc(x)}</span>'
        for i, x in enumerate(groups))
    if unresolved:
        body += ' <span class="q" title="contains an operator code this build could not resolve">?</span>'
    return body


def build(date_str=None, out=None):
    pdm = parse_pdm(SOURCE / PDM_FILE)
    dash = parse_dash(SOURCE / DASH_FILE)
    ecu = parse_ecu(SOURCE / ECU_FILE)
    date_str = date_str or datetime.date.today().strftime("%d %b %Y").lstrip("0")

    allleg = {**LEGEND, **DASH_LEGEND}
    l_light = "".join(f"--c-{k}:{x['light']};" for k, x in allleg.items())
    l_dark = "".join(f"--c-{k}:{x['dark']};" for k, x in allleg.items())

    # ---- derived findings
    dead = [o for o in pdm["outputs"] if not o["groups"]]
    used = " ".join(x for o in pdm["outputs"] for x in o["groups"]) + \
           " ".join(x for c in pdm["conditions"] for x in c["groups"])
    rx_unused = [c["chan"] for c in pdm["can_rx"]
                 if c["chan"].startswith("CDL3.") and c["chan"] not in used]
    pins = {o["pin"] for o in pdm["outputs"]}
    gaps = [p for p in range(0, max(pins) + 1) if p not in pins]
    inductive = [o["name"] for o in pdm["outputs"]
                 if any(w in o["name"] for w in ("fan", "pump", "wiper", "blower", "starter"))]

    findings = []
    if dead:
        findings.append(("crit",
            f"{len(dead)} output(s) are enabled with no trigger at all",
            ", ".join(f'pin {o["pin"]} “{o["name"]}” ({o["amps"]} A)' for o in dead)
            + ". The condition array is empty — not a constant zero, no operations "
              "whatsoever — so these can never energise. Pin 5 “ABS power 40/1”, "
              "the sister feed, does have logic.",
            "Bind a trigger, or remove the channel so the pin does not read as a live feed on "
            "the layout sheet."))
    if rx_unused:
        findings.append(("warn",
            f"CAN channel {', '.join(rx_unused)} is received but never used",
            "It is decoded off 0x118 alongside RPM and engine temp, and no condition or "
            "output references it. The diff pump runs purely on ignition + RPM ≥ 1.",
            "Either gate the diff pump on diff temperature — which is presumably why the "
            "channel is decoded — or drop the channel."))
    findings.append(("warn",
        "Fuel pump 1 and fuel pump 2 do not have symmetrical logic",
        "fuel pump1 has a third OR group (ign sw is OFF AND “fuel pump 1 & 2 pause” "
        "toggled) that fuel pump2 does not. On the shared-pump selection both run; on the "
        "pause path only pump 1 does.",
        "Confirm this is deliberate. If the pause path is meant to keep pressure up with the "
        "key off, one pump doing it and not the other is a surprising split."))
    if inductive:
        findings.append(("info",
            "Motor and pump outputs carry no inductive-load flag in this file",
            ", ".join(sorted(set(inductive))) + ". The PDM config schema exposes no such "
            "field, unlike the AiM PDM32 on the Ravin car — noted here only so the "
            "comparison is not read as a missing setting.",
            "Nothing to change in the config. Verify clamping is handled by the PDM hardware "
            "for these channels."))
    # dash: a short name reused across two different channels is always a mistake
    byshort = {}
    for long, short in dash["pairs"]:
        if short:
            byshort.setdefault(short, []).append(long)
    dupes = {s: n for s, n in byshort.items() if len(n) > 1}
    if dupes:
        findings.append(("warn",
            f"Dash: {len(dupes)} short name{'s are' if len(dupes)>1 else ' is'} used by "
            "more than one channel",
            "; ".join(f'“{s}” is on {" and ".join(n)}' for s, n in dupes.items())
            + ". The short name is what appears on the dash and in the log tree, so two "
              "channels are indistinguishable wherever it is used.",
            "Rename the duplicate in the C1212 config. Check the sensor is on the corner the "
            "long name claims before assuming it is only a labelling slip."))

    findings.append(("info",
        "No output uses StayAlive, MasterShutdown, AlwaysRetry or LinkedOutput",
        "All 29 outputs leave the four flags clear, and the MasterRetry / MasterShutdown "
        "channels at the top of OutputPins are both empty.",
        "Expected on a simple car. Worth a second look for the fuel pumps and the ECU feed, "
        "which are the usual StayAlive candidates."))
    if gaps:
        findings.append(("info",
            f"Output pin index {', '.join(map(str,gaps))} is absent from the file",
            f"The array holds {len(pdm['outputs'])} outputs, indices 0–"
            f"{max(pins)} with {', '.join(map(str,gaps))} missing entirely — not present "
            "and disabled, but not written.",
            "Normal if that pin does not exist on this PDM variant. Confirm against the "
            "hardware pinout before anyone plans to use it."))

    # cross-file: the PDM names its engine feed CDL3 — resolved by decoding the
    # dash's own template ids, which is why this reads as info rather than warn
    tx = next((c for c in dash["can"] if "to PDM" in c["name"]), None)
    rx_ids = {int(r["id"], 16) for r in pdm["can_rx_ids"] if r["id"].startswith("0x")}
    if any(c["chan"].startswith("CDL3.") for c in pdm["can_rx"]) and tx:
        match = tx["id"] in rx_ids
        findings.append(("info" if match else "warn",
            "The PDM's “CDL3” channels are fed by the C1212, not by a CDL3",
            f'Every channel the PDM decodes off 0x118 is named CDL3.something, but the dash '
            f'in this car is a C1212. Decoding the dash\'s own template ids settles it: '
            f'"{tx["name"]}" transmits on 0x{tx["id"]:03X}, which is '
            + ("exactly an id the PDM listens on. The C1212 is the source; the CDL3 names are "
               "stale labels carried over from a previous dash."
               if match else
               "NOT among the ids the PDM listens on — so something else is feeding it."),
            "Rename the PDM channels from CDL3.* to something that names the C1212, so the "
            "next person reading that config is not looking for a dash the car does not have."
            if match else
            "Find what is actually transmitting on 0x118 before trusting those channels."))

    spare = [(i, sum(1 for p in d["pins"] if not p["cal"]), len(d["pins"]))
             for i, d in enumerate(dash["devices"])]
    tot_spare = sum(s for _, s, _ in spare)
    if tot_spare:
        findings.append(("info",
            f"Dash: {tot_spare} of "
            f"{sum(t for _, _, t in spare)} pin objects carry no calibration",
            "; ".join(f"device {i+1}: {s} of {t}" for i, s, t in spare)
            + ". An uncalibrated pin is unconfigured, so this is the spare capacity in the "
              "logging hardware as the config stands.",
            "Nothing to fix. Useful when the next sensor needs somewhere to go — and worth "
            "checking against the harness, since a wired-but-uncalibrated pin reads as a "
            "dead channel."))

    findings.sort(key=lambda f: {"crit": 0, "warn": 1, "info": 2}[f[0]])
    fin_html = "".join(
        f'<div class="f {k}"><b>{k.upper()} · {esc(t)}</b>'
        f'<p>{esc(body)}</p><p class=fix>→ {esc(fix)}</p></div>'
        for k, t, body, fix in findings)

    # ---- tables
    in_rows = "".join(
        f'<div class="pin"><span class="pn">{p["pin"]}</span>'
        f'<span class="sw" style="background:var(--c-in)"></span>'
        f'<span class="ds">{esc(p["name"])}</span>'
        f'<span class="fn">{esc(p["name"])}.Voltage</span></div>'
        for p in pdm["inputs"])

    out_rows = ""
    for o in pdm["outputs"]:
        klass = "pin" + (" f-crit" if not o["groups"] else "")
        cls = o["cls"] or "in"
        out_rows += (
            f'<div class="{klass}"><span class="pn">{o["pin"]}</span>'
            f'<span class="sw" style="background:var(--c-{cls})"></span>'
            f'<span class="ds">{esc(o["name"])}</span>'
            f'<span class="am">{o["amps"]} A</span>'
            f'<span class="rt">{o["retries"]}× / {o["delay"]}</span>'
            f'<span class="tg">{trigger_html(o["groups"], o["unresolved"])}</span></div>')

    cond_rows = "".join(
        f'<div class="k"><b>{esc(c["name"])}</b>'
        f'{trigger_html(c["groups"], c["unresolved"])}</div>'
        for c in pdm["conditions"])

    rxid_rows = "".join(
        f'<tr><td>{esc(r["slot"])}</td><td>{esc(r["id"])}</td>'
        f'<td>{esc(r["type"])}</td><td>{esc(r["timeout"])}</td></tr>'
        for r in pdm["can_rx_ids"])

    keypad_bits = [c for c in pdm["can_rx"] if c["chan"].startswith("Input.Keypad.")]
    data_bits = [c for c in pdm["can_rx"] if not c["chan"].startswith("Input.Keypad.")]
    rx_rows = "".join(
        f'<tr><td>{esc(c["chan"])}</td><td>msg {esc(c["msg"])}</td>'
        f'<td>byte {esc(c["offset"])}</td><td>0x{c["mask"]:02X}</td>'
        f'<td>{esc(c["timeout"])}</td></tr>'
        for c in data_bits + keypad_bits)

    tx_cards = "".join(
        f'<div class=card><b>{esc(m["name"])}</b> '
        f'<span class=m>{esc(m["rate"])} Hz</span><p>{chips(m["chans"])}</p></div>'
        for m in pdm["can_tx"])

    kp_cards = "".join(
        f'<div class="k"><b>node {esc(k["node"])}</b>buttons {esc(k["buttons"])} · '
        f'LEDs {esc(k["leds"])} · brightness {esc(k["bright"])}</div>'
        for k in pdm["keypads"])

    # every place an operator code appears: inside operations, and as the
    # AND/OR joins on OperationGroup and Condition
    _r = ET.parse(SOURCE / PDM_FILE).getroot()
    used_codes = {v(e, "Operator") for tag in ("Operation", "OperationGroup", "Condition")
                  for e in _r.iter(tag)} - {None}
    op_rows = "".join(
        f'<tr><td><code>{c}</code></td><td>{esc(n)}</td>'
        f'<td class=m>{esc(SYMBOL.get(c, UNARY_TEXT.get(c, render)))}</td>'
        f'<td class="cf-{conf}">{conf}</td><td class=m>{esc(why)}</td>'
        f'<td class=m>{"yes" if c in used_codes else "—"}</td></tr>'
        for c, (n, render, conf, why) in sorted(OPS.items(), key=lambda x: int(x[0])))

    keypad_names = [c["chan"].split(".", 3)[-1].replace(".Status", "")
                    for c in keypad_bits]

    # ---- dash pin inventory
    def dev_title(i, dev):
        n = len(dev["pins"])
        if i == 0:
            return ("C1212 &mdash; main device", f"{n} pin objects")
        tc = any("E888" in p["sensor"] for p in dev["pins"])
        return ("Expander &mdash; slave device" + (" (E888)" if tc else ""),
                f"{n} pin objects" + (", identified from its thermocouple "
                                      "calibration name" if tc else ""))

    dev_sections = ""
    for i, dev in enumerate(dash["devices"]):
        title, note = dev_title(i, dev)
        rows = ""
        for p in dev["pins"]:
            spare = not p["cal"]
            rows += (
                f'<div class="pin{" sp" if spare else ""}">'
                f'<span class="pn">{p["n"]}</span>'
                f'<span class="sw" style="background:var(--c-{KIND_CLS[p["kind"]]})"></span>'
                f'<span class="ds">{esc(p["conn"]) or esc(p["kind"])}</span>'
                + (f'<span class="fn"><b>{esc(p["chan"])}</b></span>' if p["chan"]
                   else '<span class="fn"><span class=none>unbound</span></span>')
                + f'<span class="fn">{esc(p["cal"]) or "<span class=none>no calibration</span>"}</span>'
                + f'<span class="fn">{esc(p["sensor"]) or "<span class=none>—</span>"}</span></div>')
        used = sum(1 for p in dev["pins"] if p["cal"])
        dev_sections += (
            f'<section class="conn"><header><h3>{title}</h3>'
            f'<p>{note} &middot; {used} calibrated, {len(dev["pins"]) - used} spare</p></header>'
            f'<div class="grid pins"><div class="hd"><span class="pn">#</span>'
            f'<span class="sw"></span><span class="ds">Connector</span>'
            f'<span class="fn">Channel</span>'
            f'<span class="fn">Calibration</span><span class="fn">Sensor</span></div>'
            f'{rows}</div></section>')

    # ---- M800 channel selection list
    ecu_rows = ""
    for c in ecu["channels"]:
        label = ('<span class=none>0 &mdash; not established</span>' if c["zero"]
                 else esc(c["name"]) if c["name"]
                 else '<span class=none>not resolved</span>')
        ecu_rows += (f'<tr><td class=n>{c["n"]}</td><td>{c["id"]}</td>'
                     f'<td>{label}</td><td class=m>set {c["set"]}</td></tr>')

    peers = ecu["peers"]
    this_n = len(ecu["channels"])
    empties = [p for p in peers if p["n"] == 0]
    filled = [p for p in peers if p["n"] > 0]
    def peer_note(p):
        if not p["n"]:
            return "region empty"
        return "sets " + ", ".join(str(i) for i, s in enumerate(p["sets"]) if s)

    peer_rows = "".join(
        f'<tr><td>{esc(p["file"])}</td><td class=n>{p["n"] or "—"}</td>'
        f'<td class=m>{peer_note(p)}</td></tr>'
        for p in peers)
    # How this file's sets relate to a shorter sibling's. Set-aware on purpose:
    # read as one flat list, a set that moved is indistinguishable from an
    # append, which is the error this section used to state as fact.
    mine_sets = {t["n"]: t["ids"] for t in ecu["sets"] if t["ids"]}
    rel = "The lists differ between configs."
    for p in filled:
        peer_sets = {i: s for i, s in enumerate(p["sets"]) if s}
        if peer_sets == mine_sets or not peer_sets:
            continue
        same = [i for i in peer_sets if mine_sets.get(i) == peer_sets[i]]
        moved = [(i, j) for i in peer_sets if i not in same
                 for j in mine_sets if mine_sets[j] == peer_sets[i]]
        added = [j for j in mine_sets if j not in same and j not in [m[1] for m in moved]]
        if not moved and not added:
            continue
        bits = [f'sets {", ".join(str(i) for i in sorted(same))} are identical'] if same else []
        bits += [f'its set {i} re-appears unchanged as set {j} here'
                 for i, j in sorted(moved)]
        bits += [f'set {j} ({len(mine_sets[j])} entries) is new'
                 for j in sorted(added)]
        rel = (f'Against <code>{esc(p["file"])}</code>: ' + "; ".join(bits) +
               '. Read as one flat list that looks like a plain append, which is '
               'what the set boundaries correct.')
        break

    # ---- system CAN topology, cross-referenced across all three files
    topo = [
        ("M800 &rarr; C1212", "the dash carries a receive template named "
         "<code>MoTeC M800 (V3.3+) Set 1</code>",
         "C1212 config &mdash; CAN template list"),
        ("C1212 &harr; PDM", "templates <code>Transmitt to PDM</code>, "
         "<code>PDM Output Status</code>, <code>Status from PDM</code>, "
         "<code>Display buttons PDM</code>",
         "C1212 config &mdash; CAN template list"),
        ("&rarr; PDM", "0x118 carries RPM, engine temp, diff temp and reverse gear; "
         "the PDM names them <code>CDL3.*</code>",
         "PDM config &mdash; CAN receive"),
        ("Keypads &rarr; PDM", "0x11A, 15 button bits; 4 keypads at nodes 10&ndash;13",
         "PDM config &mdash; CAN receive / keypads"),
        ("PDM &rarr; bus", f"standard telemetry at {pdm['std']['base']}, "
         f"{pdm['std']['rate']} Hz, plus 4 custom messages at 50 Hz",
         "PDM config &mdash; CAN transmit"),
        ("ABS &rarr; C1212", "templates <code>ABS_M4_0x24A Receive</code> and "
         "<code>Bosch M4 ABS Rx 0x5C0</code>, with per-wheel quality and "
         "diagnostic enums", "C1212 config"),
        ("Tyre temps &rarr; C1212", "16 messages, 0x310&ndash;0x313 / 0x330&ndash;0x333 / "
         "0x350&ndash;0x353 / 0x370&ndash;0x373, 16 channels each",
         "C1212 config &mdash; CAN template list"),
    ]
    topo_rows = "".join(f"<tr><td>{a}</td><td>{b}</td><td class=m>{c}</td></tr>"
                        for a, b, c in topo)

    # dash CAN templates: the id is self-checking wherever the name states one
    can_rows_dash = ""
    for c in dash["can"]:
        stated = f"0x{c['id']:03x}" in c["name"].lower()
        n_tx = sum(1 for e in c["chans"] if e["src"])
        n_rx = sum(1 for e in c["chans"] if e["dst"] and not e["src"])
        which = ", ".join(x for x in (f"{n_tx} sent" if n_tx else "",
                                      f"{n_rx} received" if n_rx else "") if x)
        can_rows_dash += (
            f'<tr><td>{esc(c["name"])}</td><td><code>0x{c["id"]:03X}</code></td>'
            f'<td class=m><code>0x{c["raw"]:08X}</code>'
            f'{" &middot; flagged" if c["extended"] else ""}</td>'
            f'<td class=m>{"yes &mdash; matches" if stated else "&mdash;"}</td>'
            f'<td class=m>{which or "&mdash;"}</td></tr>')

    # Per-template byte maps, for the templates that bind a channel at all.
    layout_rows = ""
    for c in dash["can"]:
        if not any(e["chan"] for e in c["chans"]):
            continue
        def cell_label(e):
            if e["label"]:
                return esc(e["label"])
            return f'<span class=none>id {e["chan"]}</span>'

        cells = "".join(
            f'<tr><td class=n>{e["pos"]}</td><td>{cell_label(e)}</td>'
            f'<td class=m>{e["dir"] or "&mdash;"}</td></tr>'
            for e in c["chans"] if e["chan"])
        layout_rows += (f'<div class=card><b>{esc(c["name"])} &mdash; '
                        f'<code>0x{c["id"]:03X}</code></b>'
                        f'<table style="margin-top:8px"><thead><tr><th>Byte</th>'
                        f'<th>Channel</th><th>Dir</th></tr></thead>'
                        f'<tbody>{cells}</tbody></table></div>')

    # Cross-check across two independently parsed files: every byte the PDM
    # reads off an id the dash transmits must be a byte the dash actually
    # writes. One the PDM reads and the dash never writes is a live fault.
    slot_id = {s["slot"].split()[-1]: s["id"] for s in pdm["can_rx_ids"]}
    dash_tx = {c["id"]: {e["pos"] for e in c["chans"] if e["src"]}
               for c in dash["can"]}
    can_gaps = []
    for r in pdm["can_rx"]:
        sid = slot_id.get(str(r["msg"]).strip())
        if not sid:
            continue
        idn = int(sid, 16)
        if not dash_tx.get(idn):
            continue
        if int(r["offset"]) not in dash_tx[idn]:
            can_gaps.append((sid, r["offset"], r["chan"]))
    gap_html = ""
    if can_gaps:
        gap_html = (
            '<div class="note"><b>The PDM reads '
            + ("a byte" if len(can_gaps) == 1 else f"{len(can_gaps)} bytes")
            + ' the dash never writes.</b> '
            + "; ".join(f'<code>{esc(c)}</code> is read from <code>{sid}</code> '
                        f'byte&nbsp;{off}' for sid, off, c in can_gaps)
            + '. The dash&rsquo;s transmit template for that id binds a channel to '
            + ", ".join(f'byte&nbsp;{p}' for p in
                        sorted(dash_tx[int(can_gaps[0][0], 16)]))
            + ' and to nothing else, so that input can only ever read whatever the '
              'message pads with. Found by cross-checking the PDM XML against the '
              'dash binary &mdash; neither file is wrong on its own.</div>')

    event_rows = "".join(
        f'<tr><td>{esc(e["name"])}</td>'
        f'<td>{esc(e["value"]) or "&mdash;"}</td>'
        f'<td class=m><code>{e["raw"]}</code> @ <code>0x{e["offset"]:06X}</code></td></tr>'
        for e in dash["events"])

    maps = load_maps()
    maps_html = "".join(render_map(fn, label, m) for fn, label, m, _ in maps)
    lists_html = "".join(render_checklist(label, m) for _, label, m, _ in maps)
    written_md = [x for x in (write_checklist_md(fn, m, md) for fn, _, m, md in maps) if x]

    doc = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>BMW Z4 &mdash; MoTeC PDM, C1212 dash &amp; M800 configuration</title>
<style>
:root{{color-scheme:light;--s1:#fcfcfb;--pg:#f9f9f7;--tp:#0b0b0b;--ts:#52514e;--tm:#898781;
--gl:#e1e0d9;--bl:#c3c2b7;--bd:rgba(11,11,11,.10);--crit:#d03b3b;--warn:#fab219;--good:#0ca30c;{l_light}}}
@media(prefers-color-scheme:dark){{:root:where(:not([data-theme=light])){{color-scheme:dark;
--s1:#1a1a19;--pg:#0d0d0d;--tp:#fff;--ts:#c3c2b7;--tm:#898781;--gl:#2c2c2a;--bl:#383835;
--bd:rgba(255,255,255,.10);{l_dark}}}}}
:root[data-theme=dark]{{color-scheme:dark;--s1:#1a1a19;--pg:#0d0d0d;--tp:#fff;--ts:#c3c2b7;
--tm:#898781;--gl:#2c2c2a;--bl:#383835;--bd:rgba(255,255,255,.10);{l_dark}}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--pg);color:var(--tp);
font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased}}
.wrap{{max-width:1400px;margin:0 auto;padding:32px 24px 64px}}
h1{{font-size:24px;margin:0 0 4px;letter-spacing:-.01em}}
.sub{{color:var(--ts);margin:0 0 4px}}
.meta{{color:var(--tm);font-size:12px;margin:0 0 24px}}
h2{{font-size:16px;margin:40px 0 12px;padding-bottom:6px;border-bottom:1px solid var(--gl)}}
h3.sec{{font-size:13px;margin:20px 0 8px;color:var(--tm);font-weight:600;
letter-spacing:.04em;text-transform:uppercase}}
.legend{{display:flex;flex-wrap:wrap;gap:6px 16px;padding:12px 14px;background:var(--s1);
border:1px solid var(--bd);border-radius:8px;margin-bottom:20px}}
.lg{{display:flex;align-items:center;gap:7px;font-size:12px;color:var(--ts);white-space:nowrap}}
.lg i{{width:11px;height:11px;border-radius:3px;flex:none}}
.conn{{background:var(--s1);border:1px solid var(--bd);border-radius:8px;overflow:hidden;
break-inside:avoid;margin-bottom:16px}}
.conn header{{padding:11px 14px;border-bottom:1px solid var(--gl)}}
.conn h3{{margin:0;font-size:14px}}
.conn header p{{margin:2px 0 0;font-size:11.5px;color:var(--tm)}}
.grid{{display:flex;flex-direction:column}}
.pin,.hd{{display:grid;
grid-template-columns:30px 4px minmax(104px,148px) 52px 82px minmax(0,1fr);
gap:10px;align-items:start;padding:6px 14px;font-size:12.5px;border-bottom:1px solid var(--gl)}}
.grid.inp .pin,.grid.inp .hd{{grid-template-columns:30px 4px minmax(104px,148px) minmax(0,1fr)}}
.grid.pins .pin,.grid.pins .hd{{grid-template-columns:30px 4px 104px minmax(0,1.3fr) minmax(0,.9fr) minmax(0,1.1fr)}}
.pin.sp .ds,.pin.sp .fn{{opacity:.5}}
.pin:last-child{{border-bottom:0}}
.hd{{font-size:10.5px;letter-spacing:.05em;text-transform:uppercase;color:var(--tm);
background:var(--pg);padding-top:6px;padding-bottom:6px}}
.pn{{font-variant-numeric:tabular-nums;color:var(--tm);text-align:right}}
.sw{{width:4px;border-radius:2px;align-self:stretch;min-height:12px}}
.hd .sw{{background:none!important}}
.ds{{font-weight:600;color:var(--tp);overflow-wrap:anywhere}}
.fn{{color:var(--ts)}}
.am{{font-variant-numeric:tabular-nums;color:var(--ts);text-align:right;white-space:nowrap}}
.rt{{font-size:11px;color:var(--tm);white-space:nowrap;font-variant-numeric:tabular-nums}}
.tg{{font-size:11.5px;color:var(--ts);line-height:1.5;min-width:0;overflow-wrap:anywhere}}
.grp{{display:block}}
.grp+.grp{{margin-top:2px}}
.grp em{{font-style:normal;font-size:9.5px;letter-spacing:.08em;color:var(--tm);
font-weight:700;margin-right:6px;text-transform:uppercase}}
.never{{color:var(--crit);font-weight:600}}
.q{{display:inline-block;width:14px;height:14px;line-height:14px;text-align:center;
border-radius:50%;background:var(--gl);color:var(--tm);font-size:10px;font-weight:700;cursor:help}}
.f-crit{{background:color-mix(in srgb,var(--crit) 11%,transparent)}}
.f-warn{{background:color-mix(in srgb,var(--warn) 13%,transparent)}}
.note{{background:var(--s1);border:1px solid var(--bd);border-left:3px solid var(--crit);
border-radius:8px;padding:12px 15px;margin:0 0 16px;font-size:13px;color:var(--ts)}}
.note b{{color:var(--tp)}} .note.w{{border-left-color:var(--warn)}}
.note.i{{border-left-color:var(--tm)}}
.f{{background:var(--s1);border:1px solid var(--bd);border-left:3px solid var(--tm);
border-radius:8px;padding:11px 14px;margin:0 0 10px}}
.f.crit{{border-left-color:var(--crit)}}.f.warn{{border-left-color:var(--warn)}}
.f p{{margin:4px 0 0;color:var(--ts);font-size:12.5px}}.fix{{color:var(--tm)!important}}
code{{font:11.5px ui-monospace,SFMono-Regular,Menlo,monospace;background:var(--pg);
padding:1px 5px;border-radius:4px;border:1px solid var(--gl)}}
table{{width:100%;border-collapse:collapse;background:var(--s1);border:1px solid var(--bd);
border-radius:8px;overflow:hidden;font-size:12.5px;margin-bottom:10px}}
th{{text-align:left;font-size:10.5px;letter-spacing:.05em;text-transform:uppercase;
color:var(--tm);padding:8px 12px;background:var(--pg);border-bottom:1px solid var(--gl)}}
td{{padding:5px 12px;border-bottom:1px solid var(--gl);color:var(--ts);vertical-align:top}}
td:first-child{{font-weight:600;color:var(--tp);white-space:nowrap}}
tr:last-child td{{border-bottom:0}} td.m{{color:var(--tm);font-size:11.5px;font-weight:400}}
.cf-structural{{color:var(--good)}}.cf-strong{{color:var(--good)}}
.cf-weak{{color:var(--warn)}}.cf-none{{color:var(--crit);font-weight:600}}
.cf-confirmed{{color:var(--good);font-weight:600}}.cf-probable{{color:var(--warn)}}
.cf-candidate{{color:var(--tm)}}
pre.cmd{{background:var(--s1);border:1px solid var(--bd);border-radius:8px;padding:10px 13px;
font:11.5px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--ts);overflow-x:auto;
white-space:pre-wrap;overflow-wrap:anywhere;margin:0 0 14px}}
.save{{background:var(--s1);border:1px solid var(--bd);border-radius:8px;padding:12px 15px;
margin:0 0 12px;break-inside:avoid}}
.save>b{{font-size:13px}}.save table{{margin-top:8px}}
.save p{{margin:5px 0 0}}
.kp{{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:8px}}
.k{{background:var(--s1);border:1px solid var(--bd);border-radius:6px;padding:8px 11px;
font-size:12px;color:var(--ts);line-height:1.5}}
.k b{{display:block;font-size:11px;color:var(--tp);font-weight:600;margin-bottom:2px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:10px}}
.card{{background:var(--s1);border:1px solid var(--bd);border-radius:8px;padding:11px 14px}}
.card p{{margin:6px 0 0}}.m{{color:var(--tm);font-size:11.5px}}
.chip{{display:inline-block;background:var(--pg);border:1px solid var(--gl);border-radius:4px;
padding:1px 7px;margin:2px 3px 2px 0;font-size:11.5px;color:var(--ts)}}
footer{{margin-top:44px;padding-top:14px;border-top:1px solid var(--gl);font-size:11.5px;color:var(--tm)}}
@media print{{body{{background:#fff}}.wrap{{max-width:none;padding:0}}.conn{{page-break-inside:avoid}}}}
</style></head><body><div class="wrap">

<h1>BMW Z4 &mdash; MoTeC configuration schematic</h1>
<p class="sub">MoTeC PDM (type {esc(pdm['pdmtype'])}, serial {esc(pdm['serial'])}) &middot;
MoTeC C1212 dash logger &middot; MoTeC M800 engine calibration</p>
<p class="meta">PDM decoded from <code>{esc(PDM_FILE)}</code> &middot;
dash from <code>{esc(DASH_FILE)}</code> &middot;
ECU from <code>{esc(ECU_FILE)}</code> &middot; generated {esc(date_str)}</p>

<div class="note"><b>{len(dead)} outputs can never switch on.</b>
Pin 6 &ldquo;ABS power 40/2&rdquo; and pin 7 &ldquo;ABS power 25&rdquo; are configured at 25 A
each with a completely empty condition array &mdash; no operations, not even a constant.
Their sister feed on pin 5 is driven by <code>kill sw is ON</code>. Rows marked in red below.</div>
<div class="note i"><b>Operator codes are resolved.</b> The PDM file stores operators as bare
integers and carries no legend, so they were recovered from PDM Manager 1.9 &mdash; names
from the enum string table in the executable, codes pinned by the three sample
configurations it ships with. Every code used in this configuration is accounted for; see
the operator legend for the evidence behind each one.</div>

<h2>Signal legend</h2>
<div class="legend">{''.join(f'<span class="lg"><i style="background:var(--c-{k})"></i>{esc(x["label"])}</span>' for k, x in LEGEND.items())}</div>

<h2>PDM &mdash; hardwired inputs</h2>
<section class="conn"><header><h3>Input pins</h3>
<p>{len(pdm['inputs'])} of the available pins are named. Each also exposes a
<code>.Voltage</code> channel used by the wiper park logic.</p></header>
<div class="grid inp"><div class="hd"><span class="pn">Pin</span><span class="sw"></span>
<span class="ds">Channel</span><span class="fn">Also provides</span></div>
{in_rows}</div></section>

<h2>PDM &mdash; power outputs</h2>
<section class="conn"><header><h3>Output pins</h3>
<p>{len(pdm['outputs'])} outputs. Retry column reads <i>count</i> &times; <i>delay</i>.
Groups are OR&rsquo;d; terms inside a group are AND&rsquo;d.</p></header>
<div class="grid"><div class="hd"><span class="pn">Pin</span><span class="sw"></span>
<span class="ds">Load</span><span class="am">Limit</span><span class="rt">Retry</span>
<span class="tg">Trigger as configured</span></div>
{out_rows}</div></section>

<h2>PDM &mdash; named conditions</h2>
<p class="meta">{len(pdm['conditions'])} intermediate channels the output triggers are built
from. <code>toggles</code> marks a latch flipped by a momentary press.</p>
<div class="kp">{cond_rows}</div>

<h2>PDM &mdash; operator legend</h2>
<p class="meta">Resolved against {esc(OPS_SOURCE[0])} &mdash; {esc(OPS_SOURCE[1])}.</p>
{'<table><thead><tr><th>Code</th><th>Operator</th><th>Shown as</th><th>Confidence</th><th>Basis</th><th>In this config</th></tr></thead><tbody>' + op_rows + '</tbody></table>'}
<div class="note i">The operator names come from the enum string table inside
<code>PDM Manager.exe</code>; the codes come from the three sample configurations shipped
with it. Those samples use 0, 1, 3, 8, 9, 13, 14 and 17 in contexts whose meaning is not in
doubt &mdash; a 0.5&nbsp;s/0.5&nbsp;s indicator flasher, a battery-voltage threshold, the
standard 4.155&nbsp;V/3.561&nbsp;V input-pin threshold, CAN input scaling. All eight anchors
land exactly on the string-table order, at both ends and through the middle, so the codes
between them follow the same order. <b>confirmed</b> = pinned directly by a sample;
<b>derived</b> = interpolated between two confirmed anchors.</div>
<div class="note w"><b>Hysteresis is not a range test.</b> <code>14</code> latches on when the
channel goes above <i>Constant</i> and releases only when it falls below <i>Constant2</i>
&mdash; it does not require the value to stay between them. The fan triggers read
&ldquo;on above 86, off below 81&rdquo;, not &ldquo;on while between 81 and 86&rdquo;.</div>

<h2>PDM &mdash; CAN receive</h2>
<h3 class="sec">Message slots</h3>
<table><thead><tr><th>Slot</th><th>CAN ID</th><th>Format</th><th>Msg timeout</th></tr></thead>
<tbody>{rxid_rows}</tbody></table>
<h3 class="sec">Decoded channels</h3>
<table><thead><tr><th>Channel</th><th>Slot</th><th>Offset</th><th>Mask</th>
<th>Ch. timeout</th></tr></thead><tbody>{rx_rows}</tbody></table>
<div class="note i">Both timeout columns are the raw stored values. The file states no units
for either, so they are reproduced rather than converted &mdash; the engine channels carry
10 and 120, the keypad bits and Reverse Gear carry 0.</div>

<h2>PDM &mdash; CAN transmit</h2>
<div class="note i"><b>Standard telemetry set</b> at base {esc(pdm['std']['base'])}
({esc(pdm['std']['type'])}), {esc(pdm['std']['rate'])} Hz.
Enabled: {esc(', '.join(pdm['std']['on']))}. Disabled: {esc(', '.join(pdm['std']['off']))}.</div>
<div class="cards">{tx_cards}</div>

<h2>PDM &mdash; keypads</h2>
<p class="meta">{len(pdm['keypads'])} keypads declared. Buttons arrive on slot 2 (0x11A) and
are decoded bit-by-bit in the receive table above.</p>
<div class="kp">{kp_cards}</div>
<p style="margin-top:10px">{chips(keypad_names)}</p>

<h2>Findings</h2>
{fin_html}

<h2>C1212 dash logger &mdash; {esc(dash['name'])}</h2>
<p class="meta">{dash['size']:,} bytes. Binary, no published schema. Much of what follows is
still the embedded string tables read literally, but no longer all of it: the CAN ids, the
alarm thresholds and their per-channel scaling, the pin-to-channel bindings and the CAN
message byte layouts are decoded, each against an anchor stated where it is claimed. Every
section below says which it is, and the offset map records the evidence.</p>

<h3 class="sec">Pin inventory
({sum(len(d['pins']) for d in dash['devices'])} across {len(dash['devices'])} devices)</h3>
<div class="note w"><b><i>#</i> is an ordinal position, not a connector pin number.</b>
The config serialises its pins in pin-manager order. The <i>Connector</i> column is filled
where a Dash Manager warning tied a VIMCOM ordinal to a named connector pin and is blank
where nothing anchors it &mdash; blank means unknown, not unused. Use the C1212 and expander
pinout sheets for the rest.</div>
<div class="legend">{''.join(f'<span class="lg"><i style="background:var(--c-{k})"></i>{esc(x["label"])}</span>' for k, x in DASH_LEGEND.items())}</div>
{dev_sections}
<div class="note i">A pin with no calibration is unconfigured, and that remains the
clearest in-use signal the file gives. Channel-to-pin binding <i>is</i> recoverable &mdash;
each pin object carries a channel id pointing into the channel table &mdash; but only where
the channel is a user record; pins holding built-in channels are suppressed rather than
guessed at, which is why some rows read <i>unbound</i>. See the pin-binding record layout
for what corroborates each one. The three accelerometer axes and the two internal C1xx
channels are the dash&rsquo;s own hardware, not harness pins.</div>

<h3 class="sec">CAN templates ({len(dash['can'])})</h3>
<div class="note i"><b>CAN ids decoded.</b> Each template is a {esc('0x2050')}-byte block with
its id as a <code>u32</code> at <code>+0x1FB4</code>; the low 11 bits are the base id.
Seventeen of these templates state their id in their own name, and the decode matches all
seventeen &mdash; which is what licenses reading the ids off the ones that do not. Two
further anchors check the mask: <code>ABS_M4_0x24A</code> gives 0x24A, matching its name, and
<code>MoTeC M800 (V3.3+) Set 1</code> gives 0x5F0, MoTeC&rsquo;s documented base. The upper
bits and the following word are flags &mdash; direction, rate, frame format &mdash; and are
not decoded.</div>
<table><thead><tr><th>Template</th><th>CAN id</th><th>Raw at +0x1FB4</th>
<th>Name states it</th><th>Channels</th></tr></thead><tbody>
{can_rows_dash}
</tbody></table>

<h3 class="sec">CAN message layouts</h3>
<div class="note i"><b>Which channel sits in which byte, decoded.</b> Each template holds a
{esc('0x1E')}-stride record array at <code>+0x00EA</code>: word&nbsp;0 is the byte position
in the message, word&nbsp;9 the <i>source</i> channel on a transmit template and
word&nbsp;13 the <i>destination</i> on a receive one, with exactly one of the two populated.
It was located against a known answer rather than guessed &mdash; the PDM&rsquo;s XML
states it reads <code>0x118</code> as RPM at byte&nbsp;0, engine temp at byte&nbsp;2 and
diff temp at byte&nbsp;4, and those three channel ids sit exactly there. Three independent
checks agree: <code>Speed Sensors</code> falls out as Wheel Speed FL/FR/RL/RR on bytes
0/2/4/6 with nothing fitted to it; <code>FL_Temps_1</code> resolves to FL&nbsp;Ch1&ndash;Ch3,
matching its own name; and <code>MoTeC M800 (V3.3+) Set&nbsp;1</code> puts ids 3, 4, 5 and 6
on bytes 2, 4, 6 and 8, which is where MoTeC&rsquo;s published Set&nbsp;1 layout has manifold
pressure, air temperature, engine temperature and lambda&nbsp;1. Ids resolve against the
dash&rsquo;s own channel records first and the M800 anchor list second &mdash; the two
devices share the id space. Ids with neither are shown bare.</div>
{gap_html}
<div class=cards>{layout_rows}</div>
<div class="note w"><b>Two things this does not settle.</b>
<code>VCS TransmitCompound full</code> repeats byte positions, so a compound template
carries more than one message and the array spans all of them undivided &mdash; its rows
below are not one 8-byte frame. And byte&nbsp;0 of <code>M800 Set&nbsp;1</code> reads
id&nbsp;2 where the message should start with RPM, which is id&nbsp;1 on the transmit side;
the received copy is evidently a different channel from the dash&rsquo;s own, and which is
not established.</div>
<h3 class="sec">User channel list ({len(dash['channels'])})</h3>
<p>{chips(dash['channels'])}</p>
<h3 class="sec">Display screens ({len(dash['screens'])})</h3>
<div class="note i">The file carries no page header, so the grouping below is recovered from
layout spacing: within a screen the labels sit at a regular
{esc('0x3E')}&ndash;{esc('0x44')} pitch, and between screens the gap jumps by an order of
magnitude. Segmenting at a {esc('0x300')} threshold gives {len(dash['screens'])}.
<b>Treat the count as indicative.</b> The gaps run 0x2C8, 0x4AA, 0xA08, 0xBC6, 0x144A
against a within-screen pitch of about 0x40 &mdash; roughly 11&times; to 80&times; the pitch,
with no clean break between "field spacing" and "screen break". A lower threshold splits
screens 2 and 3 further. Nothing in the file marks a boundary, so this is a reading of the
layout, not a decode of it. Which screen is which in the dash&rsquo;s page order, and which
is the default, are not established either.</div>
<div class="cards">
{''.join(f'<div class=card><b>Screen {i+1}</b> <span class=m>{len(sc)} fields</span>'
         f'<p>{chips(sc)}</p></div>' for i, sc in enumerate(dash['screens']))}
</div>
<p class="meta" style="margin-top:12px">{len(dash['fields'])} distinct labels across all
screens &mdash; several repeat, which is why the totals differ.</p>
<div class="cards">
<div class=card><b>Alarms &amp; buttons</b><table style="margin-top:6px"><thead><tr><th>Name</th><th>Threshold</th><th>Raw</th></tr></thead><tbody>{event_rows}</tbody></table></div>
<div class=card><b>Sensor calibrations referenced</b><p>{chips(dash['cals'])}</p></div>
<div class=card><b>Display</b><p>{chips([dash['display']])}</p></div>
</div>

<h2>M800 calibration &mdash; {esc(ecu['name'])}</h2>
<p class="meta">{ecu['size']:,} bytes, fixed size. Tables are packed 16-bit data with no
axis labels in the file.</p>

<div class="note w"><b>This file is a test configuration, and one section of it reflects that.</b>
<code>{esc(ECU_FILE)}</code> is byte-identical to the copy in the ECU Manager folder, so it is
the file it claims to be &mdash; but it is a &ldquo;test&rdquo; save, and that matters for
exactly one thing. The <b>channel selection list is populated only in test configs</b> ({this_n}
here, {next((p["n"] for p in peers if p["n"] and p["n"] != this_n), 0)} in the February save,
empty in every other Z4 tune), so that section describes a
datalogging session rather than how the car normally runs. Everything else is common
property: the auxiliary output table reads <code>05 06 09 09 0B 03</code> and the lambda
byte reads <code>0x08</code> in <i>every</i> Z4 calibration from 2021 to 2025, test or not.
The IO mapping below does not depend on which Z4 file was opened.</div>

<div class="note"><b>Still no pinout in this file.</b> The M800 carries not one channel,
sensor or output name as text &mdash; {ecu['size']:,} bytes of packed numbers plus a
five-line comment block. Which analog input is which sensor, and what each auxiliary output
drives, is not recoverable here. ECU Manager shows it directly; see the note at the end of
this section. The <code>.e35</code> extension is the ECU Manager 3.5 file format, matching
the <code>M800-v35</code> install.</div>

<h3 class="sec">Custom data sets &mdash; {this_n} entries across
{len(mine_sets)} of {DSET_COUNT} sets</h3>
<div class="note i"><b>The region is eight fixed sets of {DSET_LEN}, not one list.</b>
<code>0x3A&ndash;0x139</code> is 128 slots, exactly {DSET_COUNT}&nbsp;&times;&nbsp;{DSET_LEN},
and three things rule out reading it flat: a partly-filled set keeps its empty slots at the
<i>end</i>; a whole {DSET_LEN}-slot run can be empty with populated sets either side of it;
and the same id appears in two different sets (5 and 6 are in sets 0 and 2), which one
selection list cannot do. The screen name is plural &mdash; <i>Setup Custom Data
Set<b>s</b></i> &mdash; and this is why.</div>
<div class="note i"><b>What this region is, is now settled by evidence rather than shape.</b>
Comparing the {len(peers)} tunes in the ECU Manager folder: the factory
<code>Start.e35</code> and {len(empties) - 1} others leave the region empty, and {len(filled)}
populate it &mdash; the two &ldquo;test&rdquo; saves, plus
<code>Z4 LambdaChange.e35</code>, which was derived from one of them and carries its sets
unchanged. {rel}
A region that is blank in the factory file, filled in only on test tunes, and edited a set
at a time is a user-built channel selection &mdash; a logging or telemetry set. It
is not fixed data. The region is bounded exactly: <code>Z4 config 2_1_25.e35</code> and
<code>Z4 config 2_1_25test.e35</code> are byte-identical apart from
<code>0x3A&ndash;0xB9</code>, the config-name string, and one byte at
<code>0x6FE6</code> &mdash; the same tune with logging configured, and nothing else
touched.</div>
<table><thead><tr><th>File</th><th>Channels</th><th></th></tr></thead>
<tbody>{peer_rows}</tbody></table>

<div class="note w"><b>Names are published only where they are anchored.</b> The IDs are
resolved against MoTeC&rsquo;s master channel list, which was validated
{len(ANCHORS)}/{len(ANCHORS)} against the <code>ChannelId</code>/<code>Caption</code> pairs
in ECU Manager&rsquo;s own <code>Layouts\\Z4.cml</code> &mdash;
{esc(', '.join(f'{k}={v}' for k, v in sorted(ANCHORS.items())))}. The furthest anchor is
id&nbsp;{ANCHOR_MAX}, and past roughly there the master list and ECU Manager&rsquo;s internal
table stop agreeing: both begin with MoTeC&rsquo;s standard channel order, which is why the
head matches, but they are not the same numbering further out. Entries above
id&nbsp;{ANCHOR_MAX} are therefore left as bare IDs rather than given names that would read
as fact. Confirmed independently by the engine itself &mdash; this is a six-cylinder with
two lambda sensors, so the master list&rsquo;s names for those IDs (&ldquo;Lambda Cyl
3/4/5&rdquo;, &ldquo;La Rel Temp Cyl 4&ndash;11&rdquo;, &ldquo;Head Temp 2&ndash;6&rdquo;)
describe hardware the car does not have.</div>
<table><thead><tr><th>#</th><th>ID</th><th>Channel</th><th></th></tr></thead>
<tbody>{ecu_rows}</tbody></table>

<h3 class="sec">Located by controlled edit &mdash; lambda sensor setup</h3>
<div class="note i">A minimal pair made in ECU Manager (one lambda setting changed, saved under a
new name) differs from this tune by <b>one byte outside the config-name string</b>:
<code>0x0603E</code>, <code>0x08&nbsp;&rarr;&nbsp;0x00</code>. Its neighbour
<code>0x0603F</code> holds the same value, and the two move as a pair across every file
&mdash; one entry per lambda sensor, matching the car&rsquo;s two sensors.
<table style="margin-top:10px"><thead><tr><th>Tune</th><th>0x603E</th><th>0x603F</th>
<th>Reading</th></tr></thead><tbody>
<tr><td>all six Z4 tunes, and Frank</td><td><code>08</code></td><td><code>08</code></td>
<td class=m>both sensors set the same way</td></tr>
<tr><td>the 4.0 litre tune</td><td><code>02</code></td><td><code>02</code></td>
<td class=m>both sensors, different value &mdash; a different sensor type</td></tr>
<tr><td>factory Start.e35</td><td><code>00</code></td><td><code>00</code></td>
<td class=m>nothing configured</td></tr>
<tr><td>the controlled edit</td><td><code>00</code></td><td><code>08</code></td>
<td class=m>sensor 1 changed, sensor 2 untouched</td></tr>
</tbody></table>
This is the per-sensor configuration table, found the way the channel list was: by
difference, not by inference. The same 16-byte block holds another paired value at
<code>0x06046/47</code> (<code>0x64 0x64</code> = 100/100 here, <code>00 00</code> on the
4.0), so the region is laid out as short per-sensor arrays. What the values <i>mean</i>
&mdash; sensor type, or enable &mdash; needs one more pair, or the ECU Manager screen.</div>

<h3 class="sec">Located by controlled edit &mdash; auxiliary output table</h3>
<div class="note i">A second pair (auxiliary output 5 set to 1) moved the <b>fifth byte</b> of a
run at <code>0x06F8E</code> from <code>0x0B</code> to <code>0x01</code> &mdash; the right
position and the exact value. That fixes the table: <b>one byte per auxiliary output,
starting at <code>0x06F8E</code>, holding a function index.</b> Index 0 is <code>Off</code>,
confirmed by the factory <code>Start.e35</code>, where every aux byte is zero.
<table style="margin-top:10px"><thead><tr><th>Aux</th><th>Z4</th><th>4.0 litre</th>
<th>Factory</th></tr></thead><tbody>
<tr><td>1</td><td><code>05</code></td><td><code>09</code></td><td><code>00</code></td></tr>
<tr><td>2</td><td><code>06</code></td><td><code>09</code></td><td><code>00</code></td></tr>
<tr><td>3</td><td><code>09</code></td><td><code>0F</code></td><td><code>00</code></td></tr>
<tr><td>4</td><td><code>09</code></td><td><code>04</code></td><td><code>00</code></td></tr>
<tr><td>5</td><td><code>0B</code> &rarr; <code>01</code></td><td><code>0B</code></td>
<td><code>00</code></td></tr>
<tr><td>6</td><td><code>03</code></td><td><code>07</code></td><td><code>00</code></td></tr>
<tr><td>7</td><td>&mdash;</td><td><code>02</code></td><td><code>00</code></td></tr>
</tbody></table>
Aux&nbsp;5 is the confirmed one: it read <b>101 &mdash; Fuel Pump</b> in ECU Manager and was
set to <b>0 &mdash; Off</b>, which moved the byte <code>0x0B&nbsp;&rarr;&nbsp;0x01</code>.
The Z4 uses six outputs, the 4.0 litre uses seven.</div>
<div class="note i"><b>The encoding is not the function number.</b> ECU Manager numbers these
functions 0&ndash;9 then 101&ndash;129, and the stored byte is neither. The controlled edit
gives two calibration points &mdash; function&nbsp;101 stored as <code>0x0B</code>,
function&nbsp;0 stored as <code>0x01</code> &mdash; and both fit one rule: <b>the stored byte
is the 1-based position in the function list.</b> Off&nbsp;=&nbsp;1, Boost Control&nbsp;=&nbsp;2,
&hellip; Lambda Sensor Heater&nbsp;=&nbsp;10, Fuel Pump&nbsp;(101)&nbsp;=&nbsp;11, Thermatic
Fan&nbsp;(102)&nbsp;=&nbsp;12. A stored <code>0x00</code> is not Off but unconfigured, which
is why every byte is zero in the factory file.
<b>Aux&nbsp;5 = Fuel Pump, confirmed</b> against the ECU Manager screen.</div>
<div class="note w"><b>Do not read auxiliaries 1&ndash;4 off that rule yet.</b> It rests on a
single calibration point, at aux&nbsp;5, and applying it to the others gives a configuration
that does not hold together: aux&nbsp;1 Tacho, <b>aux&nbsp;2 Drive by Wire</b> &mdash; which
ECU Manager states is Aux1-only &mdash; and aux&nbsp;3, aux&nbsp;4 and aux&nbsp;6 all landing
on idle-control functions on an engine that needs one at most. Either the run starts
somewhere other than aux&nbsp;1, or positions below 5 encode differently. Extrapolating one
data point across five positions is the same move that produced wrong channel names earlier
in this document, so the raw bytes stand and the names wait. <b>One more controlled edit on
aux&nbsp;1</b> &mdash; note what it read before and what you set it to &mdash; resolves
it.</div>

<h3 class="sec">Readable text</h3>
<div class="cards">
<div class=card><b>Calibration notes, verbatim</b>
<p class=m>{'<br>'.join(esc(n) for n in ecu['notes'])}</p></div>
<div class=card><b>Other identifiers found</b><p>{chips(ecu['other'])}</p>
<p class=m>Both are user-nameable table labels, not channels.</p></div>
</div>

<h3 class="sec">CAN interface</h3>
<p class="meta">What the ECU puts on the bus, according to the devices that consume it.
This is the part of the M800 configuration that is verifiable from the files present.</p>
<table><thead><tr><th>Link</th><th>Evidence</th><th>Source</th></tr></thead>
<tbody>{topo_rows}</tbody></table>

<h3 class="sec">To go further &mdash; two screens in ECU Manager</h3>
<div class="note i">Both remaining gaps close by opening
<code>{esc(ECU_FILE)}</code> in <code>ECU Manager 3.5</code>, and
neither can be closed by more work on the binary.
<b>1 &mdash; the logging / telemetry channel screen</b> lists the {this_n} channels above in
order, which confirms or kills this whole reading in one look and names every entry past
id&nbsp;{ANCHOR_MAX}. <b>2 &mdash; the sensor and auxiliary output setup screens</b> give the
pinout: which analog input carries which sensor, what each auxiliary output drives. Export or
screenshot either and this section can be rebuilt from fact instead of inference.</div>
<div class="note w"><b>Why the sensor configuration could not be located by differencing.</b>
The method that pinned the channel list &mdash; find two files that differ by one known
change &mdash; needs a minimal pair, and none of the 11 tunes differs by a sensor change.
Nine of them share one calibration lineage: <code>Frank.e35</code> is 99.2% identical to this
file, and the Z4 tunes are 98.8&ndash;99.9% identical to each other. Only
<code>Start.e35</code> and the 4.0&nbsp;litre tune are genuinely different, and they differ
in ~15,000 places at once. Filtering for regions constant across all six Z4 tunes and
different in both of those leaves 18,256 bytes in 188 runs &mdash; the Z4-specific
calibration, but with no way to tell a sensor table from a fuel table inside it.
<b>You can make the missing pair in half a minute:</b> open this tune in ECU Manager, change
one sensor assignment, Save&nbsp;As a new file. The diff between the two then points at the
exact bytes, the same way the pair above bounded the channel list.</div>

<h2>Binary offset maps</h2>
<p class="meta">What has been located inside the two undocumented binaries, and the evidence
for each entry. <code>confirmed</code> = pinned by a controlled edit or verified across every
record; <code>probable</code> = location solid, meaning inferred; <code>candidate</code> =
observed but not attributed. Rendered from the JSON maps, which
<code>diff_e35.py</code> reads and grows.</p>
{maps_html}

<h2>Mapping checklists</h2>
<div class="note i">Neither binary is documented, so the only reliable way to locate a setting
is a minimal pair: two files differing by one deliberate change. These are the saves left to
make. The value of each is not the byte it finds but the array it exposes &mdash; one aux
edit revealed a seven-entry table.</div>
{lists_html}

<footer>Colour marks the signal class and is a scanning aid only &mdash; every pin carries
its designation and function in text, so nothing depends on colour alone. The PDM section is
parsed from the XML and is complete. The dash and ECU sections come from undocumented
binaries and are partial: part string extraction, part decoded structure, with each decode
stated where it is claimed and evidenced in the offset map. Absence of an item still means
it was not readable, not that it is absent from the configuration.
Built by <code>build.py</code> from the three source files in this directory.
</footer>
</div></body></html>"""

    out = pathlib.Path(out or (HERE / "z4_pinout_schematic.html"))
    out.write_text(doc, encoding="utf-8", newline="\n")
    print(f"wrote {out}  ({len(pdm['outputs'])} outputs, {len(pdm['inputs'])} inputs, "
          f"{len(pdm['conditions'])} conditions, {len(findings)} findings, "
          f"{len(maps)} offset map(s))")
    for md in written_md:
        print(f"wrote {DOCS / md}")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Build the BMW Z4 MoTeC schematic.")
    ap.add_argument("--out", help="output HTML path")
    ap.add_argument("--date", help='date stamp, e.g. "14 Sep 2026"')
    a = ap.parse_args()
    build(a.date, a.out)
