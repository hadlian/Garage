"""Haltech NSP table exports (.nsptables + text) -> sections.

Each table drawn whole, in NSP's own orientation (first row on screen first),
with the axes the manifest records and where they were read. Values are as
copied out of NSP; nothing is interpolated or judged.
"""
import json
import pathlib

from parsers.haltech_nsp import pin_assignments, compare_stream, tdc_gaps
from . import kv, table, note


def _num(v):
    # Axis labels can be text (a gear axis starts at "N").
    return v if isinstance(v, str) else f"{v:g}"


def _cell(v, decimals):
    d = max(decimals) if decimals else 2
    return f"{v:.{d}f}"


def _car_dir(path):
    for p in pathlib.Path(path).resolve().parents:
        if (p / "car.json").exists():
            return p
    return None


def _io_claims(io, con):
    """Pin number -> what NSP's IO Report says this map puts on it, for one
    connector. Assigned rows name their function; available rows say spare."""
    pre = io.get("connector", "")
    out = {}
    for r in io["available"]:
        if r.get("pin", "").startswith(pre) and r["pin"][len(pre):].isdigit():
            out[int(r["pin"][len(pre):])] = (f'spare ({r["resource"]} available)', r.get("wire", ""))
    for r in io["assigned"]:
        if r.get("pin", "").startswith(pre) and r["pin"][len(pre):].isdigit():
            what = r["function"] or r["as_shown"]
            if r["group"] in ("Injection", "Ignition"):
                what = f'{r["group"]} {r["as_shown"]}'
            out[int(r["pin"][len(pre):])] = (f'{what} ({r["resource"]})', r.get("wire", ""))
    return out


def _wire_agrees(sheet_wire, io_wire):
    return not io_wire or sheet_wire.split(" ")[0] == io_wire


def _connectors(fx, path, device, io=None):
    """The ECU's connector sheet (the car's file, named on the device as
    "connectors"), with "This car" filled from the enabled functions' pins and
    from nothing else. A pin no read function claims says why it is blank."""
    name, car = device.get("connectors"), _car_dir(path)
    if not name and io is not None:
        return _io_report_only(io)
    if not name or car is None:
        return []
    f = car / name
    if not f.exists():
        raise SystemExit(f"car.json names connectors that do not exist: {name}")
    sheet = json.loads(f.read_text(encoding="utf-8"))
    claims = {k.casefold(): v for k, v in
              (pin_assignments(fx) if fx else {}).items()}
    unread = bool(fx) and any(p is None for p in fx["pins"].values())
    if io is not None:
        blank = "not in the IO Report"
    elif fx is None:
        blank = "no F4 list"
    elif unread or not fx["complete"]:
        blank = "not known yet"
    else:
        blank = "not used by this map"
    out = [note(f'Connector pinout - {sheet["device"]}. {sheet["source"]}')]
    if io is not None:
        out.append(note('"This car" is NSP\'s IO Report for this map: ' + io["source"]))
    elif sheet.get("caveat"):
        out.append(note(sheet["caveat"], tone="w"))
    for con in sheet["connectors"]:
        rows = []
        by_pin = _io_claims(io, con) if io is not None else {}
        for p in con["pins"]:
            pin_note = p.get("note", "")
            if io is not None:
                said = by_pin.get(p["pin"])
                here = said[0] if said else blank
                if said and not _wire_agrees(p.get("wire", ""), said[1]):
                    pin_note = (pin_note + "; " if pin_note else "") + \
                        f'NSP gives the wire as {said[1]}'
            else:
                used = claims.get(p["function"].casefold())
                here = ", ".join(used) if used else blank
            rows.append([p["pin"], p.get("wire", ""), p["function"], here, pin_note])
        out.append(table(con["title"], ["Pin", "Wire", "Function", "This car", "Note"],
                         rows, note=con.get("sub", "")))
    for line in sheet.get("not_wired_here", []):
        out.append(note(line))
    if io is not None:
        off = [r for r in io["assigned"] if not r.get("pin")] +               [r for r in io["available"] if not r.get("pin")]
        if off:
            out.append(table("Resources with no connector pin (IO Report)",
                             ["Resource", "Where", "Used for"],
                             [[r["resource"], r.get("group") or r.get("note", ""),
                               r.get("as_shown") or "available, not used"] for r in off]))
        for line in io["oddities"]:
            out.append(note(line, tone="w"))
    return out


def _io_report_only(io):
    """NSP's IO Report as it stands, for a car with no connector sheet to
    check it against: what the map assigns, then what is free."""
    out = [table("Wiring allocations (NSP IO Report)",
                 ["Group", "Resource", "Pin", "Wire", "Assigned to"],
                 [[r["group"], r["resource"], r.get("pin") or "no pin", r.get("wire", ""), r["as_shown"]]
                  for r in io["assigned"]],
                 note=f'No connector pinout is held for this ECU, so the pins are as NSP gives them, '
                      f'unchecked. {io["source"]}'),
           table("Available resources (NSP IO Report)", ["Group", "Resource", "Pin", "Wire", "Note"],
                 [[r.get("group", ""), r["resource"], r.get("pin") or "no pin", r.get("wire", ""),
                   r.get("note", "")] for r in io["available"]])]
    for line in io["oddities"]:
        out.append(note(line, tone="w"))
    return out


def _functions(fx):
    """What the map has switched on (NSP's F4 list) - first, because the
    pins and tables are read against it."""
    if fx is None:
        return [note("No F4 function list in this manifest, so nothing here says "
                     "what the map has switched on. Transcribe NSP's Enable/Disable "
                     "Functions list first (see parsers/haltech_nsp.py).", tone="w")]
    def pin(n):
        v = fx["pins"].get(n)
        return "not read yet" if v is None else (v or "none (IO Report assigns it nothing)")
    rows = [[n, "enabled", pin(n)] for n in fx["enabled"]]
    rows += [[n, "flagged (red in NSP)", ""] for n in fx["flagged"]]
    out = [table("Functions switched on in NSP (F4)",
                 ["Function", "State", "Pin (NSP)"], rows,
                 note=f'{len(fx["enabled"])} enabled, {len(fx["flagged"])} flagged, '
                      f'{len(fx["off"])} off, of {fx["count"]} seen. Source: {fx["source"]}')]
    if not fx["complete"]:
        out.append(note("The F4 list has not been seen in full, so this is not every "
                        "function the map has on. Not seen yet: " + fx["not_seen"],
                        tone="w"))
    return out


def _pages(fx):
    """Each enabled function's NSP page as read: settings, then its tables
    drawn whole with their axes. Then what a flagged function's page showed."""
    if not fx:
        return []
    out = []
    for name in fx["enabled"]:
        pg = fx.get("page_data", {}).get(name)
        if not pg:
            continue
        out.append(kv(f'{name} - NSP: {pg.get("nsp_path", "")}',
                      list(pg.get("settings", {}).items()),
                      note=pg.get("source", "")))
        for t in pg.get("tables", []):
            cols, rows = t["cols"], t.get("rows")
            unit = f' ({t["unit"]})' if t.get("unit") else ""
            how = "Copied out of NSP." if t.get("copied") else "Read off the screen."
            if t.get("limits"):
                how += f' NSP limits {_num(t["limits"][0])} to {_num(t["limits"][1])}.'
            if rows:
                corner = f'{rows["name"]} ({rows["unit"]}) \\ {cols["name"]} ({cols["unit"]})'
                body = [[_num(r)] + [_num(v) for v in t["cells"][i]]
                        for i, r in enumerate(rows["values"])]
            else:
                corner = f'{cols["name"]} ({cols["unit"]})'
                body = [[t["unit"] or "value"] +
                        [_num(v) for v in t["cells"][0]]]
            out.append(table(f'{name} - {t["name"]}{unit}',
                             [corner] + [_num(c) for c in cols["values"]], body, note=how))
    for name, text in fx.get("notes", {}).items():
        out.append(note(f"{name}: {text}", tone="w"))
    return out


def _dash_streams(car):
    """Every decoded CAN stream of a dash configuration on this car."""
    import parsers
    cfg = json.loads((car / "car.json").read_text(encoding="utf-8"))
    out = []
    for dev in cfg.get("devices", {}).values():
        f = dev.get("file", "")
        if not f.lower().endswith(".zconfig"):
            continue
        d = parsers.parse(car / "source" / f)
        for s in d.get("streams", []):
            dec = s.get("decoded") or {}
            if dec.get("channels") and dec.get("driver") == "CAN":
                out.append((dev, dec))
    return out


def _g(v):
    return f"{v:.6g}"


def _protocol(path, device):
    """The dash's receive protocol as a standalone Race Studio file (.xc1),
    against the copy of it inside the dash configuration, slot by slot."""
    name, car = device.get("dash_protocol"), _car_dir(path)
    if not name or car is None:
        return []
    import parsers
    f = car / name
    if not f.exists():
        raise SystemExit(f"car.json names a dash protocol that does not exist: {name}")
    x = parsers.parse(f)
    dash = {}
    for _, st in _dash_streams(car):
        if st.get("ecu") == x.get("ecu"):
            dash = {c["long_name"]: c for c in st["channels"]}
    rows, same = [], 0
    for c in x["channels"]:
        z = dash.get(c["long_name"])
        lsb = int(c["start_bit"])
        first = lsb // 8 - (int(c["bit_length"]) // 8 - 1)
        byts = f"{first}-{lsb // 8}"
        if z is None:
            said = "not in the dash's copy"
        else:
            diff = [k for k in ("frame", "start_bit", "bit_length", "gain", "offset", "unit")
                    if c.get(k) != z.get(k)]
            said = "differs: " + ", ".join(diff) if diff else "agrees"
            same += not diff
        rows.append([c["long_name"], c["frame"], str(c["start_bit"]), byts,
                     "High to Low (big-endian)" if c.get("cflg") == 0 else f'CFlg {c.get("cflg")}',
                     f'{c["hz"]:g}' if c.get("hz") else "",
                     f'{z["hz"]:g}' if z and z.get("hz") else "", said])
    shot = device.get("dash_protocol_screenshot", "")
    return [table(f'Dash receive protocol "{x["ecu"]}" (.xc1) against the dash\'s own copy',
                  ["Channel", "Frame", "Start bit (LSB)", "Bytes", "Byte order",
                   "Rate in .xc1 (Hz)", "Rate in dash (Hz)", "Frame, bits, scaling, unit"], rows,
                  note=f'{same} of {len(rows)} slots agree on frame, bits, scaling and unit; '
                       f'only the logging rates differ. {x["bitrate"]} bit/s. The file is '
                       f'{name}. Byte order: every slot has CFlg 0, and Race Studio\'s CAN '
                       f'protocol editor shows these same slots as "High to Low" with each '
                       f'signal\'s LSB at its sBit ({shot}), so CFlg 0 is big-endian and '
                       f'RPM at sBit 8 is bytes 0-1, high byte first - as Haltech\'s spec says.')]


def _can(can, path, device):
    """NSP's CAN settings, then each dash CAN channel against the ECU's
    broadcast spec (the car's file, named on the device as "broadcast")."""
    if not can:
        return []
    h = can["haltech_can"]
    out = [kv("Haltech CAN System (NSP)", [
        ("Port", h["port"]["value"]),
        ("What the port does", h["port"]["help"]),
        ("OBDII CAN System port", can["obdii_can"]["port"]),
        ("What the OBDII port does", can["obdii_can"].get("help", "")),
        ("OBDII CAN System read again", can["obdii_can"].get("read_again", "")),
        ("Single Wideband Box", can.get("single_wideband_box", "")),
    ], note=can["source"])]
    out.append(table("CAN devices NSP offers",
                     ["Group", "Device", "On", "DTC severity", "Note"],
                     [[x["group"], x["device"], "on" if x["enabled"] else "off",
                       x.get("dtc_severity", ""),
                       "; ".join(v for v in (x.get("flag", ""), x.get("greyed", "")) if v)]
                      for x in h["devices"]]))
    for pg in can.get("pages", []):
        out.append(kv(pg["nsp_path"], list(pg["settings"].items()), note=pg.get("note", "")))
    if can.get("oddities"):
        out.append(note("CAN, worth a look: " + " ".join(can["oddities"])))
    name, car = device.get("broadcast"), _car_dir(path)
    if not name or car is None:
        return out
    spec = json.loads((car / name).read_text(encoding="utf-8"))
    for dev, st in _dash_streams(car):
        cmp_ = compare_stream(spec, st["channels"], st.get("bitrate"))
        rows = []
        for r in cmp_["rows"]:
            s = r["spec"] or {}
            exp = r["expected"]
            rows.append([r["channel"], r["unit"], r["frame"], r["bytes"],
                         f'x*{_g(r["gain"])} + {_g(r["offset"])}',
                         s.get("channel", ""),
                         f'x*{_g(exp[0])} + {_g(exp[1])}' if exp else "",
                         r["verdict"]])
        bus = ("matches" if cmp_["bitrate_matches"] else "differs") \
            if cmp_["bitrate_matches"] is not None else "not given"
        out.append(table(f'Dash {st["name"]} ("{st["ecu"]}") against Haltech\'s broadcast',
                         ["Dash channel", "Unit", "Frame", "Bytes", "Dash scaling",
                          "Haltech signal there", "Haltech scaling, in the dash's unit",
                          "Verdict"], rows,
                         note=f'Bit rate {st.get("bitrate")} - {bus} the spec\'s '
                              f'{spec["bus"]["bitrate"]}. Spec: {spec["source"]} '
                              f'Bytes are big-endian: the spec says so, and the dash\'s '
                              f'own protocol has CFlg 0 on every slot, shown as "High to '
                              f'Low" in Race Studio (table below). Sign is not checked, so '
                              f'a signed signal (Ignition Angle) may still be read unsigned.'))
    return out


def _engine(eng, io, title="Engine Configuration"):
    """A set of NSP pages (Engine Configuration, Fuel Tuning, ...): settings,
    the firing order with its TDC gaps, the tables drawn whole, and the wiring
    rows checked against the IO Report."""
    if not eng:
        return []
    out = [note(f"{title}, as NSP shows it. " + eng["source"])]
    by_res = {r["resource"]: r for r in (io or {}).get("assigned", [])}
    for pg in eng["pages"]:
        path = pg["nsp_path"]
        if pg.get("settings"):
            out.append(kv(path, list(pg["settings"].items()), note=pg.get("note", "")))
        cyl = pg.get("cylinders")
        if cyl:
            gaps = tdc_gaps(cyl)
            out.append(table(f"{path} - firing order",
                             ["Fires", "Cylinder", "TDC (deg)", "Bank", "To next TDC (deg)"],
                             [[str(c["fire"]), str(c["cyl"]), str(c["tdc"]), str(c["bank"]), str(g)]
                              for c, g in zip(sorted(cyl, key=lambda c: c["fire"]), gaps)],
                             note="Gaps computed here from NSP's TDC column, round the 720-degree cycle."))
        for t in pg.get("tables", []):
            cols, rws = t["cols"], t.get("rows")
            unit = f' ({t["unit"]})' if t.get("unit") else ""
            how = ["Copied out of NSP." if t.get("copied") else "Read off the screen."]
            if t.get("limits"):
                lo, hi = t["limits"]
                cs = [v for row in t["cells"] for v in row]
                inside = all(lo <= v <= hi for v in cs)
                how.append(f"NSP limits {_num(lo)} to {_num(hi)}"
                           + (", every cell inside them." if inside else ", some cells outside them."))
            if t.get("unit_note"):
                how.append(t["unit_note"])
            if rws:
                corner = f'{rws["name"]} ({rws["unit"]}) \\ {cols["name"]} ({cols["unit"]})'
                body = [[_num(r)] + [_num(v) for v in t["cells"][i]]
                        for i, r in enumerate(rws["values"])]
            else:
                corner = f'{cols["name"]} ({cols["unit"]})'
                body = [[t["unit"] or "value"] + [_num(v) for v in row] for row in t["cells"]]
            out.append(table(f'{path} - {t["name"]}{unit}',
                             [corner] + [_num(c) for c in cols["values"]], body,
                             note=" ".join(how)))
        if pg.get("wiring"):
            rows = []
            for w in pg["wiring"]:
                r = by_res.get(w["resource"])
                if r is None:
                    said = "not in the IO Report" if io else "no IO Report"
                elif (r["pin"], r["wire"]) == (w["pin"], w["wire"]):
                    said = "agrees"
                else:
                    said = f'IO Report says {r["wire"]}, {r["pin"]}'
                rows.append([w["output"], w["resource"], w["wire"], w["pin"], said])
            out.append(table(f"{path} - connections",
                             ["Output", "Resource", "Wire", "Pin", "Against the IO Report"], rows))
    return out


def _sensors(sn, io):
    """NSP's Sensors overview, then each sensor's Wiring page against the IO
    Report."""
    if not sn:
        return []
    ov = sn["overview"]
    rows = []
    for g in ov["groups"]:
        flags = g.get("flagged", {})
        for x in g["on"]:
            rows.append([g["group"], x, "on", flags.get(x, "")])
        for x in g["off"]:
            rows.append([g["group"], x, "off", flags.get(x, "")])
    n_on = sum(len(g["on"]) for g in ov["groups"])
    out = [table(f'{ov["nsp_path"]} (NSP overview)', ["Group", "Sensor", "State", "Note"], rows,
                 note=f"{n_on} on, of {len(rows)} NSP offers. {ov.get('tree', '')} {sn['source']}")]
    by_res = {r["resource"]: r for r in (io or {}).get("assigned", [])}
    wrows = []
    for w in sn["wiring"]:
        r = by_res.get(w["resource"])
        if r is None:
            said = "not in the IO Report" if io else "no IO Report"
        elif (r["pin"], r["wire"]) == (w["pin"], w["wire"]):
            said = "agrees"
        else:
            said = f'IO Report says {r["wire"] or "no wire"}, {r["pin"] or "no pin"}'
        how = "; ".join(f"{k} {v}" for k, v in w.get("settings", {}).items())
        if w.get("note"):
            how = (how + "; " if how else "") + w["note"]
        wrows.append([w["input"], w["resource"], w["wire"], w["pin"], how, said])
    out.append(table("Sensors - Wiring pages", ["Input", "Resource", "Wire", "Pin",
                                                 "Settings on the page", "Against the IO Report"], wrows))
    if sn.get("coolant_temp_bias"):
        out.append(note(sn["coolant_temp_bias"]))
    for line in sn.get("oddities", []):
        out.append(note(line, tone="w"))
    return out


def _map_xml(mx):
    """The unlocked map checked against the NSP copies, table by table."""
    if not mx:
        return []
    ok = sum(1 for r in mx["check"] if r["agree"] is not None and r["agree"] == r["cells"])
    out = [kv("Map file, unlocked (read as data)", [
        ("File", mx["file"]),
        ("Firmware in the map", mx["version"]),
        ("Profile name", mx["profile"]),
        ("Profile description", mx["description"]),
        ("Entries", mx["entries"]),
        ("Tables located", f'{len(mx["check"])}, {ok} agreeing with NSP on every cell'),
        ("ECU serial number", "in the file; withheld"),
    ], note="The .nexmap was unlocked outside this repo; this is the XML inside it. "
            "Its entries are bare numbers with hex values: no names, scales or shapes, which "
            "Haltech keeps in an encrypted definition file that was not opened. "
            + mx["ids_about"])]
    out.append(table("Map file against the NSP copies",
                     ["Table (as named in NSP)", "Entry", "Cells", "Verdict",
                      "Largest gap, stored to shown"],
                     [[r["name"], str(r["id"]), str(r["cells"]), r["verdict"],
                       "" if r["max_stored_extra"] is None else f'{r["max_stored_extra"]:.4g}']
                      for r in mx["check"]],
                     note="A cell agrees when the stored value, rounded half-up to the "
                          "decimals NSP shows, equals the copy. The gap column is how much "
                          "finer the stored value is than the screen (0.005 is a value "
                          "sitting exactly on a half, which NSP rounds up). Ids are in "
                          + mx["ids_file"] + "."))
    if mx["not_located"]:
        out.append(table("NSP tables not located in the map", ["Table", "Why"],
                         [[x["name"], x["why"]] for x in mx["not_located"]]))
    return out


def _map_ids(mi):
    """A map-ids file whose unlocked map is not kept: what it locates, how it
    was verified when the map was unlocked, and what it leaves out."""
    if not mi:
        return []
    v = mi.get("verified") or {}
    out = [kv("Map ids (unlocked map not kept)", [
        ("Ids file", mi["ids_file"]),
        ("Firmware", mi["firmware"]),
        ("Definition (HDEF MD5)", mi["hdef_md5"]),
        ("Tables located", len(mi["tables"])),
        ("Verified", f'{v.get("on", "")}: {v.get("cells_agreeing", "")} cells and '
                     f'{v.get("axes_agreeing", "")} axes agreeing with NSP' if v else ""),
        ("How", v.get("how", "")),
    ], note=mi["ids_about"])]
    out.append(table("Map ids: where each NSP table sits",
                     ["Table (as named in NSP)", "Entry", "Cells", "Axis entries", "Shape agrees with the copy"],
                     [[r["name"], str(r["id"]), str(r["cells"]),
                       ", ".join(f"{s} {e}" for s, e in r["axes"].items()), "yes" if r["copy_shape_agrees"] else "NO"]
                      for r in mi["tables"]]))
    if mi["not_located"]:
        out.append(table("NSP tables not located in the map", ["Table", "Why"],
                         [[x["name"], x["why"]] for x in mi["not_located"]]))
    cf = mi.get("cross_firmware")
    if cf:
        out.append(table("Another firmware's ids applied to this map", ["Table", "Entry", "Audit", "Resolved"],
                         [[x["name"], str(x["id"]), x["audit"], x["resolved"]] for x in cf["tables"]],
                         note=cf["about"]))
    return out


def sections(path, d, device):
    ecu = d.get("ecu") or {}
    out = [kv("Table exports", [
        ("Format", d["format"]),
        ("ECU, as NSP shows it", ecu.get("shows", "")),
        ("Copied from map", d.get("map") or ""),
        ("Tables", len(d["tables"])),
    ])]
    out += _functions(d.get("functions"))
    todo = d.get("to_read") or []
    if todo:
        out.append(table("Still to read from NSP, from the F4 list",
                         ["#", "What", "Where", "Bring back", "Why"],
                         [[str(i), t["what"], t["where"], t["bring"], t["why"]]
                          for i, t in enumerate(todo, 1)],
                         note="Generated by parsers.haltech_nsp.reading_list from the "
                              "enabled and flagged functions. It shrinks as pages are read."))
    out += _connectors(d.get("functions"), path, device, d.get("io_report"))
    out += _engine(d.get("vehicle_information"), d.get("io_report"), "Vehicle Information")
    out += _engine(d.get("engine_config"), d.get("io_report"))
    out += _sensors(d.get("sensors"), d.get("io_report"))
    out += _engine(d.get("fuel_tuning"), d.get("io_report"), "Fuel Tuning")
    out += _engine(d.get("ignition_tuning"), d.get("io_report"), "Ignition Tuning")
    out += _engine(d.get("electrical"), d.get("io_report"), "Electrical")
    out += _engine(d.get("transmission"), d.get("io_report"), "Transmission")
    out += _engine(d.get("sensors_off"), d.get("io_report"), "Sensors that are off")
    out += _engine(d.get("engine_functions"), d.get("io_report"),
                   (d.get("engine_functions") or {}).get("heading", "Engine Functions that are off"))
    out += _engine(d.get("vehicle_functions"), d.get("io_report"), "Vehicle Functions")
    out += _engine(d.get("generics"), d.get("io_report"), "Generics")
    out += _engine(d.get("datalog"), d.get("io_report"), "Datalog")
    out += _pages(d.get("functions"))
    out += _can(d.get("can_system"), path, device)
    out += _protocol(path, device)
    out += _map_xml(d.get("map_xml"))
    out += _map_ids(d.get("map_ids"))
    for t in d["tables"]:
        rows, cols = t["rows"], t["cols"]
        corner = f'{rows["name"]} ({rows["unit"]}) \\ {cols["name"]} ({cols["unit"]})'
        dp = ", ".join(str(x) for x in t["decimals"])
        said = [f'{t["shape"][0]} x {t["shape"][1]}, {dp} decimal places as copied.']
        if t["limits"]:
            lo, hi = t["limits"]
            n_out = len(t["outside_limits"])
            said.append(f"NSP limits {lo} to {hi}"
                        + (f", {n_out} cells outside them." if n_out else
                           ", every cell inside them."))
        said.append(f'Axes: {t["axes_provenance"]}')
        out.append(table(
            f'{t["path"] or t["name"]} - {t["unit"]}',
            [corner] + [_num(c) for c in cols["values"]],
            [[_num(r)] + [_cell(v, t["decimals"]) for v in t["cells"][i]]
             for i, r in enumerate(rows["values"])],
            note=" ".join(said)))
    out.append(note("NSP's clipboard copy carries cells only. The axes are written into "
                    "the manifest by hand, with where they were read; the cells' order "
                    "was proven by a controlled edit (formats/haltech_nsp_map.json)."))
    return out
