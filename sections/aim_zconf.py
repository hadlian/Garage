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

    # Status variables and math channels, from the MathChannels feature's slot
    # list joined back to the channel catalog. The keypad's own slots (K01…,
    # and the renamed ones) are left to the keypad section below rather than
    # printed twice.
    math = d.get("math") or {}
    if math:
        sv = [c for c in math["channels"] if c["status_var"] and not c["keypad"]]
        mc = [c for c in math["channels"] if not c["status_var"]]
        kp_n = sum(1 for c in math["channels"] if c["keypad"])

        # A partial decode's raw postfix can run to hundreds of characters
        # (the keypad colour bitfields read eight channels each). The fact a
        # reader needs from such a row is WHAT it reads, which sources()
        # extracts without linearising anything, so that is what is shown —
        # the full expression stays in the parsed data.
        def trig(c):
            if c["trigger_kind"] != "partial":
                return c["trigger"]
            src = ", ".join(c["sources"]) or "no channels"
            return f"not linearised — reads {src}"

        if sv:
            out.append(table(
                "Status variables",
                ["Name", "Trigger", "Decode"],
                [[c["name"], trig(c), c["trigger_kind"]] for c in sv],
                note="A trigger marked partial contains latch or state "
                     "machinery the decoder deliberately does not linearise; "
                     "it is shown as the channels it reads, never guessed at."
                     + (f" {kp_n} keypad slot(s) are in the keypad section, "
                        f"not repeated here." if kp_n else "")))
        if mc:
            out.append(table(
                "Math channels",
                ["Name", "Kind", "Definition", "Decode"],
                [[c["name"], c["kind"], trig(c), c["trigger_kind"]]
                 for c in mc]))
        if not math["channels"]:
            out.append(note(
                f"No math channels and no status variables are configured: "
                f"the MathChannels feature is an empty scaffold "
                f"({math['unconfigured']} slot(s) with no channel behind "
                f"them)."))

    sh = d.get("shift") or {}
    if sh.get("lists"):
        out.append(table(
            "Shift lights",
            ["List", "LED", "On at", "Colour"],
            [[lst["kind"], led["led"], f'{led["on"]:g}', led["colour"]]
             for lst in sh["lists"] for led in lst["leds"]],
            note=f'Driven by {sh["rpm_channel"] or "?"}; '
                 f'{sh["lists_used"]} of {sh["lists_available"]} lists in '
                 f'use. Thresholds are as stored; the LED colour is the '
                 f'configured RGB.'))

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
    if can.get("outputs"):
        out.append(table(
            "CAN output streams",
            ["Feature", "Name", "Saved", "Bitrate", "120R", "Frames"],
            [[o["feature"], o["name"] or "—", o["date"], o["bitrate"],
              "yes" if o["r120"] else "no", o["frames"]]
             for o in can["outputs"]],
            note="Every stream whose file is a can_output_cli document, "
                 "found by its root tag rather than its filename — matching "
                 "on the name is how the CanO_S3S_Build (SmartyCam 3) output "
                 "went missing from this table. A stream with 0 frames "
                 "declares a bus and no custom frames of its own."))

    sc = d.get("smartycam") or {}
    if sc.get("functions"):
        out.append(table(
            "SmartyCam stream",
            ["Slot", "Function", "Channel"],
            [[s["slot"], s["function"], s["channel"] or "— not set —"]
             for s in sc["functions"]],
            note=f'{sc["mapped"]} of {sc["slots"]} overlay functions have a '
                 f'channel behind them.'))

    kp = d["keypad"]
    if kp["functions"]:
        out.append(table(
            "Keypad functions", ["Function", "References", "Consumed"],
            [[k["name"], k["refs"], "yes" if k["used"] else "NO — label only"]
             for k in kp["functions"]],
            note=f"A renamed button at the {kp['baseline_refs']}-reference "
                 "baseline has a label on the keypad and no consumer behind it."))

    par = d.get("parameters") or {}
    if par.get("settings") or par.get("events"):
        items = [(f"Trigger: {e['name'] or 'event'}", e["condition"])
                 for e in par.get("events", [])]
        items += sorted(par.get("settings", {}).items())
        out.append(kv(
            "Parameters", items,
            note="Settings are reported under the file's own property names "
                 "and as stored — nothing here states their units, so "
                 "nothing converts them. A trigger row is a decoded "
                 "condition tree, the same machinery as an alarm's."))

    if d["pages"]:
        out.append(table(
            "Display pages", ["Page", "Size", "Fields"],
            [[p["name"] or p["source"], p["size"],
              ", ".join(f["channel"] for f in p["fields"])] for p in d["pages"]]))
    return out
