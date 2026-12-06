"""Find where NSP's tables sit in an unlocked Haltech map, and audit an
id list against a map built for another firmware.

Works only on the unlocked `_map` XML (see haltech_map_xml.py), handed in by
path. Unlocking is done OUTSIDE this repo; this module never opens a
.nexmap and holds nothing needed to open one. The ECU serial is withheld by
haltech_map_xml.read() and so never reaches anything returned here.

Three jobs, one library, one CLI:

  locate   For each table copied out of NSP, search every entry for its
           cells (int16/int32, big-endian; divide_by 1..10000; the reader's
           conversions; row stride C/8/16/32/64; rows as shown or reversed).
           A table is LOCATED when exactly one entry matches every cell,
           rounded half-up to the copy's decimals, and - for a table with
           fewer than 8 distinct values - its own axis is also found within
           10 entries. Its own axis is the nearest match AFTER the table; a
           match only before it, or one another located table also claims,
           is most likely a neighbour's identical axis and is reported as
           such, not used as proof.
  audit    Apply an existing map-ids file to a map (typically one built for
           another firmware): definition (hdef) match, entry sizes, each
           axis header's input channel and point count (against a reference
           map when given), axis monotonic order, cells at the map's own
           dimensions, and how many entries the list leaves unnamed.
  draft    Write a map-ids skeleton (marked draft) from `locate`'s result,
           in the form haltech_map_xml.read_ids() and compare() read.

    python parsers/haltech_map_locator.py locate MAP.xml --nsp TABLES [-o out.json]
    python parsers/haltech_map_locator.py audit  MAP.xml --ids IDS.json [--ref REF.xml] [-o out.json]
    python parsers/haltech_map_locator.py draft  MAP.xml --nsp TABLES -o ids.json [--firmware TEXT] [--found-on TEXT]
    python parsers/haltech_map_locator.py near   MAP.xml --entry N --values V [V ...] [--span 25]

TABLES is a .nsptables manifest (its sibling nsp-*.json pages included) or
a JSON list of {"name", "cells", "cols": {"values"}, "rows": {"values"}}.

Nothing here changes a map: inputs are read, and output goes only to -o.
"""
import argparse
import json
import pathlib
import re
import struct
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
    from parsers import haltech_map_xml as hm
else:
    from . import haltech_map_xml as hm

DIVS = (1, 10, 100, 1000, 10000)
STRIDES = (8, 16, 32, 64)
TYPES = (("int16", "h", 2), ("int32", "i", 4))
SPAN = 10          # an axis this many entries either side counts as "beside" the table
FEW_DISTINCT = 8   # below this many distinct values, a single value match needs its axis too

# Stored int32 axis value -> what NSP shows. The names are the ones the
# map-ids files use in axis_check.
AXIS_UNITS = {
    "as stored": lambda v: v,
    "stored x10": lambda v: v / 10,
    "stored x100": lambda v: v / 100,
    "stored x1000": lambda v: v / 1000,
    "kelvin x10, shown in F": lambda v: (v / 10 - 273.15) * 1.8 + 32,
    "kelvin x10, shown in C": lambda v: v / 10 - 273.15,
    "kPa absolute x10, shown in psi gauge": lambda v: (v / 10 - 101.325) / 6.89476,
    # The same against 101.3 kPa, as the FP Miata's 3.01.2 map shows it: the
    # coolant-bias axis's 1513 is 7.3 psi on screen, which 101.325 makes 7.2.
    "kPa absolute x10, shown in psi gauge (101.3)": lambda v: (v / 10 - 101.3) / 6.89476,
    "kPa x10, shown in psi": lambda v: v / 10 / 6.89476,
}

LAYOUT = ("Cells are big-endian signed integers (int16 unless said). Row r of the table as stored starts at "
          "r * row_stride cells; 'reversed' means the lowest axis row is stored first, the opposite of NSP's "
          "display. Value = stored / divide_by, then the conversion if one is named. Axes are int32 arrays in "
          "nearby entries.")


# ---------------------------------------------------------------- reading

def load(path):
    """The unlocked map, through haltech_map_xml.read (serial withheld).
    A locked .nexmap (a zip) is refused: unlock it outside this repo."""
    path = pathlib.Path(path)
    if path.suffix.lower() == ".nexmap" or path.read_bytes()[:2] == b"PK":
        raise ValueError(f"{path.name}: a locked map; this tool reads only the unlocked map XML")
    return hm.read(path)


def _entries(m):
    return {i: b for (i, a), b in m["entries"].items() if a == 0}


def _ints(b, code, size):
    n = len(b) // size
    return struct.unpack(">%d%s" % (n, code), b[:n * size])


def nsp_tables(src):
    """Name -> {"cells", "cols", "rows"} for every table copied out of NSP.
    src: a parsed .nsptables manifest (dict with "tables"), a path to one,
    or a JSON list of tables. Two different tables under one name are
    refused, as in haltech_nsp.nsp_copies."""
    if isinstance(src, (str, pathlib.Path)):
        p = pathlib.Path(src)
        if p.suffix.lower() == ".json":
            src = json.loads(p.read_text(encoding="utf-8"))
        else:
            import parsers  # the garage's format registry (the repo root is on sys.path)
            src = parsers.parse(str(p))
    if isinstance(src, list):
        found = src
    else:
        found = list(src.get("tables", []))
        for key in ("engine_config", "fuel_tuning", "ignition_tuning", "engine_functions", "vehicle_functions"):
            for pg in (src.get(key) or {}).get("pages", []):
                found += pg.get("tables", [])
        for pg in ((src.get("functions") or {}).get("page_data") or {}).values():
            found += pg.get("tables", [])
    out = {}
    for t in found:
        keep = {"cells": t["cells"], "cols": t.get("cols"), "rows": t.get("rows")}
        if t["name"] in out and out[t["name"]]["cells"] != t["cells"]:
            raise ValueError(f'two different NSP tables are named {t["name"]!r}')
        out.setdefault(t["name"], keep)
    return out


# ---------------------------------------------------------------- tables

def find_table(m, cells, convert=None):
    """Every (entry, layout) that reproduces cells exactly, NSP's rounding
    applied. Returns map-ids style specs, simplest layout first."""
    R, C = len(cells), len(cells[0])
    n = max(hm._decimals(v) for r in cells for v in r)
    convs = list(hm.CONVERT) if convert is None else convert
    want = [[float(v) for v in r] for r in cells]
    hits = []
    for T, b in sorted(_entries(m).items()):
        for tname, code, size in TYPES:
            arr = _ints(b, code, size)
            cnt = len(arr)
            if cnt < C:
                continue
            strides = [C] + [s for s in STRIDES if s > C] if R > 1 else [C]
            for stride in strides:
                if (R - 1) * stride + C > cnt:
                    continue
                for div in DIVS:
                    for cv in convs:
                        f = hm.CONVERT[cv]
                        for rev in ((False, True) if R > 1 else (False,)):
                            if _matches(arr, want, R, C, stride, div, f, rev, n):
                                hits.append({"id": T, "type": tname, "divide_by": div, "convert": cv,
                                             "rows": R, "cols": C, "row_stride": stride,
                                             "rows_stored": "reversed" if rev else "as shown",
                                             "entry_bytes": len(b)})
    return hits


def _matches(arr, want, R, C, stride, div, f, rev, n):
    for i in range(R):
        r = R - 1 - i if rev else i
        base = r * stride
        for j in range(C):
            if hm._half_up(f(arr[base + j] / div), n) != want[i][j]:
                return False
    return True


# ---------------------------------------------------------------- axes

_NUM = re.compile(r"-?\d+(?:\.\d+)?")


def axis_numbers(values):
    """An NSP axis as numbers. Text labels ('Gear 1', '2nd', '1500 RPM')
    give the one number each holds; labels without exactly one number give
    None (a text axis, which the map cannot be checked against)."""
    if not values:
        return None
    out = []
    for v in values:
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            out.append(float(v))
            continue
        found = _NUM.findall(str(v))
        if len(found) != 1:
            return None
        out.append(float(found[0]))
    return out


def monotonic(vals):
    """Strictly rising or strictly falling."""
    pairs = list(zip(vals, vals[1:]))
    return bool(pairs) and (all(a < b for a, b in pairs) or all(a > b for a, b in pairs))


def find_axes(m, T, values, span=SPAN):
    """Every int32 entry within span of T whose first len(values) numbers,
    in one of AXIS_UNITS, equal the axis (tolerance max(0.06, 0.6% of the
    largest value)); stored in either order. Nearest after T first."""
    vals = axis_numbers(values)
    if not vals:
        return []
    G = _entries(m)
    tol = max(0.06, max(abs(v) for v in vals) * 0.006)
    res = []
    for k in range(T - span, T + span + 1):
        b = G.get(k)
        if k == T or not b or len(b) % 4 or len(b) < 4 * len(vals):
            continue
        arr = _ints(b, "i", 4)[:len(vals)]
        for rev, order in ((False, vals), (True, vals[::-1])):
            for units, f in AXIS_UNITS.items():
                if all(abs(f(arr[j]) - order[j]) <= tol for j in range(len(order))):
                    res.append({"entry": k, "offset": k - T, "units": units, "reversed": rev})
                    break
    return sorted(res, key=lambda a: (a["offset"] < 0, abs(a["offset"])))


def axis_header(m, A):
    """The header Haltech lays beside an axis entry A, in either of the two
    layouts seen:
      enable-channel-axis-count   enable (1 byte) at A-2, input channel
                                  (2 bytes) at A-1, point count (1 byte) at A+1
      channel-axis-enable-count   channel at A-1 (when there), enable at A+1,
                                  count at A+2
    The enable byte is 0 or 1, which tells the two apart (each layout's
    shape alone also fits the other's neighbour). None when neither fits."""
    G = _entries(m)

    def one(k):
        b = G.get(k)
        return b[0] if b is not None and len(b) == 1 else None

    def two(k):
        b = G.get(k)
        return struct.unpack(">H", b)[0] if b is not None and len(b) == 2 else None
    e, ch, n = one(A - 2), two(A - 1), one(A + 1)
    if e in (0, 1) and ch is not None and n is not None:
        return {"layout": "enable-channel-axis-count", "enable": e, "channel": ch, "count": n}
    e, n = one(A + 1), one(A + 2)
    if e in (0, 1) and n is not None:
        return {"layout": "channel-axis-enable-count", "enable": e, "channel": two(A - 1), "count": n}
    return None


def axis_values(m, A, units, n):
    b = _entries(m).get(A)
    if b is None or len(b) < 4 * n:
        return None
    return [round(AXIS_UNITS[units](v), 3) for v in _ints(b, "i", 4)[:n]]


def near_values(m, T, raw, span=25):
    """Small entries (1, 2 or 4 bytes) within span of T whose signed value
    is one of raw: for settings stored as single numbers (fan on/off
    temperatures and the like). Returns entry, offset, bytes, value."""
    G = _entries(m)
    raw = set(raw)
    out = []
    for k in range(T - span, T + span + 1):
        b = G.get(k)
        if not b or len(b) not in (1, 2, 4):
            continue
        v = struct.unpack(">" + {1: "b", 2: "h", 4: "i"}[len(b)], b)[0]
        if v in raw:
            out.append({"entry": k, "offset": k - T, "bytes": len(b), "value": v})
    return out


# ---------------------------------------------------------------- locate

def _distinct(cells):
    return len({v for r in cells for v in r})


def locate(m, tables, span=SPAN):
    """tables: name -> {"cells", "cols", "rows"} (see nsp_tables). Returns
    {"tables": [...located, map-ids form...], "not_located": [{"name", "why"}]}."""
    located, missing = [], []
    for name, t in tables.items():
        cells = t["cells"]
        distinct = _distinct(cells)
        hits = find_table(m, cells)
        ids = sorted({h["id"] for h in hits})
        if not ids:
            missing.append({"name": name, "why": "no entry holds its cells in any layout searched"})
            continue
        if len(ids) > 1:
            flat = " (the table is all zeros or nearly constant)" if distinct <= 2 else ""
            missing.append({"name": name, "why": f"its values match {len(ids)} entries{flat}, "
                                                 "so value-matching cannot say which",
                            "entries": ids[:12]})
            continue
        spec = dict(hits[0], name=name)
        T = spec["id"]
        checks, candidates, notes = {}, {}, []
        for side in ("cols", "rows"):
            ax = t.get(side)
            if not ax or not ax.get("values") or (side == "rows" and len(cells) == 1):
                continue
            if axis_numbers(ax["values"]) is None:
                notes.append(f"{side} axis is text labels ({ax['values'][0]} ... {ax['values'][-1]}), "
                             "not checked against the map")
                continue
            found = find_axes(m, T, ax["values"], span)
            after = [a for a in found if a["offset"] > 0]
            if after:
                checks[side] = {"entry": after[0]["entry"], "units": after[0]["units"]}
                if after[0]["reversed"]:
                    checks[side]["stored"] = "reversed"
            elif found:
                candidates[side] = {"entry": found[0]["entry"], "units": found[0]["units"],
                                    "why_not_confirmed": "only before the table: likely the neighbour's identical axis"}
        if distinct < FEW_DISTINCT and not checks:
            why = (f"its {distinct} distinct values match one entry ({T}) but no axis of its own was found "
                   f"within {span} entries, so the match is not proof")
            if candidates:
                why += " (an identical axis sits before it, most likely the neighbouring table's)"
            if notes:
                why += "; " + "; ".join(notes)
            missing.append({"name": name, "why": why, "entries": [T]})
            continue
        spec = {k: spec[k] for k in ("name", "id", "type", "divide_by", "convert", "rows", "cols",
                                     "row_stride", "rows_stored", "entry_bytes")}
        spec["axis_check"] = checks or None
        if candidates:
            spec["axis_candidate"] = candidates
        if len(hits) > 1:
            notes.append(f"{len(hits)} layouts of entry {T} reproduce the cells; the simplest is kept")
        if notes:
            spec["note"] = "; ".join(notes)
        located.append(spec)
    _collisions(located)
    return {"tables": located, "not_located": missing}


def _collisions(located):
    """An axis entry claimed by two located tables belongs to at most one of
    them: say so on each."""
    claims = {}
    for t in located:
        for side, a in (t.get("axis_check") or {}).items():
            claims.setdefault(a["entry"], []).append((t["name"], side))
    for t in located:
        for side, a in (t.get("axis_check") or {}).items():
            others = [n for n, _ in claims[a["entry"]] if n != t["name"]]
            if others:
                msg = f"{side} axis entry {a['entry']} is also matched by {', '.join(others)}: shared or a neighbour's"
                t["note"] = f"{t['note']}; {msg}" if t.get("note") else msg
                a["shared_with"] = others


def draft_ids(m, result, firmware="", found_on=""):
    """A map-ids skeleton for this map's definition, from locate()."""
    return {
        "about": ("DRAFT, written by parsers/haltech_map_locator.py: not yet reviewed. Each table was found by "
                  "searching the unlocked map for the NSP copy's cells; kept only when exactly one entry matched "
                  f"every cell and, below {FEW_DISTINCT} distinct values, its own axis was found beside it."),
        "draft": True,
        "firmware": firmware or f"map Version {m['version']}",
        "hdef_md5": m["hdef_md5"],
        "found_on": found_on,
        "layout": LAYOUT,
        "tables": result["tables"],
        "not_located": [{"name": n["name"], "why": n["why"]} for n in result["not_located"]],
    }


# ---------------------------------------------------------------- audit

def compare_maps(m, ref):
    """How much two maps share, entry by entry (no values returned)."""
    a, b = set(m["entries"]), set(ref["entries"])
    both = a & b
    return {
        "entries": len(a), "ref_entries": len(b), "shared": len(both),
        "only_here": len(a - b), "only_in_ref": len(b - a),
        "shared_same_size": sum(len(m["entries"][k]) == len(ref["entries"][k]) for k in both),
        "shared_identical": sum(m["entries"][k] == ref["entries"][k] for k in both),
        "same_definition": m["hdef_md5"].upper() == ref["hdef_md5"].upper(),
    }


def audit(m, ids, ref=None):
    """Each table of a map-ids file, applied to map m. With ref (the map the
    ids were built on), headers and values are compared against it."""
    G = _entries(m)
    R = _entries(ref) if ref else {}
    rows = []
    touched = set()
    for spec in ids["tables"]:
        T = spec["id"]
        r = {"name": spec["name"], "id": T, "issues": [], "notes": []}
        touched.add(T)
        b = G.get(T)
        if b is None:
            r["issues"].append("entry missing")
            r["verdict"] = "check"
            rows.append(r)
            continue
        if len(b) != spec["entry_bytes"]:
            r["issues"].append(f"entry is {len(b)} B, the ids file says {spec['entry_bytes']} B")
        if ref and T in R and len(R[T]) != len(b):
            r["issues"].append(f"entry is {len(b)} B, reference map {len(R[T])} B")
        own = {"rows": spec["rows"], "cols": spec["cols"]}
        for side, a in (spec.get("axis_check") or {}).items():
            A = a["entry"]
            touched.add(A)
            h = axis_header(m, A)
            rh = axis_header(ref, A) if ref else None
            if h:
                touched |= ({A - 2, A - 1, A + 1} if h["layout"].startswith("enable") else {A - 1, A + 1, A + 2})
            if h is None and rh is None:
                n = spec[side]
                vals = axis_values(m, A, a["units"], n)
                if vals is None:
                    r["issues"].append(f"{side}: axis entry {A} missing or too short")
                    continue
                r["notes"].append(f"{side}: no axis header; judged by value at the table's own {n} points")
            elif h is None or (ref and rh is None):
                r["issues"].append(f"{side}: axis header in one map only")
                continue
            else:
                n = h["count"]
                if rh and h["channel"] != rh["channel"]:
                    r["issues"].append(f"{side}: input channel {h['channel']}, reference {rh['channel']}")
                if n != spec[side]:
                    r["issues"].append(f"{side}: {n} points, the ids file says {spec[side]}")
                if rh and rh["count"] != n:
                    r["notes"].append(f"{side}: reference has {rh['count']} points")
                vals = axis_values(m, A, a["units"], n)
                if vals is None:
                    r["issues"].append(f"{side}: axis entry {A} shorter than its {n} points")
                    continue
                own[side] = n
            if len(vals) > 1 and not monotonic(vals):
                r["issues"].append(f"{side}: axis not monotonic {vals[:6]}")
            r[side] = {"entry": A, "points": len(vals), "first": vals[0], "last": vals[-1]}
            if ref:
                rv = axis_values(ref, A, a["units"], len(vals))
                r[side]["same_as_ref"] = rv == vals
        if not (spec.get("axis_check")):
            r["notes"].append("no confirmed axis in the ids file")
        shape = dict(spec, rows=own["rows"], cols=own["cols"])
        try:
            cells = hm.table(m, shape)
        except ValueError as e:
            r["issues"].append(f"cells unreadable at {own['rows']} x {own['cols']}: {e}")
        else:
            flat = [v for row in cells for v in row]
            r["shape"] = [own["rows"], own["cols"]]
            r["range"] = [min(flat), max(flat)]
            if ref and T in R and len(R[T]) == len(b) and (own["rows"], own["cols"]) == (spec["rows"], spec["cols"]):
                rc = hm.table(ref, spec)
                r["cells_differ_from_ref"] = sum(cells[i][j] != rc[i][j]
                                                 for i in range(len(cells)) for j in range(len(cells[0])))
        r["verdict"] = "consistent" if not r["issues"] else "check"
        rows.append(r)
    out = {
        "map_version": m["version"],
        "same_definition": m["hdef_md5"].upper() == ids["hdef_md5"].upper(),
        "hdef_md5": m["hdef_md5"], "ids_hdef_md5": ids["hdef_md5"],
        "consistent": sum(r["verdict"] == "consistent" for r in rows), "of": len(rows),
        "entries_named": len(touched & set(G)), "entries_unnamed": len(set(G) - touched),
        "tables": rows,
    }
    if ref:
        out["overlap"] = compare_maps(m, ref)
    return out


# ---------------------------------------------------------------- CLI

def _write(obj, out):
    text = json.dumps(obj, indent=1, ensure_ascii=False) + "\n"
    if out:
        pathlib.Path(out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="haltech_map_locator", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("locate", "audit", "draft", "near"):
        p = sub.add_parser(name)
        p.add_argument("map", help="the unlocked map XML")
        p.add_argument("-o", "--out")
        if name in ("locate", "draft"):
            p.add_argument("--nsp", required=True, help=".nsptables manifest or JSON list of tables")
            p.add_argument("--span", type=int, default=SPAN)
        if name == "draft":
            p.add_argument("--firmware", default="")
            p.add_argument("--found-on", default="")
        if name == "audit":
            p.add_argument("--ids", required=True)
            p.add_argument("--ref", help="the unlocked map the ids file was built on")
        if name == "near":
            p.add_argument("--entry", type=int, required=True)
            p.add_argument("--values", type=int, nargs="+", required=True)
            p.add_argument("--span", type=int, default=25)
    a = ap.parse_args(argv)
    if a.cmd == "draft" and not a.out:
        ap.error("draft needs -o")
    for p in (a.map, getattr(a, "ref", None)):
        if p and a.out and pathlib.Path(p).resolve() == pathlib.Path(a.out).resolve():
            ap.error("-o would overwrite an input map")
    m = load(a.map)
    if a.cmd == "locate":
        _write(locate(m, nsp_tables(a.nsp), a.span), a.out)
    elif a.cmd == "draft":
        _write(draft_ids(m, locate(m, nsp_tables(a.nsp), a.span), a.firmware, a.found_on), a.out)
    elif a.cmd == "audit":
        _write(audit(m, hm.read_ids(a.ids), load(a.ref) if a.ref else None), a.out)
    else:
        _write(near_values(m, a.entry, a.values, a.span), a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
