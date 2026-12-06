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
    # Fuel Flow Rate tuning (FP Miata, 3.01.2): stored x 600/3785.411784 is US gal/hr on screen.
    check("table: x10 cc/min to US gal/hr (Base Fuel 657 is 104.14, Cranking 3000 is 475.51)",
          [hm._half_up(hm.CONVERT["x10 cc/min to US gal/hr"](v), 2) for v in (657, 538, 3000, 500)],
          [104.14, 85.27, 475.51, 79.25])
    # Oil Pressure Minimum (FP Miata): kPa absolute x10 against 101.3, shown in psi gauge.
    check("table: kPa absolute (101.3) to psi gauge; 101.325 would show 4.3, NSP shows 4.4",
          ([hm._half_up(hm.CONVERT["kPa absolute (101.3) to psi gauge"](v / 10), 1) for v in (1313, 1713, 4013)],
           hm._half_up((131.3 - 101.325) / 6.89476, 1)),
          ([4.4, 10.2, 43.5], 4.3))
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

# The FP Miata (Elite 1000 V3.01.2): its unlocked map is NOT kept (temporary only),
# so the ids file is checked here by shape and layout; the cell check re-runs
# only when FP_MAP_XML names a fresh temporary unlock.
FP = pathlib.Path(__file__).parents[1] / "cars/fp-miata"
FPIDS = FP / "data/haltech-elite1000-3.01.2-map-ids.json"
if FPIDS.exists():
    import os
    fids = hm.read_ids(FPIDS)
    fp = parsers.parse(FP / "source/fp-miata.nsptables")
    check("fp ids: definition is Elite 1000 3.01.2's, not the Maserati's",
          (fids["hdef_md5"], fids["hdef_md5"] != "EFA1D7FDFE061942F496667254E56637"),
          ("F84BCB9DB3E09A5C77111D102C099022", True))
    check("fp ids: reviewed, not a draft", ("draft" in fids, fids["about"].startswith("DRAFT")), (False, False))
    check("fp ids: 37 tables, 1692 cells and 50 axes verified against NSP on 6 Dec 2026 (17 from hidden pages)",
          (len(fids["tables"]), fids["verified"]["cells_agreeing"], fids["verified"]["axes_agreeing"],
           sum(t["rows"] * t["cols"] for t in fids["tables"]),
           sum(len(t.get("axis_check") or {}) for t in fids["tables"])),
          (37, 1692, 50, 1692, 50))
    check("fp ids: the unlocked map it was verified on is 3.01.2 and is not in the repo",
          (fids["verified"]["map_version"].startswith("03.01.02"),
           [p.name for p in FP.rglob("*") if p.name.endswith(".map.xml") or p.name.endswith(".xml") and "map" in p.name]),
          (True, []))
    fc = {}
    from parsers import haltech_nsp as hn
    fc = hn.nsp_copies(fp)
    check("fp ids: every located table has an NSP copy of the same shape",
          [t["name"] for t in fids["tables"]
           if t["name"] not in fc or (len(fc[t["name"]]), len(fc[t["name"]][0])) != (t["rows"], t["cols"])], [])
    check("fp ids: every NSP copy is either located or listed as not located, with a reason",
          sorted(set(fc) - {t["name"] for t in fids["tables"]} - {x["name"] for x in fids["not_located"]}), [])
    fclaims = {}
    for t in fids["tables"]:
        for a in (t.get("axis_check") or {}).values():
            fclaims.setdefault(a["entry"], []).append(t["name"])
    check("fp ids: every confirmed axis sits after its own table, within 10 entries",
          [t["name"] for t in fids["tables"] for a in (t.get("axis_check") or {}).values()
           if not 0 < a["entry"] - t["id"] <= 10], [])
    check("fp ids: no axis claimed twice, none on another table's id, none marked shared",
          ({k: v for k, v in fclaims.items() if len(v) > 1}, sorted(set(fclaims) & {t["id"] for t in fids["tables"]}),
           [t["name"] for t in fids["tables"] for a in (t.get("axis_check") or {}).values() if a.get("shared_with")]),
          ({}, [], []))
    fby = {t["name"]: t for t in fids["tables"]}
    check("fp ids: Base Fuel 2677 at 19 x 21 and Base Ignition 38 at 19 x 20 (the Maserati's 16 and 22)",
          [(fby[n]["id"], fby[n]["rows"], fby[n]["cols"]) for n in ("Base Fuel", "Base Ignition Angle")],
          [(2677, 19, 21), (38, 19, 20)])
    check("fp ids: Fuel Flow Rate tables read in US gal/hr; oil pressure minimum against 101.3 kPa",
          sorted((t["name"], t["convert"]) for t in fids["tables"] if t["convert"]),
          [("Base Fuel", "x10 cc/min to US gal/hr"), ("Fuel Cranking", "x10 cc/min to US gal/hr"),
           ("Oil Pressure Minimum", "kPa absolute (101.3) to psi gauge"),
           ("Transient Throttle Fuel Enrichment Rate", "x10 cc/min to US gal/hr")])
    check("fp ids: every axis unit is one the locator knows",
          [a["units"] for t in fids["tables"] for a in (t.get("axis_check") or {}).values()
           if a["units"] not in __import__("parsers.haltech_map_locator", fromlist=["x"]).AXIS_UNITS], [])
    check("fp ids: the five cross-firmware tables, each resolved; none of the Maserati's carried without a copy",
          [(x["name"], x["resolved"].split(":")[0]) for x in fids["cross_firmware"]["tables"]],
          [("Base Fuel", "located here from the FP copy"), ("Base Ignition Angle", "located here from the FP copy"),
           ("Trigger Arming Voltage", "not carried"), ("Idle Control Min Output", "located here from the FP copy read on the hidden Idle Control page"),
           ("Idle Control Long Term Trim", "not carried")])
    check("fp ids: not located - prime pulse (fl oz), firing angle (4 entries), dead time, MAP filter, zero table",
          sorted(x["name"] for x in fids["not_located"] if "found_by" not in x and x["name"] in (
              "Fuel Prime Pulse", "Injection Stage 1 Dead Time", "Injection Stage 1 Firing Angle BTDC",
              "Manifold Pressure Filter Scale", "Transient Throttle Ignition Correction")),
          ["Fuel Prime Pulse", "Injection Stage 1 Dead Time", "Injection Stage 1 Firing Angle BTDC",
           "Manifold Pressure Filter Scale", "Transient Throttle Ignition Correction"])
    check("fp ids: hidden pages - 17 located, 8 not, none left unsearched",
          (len([t for t in fids["tables"] if "found_by" in t]),
           sorted(x["name"] for x in fids["not_located"]
                  if x["name"] not in ("Fuel Prime Pulse", "Injection Stage 1 Dead Time",
                                       "Injection Stage 1 Firing Angle BTDC", "Manifold Pressure Filter Scale",
                                       "Transient Throttle Ignition Correction")),
           [x["name"] for x in fids["not_located"] if x["why"].startswith("not searched")]),
          (17, ["Fuel Pump Table", "Idle Control Derivative Gain", "Idle Control Long Term Trim",
                "Idle Control Long Term Trim Gain", "Idle Control Proportional Gain",
                "Knock Control Bank 1 Long Term Trim", "Knock Control Bank 2 Long Term Trim",
                "RPM Limiter Fuel Amount Correction"], []))
    ft = {t["name"]: t for t in fids["tables"]}
    check("fp ids: thermo fans 1-4 at 3275, 3280, 5327, 6239, told apart by axis channel and stored on/off temps",
          [(ft[f"Thermofan {n} Duty Cycle"]["id"], ft[f"Thermofan {n} Duty Cycle"]["axis_check"]["cols"]["entry"])
           for n in (1, 2, 3, 4)], [(3275, 3278), (3280, 3283), (5327, 5330), (6239, 6242)])
    check("fp ids: idle min output sits at the Maserati's id, 5887; idle integral gain at the Maserati's 3031",
          (ft["Idle Control Min Output"]["id"], ft["Idle Control Integral Gain"]["id"]), (5887, 3031))
    check("fp ids: the parser's own check finds nothing out of place",
          {k: fp["map_ids"][k] for k in ("no_copy", "axis_before_table", "axis_claimed_twice", "axis_on_a_table_id")},
          {"no_copy": [], "axis_before_table": [], "axis_claimed_twice": {}, "axis_on_a_table_id": []})
    x = os.environ.get("FP_MAP_XML")
    if x:
        fm = hm.read(x)
        check("fp ids (FP_MAP_XML): the map is the one verified", fm["sha256"], fids["verified"]["map_xml_sha256"])
        check("fp ids (FP_MAP_XML): every located table agrees with NSP on every cell",
              [r["name"] for r in hm.compare(fm, fids, fc) if r["agree"] != r["cells"]], [])
        check("fp ids (FP_MAP_XML): the serial never leaves the reader",
              "SerialNumber" in json.dumps({k: v for k, v in fm.items() if k != "entries"}), False)

print(f"{ok} checks passed")
