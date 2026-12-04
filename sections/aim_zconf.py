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

    # The stream definitions. Every one of these is now READ rather than
    # weighed: a SmartyCam stream is plaintext XML, and an .xc1 decrypts (see
    # parsers/aim_xc1.py), so both come back confirmed and the three-way
    # confidence vocabulary this table used to need is gone with the guesswork.
    #
    # It is here because leaving it out is what cost this repo a retraction. The
    # features list marks every stream selected, empty ones included, so a page
    # built from that alone says nothing — and this dash's CAN1V2 stream is
    # 233,236 bytes where its empty neighbours are 1,188. That difference was
    # readable all along, and "there is no ECU on this car" was published anyway.
    # The size test that replaced it was right on every stream in both archives
    # and is kept below as a cross-check, which is the honest way to retire a
    # heuristic: check it against the thing that replaced it, and say so.
    if d.get("streams"):
        def _row(s):
            dec = s.get("decoded")
            if dec is not None:
                what = (f'{dec["ecu"]} — {dec["enabled"]} of '
                        f'{len(dec["channels"])} channels enabled'
                        if dec["configured"] else "decrypted — nothing configured")
                return [s["name"], f'{s["bytes"]:,}', what, "confirmed"]
            if s.get("error"):
                return [s["name"], f'{s["bytes"]:,}',
                        f'could not decode — {s["error"]}', "unread"]
            if s["readable"]:
                return [s["name"], f'{s["bytes"]:,}', "plain XML, read", "confirmed"]
            return [s["name"], f'{s["bytes"]:,}', "not read", "unread"]

        out.append(table(
            "Stream definitions",
            ["Stream", "Bytes", "What it holds", "Status"],
            [_row(s) for s in d["streams"]]))
        # The size heuristic this table used to rely on is now a cross-check
        # rather than the answer, and saying so is the point: it agreed with
        # the decode on every stream in both archives here, which is the only
        # reason it was safe to publish before.
        sized = [s for s in d["streams"] if s.get("decoded") is not None]
        if sized:
            agree = sum(1 for s in sized
                        if s["looks_loaded"] == s["decoded"]["configured"])
            out.append(note(
                f'The .xc1 streams are decrypted and read — see '
                f'parsers/aim_xc1.py. Until 24 Aug 2026 this table could only '
                f'compare their SIZE against an empty-file floor and call a '
                f'loaded stream a candidate, because the format was recorded '
                f'here as unreadable. It is not: the container is a plaintext '
                f'length followed by AES-128-ECB under a fixed vendor key. '
                f'The old heuristic agreed with the decode on {agree} of '
                f'{len(sized)} streams, which is why what it published was '
                f'right and still worth replacing — a stream now says what it '
                f'carries rather than how big it is.'))

    # What each received stream actually carries: the CAN frame and bit
    # position per channel, which is the thing the encrypted file was holding.
    for s in d.get("streams", []):
        dec = s.get("decoded")
        if not dec or not dec["configured"]:
            continue
        live = [c for c in dec["channels"] if c["enabled"]]
        out.append(table(
            f'Received CAN — {s["name"]} ({dec["ecu"]})',
            ["ID", "Channel", "Unit", "Frame", "Start bit", "Bits", "Scale"],
            [[c["id"], c["long_name"] or c["name"], c["unit"] or "—",
              c["frame"], c["start_bit"], c["bit_length"],
              _scale(c)] for c in live],
            note=f'{dec["enabled"]} of {len(dec["channels"])} channels '
                 f'enabled at {dec["bitrate"]:,} bit/s'
                 f'{", 120R terminated" if dec["terminated"] else ""}'
                 f'{", silent" if dec["silent"] else ""}. Scale is applied to '
                 f'the RAW CAN value and gives the unit in this table, which '
                 f'is not necessarily the unit the device stores or displays.'))

    # Expansion modules and what each one's inputs carry. Only a configuration
    # that declares modules gets this; the PDM32 and the MXG declare none.
    if d["expansions"]:
        out.append(table(
            "Expansion modules — inputs as configured",
            ["Slot", "Module", "Input", "Channel"],
            [[e["slot"], e["Type"], c["short"], c["name"]]
             for e in d["expansions"]
             for c in sorted(e["channels"], key=lambda c: c["index"])]
            + [[e["slot"], e["Type"], "—", "no channels of its own"]
               for e in d["expansions"] if not e["channels"]],
            note="Read from each module's own channel file. A name that is the "
                 "module's default (0Ch02, 0K8_Btn_3, 0E08_Ch04) is an input "
                 "nothing has been configured on. Which PIN each input lands on "
                 "is in AiM's technical sheet for that module, not in the "
                 "archive."))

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
            "CAN transmitted",
            ["Feature", "ID", "DLC", "Start bit", "Length", "Channel", "Unit",
             "Scaling (.cff)", "Rate (Hz)", "CFlg", "State"],
            [[t["feature"], t["id"], t["dlc"], t["start_bit"], t["length"],
              t.get("channel", ""), t.get("unit", ""), _tx_scale(t),
              f'{t["hz"]:g}' if t.get("hz") else "", t.get("cflg") or "",
              _tx_state(t)] for t in can["transmitted"]],
            note="Channel and unit from the stream's .ss.xml; scaling and rate from the "
                 "firmware-side .cff, which holds only what is sent. Scaling converts the "
                 "dash's internal value to the unit shown (bar to psi is x14.5038, C to F is "
                 "x1.8 + 32); the resolution of the 16-bit raw value (dataFormatToTx) is not "
                 "decoded. Start bit is AiM's sBit, the signal's LSB. CFlg is the byte-order/"
                 "format flag: 0 is big-endian (proven where a car's own Race Studio "
                 "screenshot shows it as 'High to Low'); other values are not established."))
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


def _tx_scale(t):
    """A transmitted slot's .cff scaling, as x*mult + offs."""
    if t.get("mult") is None:
        return ""
    o = t["offs"] or 0
    return f'x*{t["mult"]:g}' + (f' + {o:g}' if o else "")


def _tx_state(t):
    if t.get("sent"):
        return "sent"
    return "slot off, not sent" if not t.get("enabled", True) else "not in the .cff, not sent"


def _scale(c):
    """gain/offset as a readable expression, or the raw points where the pair
    is not the two AiM normally stores."""
    if c["gain"] is None:
        return " · ".join(f'{p["input"]}→{p["output"]}' for p in c["points"]) or "—"
    g = f'raw × {c["gain"]:g}'
    off = c["offset"] or 0
    return g if not off else f'{g} {"+" if off > 0 else "−"} {abs(off):g}'
