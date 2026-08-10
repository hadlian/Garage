"""MoTeC PDM configuration -> sections. The XML states everything it knows,
so this is the one format whose default page can afford to be thorough."""
from . import kv, legend, table, note

# The signal classes the parser assigns to each output (parsers/motec_pdm.py
# CLASS), with the labels the Z4 schematic's legend established. "in" is the
# hardwired inputs' own class, not an output fallback.
SIGNALS = [("eng", "Engine / driveline"), ("fuel", "Fuel"), ("abs", "ABS"),
           ("light", "Lighting"), ("cab", "Cabin / body"),
           ("in", "Hardwired input")]


def _trigger(groups, unresolved):
    t = "  OR  ".join(groups) if groups else "always off"
    if unresolved:
        t += "   [unresolved: " + ", ".join(sorted(unresolved)) + "]"
    return t


def _flags(o):
    f = [k for k, on in (("stay-alive", o["stayalive"]),
                         ("master-shutdown", o["mastershutdown"]),
                         ("always-retry", o["alwaysretry"])) if on]
    if o["linked"]:
        f.append(f"linked: {o['linked']}")
    return ", ".join(f)


def sections(path, d, device):
    out = [kv("Device", [("Type", d["pdmtype"]), ("Serial", d["serial"]),
                         ("Outputs", len(d["outputs"])),
                         ("Inputs", len(d["inputs"])),
                         ("Conditions", len(d["conditions"]))])]

    if d["outputs"] or d["inputs"]:
        out.append(legend("Signal legend", SIGNALS))
    if d["outputs"]:
        out.append(table(
            "Outputs", ["Pin", "Output", "Max A", "Retries", "Flags", "Trigger"],
            [[o["pin"], (o["name"], o["cls"]) if o["cls"] else o["name"],
              o["amps"], o["retries"], _flags(o),
              _trigger(o["groups"], o["unresolved"])] for o in d["outputs"]],
            note="Operator codes are inferred from operand context — see "
                 "formats/pdm_operators.json for the confidence per code. "
                 "Codes rendered op<n> could not be pinned down. An output "
                 "with no swatch is one the class list does not cover."))
    if d["inputs"]:
        out.append(table("Inputs", ["Pin", "Name"],
                         [[i["pin"], (i["name"], "in")] for i in d["inputs"]]))
    if d["conditions"]:
        out.append(table("Conditions", ["Name", "Logic"],
                         [[c["name"], _trigger(c["groups"], c["unresolved"])]
                          for c in d["conditions"]]))

    if d["can_rx_ids"]:
        out.append(table("CAN receive slots", ["Slot", "ID", "Type", "Timeout"],
                         [[r["slot"], r["id"], r["type"], r["timeout"]]
                          for r in d["can_rx_ids"]]))
    if d["can_rx"]:
        out.append(table(
            "CAN received channels", ["Message", "Offset", "Size", "Channel", "Timeout"],
            [[r["msg"], r["offset"], r["size"], r["chan"], r["timeout"]]
             for r in d["can_rx"]],
            note="Which channel is read from which byte of which message — the "
                 "known answers the C1212 decode was solved against."))
    if d["can_tx"]:
        out.append(table("CAN transmitted messages", ["Message", "ID", "Rate", "Channels"],
                         [[t["name"], t["id"], t["rate"], ", ".join(t["chans"])]
                          for t in d["can_tx"]]))
    if d["std"]:
        s = d["std"]
        out.append(kv("Standard CAN messages",
                      [("Base ID", s["base"]), ("Type", s["type"]),
                       ("Rate", s["rate"]), ("Sections on", ", ".join(s["on"])),
                       ("Sections off", ", ".join(s["off"]))]))
    if d["keypads"]:
        out.append(table("Keypads", ["Node", "Buttons", "LEDs", "Brightness"],
                         [[k["node"], k["buttons"], k["leds"], k["bright"]]
                          for k in d["keypads"]]))
    return out
