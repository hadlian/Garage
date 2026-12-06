"""Tests for parsers/haltech_map_locator.py, on synthetic maps only.

No real map is read here: every map is written by this file into a temp
folder, with a made-up serial that is then shown never to come out.

Map 1 holds:
  100  A  3x4, int16 /10, stride 8, rows reversed; header enable-channel-axis-count
          (cols axis 103 in kPa absolute x10, rows axis 107 as stored)
  190  D  1x8, 8 distinct; axis 192 in kelvin x10, header channel-axis-enable-count
  200  C  1x8, 4 distinct, no axis after it: D's identical axis sits before it
  300  E  1x8 and 305 F 1x8: both have their axis at 308 (a shared claim)
   500, 510  zeros: the flat table G matches them (and more)
  600  H  per kPa shown per psi
  700  I  axis labelled 'Gear 1..3' (numbers inside text)
  800  J  axis labelled Off/Low/High (pure text), 3 distinct
  850  K  8 distinct, text axis
Map 2 is "another firmware": A grows a row, D's input channel changes, H is
gone, E/F's axis is no longer in order.
"""
import hashlib
import json
import pathlib
import struct
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
from parsers import haltech_map_locator as L
from parsers import haltech_map_xml as hm

ok = 0
FAKE_SERIAL = "987654321098"


def check(label, got, want):
    global ok
    if got != want:
        raise AssertionError(f"{label}\n  got  {got!r}\n  want {want!r}")
    ok += 1


def raises(label, fn, needle, exc=ValueError):
    global ok
    try:
        fn()
    except exc as e:
        if needle not in str(e):
            raise AssertionError(f"{label}: wrong message {e}")
        ok += 1
        return
    raise AssertionError(f"{label}: did not raise")


def hexs(fmt, vals):
    return struct.pack(">" + fmt * len(vals), *vals).hex().upper()


def doc(entries, hdef="ABC", version="03.07.01"):
    meta = (f'<Tag>00</Tag><SerialNumber>{FAKE_SERIAL}</SerialNumber>'
            f'<HDEF_MD5>{hdef}</HDEF_MD5><Version id="3" attrId="0">{version.encode().hex()}</Version>'
            f'<IsProtected id="8" attrId="0">00</IsProtected>'
            f'<ProfileName id="1501" attrId="0">{("Test" + chr(0) * 4).encode().hex()}</ProfileName>')
    body = "".join(f'<G id="{i}" attrId="0">{h}</G>' for i, h in sorted(entries.items()))
    return f'﻿<?xml version="1.0" encoding="utf-8"?>\n<Template><MetaData>{meta}</MetaData><Data>{body}</Data></Template>'


def kpa_abs_x10(psi):
    return round((psi * 6.89476 + 101.325) * 10)


def kelvin_x10(f):
    return round(((f - 32) / 1.8 + 273.15) * 10)


FAHR = [32, 50, 68, 86, 104, 122, 140, 158]
PSI = [0.0, 5.0, 10.0, 15.0]
H_STORED = [13, 27, 41, 58, 66, 79, 85, 92]

E1 = {
    # A: displayed top row first; stored lowest row first, stride 8
    100: hexs("h", [11, 12, 13, 14, 0, 0, 0, 0, 21, 22, 23, 24, 0, 0, 0, 0, 31, 32, 33, 34, 0, 0, 0, 0]),
    101: "01", 102: hexs("H", [224]), 103: hexs("i", [kpa_abs_x10(p) for p in PSI] + [0] * 4), 104: "04",
    105: "01", 106: hexs("H", [384]), 107: hexs("i", [1000, 2000, 3000] + [0] * 5), 108: "03",
    # D and its axis (channel-axis-enable-count)
    190: hexs("h", [7, 14, 21, 28, 35, 42, 49, 56]),
    191: hexs("H", [229]), 192: hexs("i", [kelvin_x10(f) for f in FAHR]), 193: "01", 194: "08",
    # C: few values, nothing after it
    200: hexs("h", [0, 0, 5, 5, 10, 10, 15, 15]),
    # E and F, one axis between them
    300: hexs("h", [100, 200, 300, 400, 500, 600, 700, 800]),
    305: hexs("h", [-1, -2, -3, -4, -5, -6, -7, -8]),
    308: hexs("i", [10, 20, 30, 40, 50, 60, 70, 80]),
    # zeros
    500: hexs("h", [0] * 8), 510: hexs("h", [0] * 8),
    # H: per kPa
    600: hexs("h", H_STORED),
    # I: 'Gear n' axis
    700: hexs("h", [15, 15, 20, 0]), 701: "01", 702: hexs("H", [300]), 703: hexs("i", [1, 2, 3, 0]), 704: "03",
    # J and K: text axes
    800: hexs("h", [7, 8, 9, 0]),
    850: hexs("h", [21, 22, 23, 24, 25, 26, 27, 28]),
}

NSP = [
    {"name": "A", "cells": [[3.1, 3.2, 3.3, 3.4], [2.1, 2.2, 2.3, 2.4], [1.1, 1.2, 1.3, 1.4]],
     "cols": {"values": PSI}, "rows": {"values": [3000, 2000, 1000]}},
    {"name": "D", "cells": [[7, 14, 21, 28, 35, 42, 49, 56]], "cols": {"values": FAHR}},
    {"name": "C", "cells": [[0, 0, 5, 5, 10, 10, 15, 15]], "cols": {"values": FAHR}},
    {"name": "E", "cells": [[100, 200, 300, 400, 500, 600, 700, 800]], "cols": {"values": [10, 20, 30, 40, 50, 60, 70, 80]}},
    {"name": "F", "cells": [[-1, -2, -3, -4, -5, -6, -7, -8]], "cols": {"values": [10, 20, 30, 40, 50, 60, 70, 80]}},
    {"name": "G", "cells": [[0, 0, 0, 0]]},
    {"name": "H", "cells": [[hm._half_up(v / 100 * 6.89476, 2) for v in H_STORED]]},
    {"name": "I", "cells": [[1.5, 1.5, 2.0]], "cols": {"values": ["Gear 1", "Gear 2", "Gear 3"]}},
    {"name": "J", "cells": [[7, 8, 9]], "cols": {"values": ["Off", "Low", "High"]}},
    {"name": "K", "cells": [[21, 22, 23, 24, 25, 26, 27, 28]], "cols": {"values": list("ABCDEFGH")}},
    {"name": "Nowhere", "cells": [[123.4, 567.8]]},
]

# ------------------------------------------------------------ small helpers
check("axis_numbers: numbers inside labels", L.axis_numbers(["Gear 1", "2nd", "1500 RPM"]), [1.0, 2.0, 1500.0])
check("axis_numbers: pure text", L.axis_numbers(["Off", "Low"]), None)
check("axis_numbers: two numbers in a label", L.axis_numbers([1, "2 to 3"]), None)
check("axis_numbers: empty", L.axis_numbers([]), None)
check("monotonic rising", L.monotonic([1, 2, 3]), True)
check("monotonic falling", L.monotonic([3, 2, 1]), True)
check("not monotonic", L.monotonic([1, 3, 2]), False)
check("flat is not monotonic", L.monotonic([1, 1, 2]), False)
check("one point is not monotonic", L.monotonic([1]), False)
check("the reader's conversions are the locator's", L.hm.CONVERT is hm.CONVERT, True)

# ------------------------------------------------------------ the security boundary, in the source
src = (pathlib.Path(L.__file__)).read_text(encoding="utf-8").lower()
for word in ("password", "nexmap_full_parser", "decrypt", "cryptography", "zipfile", "pyzipper"):
    check(f"source never mentions {word!r}", word in src, False)
check("source never imports haltech_nsp's unlocking neighbours", "nexmap_parser" in src, False)

with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)
    f1 = td / "one.map.xml"
    f1.write_text(doc(E1), encoding="utf-8")
    sha1 = hashlib.sha256(f1.read_bytes()).hexdigest()
    m = L.load(f1)
    check("serial withheld by the reader", FAKE_SERIAL in json.dumps({k: v for k, v in m.items() if k != "entries"}), False)

    # ------------------------------------------------------------ refusals
    locked = td / "car.nexmap"
    locked.write_bytes(b"PK\x03\x04 not really")
    raises("a .nexmap is refused", lambda: L.load(locked), "locked map")
    zipped = td / "renamed.xml"
    zipped.write_bytes(b"PK\x03\x04 not really")
    raises("a zip by another name is refused", lambda: L.load(zipped), "locked map")

    # ------------------------------------------------------------ nsp_tables
    tables = L.nsp_tables(NSP)
    check("nsp_tables: list form", sorted(tables), sorted(t["name"] for t in NSP))
    raises("nsp_tables: two tables, one name", lambda: L.nsp_tables(NSP + [{"name": "A", "cells": [[9]]}]),
           "two different NSP tables")
    check("nsp_tables: same table twice is fine", len(L.nsp_tables(NSP + [NSP[0]])), len(NSP))
    man = {"tables": [NSP[0]], "fuel_tuning": {"pages": [{"tables": [NSP[1]]}]},
           "functions": {"page_data": {"x": {"tables": [NSP[2]]}}}}
    check("nsp_tables: manifest form gathers pages", sorted(L.nsp_tables(man)), ["A", "C", "D"])
    nsp_file = td / "nsp.json"
    nsp_file.write_text(json.dumps(NSP), encoding="utf-8")
    check("nsp_tables: from a JSON file", sorted(L.nsp_tables(nsp_file)), sorted(tables))

    # ------------------------------------------------------------ find_table
    hits = L.find_table(m, NSP[0]["cells"])
    check("A: one hit", len(hits), 1)
    check("A: layout", {k: hits[0][k] for k in ("id", "type", "divide_by", "convert", "row_stride", "rows_stored", "entry_bytes")},
          {"id": 100, "type": "int16", "divide_by": 10, "convert": None, "row_stride": 8,
           "rows_stored": "reversed", "entry_bytes": 48})
    hits = L.find_table(m, tables["H"]["cells"])
    check("H: per kPa to per psi", [(h["id"], h["divide_by"], h["convert"]) for h in hits], [(600, 100, "per kPa to per psi")])
    zero_hits = {h["id"] for h in L.find_table(m, [[0, 0, 0, 0]])}
    check("G: zeros match the zero entries, and any small values at /10000", ({500, 510} <= zero_hits, len(zero_hits) > 2),
          (True, True))
    check("nowhere: no hit", L.find_table(m, [[123.4, 567.8]]), [])
    check("restricting conversions", L.find_table(m, tables["H"]["cells"], convert=[None]), [])

    # ------------------------------------------------------------ axes
    check("A cols axis found after it", L.find_axes(m, 100, PSI)[0],
          {"entry": 103, "offset": 3, "units": "kPa absolute x10, shown in psi gauge", "reversed": False})
    check("A rows axis, stored the other way round", L.find_axes(m, 100, [3000, 2000, 1000])[0],
          {"entry": 107, "offset": 7, "units": "as stored", "reversed": True})
    check("C: the only match is D's axis, before it", [(a["entry"], a["offset"]) for a in L.find_axes(m, 200, FAHR)],
          [(192, -8)])
    check("text axis: nothing to search", L.find_axes(m, 800, ["Off", "Low", "High"]), [])
    check("header enable-channel-axis-count", L.axis_header(m, 103),
          {"layout": "enable-channel-axis-count", "enable": 1, "channel": 224, "count": 4})
    check("header channel-axis-enable-count", L.axis_header(m, 192),
          {"layout": "channel-axis-enable-count", "enable": 1, "channel": 229, "count": 8})
    check("no header", L.axis_header(m, 308), None)
    check("axis values in shown units", L.axis_values(m, 103, "kPa absolute x10, shown in psi gauge", 4),
          [-0.004, 5.0, 10.004, 14.993])
    check("axis values: entry too short", L.axis_values(m, 703, "as stored", 9), None)
    check("near_values: the two point counts beside A", [(n["entry"], n["value"]) for n in L.near_values(m, 100, [3, 4])],
          [(104, 4), (108, 3)])

    # ------------------------------------------------------------ locate
    res = L.locate(m, tables)
    got = {t["name"]: t for t in res["tables"]}
    why = {n["name"]: n["why"] for n in res["not_located"]}
    check("located", sorted(got), ["A", "D", "E", "F", "H", "I", "K"])
    check("not located", sorted(why), ["C", "G", "J", "Nowhere"])
    check("A spec", got["A"], {
        "name": "A", "id": 100, "type": "int16", "divide_by": 10, "convert": None, "rows": 3, "cols": 4,
        "row_stride": 8, "rows_stored": "reversed", "entry_bytes": 48,
        "axis_check": {"cols": {"entry": 103, "units": "kPa absolute x10, shown in psi gauge"},
                       "rows": {"entry": 107, "units": "as stored", "stored": "reversed"}}})
    check("D: its own axis after it", got["D"]["axis_check"], {"cols": {"entry": 192, "units": "kelvin x10, shown in F"}})
    check("C: few values, neighbour's axis is no proof", "no axis of its own" in why["C"] and "neighbouring" in why["C"], True)
    check("G: flat", "all zeros or nearly constant" in why["G"] and f"{len(zero_hits)} entries" in why["G"], True)
    check("J: text axis named in the reason", "text labels" in why["J"], True)
    check("Nowhere: reason", why["Nowhere"], "no entry holds its cells in any layout searched")
    check("E/F: the shared axis is flagged on both", (got["E"]["axis_check"]["cols"]["shared_with"],
                                                      got["F"]["axis_check"]["cols"]["shared_with"]), (["F"], ["E"]))
    check("E/F: note says so", "also matched by F" in got["E"]["note"], True)
    check("H: located without an axis (8 distinct)", (got["H"]["convert"], got["H"]["axis_check"]), ("per kPa to per psi", None))
    check("I: 'Gear n' labels checked as numbers", got["I"]["axis_check"], {"cols": {"entry": 703, "units": "as stored"}})
    check("K: text axis noted, located on its values", (got["K"]["axis_check"], "text labels" in got["K"]["note"]), (None, True))
    narrow = {n["name"] for n in L.locate(m, {"A": tables["A"]}, span=2)["tables"]}
    check("span limits the axis search (A still located on its 12 values)", narrow, {"A"})
    check("span limits the axis search (I lost)", L.locate(m, {"I": tables["I"]}, span=2)["tables"], [])

    # ------------------------------------------------------------ draft ids
    draft = L.draft_ids(m, res, found_on="synthetic")
    check("draft is marked draft", (draft["draft"], draft["about"].startswith("DRAFT")), (True, True))
    check("draft hdef is the map's", draft["hdef_md5"], "ABC")
    check("draft firmware defaults to the map version", draft["firmware"], "map Version 03.07.01")
    check("draft not_located keeps name and why only", sorted(draft["not_located"][0]), ["name", "why"])
    ids_file = td / "ids.json"
    ids_file.write_text(json.dumps(draft, indent=1), encoding="utf-8")
    ids = hm.read_ids(ids_file)
    cmp = hm.compare(m, ids, {n: t["cells"] for n, t in tables.items()})
    check("draft reads back through compare: every cell agrees",
          {r["name"]: r["verdict"] for r in cmp}, {n: "every cell agrees" for n in got})

    # ------------------------------------------------------------ audit, same map
    a = L.audit(m, ids, m)
    check("audit own map: all consistent", (a["consistent"], a["of"]), (7, 7))
    check("audit own map: same definition", a["same_definition"], True)
    check("audit own map: overlap identical", a["overlap"]["shared_identical"], len(E1))
    check("audit: header counts confirm A", (a["tables"][0]["cols"]["points"], a["tables"][0]["rows"]["points"]), (4, 3))
    check("audit: E judged by value (no header)", any("no axis header" in n for n in
                                                      [t for t in a["tables"] if t["name"] == "E"][0]["notes"]), True)
    check("audit: named entries (7 tables, 5 axes as E and F share one, 4 headers x3)", a["entries_named"], 7 + 5 + 12)

    # ------------------------------------------------------------ audit, another firmware
    E2 = dict(E1)
    E2[100] = hexs("h", [11, 12, 13, 14, 0, 0, 0, 0, 21, 22, 23, 24, 0, 0, 0, 0,
                         31, 32, 33, 34, 0, 0, 0, 0, 41, 42, 43, 44, 0, 0, 0, 0])
    E2[107] = hexs("i", [1000, 2000, 3000, 4000] + [0] * 4)
    E2[108] = "04"
    E2[191] = hexs("H", [230])
    del E2[600]
    E2[308] = hexs("i", [10, 30, 20, 40, 50, 60, 70, 80])
    E2[999] = hexs("h", [1])
    f2 = td / "two.map.xml"
    f2.write_text(doc(E2, hdef="DEF", version="03.01.02"), encoding="utf-8")
    m2 = L.load(f2)
    a2 = L.audit(m2, ids, m)
    by = {t["name"]: t for t in a2["tables"]}
    check("audit: other definition seen", (a2["same_definition"], a2["hdef_md5"], a2["ids_hdef_md5"]), (False, "DEF", "ABC"))
    check("audit: A has a row more", [i for i in by["A"]["issues"] if "points" in i], ["rows: 4 points, the ids file says 3"])
    check("audit: A entry size", any("64 B, the ids file says 48 B" in i for i in by["A"]["issues"]), True)
    check("audit: A decoded at its own size", (by["A"]["shape"], by["A"]["range"]), ([4, 4], [1.1, 4.4]))
    check("audit: D's input channel changed", by["D"]["issues"], ["cols: input channel 230, reference 229"])
    check("audit: H gone", by["H"]["issues"], ["entry missing"])
    check("audit: E's axis out of order", any("not monotonic" in i for i in by["E"]["issues"]), True)
    check("audit: F shares that axis", any("not monotonic" in i for i in by["F"]["issues"]), True)
    check("audit: I untouched", (by["I"]["verdict"], by["I"]["cells_differ_from_ref"], by["I"]["cols"]["same_as_ref"]),
          ("consistent", 0, True))
    check("audit: consistent count", a2["consistent"], 2)
    check("audit: overlap", {k: a2["overlap"][k] for k in ("only_here", "only_in_ref", "same_definition")},
          {"only_here": 1, "only_in_ref": 1, "same_definition": False})
    check("audit without a reference still checks counts against the ids file",
          [i for i in {t["name"]: t for t in L.audit(m2, ids)["tables"]}["A"]["issues"] if "points" in i],
          ["rows: 4 points, the ids file says 3"])

    # ------------------------------------------------------------ CLI
    out = td / "out"
    out.mkdir()
    check("cli locate", L.main(["locate", str(f1), "--nsp", str(nsp_file), "-o", str(out / "loc.json")]), 0)
    check("cli locate output", sorted(t["name"] for t in json.loads((out / "loc.json").read_text(encoding="utf-8"))["tables"]),
          sorted(got))
    check("cli draft", L.main(["draft", str(f1), "--nsp", str(nsp_file), "-o", str(out / "ids.json"),
                               "--firmware", "Test fw", "--found-on", "here"]), 0)
    d = hm.read_ids(out / "ids.json")
    check("cli draft output reads", (d["firmware"], d["found_on"], len(d["tables"])), ("Test fw", "here", 7))
    check("cli audit", L.main(["audit", str(f2), "--ids", str(out / "ids.json"), "--ref", str(f1), "-o", str(out / "aud.json")]), 0)
    check("cli audit output", json.loads((out / "aud.json").read_text(encoding="utf-8"))["consistent"], 2)
    check("cli near", L.main(["near", str(f1), "--entry", "100", "--values", "3", "4", "-o", str(out / "near.json")]), 0)
    check("cli near output", len(json.loads((out / "near.json").read_text(encoding="utf-8"))), 2)
    raises("cli draft needs -o", lambda: L.main(["draft", str(f1), "--nsp", str(nsp_file)]), "", SystemExit)
    raises("cli refuses to write over the map", lambda: L.main(["locate", str(f1), "--nsp", str(nsp_file), "-o", str(f1)]),
           "", SystemExit)
    raises("cli refuses a locked map", lambda: L.main(["locate", str(locked), "--nsp", str(nsp_file)]), "locked map")
    check("the input map is unchanged", hashlib.sha256(f1.read_bytes()).hexdigest(), sha1)
    for p in out.iterdir():
        check(f"no serial in {p.name}", FAKE_SERIAL in p.read_text(encoding="utf-8"), False)
    check("no serial in any result", any(FAKE_SERIAL in json.dumps(x) for x in (res, draft, a, a2)), False)

print(f"haltech_map_locator: {ok} checks passed")
