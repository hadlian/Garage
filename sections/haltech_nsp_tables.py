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


def _connectors(fx, path, device):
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
    if fx is None:
        blank = "no F4 list"
    elif unread or not fx["complete"]:
        blank = "not known yet"
    else:
        blank = "not used by this map"
    out = [note(f'Connector pinout - {sheet["device"]}. {sheet["source"]}'),
           note(sheet["caveat"], tone="w")] if sheet.get("caveat") else \
          [note(f'Connector pinout - {sheet["device"]}. {sheet["source"]}')]
    for con in sheet["connectors"]:
        rows = []
        for p in con["pins"]:
            used = claims.get(p["function"].casefold())
            rows.append([p["pin"], p.get("wire", ""), p["function"],
                         ", ".join(used) if used else blank, p.get("note", "")])
        out.append(table(con["title"], ["Pin", "Wire", "Function", "This car", "Note"],
                         rows, note=con.get("sub", "")))
    for line in sheet.get("not_wired_here", []):
        out.append(note(line))
    return out


def _functions(fx):
    """What the map has switched on (NSP's F4 list) - first, because the
    pins and tables are read against it."""
    if fx is None:
        return [note("No F4 function list in this manifest, so nothing here says "
                     "what the map has switched on. Transcribe NSP's Enable/Disable "
                     "Functions list first (see parsers/haltech_nsp.py).", tone="w")]
    rows = [[n, "enabled", fx["pins"].get(n) or "page not read yet"]
            for n in fx["enabled"]]
    rows += [[n, "flagged (red in NSP)", ""] for n in fx["flagged"]]
    out = [table("Functions switched on in NSP (F4)",
                 ["Function", "State", "Pin, from its NSP page"], rows,
                 note=f'{len(fx["enabled"])} enabled, {len(fx["flagged"])} flagged, '
                      f'{len(fx["off"])} off, of {fx["count"]} seen. Source: {fx["source"]}')]
    if not fx["complete"]:
        out.append(note("The F4 list has not been seen in full, so this is not every "
                        "function the map has on. Not seen yet: " + fx["not_seen"],
                        tone="w"))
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
    out += _connectors(d.get("functions"), path, device)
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
