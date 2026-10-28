#!/usr/bin/env python3
"""Tests for the MaxxECU tune and log readers.

    python3 parsers/test_maxxecu.py

The two committed porsche-914 tunes are the tune fixtures. The log is run data and
gitignored, so the log half runs against a small archive built here in the
format observed, and against the real log too when it is present.

The checks that matter most are the ones a structural test would miss: that a
table's rows are its Y axis rows (a comma split alone loses Y-1 cells per
table, and still "parses"), and that the row order runs the right way up.

No framework. Failures raise.
"""
import io
import pathlib
import sys
import tempfile
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
import parsers
from parsers import maxxecu_log, maxxecu_save

ROOT = pathlib.Path(__file__).parents[1]
CAR = ROOT / "cars/porsche-914"
T2024 = CAR / "source/2024-5-13.MaxxECU-save"
T2023 = CAR / "source/tunes/2023-4-26 after dyno.MaxxECU-save"

ok = 0


def check(label, got, want=True):
    global ok
    if got != want:
        raise AssertionError(f"{label}\n  got  {got!r}\n  want {want!r}")
    ok += 1


# ------------------------------------------------------------------- tunes
t = maxxecu_save.parse(T2024)
check("2024 fileinfo firmware", t["firmware"], "1.149")
check("2024 hardware", (t["hw_type"], t["hw_version"]), ("RACE", "13"))
check("2024 settings count", len(t["settings"]), 9699)
check("2024 table count", len(t["tables"]), 279)
check("declared utf-16 but single-byte: the bytes are not utf-16",
      T2024.read_bytes()[:2] != b"\xff\xfe" and b'encoding="utf-16"' in T2024.read_bytes()[:64])
check("scalar setting", t["settings"]["Engine Cylcount"], 6)
check("engineering units already applied", t["settings"]["TPS Voltage Closed"], 1.924)
check("list setting", len(t["settings"]["IATSensor Input Voltage"]), 18)
# A "table" setting is rows of numbers, one per line - it came back as raw text.
trim = t["settings"]["Trim Fuel Table data"]
check("table setting is 6 rows of 6", [len(r) for r in trim], [6] * 6)
check("table setting values are numbers", trim[3][:2], [-4.87, -4.42])
check("every table holds YSize rows of XSize", all(x["shape_ok"] for x in t["tables"]))

ve = next(x for x in t["tables"] if x["name"] == "VE Table 1 data")
check("VE size", (ve["x_size"], ve["y_size"]), (17, 11))
check("VE axis sources are realtime channels",
      (maxxecu_save.channel_name(ve["axes"]["X"]["source"]),
       maxxecu_save.channel_name(ve["axes"]["Y"]["source"])),
      ("RPM", "Throttle position"))
# Row order, from shape: if rows were bottom-up these would all run the wrong
# way. The proof against the ECU itself is in the real-log section below.
ign = next(x for x in t["tables"] if x["name"] == "IgnAdv Table 1 data")
lam = next(x for x in t["tables"] if x["name"] == "Lambda Table 1 data")
mid = lambda row: sum(row[6:12]) / 6
check("VE rises with throttle rows", mid(ve["rows"][-1]) > mid(ve["rows"][0]))
check("advance falls with throttle rows", mid(ign["rows"][-1]) < mid(ign["rows"][0]))
check("lambda richens with throttle rows", mid(lam["rows"][-1]) < mid(lam["rows"][0]))

check("PDM2..n resolve to PDM1's definition",
      maxxecu_save.definition("PDM2 PinFunction 1"),
      maxxecu_save.definition("PDM1 PinFunction 1"))
fams = {" ".join(n.split()[:2]) for n in t["undefined"]}
check("2024 undefined are only the dropped families",
      fams <= {"TracMod AIN", "TracMod Temp", "TracMod AOUT", "CANMOD Trac",
               "Lambdareg dummy02", "Lambdareg dummy03"})

old = maxxecu_save.parse(T2023)
check("2023 firmware", old["firmware"], "1.147.16613")
check("2023 tables shaped", all(x["shape_ok"] for x in old["tables"]))

check("registry detects mixed-case extension", parsers.detect(T2024), "maxxecu_save")
check("registry sniff", parsers.sniff(T2024), True)
check("sniff rejects a zip", parsers.sniff(CAR / "source/MXP Chiquita 2026-9.zconf2",
                                           "maxxecu_save"), False)

# ------------------------------------------------------------------ pinout
import json
from sections import maxxecu_save as sec

ecu = json.loads((CAR / "car.json").read_text(encoding="utf-8"))["devices"]["ecu"]
pin = json.loads((CAR / ecu["connectors"]).read_text(encoding="utf-8"))
c1, c2 = pin["connectors"]["connector 1"], pin["connectors"]["connector 2"]
check("connector sizes", (len(c1), len(c2)), (48, 32))
check("pins are unique per connector",
      (len({p["pin"] for p in c1}), len({p["pin"] for p in c2})), (48, 32))
fn = {p["pin"]: p["function"] for p in c1}
check("manual anchors", (fn["A2"], fn["K1"], fn["H3"], fn["A1"]),
      ("IGN 1", "INJ 1", "TRIGGER", "GPO 5"))
check("join by name", sec._join("IGN 3"), ("GPO PinFunc IGN 3", "name match"))
check("GPO joins to AUX, confirmed by MTune's Output Config screen",
      sec._join("gpo 15(+12v)"), ("GPO PinFunc AUX 15", "MTune screen"))
check("the internal wideband's heater pin is GP Out 9",
      sec._join("WBO2 Heater-"), ("GPO PinFunc AUX 9", "MTune screen"))
check("a supply pin joins nothing", sec._join("+5V sensor supply"), ("", ""))
check("the pinout is the car's file, not the format's",
      (ROOT / "formats/maxxecu_pinout.json").exists(), False)
secs = sec._connectors(t, T2024, ecu)

# MTune's Engine settings screen shows Cyl 1, 6, 2, 4, 3, 5 for a stored
# 0, 5, 1, 3, 2, 4, and names Engine Type 0; the page shows both.
card = next(x for x in sec.sections(T2024, t, ecu) if x.get("title") == "Engine")
items = dict(card["items"])
check("firing order shown as cylinders", items["Firing order (cylinders)"], "1, 6, 2, 4, 3, 5")
check("an option named where a screen showed it", items["Engine Type"], "0 (Piston 4-stroke)")
check("an option no screen has shown stays a number", items["Fuel Inj Type"], "0")
rows = {r[0]: r for r in secs[0]["rows"]}
check("A2 carries IGN 1's value", rows["A2"][3].split()[0], "51")
check("AUX 9 = 91 is the lambda heater on D1, not a stray",
      rows["D1"][2:5], ["GPO PinFunc AUX 9", "91 (Lambda sensor 1 heater)", "MTune screen"])
check("the fuel pump relay is named where the screen named it",
      rows["A1"][3], "101 (Fuel pump relay)")
check("no output is left set on no pin",
      not any("on no" in s.get("text", "") for s in secs))
# MTune's INJ/IGN Output Functions screen: outputs in firing order, function
# 60 + c is cylinder c's injector and 50 + c its coil.
check("IGN out 1 is cylinder 1's coil", rows["A2"][3], "51 (Ignition output cylinder 1)")
inj = {r[2]: r[3] for r in rows.values() if r[2].startswith("GPO PinFunc INJ ")}
check("INJ out 2 fires cylinder 6", inj["GPO PinFunc INJ 2"], "66 (Primary injector 6)")
check("the six injector outputs follow the firing order",
      [inj[f"GPO PinFunc INJ {i}"].split()[-1].rstrip(")") for i in range(1, 7)],
      ["1", "6", "2", "4", "3", "5"])

# --------------------------------------------------------------------- logs
HEAD = "RPM [61]\tCoolant temp [18]\tLog Timestamp [498]\tNot a channel\t"
ROWS = ["800\t60.5\t-0.01\t1\t", "900\t60.6\t40\t2\t", "1000\t60.7\t40.02\t3\t"]

with tempfile.TemporaryDirectory() as d:
    p = pathlib.Path(d) / "log_2025-01-02_030405_000.MaxxECU-Zip-log"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("log_2025-01-02_030405_000.MaxxECU-Log",
                   ("\r\n".join([HEAD] + ROWS) + "\r\n").encode("cp1252"))
        z.writestr("fileinfo01.LogMetaData", "LogRate=0.04\r\n")
        z.writestr("Embedded Tune 2025-01-02_030410.MaxxECU-save",
                   T2024.read_bytes())
    p.write_bytes(buf.getvalue())

    log = maxxecu_log.parse_log(p)
    check("log date from the member name", (log["date"], log["time"]),
          ("2025-01-02", "03:04:05"))
    check("rate", log["rate_s"], 0.04)
    check("rows, trailing tab not a channel", (log["rows"], len(log["channels"])), (3, 4))
    check("channel id parsed", [c["id"] for c in log["channels"]], [61, 18, 498, None])
    check("rpm unit from definitions", log["channels"][0]["unit"], "rpm")
    check("temp class stored as C", log["channels"][1]["unit"], "C")
    check("relpressure stored as kPa (confirmed)", maxxecu_log.CLASS_UNIT["relpressure"], "kPa")
    check("unknown header kept, undefined", log["channels"][3]["defined"], False)
    _, s = maxxecu_log.series(p)
    check("series values", s["RPM"], [800.0, 900.0, 1000.0])
    check("embedded tune read", maxxecu_log.embedded_tune(p)["firmware"], "1.149")
    check("registry: log format is run data", "maxxecu_log" in parsers.LOG_FORMATS)
    check("registry detects the log", parsers.detect(p), "maxxecu_log")

    from analysis.log_inventory import read_series
    _, rows, times = read_series(p)
    check("inventory reads it", [r[0] for r in rows][:2], ["RPM", "Coolant temp"])
    check("inventory times from LogRate", times["RPM"], [0.0, 40.0, 80.0])

real = sorted((CAR / "logs").glob("*.MaxxECU-Zip-log"))
if real:
    log, s = maxxecu_log.series(real[0])
    check("real log channels", len(log["channels"]), 58)
    check("real log rows", log["rows"], 21566)
    check("every real cell numeric", all(v is not None for c in s.values() for v in c))
    check("every real channel id is defined", all(c["defined"] for c in log["channels"]))
    check("user CAN units come from the tune the log carries, as typed",
          {c["name"]: c["unit"] for c in log["channels"] if c["name"].startswith("User CAN")},
          {"User CAN1 (Fuel Pressure)": "kpa", "User CAN2 (Left Lambda)": "Lambd",
           "User CAN3 (Speed)": "MPH", "User CAN4 (Lap Number)": ""})
    check("no placeholder unit is left", any(c["unit"] == "{y}" for c in log["channels"]), False)
    check("real embedded tune is 1.153",
          maxxecu_log.embedded_tune(real[0])["firmware"], "1.153.18144")

    # Row order, proven against the ECU: the tune the log carries, read the
    # way the parser reads it, must reproduce the ECU's own lambda target.
    # Reversed rows must not. The figures are in table_row_order's evidence.
    import bisect
    def at(ax, v):
        if v <= ax[0]: return 0, 0, 0.0
        if v >= ax[-1]: return len(ax) - 1, len(ax) - 1, 0.0
        i = bisect.bisect_right(ax, v) - 1
        return i, i + 1, (v - ax[i]) / (ax[i + 1] - ax[i])
    def look(tb, rows, x, y):
        i0, i1, fx = at(tb["axes"]["X"]["values"], x)
        j0, j1, fy = at(tb["axes"]["Y"]["values"], y)
        a = rows[j0][i0] * (1 - fx) + rows[j0][i1] * fx
        b = rows[j1][i0] * (1 - fx) + rows[j1][i1] * fx
        return a * (1 - fy) + b * fy
    lt = next(x for x in maxxecu_log.embedded_tune(real[0])["tables"]
              if x["name"] == "Lambda Table 1 data")
    run = [k for k, r in enumerate(s["RPM"]) if r > 600]
    exact = lambda rows: sum(abs(look(lt, rows, s["RPM"][k], s["Throttle position"][k])
                                 - s["Lambda target"][k]) < 0.0015 for k in run) / len(run)
    check("rows as read reproduce the logged lambda target", exact(lt["rows"]) > 0.75)
    check("reversed rows do not", exact(lt["rows"][::-1]) < 0.10)
else:
    print("  (no porsche-914 log present - real-log checks skipped; logs are not committed)")

print(f"all {ok} checks passed")
