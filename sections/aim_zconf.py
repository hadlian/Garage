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

    # The stream definitions, and how far each can be trusted. This is the one
    # place an AiM archive earns all three confidence words, and it earns them
    # honestly: a SmartyCam stream is plaintext XML and is simply read; a loaded
    # .xc1 is encrypted, so its existence is certain and its contents are not;
    # an .xc1 at the empty floor is inferred to be empty FROM ITS SIZE, which is
    # weaker than reading it.
    #
    # It is here because leaving it out is what cost this repo a retraction. The
    # features list marks every stream selected, empty ones included, so a page
    # built from that alone says nothing — and this dash's CAN1V2 stream is
    # 233,236 bytes where its empty neighbours are 1,188. That difference was
    # readable all along, and "there is no ECU on this car" was published anyway.
    if d.get("streams"):
        def _row(s):
            if s["readable"]:
                return [s["name"], f'{s["bytes"]:,}', "plain XML, read",
                        "confirmed"]
            if s["loaded"]:
                return [s["name"], f'{s["bytes"]:,}',
                        "encrypted — configured, contents unreadable", "candidate"]
            return [s["name"], f'{s["bytes"]:,}',
                    "encrypted — at the empty floor, so read as unconfigured",
                    "probable"]
        out.append(table(
            "Stream definitions",
            ["Stream", "Bytes", "What can be read", "Status"],
            [_row(s) for s in d["streams"]]))
        out.append(note(
            "A stream's size is the only field here that separates a configured "
            "stream from an absent one: the archive marks every stream selected, "
            "and the .xc1 blobs are encrypted under a fixed vendor key. Nothing "
            "in this repo can read one, and nothing needs to in order to tell "
            "that one of them is full."))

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
