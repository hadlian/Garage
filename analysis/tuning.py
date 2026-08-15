#!/usr/bin/env python3
"""What the engine did — power, losses, and mixture — from a log alone.

This is the tuning read, not the safety read. `log_checks.py` asks "is anything
about to break"; this asks "where is the power, what is costing you, and how
lean or rich is it", which is what a log gets opened for.

No tune file is involved and none is needed. Everything here comes from what the
engine actually did:

- **Where the power is.** Wide-open-throttle pulls are found in the log, and
  within a pull dRPM/dt is proportional to torque at the wheels in that gear.
  Binned by RPM and normalised to its own peak that gives a torque curve shape
  and, multiplied by RPM, a power curve shape. Shape only — there is no mass, no
  gearing and no dyno here, so it says where peak torque and peak power fall and
  how fast it signs off, not how many of anything.
- **What is lost.** Ignition retard against the best timing that same cell saw,
  injector duty approaching its ceiling, fuel pressure sagging during a pull,
  intake air heating up across a session. Each is reported where it happened —
  in the RPM/load cell — because "you are down 6 degrees at 5500 under load" is
  actionable and "timing looks retarded" is not.
- **How lean or rich.** Lambda binned onto the same RPM × load grid, against a
  target that varies with load: an engine wants roughly stoichiometric off
  throttle and rich under it. Cells are reported as lean or rich by how far they
  sit from that target, worst first.

Load axis, in order of preference: manifold pressure, then mass air flow, then
throttle. Which one was used is stated in the report, because a throttle-based
load axis is a different thing from a real one and the difference matters when
reading the map — the same caveat `cars/z4/tools/fuel_correction.py` prints.

Cylinder balance comes from EGT where the log has per-cylinder probes: at the
same instant, the spread between runners is a direct read on distribution, and
one cylinder consistently high or low is a real finding.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import log_inventory as inv  # noqa: E402

#: RPM bin width and load bin count for every map on the page
RPM_STEP = 500
LOAD_BINS = 8

#: Ignition retard is only meaningful away from idle — see losses().
RETARD_MIN_RPM = 2000
RETARD_MIN_LOAD = 0.30

#: Channel-name candidates per role. First match that carries usable data wins.
ROLES = {
    "rpm": ["Engine RPM", "RPM", "Engine Speed", "Engine Speed (RPM)"],
    "map": ["Manifold Pres", "Inlet Manifold Pressure", "MAP", "Manifold Pressure",
            "Inlet Manifold Pressure Bank 1"],
    "maf": ["Mass Air Flow", "Airbox Mass Flow", "MAF"],
    "tps": ["Throttle Pos A", "Throttle Position", "Throttle Pos", "TPS"],
    "pedal": ["Accel Pedal Pos", "Throttle Pedal", "APP"],
    "lambda1": ["Lambda 1", "Lambda", "Lambda Bank 1", "LA1"],
    "lambda2": ["Lambda 2", "Lambda Bank 2", "LA2"],
    "ign": ["Ign Advance", "Ignition Advance", "Ignition Timing", "Ign Timing"],
    "inj_pw": ["Fuel Effective PW", "Injector Pulse Width", "Fuel Actual Pulse Width",
               "Inj PW"],
    "inj_duty": ["Injector Duty Cycle", "Fuel Injector Duty", "Inj Duty"],
    "fuel_p": ["Fuel Pres", "Fuel Pressure", "Fuel Rail Pres Prim"],
    "oil_p": ["Eng Oil Pres", "Engine Oil Pressure", "Oil Pressure", "Oil Pres"],
    "iat": ["Air Temp Inlet", "Inlet Air Temperature", "IAT", "Airbox Temperature",
            "Ambient Air Temp", "Air Temp"],
    "coolant": ["Engine Temp", "Coolant Temperature", "Water Temperature",
                "Water Temp 01", "Water Temp", "Coolant Temp"],
    "oil_t": ["Eng Oil Temp", "Engine Oil Temperature", "Oil Temp"],
    "baro": ["Ambient Pres", "Barometric Pressure", "Ambient Pressure", "Baro Pres"],
    #: Some ECUs publish their own torque model. When they do it beats any
    #: proxy derived from how fast the engine spun up — it is the ECU's own
    #: answer, at load, without assuming anything about mass or gearing.
    "torque": ["Engine Torque", "Torque", "Engine Torque Actual"],
    "knock": ["Knock Level", "Knock", "Ign Retard", "Knock Retard"],
    "gear": ["Gear"],
    "speed": ["GPS Speed", "Ground Speed", "Vehicle Speed"],
}

#: Air-fuel ratio is the same measurement as lambda in different clothes, and
#: some loggers only publish it that way — the M3's PDM32 logs `AFR` and no
#: lambda at all. Accepted as a lambda source, divided by the stoichiometric
#: ratio, but only when the numbers actually look like AFR: a channel NAMED afr
#: that reads 0.9 is already lambda, and dividing it again would invent a
#: catastrophically lean engine out of a healthy one.
AFR_NAMES = ["AFR", "Air Fuel Ratio", "AFR 1", "Air/Fuel Ratio"]
STOICH = 14.7          #: petrol. E85 is ~9.8, and this assumption is reported.


def _squash(name):
    """Fold a channel name to letters and digits.

    `Oil_Pressure`, `OilPressure` and `Oil Pressure` are one channel with three
    loggers' punctuation on it. Exact matching missed all of the M3's names —
    every role came back unresolved against a real PDM32 channel list, so every
    check silently did nothing. Matching on the squashed form fixes that without
    resorting to prefixes, which would start confusing `Oil Temp` with
    `Oil Temp Sensor Fault`.
    """
    return re.sub(r"[^a-z0-9]", "", name.lower())

#: What lambda should be, by load fraction (0-1). Petrol, naturally aspirated or
#: mild boost. Deliberately a band and not a number — this is for spotting a cell
#: that is far out, not for judging a tuner's target.
def lambda_target(load_frac):
    if load_frac < 0.35:
        return 1.00
    if load_frac < 0.60:
        return 0.97
    if load_frac < 0.80:
        return 0.92
    return 0.87


def _f_to_c(v):
    return (v - 32.0) * 5.0 / 9.0


def resolve(rows):
    """{role: name} for roles whose channel exists and carries usable data."""
    bad = {r["name"] for r in rows
           if r.get("suspect") or r.get("implausible") or r.get("flat")
           or r.get("constant") or r.get("invalid_pct", 0) > 99 or not r.get("count")}
    have = {r["name"]: r for r in rows}
    fold = {}
    for r in rows:
        fold.setdefault(_squash(r["name"]), r["name"])
    out = {}
    for role, names in ROLES.items():
        for n in names:
            got = n if n in have else fold.get(_squash(n))
            if got and got not in bad:
                out[role] = got
                break

    if "lambda1" not in out:
        for n in AFR_NAMES:
            got = n if n in have else fold.get(_squash(n))
            if not got or got in bad:
                continue
            med = have[got].get("p50")
            if med is None or med < 5:      # already lambda despite the name
                continue
            out["lambda1"] = got
            out["afr_as_lambda"] = got
            break
    # EGT is a family, not one channel
    egt = [r["name"] for r in rows
           if r["name"] not in bad
           and any(k in r["name"].lower() for k in ("exh temp", "egt", "exhaust temp"))]
    if egt:
        out["egt"] = sorted(egt)
    return out


def series(path):
    """{name: (values, unit, freq)} for every channel that decoded."""
    _, chans = inv.read_channels(path)
    return {n: ([v for v in vals if v != -1], unit, freq)
            for n, unit, freq, vals in chans if not isinstance(vals, Exception)}


def at(vals, frac):
    """Value at a fraction through a channel — the poor man's time alignment.

    Every channel spans the same session, so position is time. Exact enough for
    binning; it is not exact enough for anything that needs edge alignment, and
    nothing here does.
    """
    if not vals:
        return None
    i = int(frac * (len(vals) - 1))
    return vals[max(0, min(len(vals) - 1, i))]


def load_axis(have, data):
    """(name, values, kind, caveat) — the best available load channel."""
    for role, kind, caveat in (
            ("map", "manifold pressure", ""),
            ("maf", "mass air flow", ""),
            ("tps", "throttle position",
             "Throttle is a poor load axis: the same opening is a different load "
             "at different engine speeds. Read the map with that in mind."),
            ("pedal", "pedal position",
             "Pedal is the weakest load axis available — it is a driver input, "
             "not an engine state.")):
        if role in have:
            return have[role], data[have[role]][0], kind, caveat
    return None, [], "", ""


def cells(path, rows):
    """Bin the log onto an RPM x load grid. -> (grid, meta)."""
    have = resolve(rows)
    data = series(path)
    if "rpm" not in have:
        return {}, {"error": "no usable engine speed channel — nothing can be binned"}
    rpm = data[have["rpm"]][0]
    lname, load, lkind, lcaveat = load_axis(have, data)
    if not load:
        return {}, {"error": "no usable load channel (manifold pressure, mass air "
                             "flow, throttle or pedal) — nothing can be binned"}

    afr_div = STOICH if have.get("afr_as_lambda") else 1.0

    lo, hi = min(load), max(load)
    span = (hi - lo) or 1.0
    n = max(len(rpm), len(load))
    grid = {}
    for i in range(n):
        f = i / max(1, n - 1)
        r = at(rpm, f)
        l = at(load, f)
        if r is None or l is None or r < 500:
            continue
        rb = int(r // RPM_STEP) * RPM_STEP
        lf = (l - lo) / span
        lb = min(LOAD_BINS - 1, int(lf * LOAD_BINS))
        c = grid.setdefault((rb, lb), {"n": 0, "load_frac": 0.0})
        c["n"] += 1
        c["load_frac"] += lf
        for role in ("lambda1", "lambda2", "ign", "inj_pw", "inj_duty",
                     "fuel_p", "iat", "knock"):
            if role in have:
                v = at(data[have[role]][0], f)
                if v is not None:
                    c.setdefault(role, []).append(v / afr_div if role.startswith("lambda")
                                                 else v)
    for c in grid.values():
        c["load_frac"] /= max(1, c["n"])
    meta = {"have": have, "load_name": lname, "load_kind": lkind,
            "load_caveat": lcaveat, "rpm_name": have["rpm"]}
    if have.get("afr_as_lambda"):
        meta["lambda_caveat"] = (
            f'No lambda channel; {have["afr_as_lambda"]} was read as air-fuel '
            f"ratio and divided by {STOICH} for petrol. On E85 the true "
            f"stoichiometric ratio is nearer 9.8, which would make every "
            f"figure here read far leaner than the engine actually is.")
    return grid, meta


def pulls(path, rows, min_seconds=1.0, min_gain=400):
    """Wide-open-throttle pulls: sustained high throttle with a net rpm gain.

    Deliberately NOT "rpm rose at every sample". Engine speed at 100 Hz is a
    noisy signal and a strictly monotonic run of any length barely exists in it:
    that test found zero pulls in a 57-minute Watkins Glen log whose median
    throttle was 78%. What identifies a pull is sustained throttle for a real
    length of time and a net gain in engine speed across it, both measured in
    seconds and rpm rather than in samples.
    """
    have = resolve(rows)
    data = series(path)
    if "rpm" not in have:
        return []
    thr_role = "tps" if "tps" in have else ("pedal" if "pedal" in have else None)
    if not thr_role:
        return []
    rpm, _, rfreq = data[have["rpm"]]
    thr = data[have[thr_role]][0]
    if not rpm or not thr:
        return []
    rfreq = rfreq or 1
    gate = 0.80 * max(thr)
    min_n = max(3, int(min_seconds * rfreq))

    runs, cur = [], []
    n = len(rpm)
    for i in range(n):
        t = at(thr, i / max(1, n - 1))
        if t is not None and t >= gate:
            cur.append(i)
        else:
            if len(cur) >= min_n:
                runs.append(cur)
            cur = []
    if len(cur) >= min_n:
        runs.append(cur)

    out = []
    for idx in runs:
        seq = [rpm[i] for i in idx]
        if max(seq) - min(seq) < min_gain:      # sustained throttle, no pull
            continue
        out.append({"idx": idx, "rpm": seq, "freq": rfreq})
    return out


def torque_curve(path, rows):
    """Relative torque and power by RPM from WOT pulls. Shape only, not numbers.

    Within a pull, in a fixed gear, dRPM/dt is proportional to torque at the
    wheels: the engine is accelerating its own rotating mass and the car's. No
    mass, no gear ratio and no dyno here, so both curves are normalised to their
    own peak — they say WHERE peak torque and peak power fall and how sharply it
    signs off after, which is what a log can honestly support.
    """
    have = resolve(rows)
    data = series(path)
    ps = pulls(path, rows)
    if not ps:
        return {}, 0

    # If the ECU publishes a torque model, use it: it is a real answer at load
    # rather than a proxy, and it does not care about gear or mass.
    if "torque" in have:
        tq = data[have["torque"]][0]
        rpm_len = len(data[have["rpm"]][0])
        acc = {}
        for p in ps:
            for i, r in enumerate(p["rpm"]):
                v = at(tq, p["idx"][i] / max(1, rpm_len - 1))
                if v is not None and v > 0:
                    acc.setdefault(int(r // RPM_STEP) * RPM_STEP, []).append(v)
        curve = {rb: sum(v) / len(v) for rb, v in acc.items() if len(v) >= 3}
        if curve:
            t_peak = max(curve.values()) or 1.0
            power = {rb: v * rb for rb, v in curve.items()}
            p_peak = max(power.values()) or 1.0
            return ({rb: {"torque": 100.0 * curve[rb] / t_peak,
                          "power": 100.0 * power[rb] / p_peak,
                          "n": len(acc[rb]), "source": "ECU torque model"}
                     for rb in sorted(curve)}, len(ps))

    acc = {}
    for p in ps:
        freq = p["freq"] or 1
        r = p["rpm"]
        # Slope over a window, not between neighbours: at 100 Hz the difference
        # between two adjacent samples is mostly noise.
        w = max(2, int(0.2 * freq))
        for i in range(w, len(r)):
            drpm = (r[i] - r[i - w]) * freq / w          # rpm per second
            if drpm <= 0:
                continue
            acc.setdefault(int(r[i] // RPM_STEP) * RPM_STEP, []).append(drpm)
    curve = {rb: sum(v) / len(v) for rb, v in acc.items() if len(v) >= 3}
    if not curve:
        return {}, len(ps)
    t_peak = max(curve.values()) or 1.0
    power = {rb: v * rb for rb, v in curve.items()}
    p_peak = max(power.values()) or 1.0
    return ({rb: {"torque": 100.0 * curve[rb] / t_peak,
                  "power": 100.0 * power[rb] / p_peak,
                  "n": len(acc[rb]), "source": "dRPM/dt in gear"}
             for rb in sorted(curve)}, len(ps))


def mixture(grid):
    """Cells whose lambda is far from what that load wants. Worst first."""
    out = []
    for (rb, lb), c in grid.items():
        la = c.get("lambda1") or []
        if len(la) < 5:
            continue
        mean = sum(la) / len(la)
        tgt = lambda_target(c["load_frac"])
        out.append({"rpm": rb, "load_bin": lb, "load_frac": c["load_frac"],
                    "lambda": mean, "target": tgt, "delta": mean - tgt,
                    "n": c["n"], "pct": 100.0 * (mean - tgt) / tgt})
    return sorted(out, key=lambda x: -abs(x["delta"]))


def losses(grid, path, rows):
    """Where the engine is giving something up, and where it happened."""
    have = resolve(rows)
    data = series(path)
    found = []

    # Ignition retard, judged ONLY inside wide-open-throttle pulls.
    #
    # Comparing a cell's mean timing against its own maximum looked reasonable
    # and was not: an RPM/load cell collects on-power AND overrun samples, and
    # the ECU retards hard on a closed throttle. On a garage log that produced
    # "42 degrees down at 2500 rpm" from a cell whose mean was -11 — an engine
    # on the overrun, compared against itself on throttle. Timing is only
    # interpretable against like conditions, so pulls are the unit: at the same
    # RPM, across pulls, less advance is advance being taken away.
    if "ign" in have and "rpm" in have:
        ig = data[have["ign"]][0]
        by_rpm = {}
        for pl in pulls(path, rows):
            n = len(pl["rpm"])
            for i, r in enumerate(pl["rpm"]):
                v = at(ig, pl["idx"][i] / max(1, len(data[have["rpm"]][0]) - 1))
                if v is not None:
                    by_rpm.setdefault(int(r // RPM_STEP) * RPM_STEP, []).append(v)
        for rb, vs in sorted(by_rpm.items()):
            if len(vs) < 8:
                continue
            vs_sorted = sorted(vs)
            best_v = vs_sorted[int(0.95 * (len(vs_sorted) - 1))]
            # Mean, not median: the question is how much advance is given up on
            # average, and a bimodal split — one pull clean, the next pulled —
            # leaves the median sitting on whichever half is larger and reports
            # nothing at all.
            mean = sum(vs) / len(vs)
            if best_v - mean >= 3.0:
                found.append({
                    "kind": "ignition retard", "rpm": rb, "load_bin": None,
                    "detail": f"mean {mean:.1f}° against {best_v:.1f}° at its best, "
                              f"over {len(vs):,} at-throttle samples",
                    "why": "advance being pulled at full throttle — knock control, "
                           "a charge-temperature correction, or a limit being hit"})

    # injectors approaching their ceiling
    for (rb, lb), c in grid.items():
        duty = c.get("inj_duty") or []
        if duty:
            m = max(duty)
            if m >= 85:
                found.append({"kind": "injector duty", "rpm": rb, "load_bin": lb,
                              "detail": f"peak duty {m:.0f}%",
                              "why": "above about 85% an injector is out of room; "
                                     "beyond 100% it cannot deliver what the table asks"})

    # fuel pressure sagging inside a pull
    if "fuel_p" in have:
        fp = data[have["fuel_p"]][0]
        for p in pulls(path, rows):
            seg = [at(fp, i / max(1, len(p["rpm"]) - 1)) for i in range(len(p["rpm"]))]
            seg = [v for v in seg if v is not None]
            if len(seg) > 5 and (max(seg) - min(seg)) > 0.15 * max(1e-9, max(seg)):
                found.append({
                    "kind": "fuel pressure", "rpm": int(p["rpm"][0]), "load_bin": None,
                    "detail": f"fell from {max(seg):.0f} to {min(seg):.0f} during a pull",
                    "why": "pressure dropping under load leans the mixture exactly "
                           "when it can least afford it"})
                break

    # intake air heating across the session
    if "iat" in have:
        iat, unit, _ = data[have["iat"]]
        if len(iat) > 20:
            head = iat[:len(iat)//5]
            tail = iat[-len(iat)//5:]
            a = sum(head)/len(head)
            b = sum(tail)/len(tail)
            if (unit or "").upper() == "F":
                a, b = _f_to_c(a), _f_to_c(b)
            if b - a > 12:
                found.append({"kind": "intake air temperature", "rpm": None,
                              "load_bin": None,
                              "detail": f"rose {b - a:.0f} °C across the session "
                                        f"({a:.0f} → {b:.0f})",
                              "why": "hot intake air is less dense and usually buys "
                                     "timing retard — later runs will not match earlier ones"})
    return found


def egt_balance(path, rows):
    """Per-cylinder EGT spread — a direct read on distribution."""
    have = resolve(rows)
    names = have.get("egt") or []
    if len(names) < 2:
        return {}
    data = series(path)
    out = {}
    for n in names:
        vals = data.get(n, ([], "", 0))[0]
        if not vals:
            continue
        v = sorted(vals)
        out[n] = v[int(0.9 * (len(v) - 1))]          # p90: what it runs at, hot
    if len(out) < 2:
        return {}
    hi = max(out, key=out.get)
    lo = min(out, key=out.get)
    return {"per_cylinder": out, "hottest": hi, "coldest": lo,
            "spread": out[hi] - out[lo]}
