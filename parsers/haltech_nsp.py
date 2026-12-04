#!/usr/bin/env python3
"""Haltech NSP: the map file (.nexmap) and the tables copied out of NSP.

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


def parse_tables(path):
    """A `.nsptables` manifest and every table file it names."""
    path = pathlib.Path(path)
    m = json.loads(path.read_text(encoding="utf-8-sig"))
    if m.get("format") != "haltech_nsp_tables":
        raise ValueError(f"{path.name}: not a haltech_nsp_tables manifest")
    tables = [_read_table(path.parent, t) for t in m.get("tables", [])]
    return {
        "format": "Haltech NSP table exports",
        "file": path.name,
        "ecu": m.get("ecu"),
        "map": m.get("map"),
        "tables": tables,
    }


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
            for t in d["tables"]:
                print(f"{t['name']}: {t['shape'][0]} x {t['shape'][1]} {t['unit']}, "
                      f"{t['decimals']} dp, {len(t['outside_limits'])} outside limits")
