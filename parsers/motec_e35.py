#!/usr/bin/env python3
"""MoTeC M800 calibration (.e35), ECU Manager 3.5.

Undocumented binary, fixed 72 KB, and it carries no field names at all — not one
channel, sensor or output name as text. Everything known about it was won by
controlled edit: change one setting in ECU Manager, Save As, diff. The offsets
and the evidence are in formats/e35_map.json.

Channel names are resolved against MoTeC's master list, committed as
formats/m800_channels.json, and are only trustworthy to id 26 — past the
furthest validated anchor that list and ECU Manager's internal table stop
agreeing. Do not extend it without a new anchor.
"""
import json, pathlib, re, struct

from .binary import ascii_runs, cstr

FORMATS = pathlib.Path(__file__).parents[1] / "formats"


EMPTY = 0x7FFF

# Reference data, committed rather than read from a MoTeC install. See
# formats/m800_channels.json for how it was derived and why names stop where they do.
CHANNELS_JSON = FORMATS / "m800_channels.json"
_CH = (json.loads(CHANNELS_JSON.read_text(encoding="utf-8"))
       if CHANNELS_JSON.exists() else {})
# Names are published only up to ANCHOR_MAX: past the furthest validated anchor
# the dash master list and ECU Manager's internal table stop agreeing.
ANCHOR_MAX = _CH.get("anchor_max", 26)
ANCHORS = {int(k): v for k, v in (_CH.get("anchors") or
                                  {"1": "RPM", "3": "MAP", "4": "Air Temp",
                                   "5": "Engine Temp", "6": "Lambda 1",
                                   "26": "Bat V"}).items()}


def parse_master_chl(path=None):
    """id -> channel name, from the committed reference derived from master.chl."""
    return {int(k): v for k, v in (_CH.get("names") or {}).items()}


DSET_BASE, DSET_COUNT, DSET_LEN = 0x3A, 8, 16


def parse_datasets(data, base=DSET_BASE, count=DSET_COUNT, size=DSET_LEN):
    """M800 custom data sets: `count` fixed sets of `size` 16-bit channel ids.

    The region is 0x3A–0x139 — 128 slots, exactly 8 x 16 — and 0x7FFF marks an
    unused slot. The structure is fixed, not sniffed, because three independent
    observations rule out reading it as one flat list:

      * a partly-filled set has its empties at the END of the set, never
        scattered (set 5 of 12_19_25test is 15/16);
      * a whole 16-slot run can be empty with populated sets on both sides of
        it, which a flat list cannot produce;
      * the same id appears in more than one set (ids 5 and 6 are in sets 0 and
        2), which a single selection list cannot contain.

    Set boundaries are what make the 2_1_25test -> 12_19_25test change legible:
    set 3 was cleared and its 16 entries re-appear as set 4. Read flat, that
    looks like a pure append; read as sets, it is a move.

    Slot 0 of set 0 holds 0 rather than 0x7FFF on both populated tunes. It is
    kept — 0 is not the empty marker here — but see the map's open question:
    whether it is channel id 0 or a "none" placeholder is not established.
    """
    sets = []
    for s in range(count):
        off = base + s * size * 2
        slots = [struct.unpack_from("<H", data, off + 2 * i)[0] for i in range(size)]
        ids = [x for x in slots if x != EMPTY]
        sets.append({"n": s, "off": off, "ids": ids,
                     "trailing_gap": ids != [x for x in slots[:len(ids)]]})
    return sets



_SIZES = {"u8": 1, "u16": 2}


def read_mapped(data, map_path=None):
    """Read every simple field the offset map locates, using the map as the spec.

    This is the map earning its keep. Its offsets, element types and counts were
    won by controlled edit and written down as documentation; here they are used
    as the reader, so a page showing "the aux table reads 05 06 09 09 0B 03"
    shows what is in the file in front of it rather than what someone typed
    after looking once. Open a different tune and the numbers follow.

    Fields whose stride is not their element size are skipped — the custom data
    sets are 8 groups of 16 at a 32-byte stride and have parse_datasets for
    exactly that reason. Skipped fields are returned with values=None rather
    than dropped, so nothing goes quiet.
    """
    spec = json.loads((pathlib.Path(map_path) if map_path else
                       FORMATS / "e35_map.json").read_text(encoding="utf-8"))
    out = {}
    for f in spec.get("fields", []):
        elem, off = f.get("element"), f.get("offset")
        rec = {"offset": off, "element": elem, "status": f.get("status"),
               "encoding": f.get("encoding"), "index_base": f.get("index_base", 0),
               "values": None}
        try:
            base = int(str(off), 16)
        except (TypeError, ValueError):
            out[f["name"]] = rec
            continue
        size = _SIZES.get(elem)
        stride = f.get("stride", size)
        count = f.get("count", 1)
        if elem == "asciiz":
            rec["values"] = [cstr(data, base, 64)]
        elif size and stride == size and base + count * size <= len(data):
            fmt = "<B" if size == 1 else "<H"
            rec["values"] = [struct.unpack_from(fmt, data, base + i * stride)[0]
                             for i in range(count)]
        out[f["name"]] = rec
    return out


def aux_function_names(map_path=None):
    """The auxiliary-output function list, in the order the stored byte indexes.

    The byte is a 1-based position in ECU Manager's list, not the function
    number — the manual's numbering (0-9 then 101-129) maps every output wrong.
    See formats/e35_map.json, encodings.aux_function.
    """
    spec = json.loads((pathlib.Path(map_path) if map_path else
                       FORMATS / "e35_map.json").read_text(encoding="utf-8"))
    enc = (spec.get("encodings") or {}).get("aux_function") or {}
    return enc.get("order") or []


def parse_ecu(path, tunes_dir=None):
    data, runs = ascii_runs(path, 4)
    name = next((s for o, s in runs if 0x2c00 < o < 0x2d00), "?")
    notes = [s for o, s in runs if 0x80f0 <= o < 0x8200 and any(c.isalpha() for c in s)]
    # most printable runs in this file are table data that happens to be ASCII;
    # require real lexical variety and drop the config name, shown separately
    ident = [s for o, s in runs
             if (o < 0x80f0 or o >= 0x8200)
             and re.fullmatch(r"[A-Za-z][\w ]{3,}", s)
             and len(set(s.strip())) >= 5 and s != name]
    sets = parse_datasets(data)
    chl = parse_master_chl()
    chans, n = [], 0
    for t in sets:
        for x in t["ids"]:
            n += 1
            chans.append({"n": n, "set": t["n"], "id": x,
                          "name": chl.get(x, "") if 0 < x <= ANCHOR_MAX else "",
                          "beyond": x > ANCHOR_MAX, "zero": x == 0})

    # Sibling tunes: how many channels each selects. This is what establishes the
    # region as a user-built list rather than fixed data — the factory Start.e35
    # leaves it empty. The directory is the caller's to name, because which tunes
    # are siblings is a fact about a car and not about the format.
    peers = []
    tunes_dir = pathlib.Path(tunes_dir) if tunes_dir else None
    for p in sorted(tunes_dir.glob("*.e35")) if tunes_dir and tunes_dir.is_dir() else []:
        try:
            ps = parse_datasets(p.read_bytes())
            peers.append({"file": p.name,
                          "n": sum(len(t["ids"]) for t in ps),
                          "sets": [t["ids"] for t in ps],
                          "ids": [x for t in ps for x in t["ids"]]})
        except OSError:
            pass

    return {"size": len(data), "name": name, "notes": notes, "other": ident,
            "sets": sets, "channels": chans, "peers": peers,
            "have_chl": bool(chl)}

