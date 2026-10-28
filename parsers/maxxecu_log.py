#!/usr/bin/env python3
"""MaxxECU logged data (.MaxxECU-Zip-log), as downloaded by MaxxECU MTune.

A zip of three members, observed on the one log this garage holds
(log_2025-04-27_162645_426, MTune 1.161):

    log_<date>_<hhmmss>_<ms>.MaxxECU-Log      the samples
    fileinfo01.LogMetaData                    "LogRate=0.04" - seconds per row
    Embedded Tune <date>_<hhmmss>.MaxxECU-save the calibration that was running

The samples are tab-separated text, cp1252, CRLF, one header line then one row
per sample, every line ending in a trailing tab. Each header names its channel
and its realtime index - "RPM [61]" - the same index MTune's
ecuRealtimeDataDefinitions.xml uses and a tune's table axes point at, so the
log, the tune and the definitions share one id space. Every channel is sampled
on every row: one rate for the whole log, from LogRate.

Units are NOT in the file. They come from the vendored definitions
(formats/maxxecu_defs.json) by index. Most channels carry a fixed unit there
("rpm", "%", "V"); about ninety carry a unitClass instead - "temp",
"relpressure", "speed" - meaning whichever unit MTune is set to display. What
the LOG stores for a class is a separate question, answered here only where the
one log held says so: "temp" is Celsius (Coolant temp 56-106, Intake air temp
20-33 across a 14-minute run). The other classes are reported as their class
name with no unit, because the only pressure channel in that log reads a
constant 8.0 and settles nothing.

"Log Timestamp [498]" looks like a clock and is not one: it reads about 40 on
most rows - the 0.04 s row interval in ms - starts at -0.01 and dips negative,
so times here are row number x LogRate and that column is reported as data.

The date and time are the ones the logger wrote into the log member's own
name inside the archive, which survives the outer file being renamed.

The embedded tune is the strongest thing a log carries: the exact calibration
the car ran while it recorded. embedded_tune() parses it with the tune reader.
"""
import pathlib, re, zipfile
import xml.etree.ElementTree as ET

from . import maxxecu_save

_HEAD = re.compile(r"^(.*) \[(\d+)\]$")
_WHEN = re.compile(r"log_(\d{4}-\d{2}-\d{2})_(\d{2})(\d{2})(\d{2})")

#: What a log stores for a unitClass, where a log has shown it. "C" is the
#: house spelling the log inventory's plausibility gate expects.
# relpressure is kPa, confirmed - see log_units in formats/maxxecu_map.json.
CLASS_UNIT = {"temp": "C", "relpressure": "kPa"}


def _members(z):
    names = z.namelist()
    log = [n for n in names if n.lower().endswith(".maxxecu-log")]
    if len(log) != 1:
        raise ValueError(f"expected one .MaxxECU-Log in the archive, found {len(log)}")
    meta = next((n for n in names if n.lower().endswith(".logmetadata")), None)
    tune = next((n for n in names if n.lower().endswith(".maxxecu-save")), None)
    return log[0], meta, tune


def _rate(z, meta):
    if not meta:
        return None
    for line in z.read(meta).decode("cp1252").splitlines():
        k, _, v = line.partition("=")
        if k.strip() == "LogRate":
            return float(v)
    return None


def _read(path):
    path = pathlib.Path(path)
    with zipfile.ZipFile(path) as z:
        log_name, meta, tune = _members(z)
        rate = _rate(z, meta)
        text = z.read(log_name).decode("cp1252")
        when = z.getinfo(log_name).date_time
    lines = [l for l in text.split("\r\n") if l]
    heads = lines[0].rstrip("\t").split("\t")
    return path, log_name, meta, tune, rate, when, heads, lines[1:]


def _header(h):
    m = _HEAD.match(h)
    return (m.group(1), int(m.group(2))) if m else (h, None)


def parse_log(path):
    """Header facts and every channel's metadata; samples are series()."""
    path, log_name, meta, tune, rate, when, heads, rows = _read(path)
    rt = maxxecu_save._defs()["realtime"]
    m = _WHEN.search(log_name)
    date, time_s = ((m.group(1), f"{m.group(2)}:{m.group(3)}:{m.group(4)}") if m
                    else ("%04d-%02d-%02d" % when[:3], "%02d:%02d:%02d" % when[3:6]))
    chans = []
    for h in heads:
        name, idx = _header(h)
        d = rt.get(str(idx), {}) if idx is not None else {}
        chans.append({"name": name, "id": idx,
                      "unit": d.get("unit") or CLASS_UNIT.get(d.get("unitClass"), ""),
                      "unit_class": d.get("unitClass", ""),
                      "group": d.get("group", ""), "lookup": d.get("lookup", ""),
                      "defined": bool(d), "freq": round(1 / rate, 3) if rate else 0,
                      "n": len(rows)})
    _user_can_units(path, chans)
    return {"file": path.name, "size": path.stat().st_size,
            "date": date, "time": time_s, "label": "",
            "member": log_name, "rate_s": rate, "rows": len(rows),
            "duration_s": round(len(rows) * rate, 2) if rate else None,
            "embedded_tune": tune or "", "channels": chans}


_USER_CAN = re.compile(r"User CAN(\d+) \(")


def _user_can_units(path, chans):
    """Fill the user CAN inputs' units from the tune the log carries.

    MTune's definitions give these channels the unit "{y}", a placeholder for
    whatever the tune's author typed in that CAN input's Unit field
    (CANInVal n TextUnit). The embedded tune is the one the ECU ran, so its
    text is the right one. Kept as typed - the 914's reads "kpa", "Lambd"
    (MTune's field is five characters) and "MPH" - and empty where the field
    is empty, never a guess."""
    if not any(c["unit"] == "{y}" for c in chans):
        return
    tune = embedded_tune(path)
    settings = tune["settings"] if tune else {}
    for c in chans:
        m = _USER_CAN.match(c["name"])
        if c["unit"] == "{y}" and m:
            c["unit"] = str(settings.get(f"CANInVal {m.group(1)} TextUnit") or "")


def series(path):
    """(log, {channel name: [float, ...]}) - every column, in file order. A
    cell that is not a number (none observed) reads as None."""
    log = parse_log(path)
    *_, heads, rows = _read(path)
    cols = [[] for _ in heads]
    for line in rows:
        cells = line.split("\t")
        for i in range(len(heads)):
            try:
                cols[i].append(float(cells[i]))
            except (IndexError, ValueError):
                cols[i].append(None)
    return log, {c["name"]: v for c, v in zip(log["channels"], cols)}


def embedded_tune(path):
    """The calibration the ECU ran while it logged, through the tune reader."""
    with zipfile.ZipFile(path) as z:
        _, _, tune = _members(z)
        if not tune:
            return None
        raw = z.read(tune)
    text = maxxecu_save.decode(raw)
    return maxxecu_save.parse_root(ET.fromstring(text), tune)
