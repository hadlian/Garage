#!/usr/bin/env python3
"""MoTeC PDM configuration (.pdm).

The only one of these formats that is structured — it is XML, and it took an
afternoon rather than a campaign of controlled edits. That is why it can serve
as the known answer the undocumented ones are solved against: it states which
channel it reads from which byte of a CAN message, and the dash binary can be
searched for exactly that.

What it does NOT carry is a legend for its own operator codes; see OPS.
"""
import json, pathlib
import xml.etree.ElementTree as ET


# The operator legend is FORMAT knowledge, not code: twenty codes, each with the
# evidence that pinned it and whether it was confirmed or interpolated between
# anchors. It lives in formats/pdm_operators.json with everything else of that
# kind, so it can be corrected without editing a parser and so the next car with
# a MoTeC PDM inherits it.
_OPS_MAP = json.loads((pathlib.Path(__file__).parents[1] / "formats" /
                       "pdm_operators.json").read_text(encoding="utf-8"))

OPS_SOURCE = (_OPS_MAP["source"]["install"], _OPS_MAP["source"]["evidence"])
OPS = {c: (o["name"], o["render"], o["status"], o["evidence"])
       for c, o in _OPS_MAP["operators"].items()}
SYMBOL = dict(_OPS_MAP["symbols"])
UNARY_TEXT = dict(_OPS_MAP["unary_text"])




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
