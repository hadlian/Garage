"""AiM RaceStudio archive -> sections. Everything here parses from the XML
side of the zip; judgement (a constant-zero trigger meaning an output can
never turn on) stays in the M3's audit, which is a car tool, not a default."""
from . import kv, table, note


def sections(path, d, device):
    out = [kv("Configuration",
              [("Name", d["config_name"]), ("Device", d["device"]),
               ("Created", d["created"]), ("Modified", d["modified"]),
               ("Last sent to device", d["last_tx"]),
               ("Channels", d["channel_count"]),
               ("Logged channels", len(d["logged"])),
               ("Display pages", len(d["pages"])),
               ("Expansions", ", ".join(e.get("Name", e.get("Type", "?"))
                                        for e in d["expansions"]))])]

    if d["outputs"]:
        out.append(table(
            "Power outputs",
            ["ID", "Output", "Limit", "Enabled", "Trigger channel", "Trigger"],
            [[o["id"], o["name"], o["class"], "yes" if o["enabled"] else "NO",
              o["trigger_channel"], o["trigger"]] for o in d["outputs"]]))
    if d["alarms"]:
        out.append(table(
            "Alarms and triggered actions",
            ["Kind", "Label", "Channel", "Condition", "Enabled"],
            [[a["kind"], a["label"], a["channel"], a["condition"],
              "yes" if a["enabled"] else "NO"] for a in d["alarms"]]))

    can = d["can"]
    if can["buses"]:
        out.append(table(
            "CAN buses", ["Feature", "Bitrate", "120R termination", "Frames"],
            [[b["feature"], b["bitrate"],
              {True: "yes", False: "no", None: "?"}[b["terminated"]],
              b["frames"]] for b in can["buses"]],
            note="Read from the firmware-side .cff, not the display XML."))
    if can["transmitted"]:
        out.append(table(
            "CAN transmitted", ["Feature", "ID", "DLC", "Start bit", "Length"],
            [[t["feature"], t["id"], t["dlc"], t["start_bit"], t["length"]]
             for t in can["transmitted"]]))

    kp = d["keypad"]
    if kp["functions"]:
        out.append(table(
            "Keypad functions", ["Function", "References", "Consumed"],
            [[k["name"], k["refs"], "yes" if k["used"] else "NO — label only"]
             for k in kp["functions"]],
            note=f"A renamed button at the {kp['baseline_refs']}-reference "
                 "baseline has a label on the keypad and no consumer behind it."))

    if d["pages"]:
        out.append(table(
            "Display pages", ["Page", "Size", "Fields"],
            [[p["name"] or p["source"], p["size"],
              ", ".join(f["channel"] for f in p["fields"])] for p in d["pages"]]))
    return out
