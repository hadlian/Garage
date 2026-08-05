#!/usr/bin/env python3
"""MoTeC PDM configuration (.pdm).

The only one of these formats that is structured — it is XML, and it took an
afternoon rather than a campaign of controlled edits. That is why it can serve
as the known answer the undocumented ones are solved against: it states which
channel it reads from which byte of a CAN message, and the dash binary can be
searched for exactly that.

What it does NOT carry is a legend for its own operator codes; see OPS.
"""
import xml.etree.ElementTree as ET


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
    # Which operator codes this configuration actually uses — inside operations,
    # and as the AND/OR joins on OperationGroup and Condition. Collected here
    # rather than by re-opening the file downstream: reading the source is this
    # module's job, and a renderer that re-parses its input can disagree with it.
    d["used_operators"] = {v(e, "Operator")
                           for tag in ("Operation", "OperationGroup", "Condition")
                           for e in root.iter(tag)} - {None}
    return d
