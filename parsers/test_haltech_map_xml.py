"""Tests for parsers/haltech_map_xml.py: the unlocked Haltech map read as data.

A synthetic map first (layout, orientation, int32, conversion, withheld
serial, refusals), then the Maserati's real map against its NSP copies.
"""
import json
import pathlib
import struct
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
import parsers
from parsers import haltech_map_xml as hm

ok = 0


def check(label, got, want):
    global ok
    if got != want:
        raise AssertionError(f"{label}\n  got  {got!r}\n  want {want!r}")
    ok += 1


def raises(label, fn, needle):
    global ok
    try:
        fn()
    except ValueError as e:
        if needle not in str(e):
            raise AssertionError(f"{label}: wrong message {e}")
        ok += 1
        return
    raise AssertionError(f"{label}: did not raise")


def hexs(fmt, vals):
    return struct.pack(">" + fmt * len(vals), *vals).hex().upper()


def doc(entries, serial="150600000001"):
    meta = (f'<Tag>00</Tag><SerialNumber>{serial}</SerialNumber>'
            f'<HDEF_MD5>ABC</HDEF_MD5><Version id="3" attrId="0">{"03.07.01".encode().hex()}</Version>'
            f'<IsProtected id="8" attrId="0">00</IsProtected>'
            f'<ProfileName id="1501" attrId="0">{("Test" + chr(0) * 4).encode().hex()}</ProfileName>')
    body = "".join(f'<G id="{i}" attrId="0">{h}</G>' for i, h in entries)
    return f'﻿<?xml version="1.0" encoding="utf-8"?>\n<Template><MetaData>{meta}</MetaData><Data>{body}</Data></Template>'


with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)
    # A 3-row x 2-col table, stride 4 cells, lowest row stored first; an
    # int32 single row; a kPa-gauge row.
    f = td / "m.xml"
    f.write_text(doc([
        (10, hexs("h", [11, 12, 0, 0, 21, 22, 0, 0, 31, 32, 0, 0])),
        (20, hexs("i", [9000, 7500])),
        (30, hexs("i", [6895, 13790])),
    ]), encoding="utf-8")
    m = hm.read(f)
    check("metadata: version text", m["version"], "03.07.01")
    check("metadata: profile name, NUL-trimmed", m["profile"], "Test")
    check("metadata: serial withheld", ("SerialNumber" in json.dumps({k: v for k, v in m.items() if k != "entries"}), m["serial_withheld"]), (False, True))
    check("metadata: not protected", m["protected"], False)
    t = {"name": "T", "id": 10, "type": "int16", "divide_by": 10, "rows": 3, "cols": 2,
         "row_stride": 4, "rows_stored": "reversed"}
    check("table: reversed rows come back top row first", hm.table(m, t), [[3.1, 3.2], [2.1, 2.2], [1.1, 1.2]])
    check("table: as stored", hm.table(m, dict(t, rows_stored="as shown")), [[1.1, 1.2], [2.1, 2.2], [3.1, 3.2]])
    check("table: int32", hm.table(m, {"name": "P", "id": 20, "type": "int32", "divide_by": 10, "rows": 1,
                                         "cols": 2, "row_stride": 2, "rows_stored": "as shown"}), [[900.0, 750.0]])
    v = hm.table(m, {"name": "K", "id": 30, "type": "int32", "divide_by": 100, "rows": 1, "cols": 2,
                     "row_stride": 2, "rows_stored": "as shown", "convert": "kPa gauge to psi"})
    check("table: kPa gauge to psi", [round(x, 2) for x in v[0]], [10.0, 20.0])
    v = hm.table(m, {"name": "K", "id": 30, "type": "int32", "divide_by": 100, "rows": 1, "cols": 2,
                     "row_stride": 2, "rows_stored": "as shown", "convert": "per kPa to per psi"})
    check("table: per kPa to per psi (a gain)", [round(x, 2) for x in v[0]], [475.39, 950.79])
    raises("table: missing entry refused", lambda: hm.table(m, dict(t, id=99)), "is not in")
    raises("table: too short refused", lambda: hm.table(m, dict(t, rows=4)), "too short")
    ids = {"tables": [t, dict(t, name="U", id=10)], "not_located": []}
    cmp_ = hm.compare(m, ids, {"T": [[3.1, 3.2], [2.1, 2.2], [1.1, 1.2]], "U": [[3.1, 3.2], [2.1, 2.2], [1.1, 1.3]]})
    check("compare: identical copy agrees", cmp_[0]["verdict"], "every cell agrees")
    check("compare: one wrong cell is caught", cmp_[1]["verdict"], "1 cells differ")
    check("compare: half rounds up, as NSP does", hm._half_up(0.865, 2), 0.87)
    dup = td / "dup.xml"
    dup.write_text(doc([(10, "00"), (10, "01")]), encoding="utf-8")
    raises("read: a repeated entry refused", lambda: hm.read(dup), "appears twice")
    junk = td / "junk.xml"
    junk.write_text("<?xml version='1.0'?><Other/>", encoding="utf-8")
    raises("read: not a map refused", lambda: hm.read(junk), "not an unlocked Haltech map")
    idf = td / "ids.json"
    idf.write_text(json.dumps({"tables": [t, t]}), encoding="utf-8")
    raises("ids: an id listed twice refused", lambda: hm.read_ids(idf), "listed twice")

CAR = pathlib.Path(__file__).parents[1] / "cars/maserati-biturbo"
if (CAR / "source/dyno run.e750-3-07-1.map.xml").exists():
    real = parsers.parse(CAR / "source/maserati.nsptables")
    mx = real["map_xml"]
    check("real: firmware in the map is 3.07.01", mx["version"].startswith("03.07.01"), True)
    check("real: definition is Elite750_3.07.1's", mx["hdef_md5"], "EFA1D7FDFE061942F496667254E56637")
    check("real: 5232 entries", mx["entries"], 5232)
    check("real: the serial number never leaves the parser",
          "150600141112" in json.dumps({k: v for k, v in mx.items()}), False)
    check("real: 50 tables located (37, then 13 from hidden pages)", len(mx["check"]), 50)
    hid = {"Boost Control Delay", "Boost Control Long Term Trim Gain", "Boost Control Closed Loop Base Output",
           "Boost Control Integral Gain", "Boost Control Output Air Temperature Correction",
           "Boost Control Target Pressure Air Temperature Correction",
           "Boost Control Target Pressure Coolant Temperature Correction",
           "Boost Control Target Pressure Flex Fuel Composition Correction", "Launch Control Fuel Correction",
           "Launch Control Ignition", "Evap O2 Active Duty Cycle", "Evap O2 Inactive Duty Cycle",
           "Lambda Fuel Composition Correction"}
    check("real: the 13 hidden-page tables located, each with its own column axis (not a neighbour's)",
          hid - {t["name"] for t in hm.read_ids(CAR / "data/haltech-elite750-3.07.1-map-ids.json")["tables"]
                 if (t.get("axis_check") or {}).get("cols") and t["axis_check"]["cols"]["entry"] > t["id"]},
          set())
    check("real: identical Thermofan tables stay unlocated (which fan is which is unknown)",
          sum(x["name"].startswith("Thermofan") for x in mx["not_located"]), 4)
    check("real: all six Ignition Tuning tables located, axis confirmed",
          {"Air Temperature Ignition Correction", "Coolant Temperature Ignition Correction",
           "Cranking Ignition Angle", "Post Start Ignition Correction",
           "RPM Limiter Ignition Correction", "Zero Demand Ignition Angle"}
          - {t["name"] for t in hm.read_ids(CAR / "data/haltech-elite750-3.07.1-map-ids.json")["tables"]
             if (t.get("axis_check") or {}).get("cols")},
          set())
    check("real: every located table agrees with NSP on every cell",
          [r["name"] for r in mx["check"] if r["agree"] != r["cells"]], [])
    by = {r["name"]: r for r in mx["check"]}
    check("real: Base Fuel is entry 2677, 304 cells", (by["Base Fuel"]["id"], by["Base Fuel"]["cells"]), (2677, 304))
    check("real: Target Lambda stored finer than shown (0.865 shown 0.87)",
          round(by["Target Lambda"]["max_stored_extra"], 6), 0.005)
    check("real: MAP Filter Scale, a coincidence, is not located",
          "MAP Filter Scale" in [x["name"] for x in mx["not_located"]], True)
    ids = hm.read_ids(CAR / "data/haltech-elite750-3.07.1-map-ids.json")
    m = hm.read(CAR / "source/dyno run.e750-3-07-1.map.xml")
    few = [t["name"] for t in ids["tables"]
           if len({round(v, 6) for r in hm.table(m, t) for v in r}) < 8 and not (t.get("axis_check") or {}).get("cols")]
    check("real: no low-information table kept without its axis", few, [])
    # A table's own axis sits after it; one before it is the previous table's identical
    # axis (four entries were recorded that way until 5 Dec 2026, from a search that
    # scanned upward from T-10). No axis entry belongs to two tables.
    claims = {}
    for t in ids["tables"]:
        for a in (t.get("axis_check") or {}).values():
            claims.setdefault(a["entry"], []).append(t["name"])
    check("real: no axis entry claimed by two tables", {k: v for k, v in claims.items() if len(v) > 1}, {})
    check("real: every confirmed axis sits after its table",
          [t["name"] for t in ids["tables"] for a in (t.get("axis_check") or {}).values() if a["entry"] < t["id"]], [])
    # Idle Control Long Term Trim: its coolant axis exists in exactly one entry (2377), far from the
    # table (3102), so it stays a candidate. If that ever stops being true, this should fail.
    import struct
    ax = [(i, o) for (i, a), b in m["entries"].items() for o in range(0, max(0, len(b) // 4 - 7))
          if [struct.unpack_from(">i", b, (o + k) * 4)[0] for k in range(8)]
          == [2531, 2731, 2931, 3131, 3331, 3431, 3531, 3631]]
    ltt = [t for t in ids["tables"] if t["name"] == "Idle Control Long Term Trim"][0]
    check("real: LTT coolant axis in one entry only, kept as a candidate, not confirmed",
          (ax, ltt["axis_candidate"]["cols"]["entry"], ltt["axis_check"]), ([(2377, 0)], 2377, None))
    ign = hm.table(m, [t for t in ids["tables"] if t["name"] == "Base Ignition Angle"][0])
    check("real: base ignition 10000 RPM / -14.5 psi from the map", ign[0][0], 34.0)
    # Haltech's map password is known here only by its sha256; any 32-hex token
    # in the repo's code or data that hashes to it would be a leak.
    import hashlib, re
    PW_SHA = "0ca18baedaff17a3789d3353d21ecd4d3115f50f7d07791cb0b5ebcaa005db3b"
    leaked = [str(p) for p in pathlib.Path(__file__).parents[1].rglob("*")
              if p.is_file() and p.suffix in (".py", ".json", ".md", ".html", ".txt")
              and ".git" not in p.parts
              and any(hashlib.sha256(tok.encode()).hexdigest() == PW_SHA
                      for tok in set(re.findall(r"[0-9A-Fa-f]{32}", p.read_text(encoding="utf-8", errors="ignore"))))]
    check("real: the repo never holds Haltech's map password", leaked, [])

print(f"{ok} checks passed")
