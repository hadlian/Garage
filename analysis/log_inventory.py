#!/usr/bin/env python3
"""What a log actually contains, before anyone asks it a question.

The first tool in the diagnostics layer, and deliberately the dullest: it makes
no judgement about the car. It reports every channel, its rate, its range, how
much of it is invalid, and — the part that matters — **which checks that does
and does not unlock**. A check nobody can run is better known about than
discovered as a silent pass.

Three things it exists to prevent:

- *Analysing a channel that was never really logged.* A flatlined or
  all-invalid channel decodes to plausible numbers and reads as data.
- *Trusting a check the rate cannot support.* Oil pressure at 1 Hz cannot see a
  200 ms dip over a kerb, and that dip is the whole reason to look. Rate is
  reported per channel and every capability states the rate it needs.
- *Attributing a log to the wrong car.* `cars/z4/source/README.md` records a
  near-miss from a file named after its owner rather than its vehicle. This
  fingerprints a log against what each car's `car.json` says it has, and
  reports the evidence rather than picking a winner.

    python3 analysis/log_inventory.py <file.ld>
    python3 analysis/log_inventory.py <file.ld> --md report.md

Format-level: it takes decoded channels, so a second log format costs a reader
and nothing here.
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import parsers  # noqa: E402
from parsers import aim_xrk, maxxecu_log, motec_ld  # noqa: E402


def config_units(log_path):
    """{channel name: the unit the log STORES it in} for a log inside a car.

    An .xrk carries no unit. The car's configuration knows which measure each
    channel is, and parsers/aim_xrk.STORED_UNIT turns a measure into the unit
    the log stores. Without this an oil pressure reads "1.58 .. 4.38" with
    nothing to say it is bar, and log_checks compares it against a psi floor.

    Resolved HERE and not in the parser, because which config belongs to a log
    is a fact about a car and parsers take no car-specific paths. A log outside
    a car folder simply gets no units, which is the honest answer rather than a
    reason to fail: the report is still readable without them.
    """
    log_path = pathlib.Path(log_path).resolve()
    car = next((d for d in log_path.parents if (d / "car.json").is_file()), None)
    if car is None:
        return {}
    try:
        m = json.loads((car / "car.json").read_text(encoding="utf-8"))
        dev = next(d for d in (m.get("devices") or {}).values()
                   if d.get("format") == "aim_zconf")
        cfg = parsers.parse(car / "source" / dev["file"], fmt="aim_zconf")
    except (OSError, ValueError, StopIteration, KeyError):
        return {}
    # Device channels first, then the configuration's own, which wins where both
    # know a channel. Neither source covers everything: the config does not list
    # the dash's housekeeping channels, and the anchored table does not try to.
    out = dict(aim_xrk.DEVICE_UNITS)
    out.update({name: aim_xrk.STORED_UNIT[u]
                for name, u in cfg.get("units", {}).items()
                if u in aim_xrk.STORED_UNIT})
    return out


def read_channels(path):
    """(log, [(name, unit, freq, values), ...]) for any log format we read.

    The inventory works on decoded channels, so a new log format costs an entry
    here and nothing else in the file.
    """
    log, rows, _ = read_series(path)
    return log, rows


def read_series(path):
    """(log, rows, {name: [t_ms]}) - read_channels, plus a time per sample.

    One assembly for both, because the times have to describe the SAME rows the
    caller gets. A separate function mirroring this one would be a second place
    to decide which stream series replaces which table row, and the two would
    disagree the first time either changed.

    Times are what let a check pair two channels by WHEN rather than by how many
    samples each happens to carry. An .xrk records one per sample and they are
    read; a .ld is a flat array at a constant declared rate, so the times are
    synthesised from that rate and are exact rather than approximate - which is
    why index pairing was never wrong on a .ld and was wrong on an .xrk.

    A row whose values failed to decode carries no times.
    """
    path = pathlib.Path(path)
    fmt = parsers.detect(path)
    data = path.read_bytes()
    if fmt == "motec_ld":
        log = motec_ld.parse_log(path)
        out, times = [], {}
        for ch in log["channels"]:
            try:
                vals = motec_ld.values(data, ch)
                out.append((ch["name"], ch["unit"], ch["freq"], vals))
                if ch["freq"]:
                    step = 1000.0 / ch["freq"]
                    times[ch["name"]] = [i * step for i in range(len(vals))]
            except Exception as exc:
                out.append((ch["name"], ch["unit"], ch["freq"], exc))
        return log, out, times
    if fmt == "aim_xrk":
        log = aim_xrk.parse_log(path)
        got = aim_xrk.samples(data, log)
        # Measured, not declared — see aim_xrk.measured_rates. The declared
        # period is right about what the device was configured to do and wrong
        # about what this file holds, and every rate gate below is a question
        # about the file.
        hz = aim_xrk.measured_rates(data, log)
        units = config_units(path)
        stamps = aim_xrk.sample_times(data, log)
        rows = [(c["name"] or c["short"],
                 units.get(c["name"] or c["short"], c["unit"]),
                 hz.get(c["index"], c["freq"]), got.get(c["index"], []))
                for c in log["channels"]]
        times = {(c["name"] or c["short"]): stamps.get(c["index"], [])
                 for c in log["channels"]}
        # A second block of channels lives in )(G records, which the channel
        # table does not describe: the ECU stream, named from the ECU's own
        # configuration page. RPM, Lambda1 and Throttle1 are declared
        # channels and none of them ever appears in a )(S. Reading only the
        # table reported an engine log as having no engine in it. A named
        # stream series REPLACES the empty table row of the same name rather
        # than sitting beside it, so a check cannot see two RPMs and pick one.
        for st in aim_xrk.stream(data):
            row = (st["name"], st["unit"], st["freq"], st["values"])
            # Replace a table row that carries nothing usable, not only an
            # empty one: this device also declares a flat "Oil Pressure" (the
            # alarm channel, 302 identical samples), and leaving both under one
            # name made the useless copy mask the real series - the check
            # reported "present but never changes" while 6,611 varying samples
            # sat in the same log.
            def dead(vals):
                return not vals or len(set(vals)) <= 1
            at = next((i for i, r in enumerate(rows)
                       if r[0] == st["name"] and dead(r[3])), None)
            if at is not None and st["named"]:
                rows[at] = row
                times[st["name"]] = list(st["times"])
            elif st["named"] or any(v != st["values"][0] for v in st["values"]):
                rows.append(row)
                times[st["name"]] = list(st["times"])
        # And a third block, for the third time the same way: <hGPS records are
        # not )(S samples either, so the sample walker never lands on one and
        # the channel table's own GPS entry looks like a channel with nothing
        # in it. This report printed "GPS - 0 samples - never changes" over a
        # log holding 15,850 fixes. The five series below are derived from
        # them; the fixes themselves are in aim_xrk.gps().
        fixes = aim_xrk.gps(data)
        if fixes:
            span = (fixes[-1]["t_ms"] - fixes[0]["t_ms"]) / 1000.0
            ghz = round(len(fixes) / span, 2) if span > 0 else 0.0
            derived = [
                ("GPS Speed", "m/s", [f["speed_ms"] for f in fixes]),
                ("GPS Altitude", "m", [f["alt_m"] for f in fixes]),
                ("GPS Latitude", "deg", [f["lat"] for f in fixes]),
                ("GPS Longitude", "deg", [f["lon"] for f in fixes]),
                ("GPS Satellites", "", [float(f["satellites"]) for f in fixes]),
            ]
            at = next((i for i, r in enumerate(rows) if r[0] == "GPS"), None)
            new_rows = [(n, u, ghz, v) for n, u, v in derived]
            gt = [f["t_ms"] for f in fixes]
            times.pop("GPS", None)
            for n, _u, _v in derived:
                times[n] = list(gt)
            if at is not None:
                rows[at:at + 1] = new_rows
            else:
                rows.extend(new_rows)
        return log, rows, times
    if fmt == "maxxecu_log":
        # One row per sample for every channel, at one rate: times are exact
        # from LogRate, as on a .ld.
        log, cols = maxxecu_log.series(path)
        step = (log["rate_s"] or 0) * 1000.0
        out, times = [], {}
        for ch in log["channels"]:
            vals = cols[ch["name"]]
            if any(v is None for v in vals):
                out.append((ch["name"], ch["unit"], ch["freq"],
                            ValueError("non-numeric cells")))
                continue
            out.append((ch["name"], ch["unit"], ch["freq"], vals))
            if step:
                times[ch["name"]] = [i * step for i in range(len(vals))]
        return log, out, times
    raise SystemExit(
        f"no log reader for {path.name} — the inventory reads "
        f"{', '.join(sorted(e for f in parsers.LOG_FORMATS for e in parsers.REGISTRY[f]['ext']))}")

#: A capability is a question the diagnostics layer can ask. Each names the
#: channels it needs (any one of each group) and the rate it needs them at.
#: Rates are the honest minimum, not a preference — below them the check
#: silently stops seeing the event it exists to catch.
CAPABILITIES = [
    ("engine speed reference", 10, [["Engine RPM", "RPM", "Engine Speed"]],
     "anchors nearly every other check"),
    ("oil pressure vs RPM", 10,
     [["Eng Oil Pres", "Engine Oil Pressure", "Oil Pres", "Oil Pressure",
       "Oil_Pressure"],
      ["Engine RPM", "RPM", "Engine Speed"]],
     "the check that saves engines; wants 20 Hz+ to catch a transient dip"),
    ("coolant / oil temperature limits", 1,
     [["Engine Temp", "Coolant Temperature", "Eng Oil Temp", "Water_Temp",
       "Oil_Temp",
       # The 914's: AiM's MaxxECU driver name, the MaxxECU log's own name, and
       # the dash's oil tank sensor. Kept in step with log_checks.ROLES by hand.
       "EngCoolTemp", "Coolant temp", "Oil_Tank_Temp"]],
     "time-above-limit and peak"),
    ("fuel pressure", 10, [["Fuel Pres", "Fuel Pressure", "Fuel Rail Pres Prim", "Fuel_Pressure"]],
     "absolute floor, and collapse under demand"),
    ("lean-under-load excursions", 10,
     [["Lambda 1", "Lambda", "Lambda 2", "Lambda1", "0Lambda"],
      ["Throttle Pos A", "Throttle Position", "Accel Pedal Pos", "Throttle1",
       "ThrotPos", "Throttle position"]],
     "sustained lean at high throttle is what melts pistons"),
    ("closed-loop trim health", 5,
     [["La 1 Short Trim", "La1 Short Term Trim", "La 2 Short Trim"]],
     "a trim pinned at its clamp means the table is wrong beyond the loop"),
    ("per-cell fuel correction", 10,
     [["Lambda 1", "Lambda"],
      ["Manifold Pres", "Inlet Manifold Pressure", "MAP", "Efficiency"],
      ["Engine RPM", "RPM", "Engine Speed"]],
     "needs a real load axis AND a readable fuel table from the tune"),
    ("electrical health", 5,
     [["Battery Volts", "Battery Voltage", "ECU V BATT",
       # What an AiM logger calls the battery it is wired to. The channel was
       # there the whole time under a name no alias matched, so the check
       # reported the log as having no battery data at all.
       "External Voltage", "VBatt", "Battery"]],
     "sag under load, overcharge"),
    ("redundant sensor divergence", 10,
     [["Throttle Pos A", "TPS1", "Throttle1"], ["Throttle Pos B", "TPS2"]],
     "catches a failing sensor with no tune at all"),
    ("wheel speed cross-check", 10,
     [["Wheel Speed FL"], ["Wheel Speed FR"]],
     "a disagreeing corner, and gear-ratio plausibility"),
    ("gear / driveline", 5, [["Gear"]], "ratio sanity against speed and RPM"),
]

def fingerprints():
    """{car: (markers, note)} read from each car's own manifest.

    Which channel names identify a car is a fact about that car, so it lives in
    its `car.json` beside everything else about it, not in a table here. This
    layer knows how to compare; it does not know what a Ravin M3 is.

    The first version of this hard-coded five M3 markers taken from the PDM32
    config's channel TABLE — the channels the device *could* log. What an .xrk
    actually contains is the logged-channel list, which shares none of those
    names, so a real M3 log would have matched zero of five and been reported as
    neither car. Reading the manifest, which records where its names came from,
    is what stops that being repeated by hand.
    """
    out = {}
    for manifest in sorted(ROOT.glob("cars/*/car.json")):
        try:
            m = json.loads(manifest.read_text(encoding="utf-8"))
        except Exception:
            continue
        lm = m.get("log_markers") or {}
        names = lm.get("names") or []
        if names:
            out[manifest.parent.name] = (names, lm.get("about", ""))
    return out


#: What a physical quantity can actually be, by logged unit. Physics and sensor
#: ranges — not car knowledge, so it lives here rather than in a car profile. A
#: median outside these means the channel is not carrying what its name says,
#: whether that is a decode fault, a dead sensor or a mislabelled channel.
#: Deliberately generous: this is for catching nonsense, not for judging tune.
PLAUSIBLE = {
    "LA":     (0.4, 2.0,  "lambda"),
    "lambda": (0.4, 2.0,  "lambda"),   # what RaceStudio calls the same unit
    "rpm":    (0, 20000,  "engine speed"),
    "psi":    (-2, 500,   "pressure"),
    # An .xrk stores pressure in bar, voltage in mV and the inertial channels
    # in g and deg/s — see parsers/aim_xrk.STORED_UNIT. Without these the gate
    # simply did not apply to any AiM channel, because the unit was "".
    "bar":    (-0.2, 35,  "pressure"),
    # An EMTRON stream channel that arrives scaled by ten - see
    # aim_xrk.STREAM_CHANNELS (106,3). Labelling it "bar" would have been a
    # wrong unit on a right number, which is what STORED_UNIT warns against.
    "0.1 bar": (-2, 350, "pressure"),
    "mV":     (-1000, 32000, "voltage"),
    "g":      (-10, 10,   "an acceleration"),
    "deg/s":  (-2000, 2000, "a rotation rate"),
    "kPa":    (-10, 10000, "pressure"),
    "mbar":   (0, 5000,   "pressure"),
    "V":      (-1, 32,    "voltage"),
    "ms":     (0, 200,    "a time"),
    "angle%": (-5, 105,   "a percentage"),
    "%":      (-105, 105, "a percentage"),
    "F":      (-40, 500,  "a temperature"),
    "C":      (-40, 260,  "a temperature"),
}


def implausible(unit, p50):
    """(reason, expected) if the median cannot be what the unit claims."""
    if p50 is None or unit not in PLAUSIBLE:
        return None
    lo, hi, what = PLAUSIBLE[unit]
    if lo <= p50 <= hi:
        return None
    return (f"median {p50:,.2f} {unit} is not {what}", f"{lo}–{hi} {unit}")


def suspect_decode(p1, p50, p99):
    """Does this channel's distribution look like a decode fault rather than data?

    The signature is a spread that is near-symmetric about zero across a wide
    range, with a median close to nothing — which is what a 16-bit quantity
    read with the wrong signedness or the wrong stride looks like, and what no
    physical channel looks like. It is a smell, not a proof: a genuinely
    bipolar channel (lateral G, steering angle, a trim) sits about zero
    honestly, so this only fires when the spread is also large.
    """
    if None in (p1, p50, p99) or p1 >= 0 or p99 <= 0:
        return False
    span = p99 - p1
    if span < 20:                       # small bipolar signals are fine
        return False
    lopsided = abs(abs(p99) - abs(p1)) / max(abs(p99), abs(p1))
    return lopsided < 0.25 and abs(p50) < 0.05 * span


def summarise(path):
    log, chans = read_channels(path)
    rows = []
    for name, unit, freq, vals in chans:
        ch = {"name": name, "unit": unit, "freq": freq}
        if isinstance(vals, Exception):                # unreadable channel
            rows.append({**ch, "error": str(vals), "n_used": 0})
            continue
        if not vals:                                   # declared, never written
            rows.append({**ch, "count": 0, "invalid": 0, "invalid_pct": 0.0,
                         "min": None, "max": None, "p1": None, "p50": None,
                         "p99": None, "flat": True, "constant": True,
                         "suspect": False, "implausible": None})
            continue
        # The format marks an invalid sample 0xFFFF, which decodes to -1 before
        # scaling. Count them rather than letting them drag a mean.
        bad = sum(1 for v in vals if v == -1)
        good = sorted(v for v in vals if v != -1)

        def pc(q):
            return good[int(q * (len(good) - 1))] if good else None

        p1, p50, p99 = pc(0.01), pc(0.50), pc(0.99)
        rows.append({
            **ch,
            "count": len(vals),
            "invalid": bad,
            "invalid_pct": 100.0 * bad / len(vals) if vals else 0.0,
            "min": good[0] if good else None,
            "max": good[-1] if good else None,
            "p1": p1, "p50": p50, "p99": p99,
            "flat": bool(good) and good[0] == good[-1],
            # p1 == p99 means the channel says nothing, even if a stray outlier
            # keeps min and max apart. A trim pinned at its clamp looks like this.
            "constant": p1 is not None and p1 == p99,
            "suspect": suspect_decode(p1, p50, p99),
            "implausible": implausible(unit, p50),
        })
    seconds = max((r["count"] / r["freq"] for r in rows
                   if r.get("count") and r.get("freq")), default=0)
    return log, rows, seconds


def capabilities(rows, configured=None):
    """Which checks this log supports.

    A channel that is present but flatlined, all-invalid or decoding
    implausibly does NOT count as available. Saying "yes" on the strength of a
    channel full of nonsense is the failure this whole tool exists to stop —
    the check would run, find nothing, and read as a clean bill of health.

    `configured` is {channel: Hz} from the car's profile (log_checks.load_rates):
    the rate the car is SET UP to log a sensor at. A channel below a check's
    wanted rate but at 90% or more of its configured rate is the car's own
    choice, not lost data, so the check counts as available - with a note that
    says the rate, because a short dip between samples can still be missed.
    """
    configured = configured or {}
    def why_unusable(r):
        if r.get("suspect"):
            return "decodes implausibly"
        if r.get("implausible"):
            return r["implausible"][0]
        if r.get("flat") or r.get("constant"):
            return "never changes"
        if r.get("invalid_pct", 0) > 99:
            return "all invalid"
        return None

    unusable = {r["name"]: why_unusable(r) for r in rows if why_unusable(r)}
    have = {r["name"] for r in rows if r.get("count") and r["name"] not in unusable}
    rates = {r["name"]: r["freq"] for r in rows}
    out = []
    for name, need_hz, groups, why in CAPABILITIES:
        found, missing, slow, broken, notes = [], [], [], [], []
        for group in groups:
            hit = next((g for g in group if g in have), None)
            if hit is None:
                dud = next((g for g in group if g in unusable), None)
                (broken if dud else missing).append(
                    f"{dud} ({unusable[dud]})" if dud else group[0])
            else:
                found.append(hit)
                if rates.get(hit, 0) < need_hz:
                    cfg = configured.get(hit)
                    if cfg and rates.get(hit, 0) >= 0.9 * cfg:
                        notes.append(f"{hit} at {rates[hit]} Hz, as this car is set up "
                                     f"to log it ({cfg:g} Hz) - below the {need_hz} Hz "
                                     f"this check wants, so a dip shorter than a "
                                     f"sample can be missed")
                    else:
                        slow.append(f"{hit} at {rates[hit]} Hz, wants {need_hz}")
        state = ("no" if missing else "broken" if broken
                 else "rate" if slow else "yes")
        out.append({"check": name, "state": state, "why": why, "found": found,
                    "missing": missing, "slow": slow, "broken": broken,
                    "notes": notes})
    return out


def fingerprint(rows, cars=None):
    names = " | ".join(r["name"] for r in rows)
    out = []
    for car, (markers, note) in (cars or fingerprints()).items():
        hits = [m for m in markers if m in names]
        out.append({"car": car, "hits": hits, "of": len(markers), "note": note})
    return sorted(out, key=lambda x: -len(x["hits"]))


def render(log, rows, seconds, caps, prints):
    L = []
    L.append(f"# Log inventory — {log['file']}")
    L.append("")
    L.append(f"- **Recorded** {log['date']} {log['time']}"
             + (f" · label “{log['label']}”" if log["label"] else ""))
    L.append(f"- **{len(rows)} channels**, longest run {seconds:,.0f} s "
             f"({seconds/60:.1f} min), {log['size']:,} bytes")
    flat = [r for r in rows if r.get("flat")]
    dead = [r for r in rows if r.get("invalid_pct", 0) > 99]
    if flat:
        L.append(f"- **{len(flat)} channels never change** — logged, but saying nothing")
    if dead:
        L.append(f"- **{len(dead)} channels are >99% invalid**")
    L.append("")
    L.append("## Which car is this?")
    L.append("")
    L.append("Evidence only — a log is named after whoever downloaded it, not the car "
             "it came off, and this repo has been caught by that before.")
    L.append("")
    for p in prints:
        mark = "**" if p["hits"] else ""
        L.append(f"- {mark}{p['car']}{mark}: {len(p['hits'])} of {p['of']} markers"
                 + (f" — {', '.join(p['hits'])}" if p["hits"] else " — none")
                 + f". {p['note']}")
    L.append("")
    L.append("## What this log can and cannot be asked")
    L.append("")
    L.append("| Check | Available | Needs |")
    L.append("|---|---|---|")
    for c in caps:
        if c["state"] == "yes":
            avail = "yes"
        elif c["state"] == "rate":
            avail = "**too slow** — " + "; ".join(c["slow"])
        elif c["state"] == "broken":
            avail = "**no** — channel present but unusable: " + ", ".join(c["broken"])
        else:
            avail = "**no** — missing " + ", ".join(c["missing"])
        L.append(f"| {c['check']} | {avail} | {c['why']} |")
    L.append("")
    sus = [r for r in rows if r.get("suspect") or r.get("implausible")]
    if sus:
        L.append("## Channels that do not decode plausibly")
        L.append("")
        L.append("Either the median is outside what the unit can physically be, or the "
                 "spread is near-symmetric about zero across a wide range — which is "
                 "what a 16-bit quantity read with the wrong signedness or stride looks "
                 "like, and what no real channel looks like. Could equally be a dead "
                 "sensor or a mislabelled channel. **Do not build a check on these until "
                 "it is settled which.**")
        L.append("")
        L.append("| Channel | Unit | p1 | median | p99 | Why |")
        L.append("|---|---|---|---|---|---|")
        for r in sorted(sus, key=lambda r: r["name"].lower()):
            why = (r["implausible"][0] if r.get("implausible")
                   else "symmetric about zero across a wide range")
            L.append(f"| {r['name']} | {r['unit']} | {r['p1']:,.2f} "
                     f"| {r['p50']:,.2f} | {r['p99']:,.2f} | {why} |")
        L.append("")

    L.append("## Every channel")
    L.append("")
    L.append("Percentiles, not min/max: one junk sample sets a min, and several "
             "channels here are invalid at the extremes while sane in the middle.")
    L.append("")
    L.append("| Channel | Unit | Rate | Samples | p1 | median | p99 | Invalid | Note |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for r in sorted(rows, key=lambda r: r["name"].lower()):
        if r.get("error"):
            L.append(f"| {r['name']} | {r['unit']} | {r['freq']} Hz | — | — | — | — | — "
                     f"| unreadable: {r['error']} |")
            continue
        note = "never changes" if (r["flat"] or r.get("constant")) else ""
        if r["invalid_pct"] > 99:
            note = "all invalid"
        if r["suspect"]:
            note = (note + "; " if note else "") + "**decode suspect**"
        if r.get("implausible"):
            note = (note + "; " if note else "") + f"**{r['implausible'][0]}**"
        cols = ((f"{r['p1']:,.2f}", f"{r['p50']:,.2f}", f"{r['p99']:,.2f}")
                if r["p1"] is not None else ("—", "—", "—"))
        L.append(f"| {r['name']} | {r['unit']} | {r['freq']} Hz | {r['count']:,} "
                 f"| {cols[0]} | {cols[1]} | {cols[2]} | {r['invalid_pct']:.1f}% | {note} |")
    L.append("")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="what a log contains, and what it "
                                             "can therefore be asked")
    ap.add_argument("log")
    ap.add_argument("--md", help="write the report here instead of stdout")
    a = ap.parse_args(argv)
    log, rows, seconds = summarise(a.log)
    text = render(log, rows, seconds, capabilities(rows), fingerprint(rows))
    if a.md:
        pathlib.Path(a.md).write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {a.md}")
    else:
        print(text)


if __name__ == "__main__":
    main()
