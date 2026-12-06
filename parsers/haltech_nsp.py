#!/usr/bin/env python3
"""Haltech NSP: the map file (.nexmap) and what is read out of NSP.

ORDER, for every Haltech car: the F4 function list first (read_functions -
what the map has switched on), then the pins each enabled function's page
names (pin_assignments), then the tables. See "functions (F4)" below.

TWO FORMATS, because the first one cannot be read.

1. The .nexmap is a zip holding ONE member, `_map`, under WinZip AES
   encryption (method 99, AE-1, AES-256, deflate inside). Every calibration
   value is in that member's ciphertext. describe_nexmap() reports the envelope
   and nothing more: the member's size and the CRC-32 of its PLAINTEXT, which
   AE-1 leaves in the clear. That CRC is useful without decrypting anything —
   two maps with the same CRC and size hold the same tune, which is how a
   controlled edit that never reached the file was caught on 3 Dec 2026.

   Recovering the key from NSP was not attempted and is not this module's
   business. What would change that: Haltech documenting the container, or
   NSP gaining an export that carries what the clipboard does not.

   The M800 method (edit one cell, save, diff the file) does NOT work on this
   format. Ciphertext changes everywhere for a one-cell edit; the diff would
   locate nothing.

2. The tables come out of NSP as text: select a table's grid, Ctrl+A, Ctrl+C,
   paste into Notepad. That copy is tab-separated cells, CRLF, in the order the
   screen shows them (top row first, left column first), and nothing else —
   NO axes, no table name, no units. So a car keeps a small JSON manifest, a
   `.nsptables` file, naming each table's text file and writing down its axes
   with where they were read. parse_tables() reads the manifest and its files.

   The controlled-edit method DOES work here, at the level of the export: change
   one cell in NSP, copy again, diff_cells() the two copies. That is how the
   orientation was proven — see formats/haltech_nsp_map.json.

Nothing here knows which car it is reading, and nothing judges a tune.
"""
import hashlib
import json
import pathlib
import struct
import zipfile

#: The member every .nexmap observed holds. One map, three copies — so this is
#: an observation, not a documented name.
NEXMAP_MEMBER = "_map"

_AES_EXTRA = 0x9901
_AES_STRENGTH = {1: 128, 2: 192, 3: 256}
_METHOD = {0: "stored", 8: "deflate"}


def _sha256(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def _aes_extra(extra):
    """The WinZip AES extra field (0x9901), or None. Layout per the WinZip
    AE-x spec: u16 version (1 = AE-1, CRC kept; 2 = AE-2, CRC zeroed),
    2-byte vendor 'AE', u8 strength, u16 the real compression method."""
    i = 0
    while i + 4 <= len(extra):
        hid, size = struct.unpack_from("<HH", extra, i)
        body = extra[i + 4:i + 4 + size]
        if hid == _AES_EXTRA and size >= 7:
            version, vendor, strength, method = struct.unpack_from("<H2sBH", body)
            return {"version": f"AE-{version}",
                    "vendor": vendor.decode("ascii", "replace"),
                    "bits": _AES_STRENGTH.get(strength),
                    "inner_method": _METHOD.get(method, method)}
        i += 4 + size
    return None


def describe_nexmap(path):
    """The readable envelope of a .nexmap. No calibration value is returned:
    none can be, the member is encrypted."""
    path = pathlib.Path(path)
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
    members = []
    for i in infos:
        aes = _aes_extra(i.extra)
        members.append({
            "name": i.filename,
            "size": i.file_size,
            "compressed": i.compress_size,
            "encrypted": bool(i.flag_bits & 1),
            "aes": aes,
            # AE-1 keeps the plaintext's CRC; AE-2 writes zero. Only an AE-1
            # CRC identifies the tune.
            "plain_crc32": (f"{i.CRC:08x}"
                            if aes is None or aes["version"] == "AE-1" else None),
        })
    readable = [m["name"] for m in members if not m["encrypted"]]
    return {
        "format": "Haltech NSP map",
        "file": path.name,
        "size": path.stat().st_size,
        "sha256": _sha256(path),
        "members": members,
        "readable_members": readable,
        "calibration": "encrypted - not readable; see the .nsptables exports",
    }


def same_tune(a, b):
    """Do two .nexmap files hold the same tune? Compares the `_map` member's
    plaintext size and CRC-32 — no decryption. True/False, or None when either
    file has no AE-1 CRC to compare."""
    def key(p):
        m = next((m for m in describe_nexmap(p)["members"]
                  if m["name"] == NEXMAP_MEMBER), None)
        return None if m is None or m["plain_crc32"] is None \
            else (m["size"], m["plain_crc32"])
    ka, kb = key(a), key(b)
    return None if ka is None or kb is None else ka == kb


# ----------------------------------------------------------- functions (F4)
# READ FIRST, for every Haltech car. NSP's Enable/Disable Functions list (F4)
# is the map's own statement of what is switched on, and everything after it
# hangs off it: a function's page names the pin it uses, so the pinout's
# "This car" column is filled from enabled functions and from nothing else.
# A pin no enabled function claims is unassigned by the map; a function the
# list has not been seen far enough to cover is UNKNOWN, never off.
#
# The list cannot be copied out of NSP as text (it is a page of radio
# buttons), so it is transcribed into a JSON file per car and this reader is
# strict about it rather than trusting the transcription.

#: How NSP draws a function in the F4 list. "flagged" is the red, half-filled
#: button; NSP's meaning for it is not established in this repo - see
#: formats/haltech_nsp_map.json.
FUNCTION_STATES = ("enabled", "off", "flagged")


def read_functions(path):
    """A car's transcribed F4 list. Returns enabled / flagged / off names,
    the pins any function page has been read for, and how much of the list
    has been seen. Refuses a duplicate name, an unknown state, a pin on a
    function that is not enabled, or a list that claims to be complete while
    naming what it has not seen."""
    path = pathlib.Path(path)
    d = json.loads(path.read_text(encoding="utf-8-sig"))
    if d.get("format") != "haltech_nsp_functions":
        raise ValueError(f"{path.name}: not a haltech_nsp_functions list")
    entries = [f for col in d["columns"].values() for f in col]
    seen = set()
    for f in entries:
        if f["name"] in seen:
            raise ValueError(f"{path.name}: {f['name']!r} listed twice")
        seen.add(f["name"])
        if f["state"] not in FUNCTION_STATES:
            raise ValueError(f"{path.name}: {f['name']!r} has state {f['state']!r}; "
                             f"expected one of {FUNCTION_STATES}")
        if f.get("pin") and f["state"] != "enabled":
            raise ValueError(f"{path.name}: {f['name']!r} names pin {f['pin']!r} "
                             f"but is {f['state']}")
    cov = d.get("coverage") or {}
    if cov.get("complete") and cov.get("not_seen"):
        raise ValueError(f"{path.name}: marked complete but names a part not seen")
    by_state = {s: [f["name"] for f in entries if f["state"] == s]
                for s in FUNCTION_STATES}
    enabled = [f for f in entries if f["state"] == "enabled"]
    return {
        "file": path.name,
        "sha256": _sha256(path),
        "source": d.get("source", ""),
        "complete": bool(cov.get("complete")),
        "not_seen": cov.get("not_seen", ""),
        "count": len(entries),
        "enabled": by_state["enabled"],
        "flagged": by_state["flagged"],
        "off": by_state["off"],
        # function -> the pin its page names; None until that page is read,
        # "" once a complete wiring source shows it has none
        "pins": {f["name"]: f.get("pin") for f in enabled},
        # enabled functions whose own settings page has been transcribed
        "pages": [f["name"] for f in enabled if f.get("page")],
        # the pages themselves: settings as NSP shows them, and any tables
        "page_data": {f["name"]: f["page"] for f in enabled if f.get("page")},
        # what a flagged function's page was seen to say
        "notes": {f["name"]: f["page_note"] for f in entries if f.get("page_note")},
    }


def read_io_report(path):
    """NSP's IO Report (Setup > IO Report): every resource, its pin and wire,
    and what the map assigns to it. Refuses a pin given twice among the
    assigned rows, or a row naming no resource."""
    path = pathlib.Path(path)
    d = json.loads(path.read_text(encoding="utf-8-sig"))
    if d.get("format") != "haltech_nsp_io_report":
        raise ValueError(f"{path.name}: not a haltech_nsp_io_report")
    seen = {}
    for r in d["assigned"]:
        if not r.get("resource"):
            raise ValueError(f"{path.name}: an assigned row names no resource")
        if r.get("pin"):
            if r["pin"] in seen:
                raise ValueError(f"{path.name}: pin {r['pin']} assigned twice "
                                 f"({seen[r['pin']]}, {r['resource']})")
            seen[r["pin"]] = r["resource"]
    return {
        "file": path.name,
        "sha256": _sha256(path),
        "source": d.get("source", ""),
        "connector": d.get("connector", ""),
        "assigned": d["assigned"],
        "available": d.get("available", []),
        "oddities": d.get("oddities", []),
    }


def apply_io_report(functions, io):
    """Fill the F4 functions' pins from the IO Report, which lists every
    allocation at once. A function the report assigns must be enabled in F4
    (refused otherwise: the two sources disagree). An enabled function the
    report assigns nothing to gets "" - read, and no pin - not None."""
    if functions is None or io is None:
        return functions
    by_fn = {}
    for r in io["assigned"]:
        fn = r.get("function")
        if not fn:
            continue
        if fn not in functions["pins"]:
            raise ValueError(f"{io['file']}: assigns {r['resource']} to {fn!r}, "
                             f"which F4 does not show enabled")
        by_fn[fn] = (f"{r['pin']} ({r['resource']})" if r.get("pin")
                     else f"{r['resource']}, no ECU pin ({r['group']})")
    for fn, pin in list(functions["pins"].items()):
        if pin is None:
            functions["pins"][fn] = by_fn.get(fn, "")
    return functions


def read_engine_config(path):
    """NSP's Engine Configuration pages as transcribed: each page's settings,
    its tables (cells, axes) and its wiring rows, plus the firing order."""
    path = pathlib.Path(path)
    d = json.loads(path.read_text(encoding="utf-8-sig"))
    if d.get("format") != "haltech_nsp_engine_config":
        raise ValueError(f"{path.name}: not a haltech_nsp_engine_config")
    for pg in d["pages"]:
        for t in pg.get("tables", []):
            n = len(t["cols"]["values"])
            rows = len(t["rows"]["values"]) if t.get("rows") else 1
            if len(t["cells"]) != rows or any(len(r) != n for r in t["cells"]):
                raise ValueError(f'{path.name}: {t["name"]} cells do not match its axes')
    return {"file": path.name, "sha256": _sha256(path), **d}


def read_sensors(path):
    """NSP's Sensors overview (every sensor, on or off, by group) and each
    enabled sensor's Wiring page, as transcribed. A sensor listed both on and
    off, or twice, is refused."""
    path = pathlib.Path(path)
    d = json.loads(path.read_text(encoding="utf-8-sig"))
    if d.get("format") != "haltech_nsp_sensors":
        raise ValueError(f"{path.name}: not a haltech_nsp_sensors")
    seen = []
    for g in d["overview"]["groups"]:
        seen += g["on"] + g["off"]
    dup = sorted({x for x in seen if seen.count(x) > 1})
    if dup:
        raise ValueError(f"{path.name}: listed more than once: {', '.join(dup)}")
    return {"file": path.name, "sha256": _sha256(path), **d}


def tdc_gaps(cylinders):
    """Degrees from each cylinder's TDC to the next in firing order, the last
    wrapping round the 720-degree cycle."""
    t = [c["tdc"] for c in sorted(cylinders, key=lambda c: c["fire"])]
    return [(t[(i + 1) % len(t)] - t[i]) % 720 for i in range(len(t))]


def read_can_system(path):
    """NSP's Haltech CAN System page as transcribed: the port and every CAN
    device NSP offers, on or off."""
    path = pathlib.Path(path)
    d = json.loads(path.read_text(encoding="utf-8-sig"))
    if d.get("format") != "haltech_nsp_can_system":
        raise ValueError(f"{path.name}: not a haltech_nsp_can_system")
    return {"file": path.name, "sha256": _sha256(path), **d}


def _to_unit(unit, gain, offset, want):
    """A linear conversion re-expressed in another unit, or None when the
    two units are not ones this knows how to relate."""
    u, w = unit.casefold(), want.casefold()
    alias = {"rpm": "rpm", "kpa": "kpa", "%": "%", "deg": "deg", "v": "v",
             "lambda": "lambda", "k": "k", "c": "c", "f": "f"}
    u, w = alias.get(u), alias.get(w)
    if u is None or w is None:
        return None
    if u == w:
        return gain, offset
    if u == "k" and w == "c":
        return gain, offset - 273.15
    if u == "k" and w == "f":
        return gain * 1.8, offset * 1.8 - 459.67
    return None


def compare_stream(spec, channels, bitrate=None):
    """A receiving device's CAN channels against the ECU's broadcast spec.

    Each enabled channel is placed by frame and byte (big-endian, AiM's start
    bit being the signal's least significant bit, so a 16-bit signal at bit
    8 is bytes 0-1), matched to the spec's signal there, and its scaling
    compared with the spec's re-expressed in the channel's own unit. Returns
    one row per channel; nothing is judged beyond the arithmetic."""
    by_pos = {(int(s["frame"], 16), s["bytes"][0]): s for s in spec["signals"]}
    rows = []
    for c in channels:
        if not c.get("enabled"):
            continue
        frame = int(str(c["frame"]), 16)
        first = (c["start_bit"] // 8) - 1 if c.get("bit_length") == 16 else None
        s = by_pos.get((frame, first))
        row = {"channel": c["name"], "unit": c["unit"], "frame": f"0x{frame:03X}",
               "bytes": f"{first}-{first + 1}" if first is not None else "?",
               "gain": c["gain"], "offset": c["offset"], "spec": None,
               "expected": None, "verdict": ""}
        if s is None:
            row["verdict"] = "no signal in the spec at this frame and byte"
        else:
            row["spec"] = s
            exp = _to_unit(s["unit"], s["gain"], s["offset"], c["unit"])
            if exp is None:
                row["verdict"] = f'units not comparable ({s["unit"]} vs {c["unit"]})'
            else:
                row["expected"] = exp
                ok = all(abs(a - b) <= 1e-6 * max(1, abs(b))
                         for a, b in zip((c["gain"], c["offset"]), exp))
                row["verdict"] = "matches" if ok else "scaling differs"
        rows.append(row)
    return {"bitrate_matches": (bitrate == spec["bus"]["bitrate"]) if bitrate else None,
            "rows": rows}


def reading_list(functions):
    """What to read next in NSP, derived from the F4 list and nothing else.

    In order: finish the F4 list if it was not seen to the bottom (anything
    past that point may be another enabled function); then every enabled
    function whose page has not been read; then every flagged function, whose
    red state NSP has to explain. Each item says where to click and what to
    bring back. In the F4 list an enabled function's name is a link to its
    page - that is how each item is reached.
    """
    if functions is None:
        return [{"what": "F4 function list", "where": "NSP: Enable/Disable Functions (F4), "
                 "Show All Functions", "bring": "screenshots of the whole list, to the bottom",
                 "why": "nothing else can be read in order until the map's functions are known"}]
    todo = []
    if not functions["complete"]:
        todo.append({"what": "rest of the F4 list",
                     "where": "NSP: F4, scroll to the bottom",
                     "bring": "screenshots of every row not yet seen",
                     "why": "not seen yet: " + (functions["not_seen"] or "the rest")})
    pages = set(functions.get("pages", []))
    for name, pin in functions["pins"].items():
        want = []
        if name not in pages:
            want.append("screenshots of its page (settings)")
        if pin is None:
            want.append("the 'Wiring' page under it in the tree (the pin it uses)")
        if want:
            todo.append({"what": name, "where": f"NSP: F4, click '{name}' (enabled, a link)",
                         "bring": " and ".join(want),
                         "why": "enabled in this map; "
                                + ("its pin fills the pinout" if pin is None
                                   else "its settings are not on the page yet")})
    for name in functions["flagged"]:
        if name in functions.get("notes", {}):
            continue
        todo.append({"what": name, "where": f"NSP: F4, '{name}' (shown red)",
                     "bring": "what NSP says about it (hover or open it), and its page",
                     "why": "flagged red; the meaning is not established"})
    return todo


def pin_assignments(functions):
    """ECU pin function (e.g. 'DPO 3', 'AVI 1') -> the enabled functions whose
    pages name it. More than one function on a pin is returned as is, not
    resolved: NSP may allow it (a switch shared by two functions) or it may be
    a transcription error, and only the page can say which."""
    out = {}
    for fn, pin in functions["pins"].items():
        if pin:
            out.setdefault(pin, []).append(fn)
    return out


# ------------------------------------------------------------- the exports

def read_cells(text):
    """NSP's clipboard copy of a table: rows of tab-separated numbers. Returns
    (cells, decimals) — cells as a list of rows of floats, decimals the set of
    decimal-place counts seen, which is the copy's resolution. Refuses a ragged
    grid or a non-numeric cell rather than guessing at it."""
    rows = [line for line in text.replace("\r\n", "\n").split("\n") if line.strip()]
    if not rows:
        raise ValueError("no cells")
    cells, decimals = [], set()
    for r, line in enumerate(rows):
        row = []
        for c, tok in enumerate(line.split("\t")):
            tok = tok.strip()
            try:
                row.append(float(tok))
            except ValueError:
                raise ValueError(f"row {r + 1}, column {c + 1}: {tok!r} is not a number "
                                 f"- an NSP grid copy is numbers only") from None
            decimals.add(len(tok.split(".")[1]) if "." in tok else 0)
        cells.append(row)
    widths = {len(r) for r in cells}
    if len(widths) != 1:
        raise ValueError(f"ragged grid: row widths {sorted(widths)}")
    return cells, decimals


def _read_table(base, t):
    f = base / t["file"]
    cells, decimals = read_cells(f.read_text(encoding="utf-8-sig"))
    rows, cols = t["rows"]["values"], t["cols"]["values"]
    if len(cells) != len(rows) or len(cells[0]) != len(cols):
        raise ValueError(
            f"{t['name']}: {f.name} is {len(cells)} x {len(cells[0])} cells but the "
            f"manifest gives {len(rows)} row and {len(cols)} column breakpoints")
    lo, hi = (t.get("limits") or (None, None))
    outside = [(rows[i], cols[j], v) for i, r in enumerate(cells)
               for j, v in enumerate(r)
               if (lo is not None and v < lo) or (hi is not None and v > hi)]
    return {
        "name": t["name"],
        "path": t.get("path", ""),
        "unit": t.get("unit", ""),
        "file": t["file"],
        "sha256": _sha256(f),
        "rows": t["rows"],
        "cols": t["cols"],
        "cells": cells,
        "shape": [len(rows), len(cols)],
        "decimals": sorted(decimals),
        "limits": list(t["limits"]) if t.get("limits") else None,
        "outside_limits": outside,
        "axes_provenance": t.get("axes_provenance", ""),
    }


def nsp_copies(d):
    """Every table copied out of NSP that this manifest holds, by name:
    the manifest's own tables, and the tables on the pages read (hidden
    pages of functions that are off included). Two different tables under
    one name are refused: the map check looks tables up by name."""
    out = {t["name"]: t["cells"] for t in d["tables"]}

    def add(t):
        if t["name"] in out and out[t["name"]] != t["cells"]:
            raise ValueError(f'two different NSP tables are named {t["name"]!r}')
        out[t["name"]] = t["cells"]
    for key in ("engine_config", "fuel_tuning", "ignition_tuning", "engine_functions", "vehicle_functions"):
        for pg in (d.get(key) or {}).get("pages", []):
            for t in pg.get("tables", []):
                add(t)
    for pg in ((d.get("functions") or {}).get("page_data") or {}).values():
        for t in pg.get("tables", []):
            add(t)
    return out


def read_map_xml(path, ids_path, d):
    """The unlocked map (read outside this repo) checked table by table
    against the NSP copies. Entries themselves are not returned."""
    from . import haltech_map_xml as hm
    m = hm.read(path)
    ids = hm.read_ids(ids_path)
    if ids["hdef_md5"].upper() != m["hdef_md5"].upper():
        raise ValueError(f"{m['file']}: firmware definition {m['hdef_md5']} is not the one "
                         f"the id list was built for ({ids['hdef_md5']})")
    return {k: v for k, v in m.items() if k != "entries"} | {
        "entries": len(m["entries"]),
        "ids_file": pathlib.Path(ids_path).name,
        "ids_about": ids["about"],
        "check": hm.compare(m, ids, nsp_copies(d)),
        "not_located": ids["not_located"],
    }


def read_map_ids(ids_path, d):
    """A map-ids file whose unlocked map is NOT kept in the repo (the FP
    Miata's: unlocked once, checked, deleted). Its cell-for-cell check was
    done then and is recorded in the file ("verified"); what can be checked
    without the map is checked here: every located table has an NSP copy of
    the same shape, and every confirmed axis sits after its own table,
    claimed once, on no other table's id."""
    from . import haltech_map_xml as hm
    ids = hm.read_ids(ids_path)
    copies = nsp_copies(d)
    rows, claims = [], {}
    for t in ids["tables"]:
        c = copies.get(t["name"])
        shape = (len(c), len(c[0])) if c else None
        rows.append({"name": t["name"], "id": t["id"], "cells": t["rows"] * t["cols"],
                     "copy_shape_agrees": shape == (t["rows"], t["cols"]),
                     "axes": {s: a["entry"] for s, a in (t.get("axis_check") or {}).items()}})
        for a in (t.get("axis_check") or {}).values():
            claims.setdefault(a["entry"], []).append(t["name"])
    table_ids = {t["id"] for t in ids["tables"]}
    return {
        "ids_file": pathlib.Path(ids_path).name,
        "ids_about": ids["about"],
        "firmware": ids["firmware"],
        "hdef_md5": ids["hdef_md5"],
        "verified": ids.get("verified"),
        "tables": rows,
        "no_copy": [r["name"] for r in rows if not r["copy_shape_agrees"]],
        "axis_before_table": [t["name"] for t in ids["tables"]
                              for a in (t.get("axis_check") or {}).values() if a["entry"] <= t["id"]],
        "axis_claimed_twice": {k: v for k, v in claims.items() if len(v) > 1},
        "axis_on_a_table_id": sorted(set(claims) & table_ids),
        "not_located": ids["not_located"],
        "cross_firmware": ids.get("cross_firmware"),
    }


def parse_tables(path):
    """A `.nsptables` manifest and every file it names. The F4 function list
    is read FIRST: what the map has switched on frames everything after it.
    A manifest without one still parses, and says so (functions is None)."""
    path = pathlib.Path(path)
    m = json.loads(path.read_text(encoding="utf-8-sig"))
    if m.get("format") != "haltech_nsp_tables":
        raise ValueError(f"{path.name}: not a haltech_nsp_tables manifest")
    functions = (read_functions(path.parent / m["functions"])
                 if m.get("functions") else None)
    io = (read_io_report(path.parent / m["io_report"])
          if m.get("io_report") else None)
    apply_io_report(functions, io)
    can = (read_can_system(path.parent / m["can_system"])
           if m.get("can_system") else None)
    eng = (read_engine_config(path.parent / m["engine_config"])
           if m.get("engine_config") else None)
    fuel = (read_engine_config(path.parent / m["fuel_tuning"])
            if m.get("fuel_tuning") else None)
    ign = (read_engine_config(path.parent / m["ignition_tuning"])
           if m.get("ignition_tuning") else None)
    elec = (read_engine_config(path.parent / m["electrical"])
            if m.get("electrical") else None)
    trans = (read_engine_config(path.parent / m["transmission"])
             if m.get("transmission") else None)
    engfn = (read_engine_config(path.parent / m["engine_functions"])
             if m.get("engine_functions") else None)
    vehicle = (read_engine_config(path.parent / m["vehicle_functions"])
               if m.get("vehicle_functions") else None)
    generics = (read_engine_config(path.parent / m["generics"])
                if m.get("generics") else None)
    datalog = (read_engine_config(path.parent / m["datalog"])
               if m.get("datalog") else None)
    vinfo = (read_engine_config(path.parent / m["vehicle_information"])
             if m.get("vehicle_information") else None)
    sensors = (read_sensors(path.parent / m["sensors"])
               if m.get("sensors") else None)
    sensors_off = (read_engine_config(path.parent / m["sensors_off"])
                   if m.get("sensors_off") else None)
    tables = [_read_table(path.parent, t) for t in m.get("tables", [])]
    out = {
        "format": "Haltech NSP table exports",
        "file": path.name,
        "ecu": m.get("ecu"),
        "map": m.get("map"),
        "functions": functions,
        "io_report": io,
        "can_system": can,
        "engine_config": eng,
        "sensors": sensors,
        "sensors_off": sensors_off,
        "fuel_tuning": fuel,
        "ignition_tuning": ign,
        "electrical": elec,
        "transmission": trans,
        "engine_functions": engfn,
        "vehicle_functions": vehicle,
        "generics": generics,
        "datalog": datalog,
        "vehicle_information": vinfo,
        # what the F4 list says to read next, in order (reading_list)
        "to_read": reading_list(functions),
        "tables": tables,
    }
    out["map_xml"] = (read_map_xml(path.parent / m["map_xml"], path.parent / m["map_ids"], out)
                      if m.get("map_xml") else None)
    # an ids file whose map is not kept: checked by shape and layout only
    out["map_ids"] = (read_map_ids(path.parent / m["map_ids"], out)
                      if m.get("map_ids") and not m.get("map_xml") else None)
    return out


def cell(table, row, col):
    """A table's value at exact breakpoints (no interpolation)."""
    i = table["rows"]["values"].index(row)
    j = table["cols"]["values"].index(col)
    return table["cells"][i][j]


def diff_cells(a, b, rows=None, cols=None):
    """Cells that differ between two copies of the same table: the controlled
    edit's readout. a, b are cell grids (read_cells()[0]); rows/cols, when
    given, label the result with breakpoints instead of indices."""
    if len(a) != len(b) or {len(r) for r in a} != {len(r) for r in b}:
        raise ValueError("the two copies are not the same shape")
    out = []
    for i, (ra, rb) in enumerate(zip(a, b)):
        for j, (va, vb) in enumerate(zip(ra, rb)):
            if va != vb:
                out.append((rows[i] if rows else i, cols[j] if cols else j, va, vb))
    return out


if __name__ == "__main__":
    import sys
    for p in sys.argv[1:]:
        p = pathlib.Path(p)
        if p.suffix.lower() == ".nexmap":
            print(json.dumps(describe_nexmap(p), indent=1))
        else:
            d = parse_tables(p)
            print(f"to read in NSP ({len(d['to_read'])}):")
            for i, t in enumerate(d["to_read"], 1):
                print(f"  {i}. {t['what']} - {t['where']} - bring {t['bring']}")
            for t in d["tables"]:
                print(f"{t['name']}: {t['shape'][0]} x {t['shape'][1]} {t['unit']}, "
                      f"{t['decimals']} dp, {len(t['outside_limits'])} outside limits")
