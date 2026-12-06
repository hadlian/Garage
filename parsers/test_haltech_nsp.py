#!/usr/bin/env python3
"""Self-contained tests for the Haltech NSP readers.

    python3 parsers/test_haltech_nsp.py

No Haltech file is committed yet. The .nexmap here is a synthetic WinZip-AES
zip built byte by byte (a hash stream stands in for the ciphertext), shaped
like the observed one: one member `_map`, flag bit 0, method 99, AE-1 extra.
The table copies reproduce the shape and the controlled edit of 3 Dec 2026
(formats/haltech_nsp_map.json), not the tune.
"""
import hashlib
import json
import pathlib
import struct
import sys
import tempfile
import zlib

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
import parsers
from parsers import haltech_nsp as h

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
    raise AssertionError(f"{label}: accepted")


def fake_nexmap(plain_size, crc, seed, ae=1):
    """A one-member WinZip-AES zip. The body is a hash stream, not ciphertext;
    describe_nexmap reads only headers, which is the point."""
    name = b"_map"
    extra = struct.pack("<HHH2sBH", 0x9901, 7, ae, b"AE", 3, 8)
    body = b"".join(hashlib.sha256(seed + bytes([i])).digest() for i in range(8))
    crc = crc if ae == 1 else 0
    local = struct.pack("<4sHHHHHIIIHH", b"PK\x03\x04", 51, 1, 99, 0, 0,
                        crc, len(body), plain_size, len(name), len(extra))
    local += name + extra + body
    central = struct.pack("<4sHHHHHHIIIHHHHHII", b"PK\x01\x02", 51, 51, 1, 99, 0, 0,
                          crc, len(body), plain_size, len(name), len(extra), 0, 0, 0,
                          0, 0) + name + extra
    end = struct.pack("<4sHHHHIIH", b"PK\x05\x06", 0, 0, 1, 1, len(central),
                      len(local), 0)
    return local + central + end


ROWS = [10000, 8000, 7000, 6000, 5000, 4500, 4000, 3500, 3000, 2500, 2000, 1500,
        1000, 500, 0]
COLS = [-14.5, -11.6, -8.7, -5.8, -2.9, 0.0, 2.9, 5.8, 8.7, 11.6, 14.5, 17.4,
        20.3, 23.2, 26.1, 29.0]


def grid_text(cells):
    return "\r\n".join("\t".join(f"{v:.2f}" for v in r) for r in cells)


base = [[round(0.80 + 0.01 * ((i + j) % 15), 2) for j in range(16)] for i in range(15)]
base[1][10] = 0.83                       # 8000 RPM / 14.5 psi, as on the car
edited = [r[:] for r in base]
edited[1][10] = 0.84                     # controlled edit 1

with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)

    # ------------------------------------------------------------- .nexmap
    orig = td / "orig.e750-3-07-1.nexmap"
    same = td / "copy.e750-3-07-1.nexmap"
    edit = td / "edit1.e750-3-07-1.nexmap"
    ae2 = td / "ae2.nexmap"
    orig.write_bytes(fake_nexmap(571639, 0xB6B275B7, b"a"))
    same.write_bytes(fake_nexmap(571639, 0xB6B275B7, b"b"))   # other bytes, same tune
    edit.write_bytes(fake_nexmap(571639, 0xBA7D703D, b"c"))
    ae2.write_bytes(fake_nexmap(571639, 0xB6B275B7, b"d", ae=2))

    check("nexmap detects", parsers.detect(orig), "haltech_nexmap")
    check("nexmap passes its sniff", parsers.sniff(orig), True)
    check("the AiM zip sniff no longer claims a nexmap",
          parsers.sniff(orig, "aim_zconf"), False)
    for fmt, entry in parsers.REGISTRY.items():
        if entry["sniff"] and fmt != "haltech_nexmap":
            check(f"{fmt} sniff rejects the nexmap", parsers.sniff(orig, fmt), False)

    d = parsers.parse(orig)
    m = d["members"][0]
    check("one member, _map", [x["name"] for x in d["members"]], ["_map"])
    check("encrypted", m["encrypted"], True)
    check("AES envelope", m["aes"], {"version": "AE-1", "vendor": "AE",
                                     "bits": 256, "inner_method": "deflate"})
    check("plaintext CRC read in the clear", m["plain_crc32"], "b6b275b7")
    check("nothing readable", d["readable_members"], [])
    check("no calibration values returned", "tables" in d, False)

    check("same tune in different bytes", h.same_tune(orig, same), True)
    check("an edit changes the tune", h.same_tune(orig, edit), False)
    check("AE-2 zeroes the CRC, so no verdict", h.same_tune(orig, ae2), None)

    # --------------------------------------------------------- table copies
    (td / "target-lambda.txt").write_text(grid_text(base), encoding="utf-8", newline="")
    (td / "target-lambda1.txt").write_text(grid_text(edited), encoding="utf-8",
                                           newline="")
    manifest = {
        "format": "haltech_nsp_tables",
        "ecu": {"shows": "Elite 750 ECU V3.07.1 - Release"},
        "map": orig.name,
        "tables": [{
            "name": "Target Lambda", "path": "Fuel Tuning / Target Lambda",
            "file": "target-lambda.txt", "unit": "lambda", "limits": [0.48, 1.36],
            "rows": {"name": "RPM", "unit": "RPM", "values": ROWS},
            "cols": {"name": "Manifold Pressure", "unit": "psi", "values": COLS},
            "axes_provenance": "synthetic"}],
    }
    mf = td / "car.nsptables"
    mf.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    check("manifest detects", parsers.detect(mf), "haltech_nsp_tables")
    check("manifest passes its sniff", parsers.sniff(mf), True)
    for fmt, entry in parsers.REGISTRY.items():
        if entry["sniff"] and fmt != "haltech_nsp_tables":
            check(f"{fmt} sniff rejects the manifest", parsers.sniff(mf, fmt), False)

    t = parsers.parse(mf)["tables"][0]
    check("shape is rows x cols", t["shape"], [15, 16])
    check("2 decimals", t["decimals"], [2])
    check("nothing outside the limits", t["outside_limits"], [])
    check("screen order: line 2 value 11 is 8000 RPM / 14.5 psi",
          h.cell(t, 8000, 14.5), 0.83)
    check("top-left is 10000 RPM / -14.5 psi", h.cell(t, 10000, -14.5), base[0][0])

    b, _ = h.read_cells((td / "target-lambda1.txt").read_text(encoding="utf-8"))
    check("controlled edit reads back as exactly one cell",
          h.diff_cells(t["cells"], b, ROWS, COLS), [(8000, 14.5, 0.83, 0.84)])


    # ------------------------------------------------- F4 functions, read first
    def fl(cols, complete=False, not_seen="the rest"):
        return {"format": "haltech_nsp_functions", "source": "synthetic",
                "coverage": {"complete": complete, "not_seen": not_seen},
                "columns": cols}
    good = fl({"left": [{"name": "Fuel Pump", "state": "enabled", "pin": "DPO 5",
                         "page": {"Prime Time": "synthetic"}},
                        {"name": "Thermofan 1", "state": "enabled", "pin": "dpo 3"},
                        {"name": "Boost Control", "state": "off"},
                        {"name": "Reverse Switch", "state": "flagged"}],
               "right": [{"name": "Idle Control", "state": "enabled"}]})
    ff = td / "nsp-functions.json"
    ff.write_text(json.dumps(good), encoding="utf-8")
    fx = h.read_functions(ff)
    check("functions: enabled", fx["enabled"], ["Fuel Pump", "Thermofan 1", "Idle Control"])
    check("functions: flagged kept apart from enabled", fx["flagged"], ["Reverse Switch"])
    check("functions: a page not read yet has no pin", fx["pins"]["Idle Control"], None)
    check("functions: pins claimed", h.pin_assignments(fx),
          {"DPO 5": ["Fuel Pump"], "dpo 3": ["Thermofan 1"]})
    check("functions: incomplete list says so", fx["complete"], False)
    todo = h.reading_list(fx)
    check("reading list: finish F4 first, then unread enabled, then flagged",
          [t["what"] for t in todo],
          ["rest of the F4 list", "Thermofan 1", "Idle Control", "Reverse Switch"])
    check("reading list: a function whose pin and page are read drops off",
          "Fuel Pump" in [t["what"] for t in todo], False)
    check("reading list: pin read, page not - asks for the page only",
          todo[1]["bring"], "screenshots of its page (settings)")
    noted = json.loads(ff.read_text(encoding="utf-8"))
    noted["columns"]["left"][3]["page_note"] = "synthetic: read, red marker on Input Mode"
    nf = td / "noted.json"
    nf.write_text(json.dumps(noted), encoding="utf-8")
    check("reading list: a flagged function whose page is noted drops off",
          "Reverse Switch" in [t["what"] for t in h.reading_list(h.read_functions(nf))], False)

    # NSP's IO Report fills every pin at once.
    io_doc = {"format": "haltech_nsp_io_report", "source": "synthetic", "connector": "A",
              "assigned": [{"group": "Digital Pulsed Outputs", "resource": "DPO 2",
                            "pin": "A1", "wire": "V/BR", "function": "Idle Control",
                            "as_shown": "Main Output for Idle Control"},
                           {"group": "Injection", "resource": "INJ1", "pin": "A19",
                            "wire": "L", "function": "", "as_shown": "Cyl 1"}],
              "available": [{"resource": "DPO 1", "pin": "A18", "wire": "V/B"}]}
    iof = td / "io.json"
    iof.write_text(json.dumps(io_doc), encoding="utf-8")
    io = h.read_io_report(iof)
    fx2 = h.apply_io_report(h.read_functions(ff), io)
    check("IO report: fills an unread pin", fx2["pins"]["Idle Control"], "A1 (DPO 2)")
    check("IO report: keeps a pin already read", fx2["pins"]["Fuel Pump"], "DPO 5")
    check("IO report: Idle Control now wants its page only",
          [t["bring"] for t in h.reading_list(fx2) if t["what"] == "Idle Control"],
          ["screenshots of its page (settings)"])
    io_doc["assigned"][0]["function"] = "Boost Control"
    iof.write_text(json.dumps(io_doc), encoding="utf-8")
    try:
        h.apply_io_report(h.read_functions(ff), h.read_io_report(iof))
        check("IO report: refuses a function F4 has off", "accepted", "refused")
    except ValueError:
        check("IO report: refuses a function F4 has off", "refused", "refused")
    io_doc["assigned"][0]["function"] = "Idle Control"
    io_doc["assigned"][1]["pin"] = "A1"
    iof.write_text(json.dumps(io_doc), encoding="utf-8")
    try:
        h.read_io_report(iof)
        check("IO report: refuses one pin assigned twice", "accepted", "refused")
    except ValueError:
        check("IO report: refuses one pin assigned twice", "refused", "refused")
    check("reading list: with no F4 list, read F4 first",
          [t["what"] for t in h.reading_list(None)], ["F4 function list"])

    manifest["functions"] = ff.name
    mf.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    check("manifest reads the F4 list first",
          parsers.parse(mf)["functions"]["enabled"], fx["enabled"])
    del manifest["functions"]
    mf.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    check("a manifest without an F4 list says so", parsers.parse(mf)["functions"], None)

    def refuse(label, d, needle):
        ff.write_text(json.dumps(d), encoding="utf-8")
        raises(label, lambda: h.read_functions(ff), needle)
    refuse("functions: duplicate name",
           fl({"left": [{"name": "A", "state": "off"}], "right": [{"name": "A", "state": "off"}]}),
           "twice")
    refuse("functions: unknown state",
           fl({"left": [{"name": "A", "state": "on"}]}), "state")
    refuse("functions: a pin on a function that is off",
           fl({"left": [{"name": "A", "state": "off", "pin": "DPO 1"}]}), "names pin")
    refuse("functions: complete but naming what was not seen",
           fl({"left": [{"name": "A", "state": "off"}]}, complete=True), "complete")

    # ---------------------------------------------------- refusals, not guesses
    raises("ragged grid", lambda: h.read_cells("1.00\t1.00\r\n1.00"), "ragged")
    raises("text in a cell", lambda: h.read_cells("1.00\tRPM"), "not a number")
    raises("empty copy", lambda: h.read_cells("\r\n"), "no cells")
    short = dict(manifest, tables=[dict(manifest["tables"][0],
                                        rows=dict(manifest["tables"][0]["rows"],
                                                  values=ROWS[:-1]))])
    bad = td / "short.nsptables"
    bad.write_text(json.dumps(short), encoding="utf-8")
    raises("axes that do not fit the grid", lambda: h.parse_tables(bad), "breakpoints")
    wild = [r[:] for r in base]
    wild[14][0] = 1.50
    (td / "target-lambda.txt").write_text(grid_text(wild), encoding="utf-8", newline="")
    check("a cell past NSP's limit is reported",
          parsers.parse(mf)["tables"][0]["outside_limits"], [(0, -14.5, 1.5)])

# ------------------------------------------------- the committed car's files
# Pinned to what was read off NSP on 3 Dec 2026 (formats/haltech_nsp_map.json).
CAR = pathlib.Path(__file__).parents[1] / "cars/maserati-biturbo/source"
if CAR.exists():
    real = parsers.parse(CAR / "maserati.nsptables")
    check("real: ECU as NSP shows it", real["ecu"]["shows"],
          "Elite 750 ECU V3.07.1 - Release")
    t = real["tables"][0]
    check("real: Target Lambda is 15 x 16", t["shape"], [15, 16])
    check("real: 2 decimals", t["decimals"], [2])
    check("real: every cell inside NSP's limits", t["outside_limits"], [])
    for (r, c), v in {(10000, -14.5): 0.86, (10000, 29.0): 0.74,
                      (8000, 14.5): 0.83, (0, 29.0): 0.83,
                      (0, -14.5): 1.00}.items():
        check(f"real: {r} RPM / {c} psi (screenshot)", h.cell(t, r, c), v)
    ev, _ = h.read_cells((CAR / "evidence/edit1-target-lambda.txt")
                         .read_text(encoding="utf-8"))
    check("real: controlled edit 1 is exactly one cell",
          h.diff_cells(t["cells"], ev, t["rows"]["values"], t["cols"]["values"]),
          [(8000, 14.5, 0.83, 0.84)])
    by = {t["name"]: t for t in real["tables"]}
    check("real: base fuel and ignition read", sorted(by),
          ["Base Fuel", "Base Ignition Angle", "Target Lambda"])
    bf, bi = by["Base Fuel"], by["Base Ignition Angle"]
    check("real: Base Fuel is 19 x 16", bf["shape"], [19, 16])
    check("real: Base Ignition is 19 x 22", bi["shape"], [19, 22])
    for t in (bf, bi):
        check(f'real: {t["name"]} inside NSP\'s limits', t["outside_limits"], [])
    for (r, c), v in {(10000, -14.5): 62.7, (10000, 14.5): 77.5,
                      (0, 14.5): 66.3, (1500, -11.6): 49.9}.items():
        check(f"real: base fuel {r} RPM / {c} psi (screen and copy)", h.cell(bf, r, c), v)
    for (r, c), v in {(10000, -14.5): 34.0, (10000, 31.9): 10.1,
                      (0, 31.9): -5.0, (4000, -11.6): 42.4}.items():
        check(f"real: base ignition {r} RPM / {c} psi (screen and copy)", h.cell(bi, r, c), v)
    # NSP's Haltech CAN System page, and the dash's CAN1 stream against
    # Haltech's broadcast spec (the car's data file).
    can = real["can_system"]
    check("CAN: port is the main connector", can["haltech_can"]["port"]["value"],
          "Main Connectors")
    check("CAN: only WBC-1 is on", [x["device"] for x in can["haltech_can"]["devices"]
                                    if x["enabled"]], ["WBC-1 (Box A)"])
    check("CAN: OBDII CAN port off", can["obdii_can"]["port"], "None")
    check("unit: K to C", h._to_unit("K", 0.1, 0, "C"), (0.1, -273.15))
    g, o = h._to_unit("K", 0.1, 0, "F")
    check("unit: K to F", (round(g, 6), round(o, 6)), (0.18, -459.67))
    check("unit: unrelated units refused", h._to_unit("kPa", 0.1, 0, "F"), None)
    spec = json.loads((CAR.parent / "data/haltech-can-broadcast-v2.json")
                      .read_text(encoding="utf-8"))
    zc = parsers.parse(CAR / "MXS 1.2 Strada 2024-06-26.zconfig")
    st = [x for x in zc["streams"] if x["name"] == "CAN1 Stream"][0]["decoded"]
    cmp_ = h.compare_stream(spec, st["channels"], st["bitrate"])
    check("CAN: dash bit rate matches Haltech's", cmp_["bitrate_matches"], True)
    verdict = {r["channel"]: r["verdict"] for r in cmp_["rows"]}
    check("CAN: 11 dash channels compared", len(verdict), 11)
    check("CAN: every channel but OAT matches",
          sorted(k for k, v in verdict.items() if v != "matches"), ["OAT"])
    check("CAN: OAT is scaled differently", verdict["OAT"], "scaling differs")
    check("CAN: AFR reads Wideband Overall",
          [r["spec"]["channel"] for r in cmp_["rows"] if r["channel"] == "AFR"],
          ["Wideband Overall"])
    nm = parsers.parse(CAR / real["map"])
    check("real: the map's tune CRC", nm["members"][0]["plain_crc32"], "b6b275b7")
    check("real: the map's tune size", nm["members"][0]["size"], 571639)

    # The vendored connector sheet (Haltech HT-150402 p.14): every pin once,
    # and the fixed ones the page relies on.
    po = json.loads((CAR.parent / "data/haltech-elite-750-pinout.json")
                    .read_text(encoding="utf-8"))
    pins = {p["pin"]: p for p in po["connectors"][0]["pins"]}
    check("pinout: 34 pins, 1-34, each once", sorted(pins), list(range(1, 35)))
    for n, fn in {3: "IGN 1", 19: "INJ 1", 26: "+12V ECU / INJECTOR PWR",
                  31: "TRIGGER +", 32: "HOME +", 24: "DPO 5"}.items():
        check(f"pinout: pin {n}", pins[n]["function"], fn)

    # NSP's F4 function list, read first through the manifest.
    fx = real["functions"]
    check("F4: read through the manifest", fx is not None, True)
    check("F4: 148 functions, the whole list", fx["count"], 148)
    check("F4: enabled, as the screenshots show them", sorted(fx["enabled"]),
          ["Coolant Temperature Sensor", "Flat Shift", "Fuel Pump", "Idle Control",
           "Intake Air Temperature Sensor", "Manifold Pressure Sensor", "O2 Control",
           "Oil Pressure Sensor", "RPM Limiter", "Throttle Position Sensor",
           "Transient Throttle", "Vehicle Speed Drive Train Sensor",
           "Wideband O2 1 Sensor", "Wideband O2 Sensors"])
    check("F4: Reverse Switch is the one flagged red", fx["flagged"], ["Reverse Switch"])
    for n in ("Boost Control", "Thermofan 1", "Tachometer", "Battery Voltage"):
        check(f"F4: {n} is off", n in fx["off"], True)
    check("F4: seen to the bottom, so marked complete", fx["complete"], True)
    check("real: reading list - every pin and page read, nothing left",
          [t["what"] for t in real["to_read"]], [])
    check("real: every enabled function has its page", sorted(fx["page_data"]),
          sorted(fx["enabled"]))
    check("real: Reverse Switch's page is noted", "Input Mode is blank"
          in fx["notes"]["Reverse Switch"], True)
    check("real: Reverse Switch's red is NSP's own error, quoted",
          all(s in fx["notes"]["Reverse Switch"] for s in
              ("This function has errors", "The value doesn't match any of the valid options")), True)
    tabs = {t["name"]: t for pg in fx["page_data"].values() for t in pg.get("tables", [])}
    for name, t in tabs.items():
        n = len(t["cols"]["values"])
        check(f"real page table {name}: every row as wide as its axis",
              {len(r) for r in t["cells"]}, {n})
        check(f"real page table {name}: as many rows as its row axis",
              len(t["cells"]), len(t["rows"]["values"]) if t.get("rows") else 1)
    check("real: rev limit at 104 F (copied)",
          tabs["Main RPM Limiter End RPM"]["cells"][0][3], 7000)
    check("real: learned fuel trim at 1000 RPM, -8.7 psi (copied)",
          tabs["O2 Control Bank 1 Long Term Fuel Trim (learned)"]["cells"][10][2], -23.8)
    check("real: idle target RPM rows on the unwired speed sensor",
          tabs["Idle Control target RPM"]["rows"]["name"], "Vehicle Speed Drive Train Sensor")

    # NSP's IO Report, read off the original map 3 Dec 2026.
    io = real["io_report"]
    check("IO report: read through the manifest", io is not None, True)
    check("IO report: pins from it", {k: v for k, v in fx["pins"].items() if v},
          {"Coolant Temperature Sensor": "A30 (AVI5)", "Fuel Pump": "A24 (DPO 5)",
           "Idle Control": "A1 (DPO 2)", "Intake Air Temperature Sensor": "A29 (AVI4)",
           "Manifold Pressure Sensor": "A15 (AVI3)", "Oil Pressure Sensor": "A2 (AVI1)",
           "Throttle Position Sensor": "A14 (AVI2)",
           "Wideband O2 1 Sensor": "WB1, no ECU pin (Wideband Inputs on Single Wideband Box)"})
    check("IO report: Vehicle Speed is enabled but has no pin",
          fx["pins"]["Vehicle Speed Drive Train Sensor"], "")
    wired = {int(r["pin"][1:]): r["wire"] for r in io["assigned"] + io["available"]
             if r.get("pin")}
    check("IO report: every one of the 34 pins accounted for", sorted(wired),
          list(range(1, 35)))
    for n, w in wired.items():
        check(f"IO report: pin A{n} wire agrees with Haltech's sheet",
              pins[n]["wire"].split(" ")[0], w)

    # NSP's Engine Configuration pages, read off the original map 3 Dec 2026.
    eng = real["engine_config"]
    check("engine: read through the manifest", eng is not None, True)
    pg = {x["nsp_path"]: x for x in eng["pages"]}
    main = pg["Engine Configuration"]
    check("engine: 2495 cc, 6 cylinders", (main["settings"]["Engine Capacity"],
          main["settings"]["Number of Cylinders"]), ("2495 cc", "6"))
    order = [c["cyl"] for c in sorted(main["cylinders"], key=lambda c: c["fire"])]
    check("engine: firing order 1-6-2-5-3-4", order, [1, 6, 2, 5, 3, 4])
    check("engine: odd-fire TDC gaps 90/150", h.tdc_gaps(main["cylinders"]),
          [90, 150, 90, 150, 90, 150])
    check("engine: gaps close the 720-degree cycle", sum(h.tdc_gaps(main["cylinders"])), 720)
    check("engine: banks alternate", [c["bank"] for c in sorted(main["cylinders"],
          key=lambda c: c["fire"])], [1, 2, 1, 2, 1, 2])
    check("tdc_gaps: wraps an even-fire four", h.tdc_gaps(
        [{"fire": i + 1, "tdc": 180 * i} for i in range(4)]), [180, 180, 180, 180])
    dw = pg["Engine Configuration / Ignition System / Dwell Time"]["tables"][0]
    check("engine: dwell copied, falls with voltage", dw["cells"][0],
          [3.0, 2.5, 2.2, 2.0, 1.9, 1.8])
    check("engine: dwell inside NSP's 0-16", all(0 <= v <= 16 for v in dw["cells"][0]), True)
    by_res = {r["resource"]: (r["pin"], r["wire"]) for r in io["assigned"]}
    for sub in ("Fuel System", "Ignition System"):
        w = pg[f"Engine Configuration / {sub} / Wiring"]["wiring"]
        check(f"engine: {sub} wiring page agrees with the IO Report",
              [(x["pin"], x["wire"]) for x in w], [by_res[x["resource"]] for x in w])
    with tempfile.TemporaryDirectory() as td2:
        bad = pathlib.Path(td2) / "bad-engine.json"
        bad.write_text(json.dumps({"format": "haltech_nsp_engine_config", "pages": [
            {"nsp_path": "x", "tables": [{"name": "t", "cols": {"values": [1, 2]},
                                          "cells": [[1]]}]}]}), encoding="utf-8")
        try:
            h.read_engine_config(bad)
            check("engine: short row refused", "read", "refused")
        except ValueError:
            check("engine: short row refused", "refused", "refused")

    # NSP's Sensors overview and Wiring pages, read off the original map 3 Dec 2026.
    sn = real["sensors"]
    check("sensors: read through the manifest", sn is not None, True)
    on = [x for g in sn["overview"]["groups"] for x in g["on"]]
    check("sensors: the six on", sorted(on), ["Air Temperature", "Coolant Temperature",
          "Manifold Pressure", "Oil Pressure", "Throttle Position", "Wideband O2"])
    vs = [g for g in sn["overview"]["groups"] if g["group"] == "Vehicle Speed"][0]
    check("sensors: overview has Vehicle Speed off", vs["off"], ["Vehicle Speed Sensor"])
    check("sensors: F4 still says the drive-train speed sensor is enabled (the conflict kept)",
          "Vehicle Speed Drive Train Sensor" in fx["enabled"], True)
    vsn = fx["notes"]["Vehicle Speed Drive Train Sensor"]
    check("sensors: Vehicle Speed explained - the page's own enable is off, the option inside it on",
          all(s in vsn for s in ("own enable beside the title is OFF", "inner option", "never saved")), True)
    for w in sn["wiring"]:
        r = by_res.get(w["resource"])
        check(f'sensors: {w["input"]} wiring agrees with the IO Report',
              (w["pin"], w["wire"]), r)
    dup = json.loads((CAR / "nsp-sensors.json").read_text(encoding="utf-8"))
    dup["overview"]["groups"][0]["off"].append("Throttle Position")
    with tempfile.TemporaryDirectory() as td3:
        bad = pathlib.Path(td3) / "dup.json"
        bad.write_text(json.dumps(dup), encoding="utf-8")
        try:
            h.read_sensors(bad)
            check("sensors: a sensor both on and off refused", "read", "refused")
        except ValueError:
            check("sensors: a sensor both on and off refused", "refused", "refused")

    # NSP's Fuel Tuning pages, copied off the original map 3 Dec 2026.
    ft = real["fuel_tuning"]
    check("fuel tuning: read through the manifest", ft is not None, True)
    fp = {x["nsp_path"]: x for x in ft["pages"]}
    check("fuel tuning: VE, MAP load, 37 psi base pressure",
          [fp["Fuel Tuning"]["settings"][k] for k in ("Tuning Method", "Fuel Load Type", "Base Fuel Pressure")],
          ["Volumetric Efficiency", "MAP Sensor", "37.0 psi"])
    ftab = {t["name"]: t for x in ft["pages"] for t in x.get("tables", [])}
    check("fuel tuning: ten tables", len(ftab), 10)
    for name, t in ftab.items():
        lo, hi = t["limits"]
        check(f"fuel tuning: {name} inside NSP's limits",
              all(lo <= v <= hi for row in t["cells"] for v in row), True)
    check("fuel tuning: coolant correction at -4 F, -14.5 psi (copied)",
          ftab["Coolant Temp Correction"]["cells"][-1][0], 45.1)
    check("fuel tuning: coolant correction at 14 F, -3.6 psi (copy, not the blurred screen)",
          ftab["Coolant Temp Correction"]["cells"][-2][2], 27.8)
    check("fuel tuning: MAP correction all zero",
          {v for row in ftab["MAP Correction"]["cells"] for v in row}, {0.0})
    check("fuel tuning: prime pulse falls as the engine warms",
          ftab["Fuel Prime Pulse"]["cells"][0] == sorted(ftab["Fuel Prime Pulse"]["cells"][0], reverse=True), True)
    check("fuel tuning: firing angle at 12000 RPM, -14.5 psi",
          ftab["Firing Angle BTDC"]["cells"][3][12], 462.0)
    check("fuel tuning: dead time copied", ftab["Dead Time"]["cells"][0],
          [2.0, 1.5, 1.2, 1.0, 0.8, 0.6])
    fc = ftab["Lambda Fuel Composition Correction"]["cells"]
    check("lambda corrections: both hidden pages read, both off; fuel comp table 11x16, -0.03 at 10000 RPM / 29 psi, 0 at idle",
          (fp["Fuel Tuning / Lambda Corrections"]["settings"], len(fc), len(fc[0]), fc[0][-1], fc[-1][0],
           fp["Fuel Tuning / Lambda Corrections / Generic Correction"]["settings"]["Target Lambda Generic Correction"][:4]),
          ({"Generic Correction": "Off", "Fuel Comp Correction": "Off"}, 11, 16, -0.03, 0.0, "0.00"))
    short = json.loads((CAR / "nsp-fuel-tuning.json").read_text(encoding="utf-8"))
    [t for x in short["pages"] for t in x.get("tables", []) if t.get("rows")][0]["cells"].pop()
    with tempfile.TemporaryDirectory() as td4:
        bad = pathlib.Path(td4) / "short.json"
        bad.write_text(json.dumps(short), encoding="utf-8")
        try:
            h.read_engine_config(bad)
            check("fuel tuning: a missing row refused", "read", "refused")
        except ValueError:
            check("fuel tuning: a missing row refused", "refused", "refused")

    # The dash's receive protocol as a standalone .xc1, and the dash's CAN output.
    xc1 = parsers.parse(CAR / "evidence/AIM_Maserati Halteck_@20230309_025856_001418.xc1")
    check("protocol: 11 slots, 1 Mbit/s", (len(xc1["channels"]), xc1["bitrate"]), (11, 1000000))
    check("protocol: every slot CFlg 0 (High to Low in Race Studio)",
          {c["cflg"] for c in xc1["channels"]}, {0})
    zch = {c["long_name"]: c for c in st["channels"]}
    for c in xc1["channels"]:
        z = zch[c["long_name"]]
        check(f'protocol: {c["long_name"]} same frame, bits and scaling as the dash copy',
              [c[k] for k in ("frame", "start_bit", "bit_length", "gain", "offset", "unit")],
              [z[k] for k in ("frame", "start_bit", "bit_length", "gain", "offset", "unit")])
    check("protocol: agrees with Haltech's spec except OAT",
          {r["channel"]: r["verdict"] for r in h.compare_stream(spec, xc1["channels"], xc1["bitrate"])["rows"]
           if r["verdict"] != "matches"}, {"OAT": "scaling differs"})
    tx = zc["can"]["transmitted"]
    sent = [t for t in tx if t["sent"]]
    check("dash output: 15 slots sent, all CAN Output1",
          (len(sent), {t["feature"].split("_")[0] for t in sent}), (15, {"CAN Output1"}))
    check("dash output: frames 0x600-0x603", sorted({t["id"] for t in sent}),
          ["0x600", "0x601", "0x602", "0x603"])
    check("dash output: 100 Hz", {t["hz"] for t in sent}, {100.0})
    check("dash output: CAN Output2 slots all off and unsent",
          {(t["enabled"], t["sent"]) for t in tx if t["feature"].startswith("CAN Output2")},
          {(False, False)})
    by_slot = {(t["id"], t["start_bit"]): t for t in sent}
    check("dash output: 0x600 bits 16-31 is MAP, bar to psi",
          (by_slot[("0x600", "16")]["channel"], by_slot[("0x600", "16")]["mult"]), ("MAP", 14.5038))
    check("dash output: coolant sent in F (x1.8 + 32)",
          (by_slot[("0x602", "0")]["mult"], by_slot[("0x602", "0")]["offs"]), (1.8, 32.0))

    # NSP's Ignition Tuning pages, copied off the original map 5 Dec 2026.
    it = real["ignition_tuning"]
    ip = {x["nsp_path"]: x for x in it["pages"]}
    check("ignition tuning: lock mode off, MAP load",
          [ip["Ignition Tuning"]["settings"][k] for k in ("Lock Mode", "Ignition Load Type")],
          ["Disabled", "MAP Sensor"])
    itab = {t["name"]: t for x in it["pages"] for t in x.get("tables", [])}
    check("ignition tuning: six tables, named apart from Fuel Tuning's",
          (len(itab), set(itab) & set(ftab)), (6, set()))
    for name, t in itab.items():
        check(f"ignition tuning: {name} inside -60..60",
              all(-60 <= v <= 60 for row in t["cells"] for v in row), True)
    check("ignition tuning: cranking 4 deg cold, 2 deg hot",
          (itab["Cranking Ignition Angle"]["cells"][0][0], itab["Cranking Ignition Angle"]["cells"][0][-1]), (4.0, 2.0))
    check("ignition tuning: zero demand 35 deg at 5000 RPM",
          itab["Zero Demand Ignition Angle"]["cells"][0][-1], 35.0)
    check("ignition tuning: hot coolant pulls 5 deg at boost",
          itab["Coolant Temperature Ignition Correction"]["cells"][0][-1], -5.0)
    gen = {k: v["settings"] for pg in (fp, ip) for k, v in pg.items() if " / Corrections / Generic " in k}
    check("generic 1/2 corrections: 8 hidden pages, each correction Off and 0.0, no Conditions enabled",
          (len(gen),
           [fp["Fuel Tuning / Corrections"]["settings"][f"Generic {n} Correction"] for n in (1, 2)]
           + [ip["Ignition Tuning / Corrections"]["settings"][f"Generic {n} Correction"] for n in (1, 2)],
           sorted({v[next(iter(v))][:3] for k, v in gen.items() if not k.endswith("Conditions")}),
           sorted({v["Conditions Enable"] for k, v in gen.items() if k.endswith("Conditions")})),
          (8, ["Off"] * 4, ["0.0"], ["off"]))
    # NSP's Electrical pages, 5 Dec 2026: every function off; battery warnings only.
    el = {x["nsp_path"]: x["settings"] for x in real["electrical"]["pages"]}
    check("electrical: all twelve functions off",
          (len(el["Electrical"]), set(el["Electrical"].values())), (12, {"Off"}))
    check("electrical: battery warning 6.50-15.00 V, both DTCs off",
          (el["Electrical / Battery Voltage"]["Warning Minimum"], el["Electrical / Battery Voltage"]["Warning Maximum"],
           el["Electrical / Battery Voltage / Diagnostics"]["Operating Min: Enable"],
           el["Electrical / Battery Voltage / Diagnostics"]["Operating Max: Enable"]),
          ("6.50 V", "15.00 V", "Off", "Off"))
    # NSP's Transmission page, 5 Dec 2026: manual, RWD, six gears; only Flat Shift on.
    tr = real["transmission"]["pages"][0]["settings"]
    check("transmission: manual, rear drive, six gears, no gear detection",
          [tr[k] for k in ("Transmission Type", "Drive Type", "Number of Forward Gears", "Gear Detection Type")],
          ["Manual", "Rear Wheel Drive", "6", "Disabled"])
    check("transmission: Flat Shift the only function on, as the F4 list has it",
          ([k for k, v in tr.items() if k.startswith("Function:") and v == "On"],
           "Flat Shift" in real["functions"]["enabled"]), (["Function: Flat Shift"], True))
    # NSP's Vehicle Functions page, 5 Dec 2026: all twelve off, as the F4 list has them.
    vf = real["vehicle_functions"]["pages"][0]["settings"]
    check("vehicle functions: all twelve off", (len(vf), set(vf.values())), (12, {"Off"}))
    check("vehicle functions: none enabled in the F4 list either",
          [n for n in ("Air Conditioner Control", "Tachometer", "Launch Control", "Shift Lights")
           if n in real["functions"]["enabled"]], [])
    # Launch Control's own pages, 5 Dec 2026 (found via the F4 search box): off, two tables copied.
    lc = {pg["nsp_path"]: pg for pg in real["vehicle_functions"]["pages"]
          if pg["nsp_path"].startswith("Vehicle Functions / Launch Control")}
    check("launch control: five pages, the page itself off",
          (len(lc), lc["Vehicle Functions / Launch Control"]["settings"]["Page enable (radio beside the title)"].startswith("off")), (5, True))
    lt = {t["name"]: t for pg in lc.values() for t in pg.get("tables", [])}
    check("launch control: both tables copied, 7 x 8, inside NSP's limits",
          [(n, t["copied"], len(t["cells"]), len(t["cells"][0]),
            all(t["limits"][0] <= v <= t["limits"][1] for r in t["cells"] for v in r)) for n, t in sorted(lt.items())],
          [("Launch Control Fuel Correction", True, 7, 8, True), ("Launch Control Ignition", True, 7, 8, True)])
    check("launch control: ignition 25 deg retard at 5000+ RPM and boost, 20 deg advance in vacuum",
          (lt["Launch Control Ignition"]["cells"][0][-1], lt["Launch Control Ignition"]["cells"][0][0]), (-25.0, 20.0))
    # Thermo fans 1-4, 5 Dec 2026 (found via the F4 search box): all off, staged 185/194/203/212 F.
    ef = {pg["nsp_path"]: pg for pg in real["engine_functions"]["pages"]}
    check("dual fuel tank transfer: off in F4 and on its page, nothing wired",
          ("Dual Fuel Tank Transfer" in real["functions"]["enabled"],
           ef["Engine Functions / Dual Fuel Tank Transfer"]["settings"]["Page enable (radio beside the title)"][:3],
           ef["Engine Functions / Dual Fuel Tank Transfer / Wiring"]["settings"]["Connections"]), (False, "off", "none"))
    check("dual intake runner: off in F4 and on its page, switch line 4200 RPM @ -5.1 psi to 4000 @ -1.5, nothing wired",
          ("Dual Intake Runner" in real["functions"]["enabled"],
           ef["Engine Functions / Dual Intake Runner"]["settings"]["Page enable (radio beside the title)"][:3],
           [ef["Engine Functions / Dual Intake Runner"]["settings"][k] for k in
            ("Min Fuel Load", "Min Load On RPM", "Max Fuel Load", "Max Load On RPM")],
           ef["Engine Functions / Dual Intake Runner / Wiring"]["settings"]["Connections"]),
          (False, "off", ["-5.1 psi", "4200 RPM", "-1.5 psi", "4000 RPM"], "none"))
    ccs = ef["Engine Functions / Cam Control Switched"]["settings"]
    check("cam control switched: off in F4 and on its page, intake and exhaust identical, nothing wired",
          ("Cam Control Switched" in real["functions"]["enabled"],
           ccs["Page enable (radio beside the title)"][:3],
           [ccs[f"Exhaust {k}"] for k in ("Min Load", "Min Load On RPM", "Max Load", "Max Load On RPM")],
           all(ccs[k].split(" (")[0] == ccs["Exhaust" + k[6:]].split(" (")[0] for k in ccs if k.startswith("Intake ")),
           ef["Engine Functions / Cam Control Switched / Wiring"]["settings"]["Connections"]),
          (False, "off", ["-5.1 psi", "6000 RPM", "-1.5 psi", "5000 RPM"], True, "none"))
    bc = {k: v for k, v in ef.items() if k.startswith("Engine Functions / Boost Control")}
    bct = {t["name"]: t for pg in bc.values() for t in pg.get("tables", [])}
    check("boost control: off in F4 and on its page, open loop, 29 pages, 18 tables copied",
          ("Boost Control" in real["functions"]["enabled"],
           bc["Engine Functions / Boost Control"]["settings"]["Page enable (radio beside the title)"][:3],
           bc["Engine Functions / Boost Control"]["settings"]["Mode"], len(bc), len(bct),
           all(t["copied"] and len(t["cells"]) == (len(t["rows"]["values"]) if t["rows"] else 1)
               and all(len(r) == len(t["cols"]["values"]) for r in t["cells"]) for t in bct.values())),
          (False, "off", "Open Loop", 29, 18, True))
    check("boost control: open-loop base all 0.0 (the mode in use), closed-loop target 10.2 psi everywhere",
          ({v for r in bct["Boost Control Open Loop Base Output"]["cells"] for v in r},
           bct["Boost Control Target Pressure"]["cells"]), ({0.0}, [[10.2] * 7]))
    check("boost control: the off function still names DPO 1 (A18), which the IO Report lists as available",
          (bc["Engine Functions / Boost Control / Wiring"]["wiring"][0]["resource"],
           [a["pin"] for a in real["io_report"]["available"] if a["resource"] == "DPO 1"]), ("DPO 1", ["A18"]))
    check("overboost cut: off in F4 and on its page, fuel cut at 21.8 psi",
          ("Overboost Cut" in real["functions"]["enabled"],
           ef["Engine Functions / Overboost Cut"]["settings"]["Page enable (radio beside the title)"][:3],
           ef["Engine Functions / Overboost Cut"]["settings"]["Cut Method"],
           ef["Engine Functions / Overboost Cut / Cut Pressure"]["settings"]["Overboost Cut Max Pressure"][:8]),
          (False, "off", "Fuel", "21.8 psi"))
    so = {pg["nsp_path"]: pg["settings"] for pg in real["sensors_off"]["pages"]}
    check("boost pressure sensor: off in F4 and on its page, diagnostics off, nothing wired",
          ("Boost Pressure Sensor" in real["functions"]["enabled"],
           so["Sensors / Boost Pressure"]["Page enable (radio beside the title)"],
           [so["Sensors / Boost Pressure / Diagnostics"][k][:3] for k in ("Raw Min: Enable", "Raw Max: Enable")],
           so["Sensors / Boost Pressure / Wiring"]["Connections"]),
          (False, "off", ["off", "off"], "none"))
    ev = {k: v for k, v in ef.items() if k.startswith("Engine Functions / EVAP")}
    check("evap: off in F4 and on its page, 7 pages, O2-active duty peaks 20 % at 3500 RPM / -1.5 psi, nothing wired",
          ("Evaporative Emissions Control" not in real["functions"]["off"],
           ev["Engine Functions / EVAP"]["settings"]["Page enable (radio beside the title)"][:3], len(ev),
           max(v for r in ev["Engine Functions / EVAP / Duty Cycle (O2 Active)"]["tables"][0]["cells"] for v in r),
           ev["Engine Functions / EVAP / Duty Cycle (O2 Active)"]["tables"][0]["cells"][1][5],
           ev["Engine Functions / EVAP / Wiring"]["settings"]["Connections"]),
          (False, "off", 7, 20.0, 20.0, "none"))
    check("thermofans: four fans, three pages each, every page enable off",
          (len([k for k in ef if "Thermo fan" in k]), [ef[f"Engine Functions / Thermo fan {n}"]["settings"]["Page enable (radio beside the title)"][:3]
                     for n in range(1, 5)]), (12, ["off"] * 4))
    check("thermofans: off in the F4 list too", [n for n in ("Thermofan 1", "Thermofan 2", "Thermofan 3", "Thermofan 4")
                                                  if n in real["functions"]["enabled"]], [])
    check("thermofans: the four duty tables copied and identical",
          {json.dumps(ef[f"Engine Functions / Thermo fan {n} / Duty Cycle"]["tables"][0]["cells"]) for n in range(1, 5)},
          {"[[0.0, 10.0, 25.0, 75.0, 90.0, 100.0]]"})
    # NSP's Generics page, 5 Dec 2026: all nine off; none enabled in the F4 list.
    gn = real["generics"]["pages"][0]["settings"]
    check("generics: all nine off", (len(gn), set(gn.values())), (9, {"Off"}))
    gp = {pg["nsp_path"]: pg["settings"] for pg in real["generics"]["pages"][1:]}
    check("generics: 21 hidden pages, every main page off, nothing wired",
          (len(gp), sorted({v["Page enable (radio beside the title)"][:3] for v in gp.values()
                            if "Page enable (radio beside the title)" in v}),
           sorted({v["Connections"] for v in gp.values() if "Connections" in v})),
          (21, ["off"], ["none"]))
    check("generics: both output tables copied as 0.0",
          [gp[f"Generics / Generic Output {n} / Generic Output {n}"][f"Generic Output {n} Table Output"][:5]
           for n in (1, 2)], ["0.0 %", "0.0 %"])
    check("generics: none enabled in the F4 list either",
          [n for n in real["functions"]["enabled"] if n.startswith("Generic")], [])
    # Haltech CAN System, read again 5 Dec 2026: only WBC-1 on; greyed values of the rest.
    cd = real["can_system"]["haltech_can"]["devices"]
    check("CAN system: WBC-1 the only device on, at Level 1",
          [(x["device"], x.get("dtc_severity")) for x in cd if x["enabled"]], [("WBC-1 (Box A)", "Level 1")])
    check("CAN system: every device that is off has its greyed values (bar those with none)",
          [x["device"] for x in cd if not x["enabled"] and "greyed" not in x],
          ["Haltech CAN Supported Dash", "TMS-4", "Dyno"])
    check("CAN system: OBDII port None, with Haltech CAN on Main Connectors (NSP allows one or the other)",
          (real["can_system"]["obdii_can"]["port"], real["can_system"]["haltech_can"]["port"]["value"]),
          ("None", "Main Connectors"))
    # NSP's Datalog page, 5 Dec 2026.
    dl = real["datalog"]["pages"][0]["settings"]
    check("datalog: 20 Hz, seven channels, 3 s off delay, TPS > 50 % row enabled",
          (dl["Sample Rate"], dl["Channels"].split(" ")[0], dl["Logger Off Delay"], dl["Condition"]),
          ("20Hz (50ms)", "7", "3.000 s", "Enabled: Throttle Position is Greater Than 50.0 %"))
    check("datalog: switch input off, as the F4 list's Datalogging Switch",
          (dl["Datalog Switch Input"], "Datalogging Switch" in real["functions"]["enabled"]), ("Off", False))
    check("CAN system: Single Wideband Box page holds only a Disable Device button",
          "one button, 'Disable Device', and no settings" in real["can_system"]["single_wideband_box"], True)
    # NSP's Vehicle Information page, 5 Dec 2026, against the unlocked map's own metadata.
    vi = real["vehicle_information"]["pages"][0]["settings"]
    check("vehicle information: name and description are the map's profile and description",
          (vi["Vehicle Name"], vi["Vehicle Description"]),
          (real["map_xml"]["profile"], real["map_xml"]["description"]) if real.get("map_xml")
          else ("Maserati Turbo", "Elite 750 Default Map"))
    check("favourites: none saved",
          real["vehicle_information"]["pages"][1]["settings"], {"Entries": "None"})
    check("vehicle information: VIN blank, as on Engine Configuration",
          (vi["VIN"], real["engine_config"]["pages"][0]["settings"]["VIN"]), ("(blank)", "(blank)"))
    # Idle Control, read again 5 Dec 2026: every table bar one copied, with NSP's limits.
    idle = real["functions"]["page_data"]["Idle Control"]
    check("idle control: ten of eleven tables copied, all with limits inside them",
          (sum(t["copied"] for t in idle["tables"]),
           [t["name"] for t in idle["tables"] if t.get("limits")
            and not all(t["limits"][0] <= v <= t["limits"][1] for r in t["cells"] for v in r)]), (10, []))
    check("idle control: BAC two-wire, closed loop, output active low",
          [idle["settings"][k] for k in ("Control Method", "Mode", "Wiring: Main Output Active State")],
          ["BAC Two Wire", "Closed Loop", "Low"])

# ------------------------------------------------- FP Miata, NSP Pass 1 (6 Dec 2026)
# Read on screen with the FP map open, read-only: F4 list, IO Report, Engine
# Configuration, engine protection, Datalog. Pinned to what was seen.
FP = pathlib.Path(__file__).parents[1] / "cars/fp-miata/source"
if (FP / "fp-miata.nsptables").exists():
    fp = parsers.parse(FP / "fp-miata.nsptables")
    fx = fp["functions"]
    check("fp: ECU as NSP shows it", fp["ecu"]["shows"], "Elite 1000 ECU V3.01.2 - Release")
    check("fp: the manifest names the map NSP had open", fp["map"], "F Prod Miata.e1000-3-01-2.nexmap")
    check("fp: F4 list complete, 214 functions", (fx["complete"], fx["count"]), (True, 214))
    check("fp: 13 enabled, 1 flagged, 200 off", (len(fx["enabled"]), fx["flagged"], len(fx["off"])),
          (13, ["Reverse Switch"], 200))
    check("fp: enabled functions", sorted(fx["enabled"]), sorted([
        "Coolant Temperature Sensor", "Exhaust Gas Temperature 1 Sensor", "Fuel Pressure Sensor",
        "Intake Air Temperature Sensor", "Manifold Pressure Sensor", "Oil Pressure Sensor", "Oil Temperature Sensor",
        "Throttle Position Sensor", "Transient Throttle", "Transmission Oil Temperature Sensor",
        "Vehicle Speed Drive Train Sensor", "Wideband O2 1 Sensor", "Wideband O2 Sensors"]))
    check("fp: off in F4 - engine protection, fuel pump, idle, O2 control, knock, RPM limiter, datalog switch",
          [n for n in ("Engine Protection", "Fuel Pump", "Idle Control", "O2 Control", "Knock Detection",
                       "Knock Control", "RPM Limiter", "Datalogging Switch") if n not in fx["off"]], [])
    check("fp: this firmware's list has no _GENERIC_SWITCHES_FUNCTION",
          "_GENERIC_SWITCHES_FUNCTION" in fx["enabled"] + fx["flagged"] + fx["off"], False)
    check("fp: every enabled sensor has its pin from the IO Report", {k: v for k, v in fx["pins"].items() if v}, {
        "Coolant Temperature Sensor": "B4 (AVI 8)", "Exhaust Gas Temperature 1 Sensor": "B20 (AVI 5)",
        "Fuel Pressure Sensor": "A15 (AVI 9)", "Intake Air Temperature Sensor": "B3 (AVI 7)",
        "Manifold Pressure Sensor": "B12 (AVI 6)", "Oil Pressure Sensor": "A16 (AVI 2)",
        "Oil Temperature Sensor": "A17 (AVI 3)", "Throttle Position Sensor": "A14 (AVI 10)",
        "Transmission Oil Temperature Sensor": "A2 (AVI 4)",
        "Wideband O2 1 Sensor": "WBI 1, no ECU pin (Wideband Inputs on Single Wideband Box)"})
    check("fp: no pin for vehicle speed, transient throttle or the wideband group",
          sorted(k for k, v in fx["pins"].items() if v == ""),
          ["Transient Throttle", "Vehicle Speed Drive Train Sensor", "Wideband O2 Sensors"])
    io = fp["io_report"]
    check("fp: IO report - 30 assigned rows, 37 available", (len(io["assigned"]), len(io["available"])), (30, 37))
    check("fp: no DPO assigned anywhere (no fuel pump relay, no idle valve)",
          [r["resource"] for r in io["assigned"] if "DPO" in r["resource"]], [])
    check("fp: every DPO on the ECU and the expander is available",
          sorted(r["resource"] for r in io["available"] if "DPO" in r["resource"]),
          ["DPO 1", "DPO 2", "DPO 3", "DPO 4", "DPO 5", "IOA DPO 1", "IOA DPO 2", "IOA DPO 3", "IOA DPO 4"])
    check("fp: knock sensor 1 wired while knock detection is off",
          ([(r["pin"], r["as_shown"]) for r in io["assigned"] if r["resource"] == "KNOCK 1"],
           "Knock Detection" in fx["off"]), ([("B21", "Knock Sensor 1")], True))
    eng = {p["nsp_path"]: p for p in fp["engine_config"]["pages"]}
    ec = eng["Engine Configuration"]
    check("fp: 2000 cc, piston 4-stroke, 4 cylinders, cranking 380 RPM",
          [ec["settings"][k] for k in ("Engine Capacity", "Engine Type", "Number Of Cylinders/Rotors", "Max Cranking RPM")],
          ["2000 cc (copied; limits 1-20000)", "Piston 4 Stroke", "4", "380"])
    check("fp: firing order 1-3-4-2, even fire, 180 degrees apart",
          ([c["cyl"] for c in sorted(ec["cylinders"], key=lambda c: c["fire"])], h.tdc_gaps(ec["cylinders"])),
          ([1, 3, 4, 2], [180, 180, 180, 180]))
    trig = eng["Engine Configuration / Trigger System"]["settings"]
    check("fp: trigger - generic standard full cycle sync, hall effect both, TDC 70.0",
          [trig[k] for k in ("Trigger Type", "Trigger Sensor Type", "Home Sensor Type", "TDC Angle (0 - 719.9 degrees)",
                             "Synchronisation Mode")],
          ["Generic - Standard - Full Cycle Sync", "Hall Effect", "Hall Effect", "70.0", "Always"])
    check("fp: tooth count greyed (not used by this trigger type)",
          (trig["Number Of Teeth"], trig["Number Of Missing Teeth"]), ("60 (greyed)", "2 (greyed)"))
    fs = eng["Engine Configuration / Fuel System"]["settings"]
    check("fp: fuel system - one stage, sequential, end of injection, 737.2 kg/m3",
          (fs["Number Of Stages"], fs["1st Stage"].split(",")[1].strip(), fs["Injector Timing Method"],
           fs["Primary Fuel Density (child page, one cell)"].split(" ")[0]),
          ("1", "Sequential", "End of Injection", "737.2"))
    check("fp: ignition - direct fire, constant charge",
          [eng["Engine Configuration / Ignition System"]["settings"][k] for k in ("Ignition Mode", "Dwell Mode")],
          ["Direct fire", "Constant Charge"])
    dwell = eng["Engine Configuration / Ignition System / Dwell Time"]["tables"][0]
    check("fp: dwell table copied, 3.0 ms at 6 V to 1.8 ms at 16 V, inside 0-16",
          (dwell["copied"], dwell["cells"][0][0], dwell["cells"][0][-1], dwell["cols"]["values"][0],
           dwell["cols"]["values"][-1], all(0 <= v <= 16 for v in dwell["cells"][0])),
          (True, 3.0, 1.8, 6.0, 16.0, True))
    by_res = {r["resource"]: r for r in io["assigned"]}
    wiring = [w for p in fp["engine_config"]["pages"] for w in p.get("wiring", [])]
    check("fp: every injector and coil wiring row agrees with the IO Report",
          (len(wiring), [w["resource"] for w in wiring
                         if (by_res[w["resource"]]["pin"], by_res[w["resource"]]["wire"]) != (w["pin"], w["wire"])]),
          (8, []))
    prot = {p["nsp_path"]: p.get("settings", {}) for p in fp["engine_functions"]["pages"]}
    check("fp: engine protection off on its page and in F4",
          (prot["Engine Functions / Engine Protection"]["Page enable (radio beside the title)"].split(";")[0],
           "Engine Protection" in fx["off"]), ("off", True))
    check("fp: wideband engine protection off too",
          prot["Sensors / Wideband O2 / Engine Protection"]["Enable Engine Protection"], "Off")
    check("fp: faint greyed values recorded as not legible, not guessed",
          [k for k, v in prot["Engine Functions / Engine Protection"].items() if v.startswith("not legible")],
          ["Retard", "Rev Limit End"])
    panel = eng["NSP side panel (warnings and errors, as the map opened)"]["settings"]
    check("fp: NSP warns both severities are disabled",
          sorted(k for k, v in panel.items() if k.startswith("Warning") and "No engine protection" in v),
          ["Warning P1165 Severity", "Warning U1828 Severity"])
    dlog = fp["datalog"]["pages"][0]["settings"]
    check("fp: datalog - TPS > 50 % trigger, 3 s off delay, 8 channels at 20 Hz, groups 2-3 empty",
          (dlog["Condition"], dlog["Logger Off Delay"], dlog["Group 1"].split(",")[1].strip(), dlog["Group 2"],
           dlog["Group 3"]),
          ("Enabled: Throttle Position is Greater Than 50.0 %", "3.000 s", "8 channels: RPM", "20Hz (50ms), empty",
           "20Hz (50ms), empty"))
    check("fp: no lambda channel in the internal log",
          any(w in dlog["Group 1"] for w in ("Lambda", "Wideband")), False)
    check("fp: reading list empty once the Sensors pass read every enabled page (13 after Pass 1)", len(fp["to_read"]), 0)
    check("fp: no map XML attached (temporary unlock only); the ids file is, checked without it",
          (fp["map_xml"], fp["map_ids"]["ids_file"], len(fp["map_ids"]["tables"])),
          (None, "haltech-elite1000-3.01.2-map-ids.json", 37))
    # The page: with no pinout sheet, the IO Report is shown as NSP gives it.
    sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
    from sections import haltech_nsp_tables as sec
    car = json.loads((FP.parent / "car.json").read_text(encoding="utf-8"))
    blocks = sec.sections(FP / "fp-miata.nsptables", fp, car["devices"]["tables"])
    titles = [b.get("title", "") for b in blocks]
    check("fp page: IO Report shown without a pinout sheet",
          [t for t in titles if "NSP IO Report" in t],
          ["Wiring allocations (NSP IO Report)", "Available resources (NSP IO Report)"])
    check("fp page: IO oddities shown as warnings",
          sum(1 for b in blocks if b["kind"] == "note" and b["tone"] == "w" and b["text"] in io["oddities"]),
          len(io["oddities"]))
    check("fp page: the Maserati still uses its pinout sheet, not the fallback",
          any("NSP IO Report" in b.get("title", "") for b in sec.sections(
              CAR / "maserati.nsptables", real,
              json.loads((CAR.parent / "car.json").read_text(encoding="utf-8"))["devices"]["tables"])), False)
    # ---- Pass 2 (6 Dec 2026): Fuel & Ignition Tuning
    tb = {t["name"]: t for t in fp["tables"]}
    check("fp2: Base Fuel 19 x 21, Base Ignition 19 x 20, both inside NSP's limits",
          [(tb[n]["shape"], tb[n]["outside_limits"]) for n in ("Base Fuel", "Base Ignition Angle")],
          [([19, 21], []), ([19, 20], [])])
    check("fp2: Base Fuel corners (gal/hr): 10000 RPM / 1.3 %, 0 RPM / 301.3 %",
          (tb["Base Fuel"]["cells"][0][0], tb["Base Fuel"]["cells"][-1][-1]), (104.14, 117.61))
    check("fp2: Base Ignition corners (deg): 10000 RPM / 1.3 %, 0 RPM / 301.3 %",
          (tb["Base Ignition Angle"]["cells"][0][0], tb["Base Ignition Angle"]["cells"][-1][-1]), (34.0, -5.0))
    check("fp2: the ignition load axis has no 11.3 column; the fuel axis does",
          (11.3 in tb["Base Fuel"]["cols"]["values"], 11.3 in tb["Base Ignition Angle"]["cols"]["values"]), (True, False))
    ft = {p["nsp_path"]: p for p in fp["fuel_tuning"]["pages"]}
    it = {p["nsp_path"]: p for p in fp["ignition_tuning"]["pages"]}
    check("fp2: fuel and ignition both run on throttle position (alpha-N), fuel by flow rate",
          (ft["Fuel Tuning"]["settings"]["Fuel Load Type"], it["Ignition Tuning"]["settings"]["Ignition Load Type"],
           ft["Fuel Tuning"]["settings"]["Tuning Method"]),
          ("Throttle Position Sensor", "Throttle Position Sensor", "Fuel Flow Rate"))
    check("fp2: so 11 Base Fuel load columns (101.3-301.3 %) lie past full throttle",
          sum(v > 100 for v in tb["Base Fuel"]["cols"]["values"]), 11)
    check("fp2: no MAP or barometric fuel correction (alpha-N with no altitude compensation)",
          [ft["Fuel Tuning / Corrections"]["settings"][k] for k in ("MAP Correction", "Barometric Pressure Correction")],
          ["Off", "Off"])
    check("fp2: fuel pressure 43.5 psi MAP-referenced; injectors 3.80 gal/hr each, high impedance",
          (ft["Fuel Tuning"]["settings"]["Base Fuel Pressure"], ft["Fuel Tuning"]["settings"]["Fuel Pressure Input Type"],
           ft["Fuel Tuning / Stage 1"]["settings"]["Flow (child page, one cell)"].split(" (")[0],
           ft["Fuel Tuning / Stage 1"]["settings"]["Setup"]),
          ("43.5 psi", "MAP Reference", "3.80 gal/hr", "High"))
    check("fp2: lambda corrections off, O2 control off on the page as in F4",
          (ft["Fuel Tuning / Lambda Corrections"]["settings"], "O2 Control" in fx["off"]),
          ({"Generic Correction": "Off", "Fuel Comp Correction": "Off"}, True))
    check("fp2: transient throttle on, by throttle position, with async pulses",
          [ft["Fuel Tuning / Transient Throttle"]["settings"][k] for k in ("Load Type", "Enable Async", "Enable Disenrich")],
          ["Throttle Position", "On", "Off"])
    tt_ign = [t for t in ft["Fuel Tuning / Transient Throttle / Enrich / Ign Corr"]["tables"]][0]
    check("fp2: the transient ignition correction is all zero", {v for r in tt_ign["cells"] for v in r}, {0.0})
    check("fp2: dead time 2.000 ms at 6 V to 0.600 ms at 16 V",
          ft["Fuel Tuning / Stage 1 / Dead Time"]["tables"][0]["cells"][0], [2.0, 1.5, 1.2, 1.0, 0.8, 0.6])
    allt = [t for doc in (fp["fuel_tuning"], fp["ignition_tuning"]) for p in doc["pages"] for t in p.get("tables", [])]
    check("fp2: 17 tables on the tuning pages, every one copied and inside its limits",
          (len(allt), all(t["copied"] for t in allt),
           [t["name"] for t in allt if not all(t["limits"][0] <= v <= t["limits"][1] for r in t["cells"] for v in r)]),
          (17, True, []))
    copies = h.nsp_copies(fp)
    # tables on the hidden pages (functions that are off, read through F4 after the tree pass)
    hid = tuple(t["name"] for p in fp["engine_functions"]["pages"] for t in p.get("tables", [])
                if not p["nsp_path"].startswith("Engine Functions / Decel"))
    later = ("Manifold Pressure Filter Scale", "Oil Pressure Minimum",
             "Calculated Air Temperature Coolant Temperature Bias", "Decel Min RPM", "Decel Cut Delay Time") + hid
    check("fp2: 20 NSP copies from Pass 1-2, no two under one name", len([k for k in copies if k not in later]), 20)
    mas = h.nsp_copies(real)
    check("fp2: eight tables are cell-for-cell the Maserati's (Haltech defaults in both, likely)",
          sorted(k for k in copies if k in mas and copies[k] == mas[k] and k not in later),
          ["Air Temperature Ignition Correction", "Coolant Temperature Ignition Correction", "Cranking Ignition Angle",
           "Post Start Ignition Correction", "Transient Throttle Coolant Temperature Fuel Correction",
           "Transient Throttle Fuel Enrichment Async Amount", "Transient Throttle Fuel Enrichment Sync Amount",
           "Transient Throttle Ignition Correction"])
    check("fp2: ignition lock only during flood clear; firing angle 0.0",
          [it["Ignition Tuning"]["settings"][k] for k in ("Lock Mode", "Firing Angle")],
          ["On During Flood Clear Only", "0.0 deg"])
    check("fp2 page: Base Fuel and Base Ignition shown, plus a Fuel and an Ignition Tuning heading",
          [t for t in titles if t in ("Fuel Tuning / Base - gal/hr", "Ignition Tuning / Base - deg", "Fuel Tuning",
                                       "Ignition Tuning")],
          ["Fuel Tuning", "Ignition Tuning", "Fuel Tuning / Base - gal/hr", "Ignition Tuning / Base - deg"])
    # ---- Sensors pass (6 Dec 2026)
    sn = fp["sensors"]
    ov = {g["group"]: g for g in sn["overview"]["groups"]}
    check("fps: overview - 10 sensors on, of 74 offered",
          (sum(len(g["on"]) for g in ov.values()), sum(len(g["on"]) + len(g["off"]) for g in ov.values())), (10, 74))
    check("fps: no vehicle speed, barometric or knock sensor on",
          [x for x in ("Vehicle Speed Sensor", "Barometric Pressure", "Knock Detection")
           if any(x in g["on"] for g in ov.values())], [])
    check("fps: Reverse Switch flagged red on the overview too", list(ov["Transmission"]["flagged"]), ["Reverse Switch"])
    io_by = {r["resource"]: r for r in io["assigned"]}
    live = [w for w in sn["wiring"] if not w["nsp_path"].endswith("(greyed; page off)")]
    check("fps: every live sensor Wiring page agrees with the IO Report (10 inputs)",
          (len(live), [w["input"] for w in live
                       if (io_by[w["resource"]]["pin"], io_by[w["resource"]]["wire"]) != (w["pin"], w["wire"])]),
          (10, []))
    vs = [w for w in sn["wiring"] if w["input"] == "Vehicle Speed Input"][0]
    check("fps: the disabled vehicle speed page still holds SPI 1 (B8), which the IO Report calls available",
          ((vs["resource"], vs["pin"]), "SPI1" in io_by,
           [r["pin"] for r in io["available"] if r["resource"] == "SPI1"]), (("SPI1", "B8"), False, ["B8"]))
    check("fps: every enabled function's page is read; nothing left to read", (len(fx["pages"]), fp["to_read"]), (13, []))
    pd = fx["page_data"]
    check("fps: vehicle speed page is off (drive train only the option inside it)",
          pd["Vehicle Speed Drive Train Sensor"]["settings"]["Page enable (radio beside the title)"].split(";")[0], "off")
    check("fps: TPS 1.00-4.00 V, MAP 0.00-4.80 V for -14.4 to 43.5 psi, oil and fuel pressure 0-150 psi",
          [pd[n]["settings"]["Calibration"].split(" (")[0] for n in
           ("Throttle Position Sensor", "Manifold Pressure Sensor", "Oil Pressure Sensor", "Fuel Pressure Sensor")],
          ["1.00 V 0.0 %, 4.00 V 100.0 %", "0.00 V -14.4 psi, 4.80 V 43.5 psi",
           "0.50 V 0.0 psi, 4.50 V 150.0 psi", "0.50 V 0.0 psi, 4.50 V 150.0 psi"])
    check("fps: coolant and oil temperature share one 16-point curve",
          pd["Coolant Temperature Sensor"]["settings"]["Calibration"].split(" (")[0],
          pd["Oil Temperature Sensor"]["settings"]["Calibration"].split(" (")[0])
    check("fps: no sensor diagnostic has a severity other than None",
          [n for n, p in pd.items() if "Diagnostics" in p["settings"]
           and "None" not in p["settings"]["Diagnostics"]], [])
    oilmin = pd["Oil Pressure Sensor"]["tables"][0]
    check("fps: oil pressure minimum 4.4 psi at 500 RPM up to 43.5 psi from 4000 RPM",
          (oilmin["cells"][0][0], oilmin["cells"][0][-1], oilmin["cols"]["values"][5]), (4.4, 43.5, 4000))
    check("fps: copies 23 after the Sensors pass (3 sensor tables added), still no two under one name",
          len([k for k in h.nsp_copies(fp) if k not in ("Decel Min RPM", "Decel Cut Delay Time") + hid]), 23)
    check("fps: coolant temp bias and oil pressure minimum match the Maserati's; the MAP filter has no counterpart",
          [(n, n in mas and h.nsp_copies(fp)[n] == mas[n]) for n in (
              "Calculated Air Temperature Coolant Temperature Bias", "Oil Pressure Minimum", "Manifold Pressure Filter Scale")],
          [("Calculated Air Temperature Coolant Temperature Bias", True), ("Oil Pressure Minimum", True),
           ("Manifold Pressure Filter Scale", False)])
    check("fps page: the Sensors overview and Wiring tables are drawn",
          [t for t in titles if t in ("Sensors (NSP overview)", "Sensors - Wiring pages")],
          ["Sensors (NSP overview)", "Sensors - Wiring pages"])
    # ---- Last pass (6 Dec 2026): Electrical, Engine Functions, Transmission, Vehicle Functions,
    #      Generics, CAN, Vehicle Information - every page the tree shows.
    efp = {p["nsp_path"]: p for p in fp["engine_functions"]["pages"]}
    ov = efp["Engine Functions"]["settings"]
    check("fpr: Engine Functions overview - 31 functions, every one off, RPM limiter and fuel pump among them",
          (len(ov), [k for k, v in ov.items() if v != "Off"], ov["Protection: Main RPM Limiter"], ov["Fuel Tank: Fuel Pump"]),
          (31, [], "Off", "Off"))
    dc = efp["Engine Functions / Decel"]["settings"]
    check("fpr: Decel cut on, TPS-detected, 10 deg retard, 25 % enrichment, the same as the Maserati's",
          (dc["Decel Cut"], dc["Decel Detection: Mode"], dc["Ignition Retard"], dc["Fuel Enrichment"]),
          ("On", "TPS", "10.0 °", "25.0 %"))
    check("fpr: Decel Min RPM and Cut Delay Time copied, inside their limits, new against the Maserati",
          [(n, copies.get(n) is not None, n in mas) for n in ("Decel Min RPM", "Decel Cut Delay Time")],
          [("Decel Min RPM", True, False), ("Decel Cut Delay Time", True, False)])
    dm = efp["Engine Functions / Decel / Min RPM"]["tables"][0]
    check("fpr: Decel Min RPM 1900-1200 at -350 RPM/s, 2500-1800 at -800, falling with coolant temp",
          (dm["cells"][0][0], dm["cells"][0][-1], dm["cells"][1][0], dm["cells"][1][-1],
           all(r[i] >= r[i + 1] for r in dm["cells"] for i in range(len(r) - 1))),
          (1900, 1200, 2500, 1800, True))
    check("fpr: engine protection pages kept, after Decel", [k for k in efp if "Protection" in k],
          ["Engine Functions / Engine Protection", "Engine Functions / Engine Protection / Wiring",
           "Engine Functions / Engine Protection / Cylinder Shutdown", "Sensors / Wideband O2 / Engine Protection"])
    el = {p["nsp_path"]: p["settings"] for p in fp["electrical"]["pages"]}
    check("fpr: Electrical - six power functions off; battery warning 6.50-15.00 V; diagnostics off, severity None",
          (sorted(set(el["Electrical"].values())), len(el["Electrical"]),
           el["Electrical / Battery Voltage"]["Warning Minimum"], el["Electrical / Battery Voltage"]["Warning Maximum"],
           [v for k, v in el["Electrical / Battery Voltage / Diagnostics"].items() if k.endswith("Severity")]),
          (["Off"], 6, "6.50 V", "15.00 V", ["None", "None"]))
    tr = fp["transmission"]["pages"][0]["settings"]
    check("fpr: Transmission - manual, RWD, six gears, gear detection off, all nine functions off",
          (tr["Transmission Type"], tr["Drive Type"], tr["Number of Forward Gears"], tr["Gear Detection Type"],
           [k for k, v in tr.items() if k.startswith("Function:") and v != "Off"],
           len([k for k in tr if k.startswith("Function:")])),
          ("Manual", "Rear Wheel Drive", "6", "Disabled", [], 9))
    vf = fp["vehicle_functions"]["pages"][0]["settings"]
    gn = fp["generics"]["pages"][0]["settings"]
    check("fpr: Vehicle Functions 16 and Generics 10, every one off",
          (len(vf), sorted(set(vf.values())), len(gn), sorted(set(gn.values()))), (16, ["Off"], 10, ["Off"]))
    check("fpr: Vehicle Functions and Generics agree with the F4 list (all off there)",
          [n for n in ("Air Conditioner Control", "Traction Control", "Tachometer", "Launch Control",
                       "Pit Lane Speed Limiter", "Generic Sensor 1", "Generic Output 1", "Generic Timer 1",
                       "Generic Channel 1") if n not in fx["off"]], [])
    vi = fp["vehicle_information"]["pages"][0]["settings"]
    check("fpr: Vehicle Information - no name, Haltech's default description, no VIN",
          (vi["Vehicle Name"].startswith("(blank"), vi["Vehicle Description"], vi["VIN"]),
          (True, "Elite 1000 Default Map", "(blank)"))
    cn = fp["can_system"]
    dv = {x["device"]: x for x in cn["haltech_can"]["devices"]}
    check("fpr: CAN - Haltech port None, OBDII on the main connector (the Maserati's the other way round)",
          (cn["haltech_can"]["port"]["value"], cn["obdii_can"]["port"],
           real["can_system"]["haltech_can"]["port"]["value"], real["can_system"]["obdii_can"]["port"]),
          ("None", "Main Connectors", "Main Connectors", "None"))
    check("fpr: CAN - only TMS-4 on; WBC-1 and I/O Expander 12 (Box A) off yet at severity Level 1",
          ([d for d, x in dv.items() if x["enabled"]],
           sorted(d for d, x in dv.items() if x.get("dtc_severity") == "Level 1" and not x["enabled"])),
          (["TMS-4"], ["I/O Expander 12 (Box A)", "WBC-1 (Box A)"]))
    tms = {p["nsp_path"]: p["settings"] for p in cn["pages"]}["Haltech CAN System / Tyre Monitoring System - 4"]
    check("fpr: TMS-4 - 36 psi front and rear, only air-leak and low-battery DTCs on",
          (tms["Recommended Front Tyre Pressure"], tms["Recommended Rear Tyre Pressure"],
           sorted(k for k, v in tms.items() if "DTC" in k and v.startswith("On"))),
          ("36.0 psi", "36.0 psi", ["Air Leak Detection DTC Enable", "Low Battery Voltage Detection DTC Enable"]))
    check("fpr: the old engine-protection file is gone; the manifest names every part of the tree",
          ((FP / "nsp-engine-protection.json").exists(),
           [k for k in ("functions", "io_report", "can_system", "engine_config", "sensors", "fuel_tuning",
                        "ignition_tuning", "electrical", "transmission", "engine_functions", "vehicle_functions",
                        "generics", "datalog", "vehicle_information") if fp.get(k) is None]),
          (False, []))
    check("fpr page: Engine Functions heading (Decel is on), the CAN tables and the TMS-4 page drawn",
          [t for t in titles if t in ("Engine Functions that are off", "CAN devices NSP offers",
                                      "Haltech CAN System / Tyre Monitoring System - 4", "Haltech CAN System (NSP)")],
          ["Haltech CAN System (NSP)", "CAN devices NSP offers", "Haltech CAN System / Tyre Monitoring System - 4"])
    check("fp page: map ids, their not-located list and the cross-firmware audit drawn",
          [t for t in titles if t.startswith("Map ids") or t in ("NSP tables not located in the map",
                                                                  "Another firmware's ids applied to this map")],
          ["Map ids (unlocked map not kept)", "Map ids: where each NSP table sits",
           "NSP tables not located in the map", "Another firmware's ids applied to this map"])
    # ---- Hidden pages (6 Dec 2026): functions that are off, read through the F4 search box
    hp = {p["nsp_path"]: p for p in fp["engine_functions"]["pages"]}
    hv = {p["nsp_path"]: p["settings"] for p in fp["vehicle_functions"]["pages"]}
    ht = {t["name"]: t for p in fp["engine_functions"]["pages"] for t in p.get("tables", []) if t["name"] in hid}
    check("fph: 25 hidden tables, every one copied, inside its limits and not already on a tree page",
          (len(hid), len(set(hid)), all(t["copied"] for t in ht.values()),
           [n for n, t in ht.items() if not all(t["limits"][0] <= v <= t["limits"][1] for r in t["cells"] for v in r)],
           [n for n in hid if n in (set(copies) - set(hid))]),
          (25, 25, True, [], []))
    check("fph: every hidden function page is off (radio beside the title empty)",
          [k for k, v in hp.items() if "Page enable (radio beside the title)" in v.get("settings", {})
           and not v["settings"]["Page enable (radio beside the title)"].startswith("off")], [])
    check("fph: main limiter off - 5500 RPM cold to 7000 RPM warm, 6000 at 248 F; ignition soft cut",
          (ht["Main RPM Limiter End RPM"]["cells"][0], hp["Engine Functions / Main Limiter"]["settings"]["Cut Method"]),
          ([5500, 6000, 6500, 7000, 7000, 7000, 7000, 6000], "Ignition"))
    check("fph: two off functions still hold wiring - knock sensor 1 at B21, fuel pump relay DPO 5 at A24",
          (hp["Sensors / Knock Detection / Wiring"]["settings"]["Knock Sensor 1"],
           "DPO 5" in hp["Engine Functions / Fuel Pump"]["settings"]["Fuel Pump Relay Output"],
           "A24" in hp["Engine Functions / Fuel Pump"]["settings"]["Fuel Pump Relay Output"]),
          ("KNOCK 1, wire [GY/G], pin B21", True, True))
    check("fph: nothing learned - knock long-term trims all zero, idle long-term trim all zero",
          {v for n in ("Knock Control Bank 1 Long Term Trim", "Knock Control Bank 2 Long Term Trim",
                       "Idle Control Long Term Trim") for r in ht[n]["cells"] for v in r}, {0.0})
    check("fph: no idle valve - idle control off, its wiring empty; long-term trim still switched on",
          (hp["Engine Functions / Idle Control / Wiring"]["settings"]["Connections"],
           hp["Engine Functions / Idle Control / Long Term Trim"]["settings"]["Enable Long Term Trim"].startswith("On")),
          ("none", True))
    check("fph: thermo fans 1-4 off, switching on at 185 / 194 / 203 / 212 F, none wired, one duty table for all",
          ([hp[f"Engine Functions / Thermo fan {n}"]["settings"]["Enable Above"] for n in (1, 2, 3, 4)],
           [hp[f"Engine Functions / Thermo fan {n} / Wiring"]["settings"]["Connections"] for n in (1, 2, 3, 4)],
           len({str(ht[f"Thermofan {n} Duty Cycle"]["cells"]) for n in (1, 2, 3, 4)})),
          (["185 °F", "194 °F", "203 °F", "212 °F"], ["none"] * 4, 1))
    check("fph: pit lane, rolling anti-lag and aux limiter off with nothing wired",
          [hv[f"Vehicle Functions / {n}"]["Wiring: Connections"] for n in
           ("Pit Lane Speed Limiter", "Rolling Anti-Lag", "Aux Limiter")], ["none"] * 3)
    same = {"RPM Limiter Fuel Amount Correction": "RPM Limiter Correction"}
    check("fph: against the Maserati - 17 hidden tables the same cell for cell (Haltech defaults, likely)",
          sorted(n for n in hid if mas.get(same.get(n, n)) == copies[n]),
          ["Idle Control Base Output (Base - Closed Loop)", "Idle Control Derivative Gain",
           "Idle Control Ignition Correction", "Idle Control Integral Gain", "Idle Control Long Term Trim Gain",
           "Idle Control Min Output", "Idle Control Proportional Gain", "Idle Control Start Base Offset",
           "Idle Control Start Target Offset", "Idle Control target RPM", "Main RPM Limiter End RPM",
           "RPM Limiter Fuel Amount Correction", "RPM Limiter Ignition Correction", "Thermofan 1 Duty Cycle",
           "Thermofan 2 Duty Cycle", "Thermofan 3 Duty Cycle", "Thermofan 4 Duty Cycle"])
    check("fph: the idle long-term trim is the one difference with a Maserati counterpart - it learned, this map did not",
          [n for n in hid if same.get(n, n) in mas and mas[same.get(n, n)] != copies[n]],
          ["Idle Control Long Term Trim"])
    check("fp: the map file the reads came from is the one in source/, untouched",
          hashlib.sha256((FP / "F Prod Miata.e1000-3-01-2.nexmap").read_bytes()).hexdigest(),
          "0d6d333dbf4763e69d639fe1323164b2c39ab879283d82fa937e63fb50e4a622")

print(f"{ok} checks passed")
