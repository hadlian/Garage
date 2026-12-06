"""Haltech map, unlocked: the XML inside a .nexmap, read as data.

The .nexmap is a password-protected zip. Unlocking it is done OUTSIDE this
repo (Harry's nexmap-decoder folder); nothing here holds Haltech's password
or opens a .nexmap. What arrives here is the inner `_map` document:

    <Template>
      <MetaData> firmware version, profile name, ECU serial, HDEF_MD5 ... </MetaData>
      <Data> <G id="N" attrId="0">HEX</G> ... </Data>
    </Template>

The entries carry no names, scales or shapes; Haltech keeps those in an
encrypted definition file (.hdef) that is NOT opened. So a table is only
named here when a list of ids (the car's data file) says where it sits, and
that list was built by matching tables already copied out of NSP.

The ECU serial number is in the metadata. It is read so that it can be
withheld: it is never returned.
"""
import hashlib
import json
import pathlib
import re
import struct
from decimal import Decimal, ROUND_HALF_UP

_G = re.compile(r'<G id="(\d+)" attrId="(\d+)">([0-9A-Fa-f]*)</G>')
_M = re.compile(r"<(\w+)(?: [^>]*)?>([0-9A-Fa-f]*)</\1>")
WITHHELD = {"SerialNumber"}


def _text(hexs):
    return bytes.fromhex(hexs).split(b"\0", 1)[0].decode("latin-1")


def read(path):
    """The unlocked map: its metadata (serial withheld) and every entry."""
    path = pathlib.Path(path)
    raw = path.read_bytes()
    t = raw.decode("utf-8-sig")
    if "<Template>" not in t[:200] or "<Data>" not in t:
        raise ValueError(f"{path.name}: not an unlocked Haltech map (<Template> ... <Data>)")
    head = t[:t.find("<Data>")]
    meta = {k: v for k, v in _M.findall(head) if k not in WITHHELD}
    entries = {}
    for i, a, h in _G.findall(t):
        key = (int(i), int(a))
        if key in entries:
            raise ValueError(f"{path.name}: entry {i}/{a} appears twice")
        entries[key] = bytes.fromhex(h)
    return {
        "file": path.name,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "version": _text(meta["Version"]) if "Version" in meta else "",
        "profile": _text(meta["ProfileName"]) if "ProfileName" in meta else "",
        "description": _text(meta["ProfileDescription"]) if "ProfileDescription" in meta else "",
        "hdef_md5": meta.get("HDEF_MD5", ""),
        "protected": meta.get("IsProtected") not in (None, "00"),
        "serial_withheld": True,
        "entries": entries,
    }


# How a stored cell becomes the value NSP shows, after divide_by. One table,
# shared with parsers/haltech_map_locator.py, so the locator only ever finds a
# table in a form this reader can read back.
CONVERT = {
    None: lambda v: v,
    "kPa gauge to psi": lambda v: v / 6.89476,
    "per kPa to per psi": lambda v: v * 6.89476,
    # Fuel Flow Rate tuning (Elite 1000 fw 3.01.2, the FP Miata): NSP shows
    # Base Fuel, Fuel Cranking and the transient enrichment rate in US gal/hr,
    # each the stored value times 600/3785.411784, i.e. read as cc/min x10
    # (one US gallon is 3785.411784 cc). Proven on every cell of those copies;
    # that the stored unit is cc/min is the arithmetic's reading, not Haltech's word.
    "x10 cc/min to US gal/hr": lambda v: v * 600 / 3785.411784,
    # Oil Pressure Minimum (FP Miata): stored kPa absolute x10, shown in psi
    # gauge against 101.3 kPa, not 101.325: 1313 is 4.4 psi on screen, which
    # 101.325 would round to 4.3. Proven on every cell of that copy.
    "kPa absolute (101.3) to psi gauge": lambda v: (v - 101.3) / 6.89476,
}


def table(m, spec):
    """One table's cells, in NSP's orientation (first row on screen first),
    from an id-list entry: id, type, divide_by, rows, cols, row_stride,
    rows_stored, convert."""
    b = m["entries"].get((spec["id"], 0))
    if b is None:
        raise ValueError(f'entry {spec["id"]} ({spec["name"]}) is not in {m["file"]}')
    fmt, size = {"int16": ("h", 2), "int32": ("i", 4)}[spec["type"]]
    R, C, s = spec["rows"], spec["cols"], spec["row_stride"]
    if ((R - 1) * s + C) * size > len(b):
        raise ValueError(f'entry {spec["id"]} is {len(b)} bytes, too short for {spec["name"]}')
    conv = CONVERT[spec.get("convert")]
    stored = [[conv(struct.unpack_from(">" + fmt, b, (r * s + c) * size)[0] / spec["divide_by"])
               for c in range(C)] for r in range(R)]
    return stored[::-1] if spec["rows_stored"] == "reversed" else stored


def _half_up(v, n):
    return float(Decimal(repr(v)).quantize(Decimal(1).scaleb(-n), rounding=ROUND_HALF_UP))


def _decimals(v):
    s = repr(float(v))
    return 0 if s.endswith(".0") else len(s.split(".")[1])


def compare(m, ids, nsp):
    """Every located table against its NSP copy (name -> cells as copied).
    A cell agrees when the map's value, rounded half-up to the copy's
    decimals, equals the copy. Returns one row per located table."""
    out = []
    for spec in ids["tables"]:
        copy = nsp.get(spec["name"])
        cells = table(m, spec)
        if copy is None:
            out.append({"name": spec["name"], "id": spec["id"], "cells": spec["rows"] * spec["cols"],
                        "agree": None, "verdict": "no NSP copy to check against", "max_stored_extra": None})
            continue
        n = max(_decimals(v) for r in copy for v in r)
        agree = sum(_half_up(cells[i][j], n) == copy[i][j]
                    for i in range(len(copy)) for j in range(len(copy[0])))
        total = len(copy) * len(copy[0])
        # how much finer the map is than the screen: largest |stored - shown|
        extra = max(abs(cells[i][j] - copy[i][j])
                    for i in range(len(copy)) for j in range(len(copy[0])))
        out.append({"name": spec["name"], "id": spec["id"], "cells": total, "agree": agree,
                    "verdict": "every cell agrees" if agree == total else f"{total - agree} cells differ",
                    "max_stored_extra": extra})
    return out


def read_ids(path):
    d = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    seen = [t["id"] for t in d["tables"]]
    if len(seen) != len(set(seen)):
        raise ValueError(f"{pathlib.Path(path).name}: an id is listed twice")
    return d
