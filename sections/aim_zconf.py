"""AiM RaceStudio archive -> sections. Everything here parses from the XML
side of the zip; judgement (a constant-zero trigger meaning an output can
never turn on) stays in the M3's audit, which is a car tool, not a default."""
import re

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

    # What is WIRED to the device, which is the input-side counterpart of the
    # PDM page's output table and the nearest thing an AiM archive supports to a
    # pinout. Ch01..Ch0n are the physical analogue inputs; everything else in the
    # logged table is the device's own - its accelerometers, its GPS, its
    # luminosity and internal temperature - and lists among them as though it
    # were wired is what makes a channel list unreadable as a device.
    #
    # NOT a pin diagram. The archive says which CHANNEL a sensor is on and not
    # which pin that channel lands on: that mapping is in the device's own
    # documentation, which this repo does not hold. The M3's pin numbers come
    # from a harness drawing transcribed by hand into cars/m3/data/pdm32.json,
    # not from its .zconf2, and the same page here would need the same document.
    ins = [c for c in d["logged"] if re.fullmatch(r"Ch\d+", c["short"] or "")]
    if ins:
        # An alarm names its channel by the catalog's spelling and the channel
        # table uses the firmware's - "Fuel Pressure" against "Fuel_Pressure" -
        # so they are matched on a normalised form rather than exactly.
        def key(s):
            return re.sub(r"[^a-z0-9]", "", (s or "").lower())
        watched = {}
        for al in d["alarms"]:
            seen = watched.setdefault(key(al["channel"]), [])
            # A channel commonly carries several alarms with ONE condition — a
            # message and an LED on the same trigger — and printing it twice
            # reads as two different thresholds.
            if al["condition"] not in seen:
                seen.append(al["condition"])
        out.append(table(
            "Analogue inputs — what is wired to this device",
            ["Input", "Sensor", "Unit", "Rate", "Alarm on it"],
            [[c["short"], c["name"], c["unit"] or "—",
              f'{c["hz"]:g} Hz' if c["hz"] else "—",
              " · ".join(watched.get(key(c["name"]), [])) or "none"]
             for c in ins]))
        internal = [c for c in d["logged"] if c not in ins]
        if internal:
            out.append(note(
                f"{len(ins)} wired input(s). The other {len(internal)} logged "
                f"channels are the device's own — inertial, GPS, luminosity, "
                f"logger temperature — and are not wired to anything. Which PIN "
                f"each input lands on is not in the archive: it says the channel, "
                f"and the pin is a fact about the hardware. "
                f"An alarm's threshold is in the unit the device STORES, not the "
                f"one it displays: 2.06842 against a channel shown in psi is "
                f"2.06842 bar, which is 30.0 psi. That mismatch is not a fault "
                f"here — it is the evidence that settled what an .xrk stores, "
                f"from a second file by a different code path."))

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
