"""Haltech NSP table exports (.nsptables + text) -> sections.

Each table drawn whole, in NSP's own orientation (first row on screen first),
with the axes the manifest records and where they were read. Values are as
copied out of NSP; nothing is interpolated or judged.
"""
import json
import pathlib

from parsers.haltech_nsp import pin_assignments
from . import kv, table, note


def _num(v):
    return f"{v:g}"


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
    out += _pages(d.get("functions"))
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
