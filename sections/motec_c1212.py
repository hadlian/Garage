"""MoTeC C1212 dash -> sections. parse_dash's own warning applies to the
whole format: the record layout is unpublished, most reads are string scans,
and the page must say so rather than render the same tables as an XML's."""
from . import kv, legend, table, note

# Pin kinds in the colours the Z4 schematic's dash legend established.
KIND_CLS = {"input": "din", "speed": "dspd", "output": "dout"}
KINDS = [("din", "Analog / digital input"), ("dspd", "Speed input"),
         ("dout", "Output")]


def sections(path, d, device):
    out = [
        kv("Dash", [("Name", d["name"]), ("File size", f'{d["size"]:,} bytes'),
                    ("Channels", len(d["channels"])),
                    ("Display", d["display"]),
                    ("Alarms", ", ".join(d["alarms"])),
                    ("Buttons", ", ".join(d["buttons"]))]),
        note("Undocumented binary, read by string scan plus offsets derived "
             "from the file itself — indicative, not authoritative. What has "
             "been located, and the controlled-edit evidence, is "
             "formats/c1212_map.json.", tone="w"),
    ]

    if d["devices"]:
        out.append(legend("Pin kinds", KINDS))
    for i, dev in enumerate(d["devices"]):
        # Biggest device first is the dash itself (parse_pins' ordering); an
        # expander announces itself only through its calibration names.
        if i == 0:
            label = "main device"
        else:
            e888 = any("E888" in p["sensor"] for p in dev["pins"])
            label = "expander (E888, from its thermocouple calibration)" if e888 \
                else "expander"
        out.append(table(
            f"Pins — {label}",
            ["Ordinal", "Connector", "Kind", "Channel", "Calibration", "Sensor"],
            [[p["n"], p["conn"],
              (p["kind"], KIND_CLS[p["kind"]]) if p["kind"] in KIND_CLS
              else p["kind"],
              p["chan"], p["cal"], p["sensor"]] for p in dev["pins"]],
            note="Ordinals are positions in the device's pin manager, NOT "
                 "physical connector pins — that mapping is not in the file. "
                 "Only input-pin channel bindings are corroborated; speed and "
                 "digital pins carry built-ins the rule cannot name."))

    can = [m for m in d["can"] if m["chans"]]
    if can:
        out.append(table(
            "CAN message templates", ["Template", "ID", "Direction", "Bytes -> channels"],
            [[m["name"],
              ("0x%X" % m["id"]) + (" (flagged)" if m["flagged"] else ""),
              "/".join(sorted({e["dir"] for e in m["chans"] if e["dir"]})) or "?",
              "; ".join(f'{e["pos"]}: {e["label"] or e["chan"]}'
                        for e in m["chans"])] for m in can],
            note="Layouts solved against the PDM's XML, which states which "
                 "channel it reads from which byte — a known answer, not a "
                 "guess. Unnamed ids fall back to the M800 anchor list; the "
                 "two devices share the id space."))

    if d["events"]:
        out.append(table("Alarms and buttons", ["Name", "Kind", "Threshold"],
                         [[e["name"], e["kind"], e["value"]] for e in d["events"]]))
    if d["screens"]:
        out.append(table("Display screens", ["Screen", "Fields"],
                         [[i + 1, ", ".join(s)] for i, s in enumerate(d["screens"])],
                         note="Screens recovered by segmenting label spacing — "
                              "the file has no explicit page header."))
    return out
