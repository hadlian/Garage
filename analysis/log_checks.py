#!/usr/bin/env python3
"""Findings from a log alone — no tune required.

The inventory says which questions a log can answer. This asks them. Every
check is gated on that answer, so a check never runs against a channel that is
flatlined, all-invalid, pinned at a clamp or decoding to nonsense: it reports
that it could not run, which is a different and more useful thing than passing.

Thresholds are the weak point and are treated as such. A real limit is a fact
about an engine — oil pressure at idle, a coolant ceiling, a rev limit — and
belongs in a per-car profile beside its evidence, exactly as
`cars/m3/tools/audit_profile.json` holds the PDM's. Until a car has one, the
generic values in DEFAULTS are used and every finding says so. They are set
where almost any engine would agree, so they under-report rather than cry wolf:
a quiet report here means "nothing obvious", never "nothing wrong".

Findings come back in the same shape `aim_audit.py` produces — severity, title,
detail, fix — so both render the same way and neither needs its own vocabulary.
"""
import bisect
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import log_inventory as inv  # noqa: E402

#: Generic limits. Deliberately loose — see the module docstring.
DEFAULTS = {
    "oil_psi_per_1000rpm": 10.0,   # the old rule of thumb, as a floor not a target
    "oil_psi_floor": 15.0,         # below this while running is a finding at any rpm
    # Where the rule of thumb stops being evidence. Left uncapped it demanded 85
    # psi at 8,500 rpm from an engine measured at 64.6 and reported every fast
    # lap on a healthy engine as a loss of oil pressure - the first real log this
    # layer met, and a CRIT at that. This is NOT a claim about any particular
    # relief valve: it is the point past which 10 psi per 1,000 rpm is
    # extrapolation, set low on purpose so the generic layer under-reports. A car
    # that knows its own relief setting says so in its profile, as
    # cars/e46-canada/tools/log_profile.json does.
    "oil_psi_ceiling": 45.0,
    # An engine with an oil pressure relief valve does not keep making more
    # pressure as it revs - it plateaus, and a floor that keeps rising past that
    # plateau demands what the engine cannot deliver. Both None generically,
    # because where the plateau sits is a fact about one engine: set them in a
    # car profile and the check compares the MEDIAN above plateau_rpm, not each
    # sample, since cornering surge puts single samples well below a healthy
    # plateau. See cars/e46-canada/tools/log_profile.json.
    "oil_psi_plateau_rpm": None,
    "oil_psi_plateau_min": None,
    "running_rpm": 1200,           # above this the engine is turning under its own power
    "coolant_max_c": 110.0,
    "oil_max_c": 130.0,
    "fuel_psi_floor": 30.0,
    # A second floor for when the engine is pulling. None generically: where a
    # rail sits and how far a regulator lets it fall off-throttle is a fact
    # about one fuel system, and the generic layer has no business asserting it.
    "fuel_psi_load_floor": None,
    "lean_lambda": 1.05,           # above this at load is lean for a petrol engine
    "load_throttle_pct": 60.0,
    "battery_min_v": 11.5,
    "battery_max_v": 15.2,
    "trim_rail_pct": 24.0,         # a trim sitting here is out of authority
    "divergence_pct": 8.0,         # redundant pair disagreeing by more than this
}

#: name candidates per role, first match wins
ROLES = {
    "rpm": ["Engine RPM", "RPM", "Engine Speed"],
    # The underscored spellings are what an AiM dash logs its own analogue
    # inputs as; they are the car's real sensors and were unreachable until the
    # units came in from the configuration.
    "oil_p": ["Eng Oil Pres", "Engine Oil Pressure", "Oil Pres", "Oil_Pressure", "OilPr"],
    "oil_t": ["Eng Oil Temp", "Engine Oil Temperature", "Oil Temp", "Oil_Temp", "OilTmp",
              "Oil_Tank_Temp"],
    "coolant": ["Engine Temp", "Coolant Temperature", "Water Temp 01", "ECT",
                "Water_Temp", "EngTmp", "EngCoolTemp", "Coolant temp"],
    "fuel_p": ["Fuel Pres", "Fuel Pressure", "Fuel_Pressure", "FuelPr"],
    # 0Lambda is an AiM LambdaCAN's own reading - last, so an ECU's lambda is
    # preferred, and taken when the ECU's is refused (the 914's reads 2.0).
    "lambda": ["Lambda 1", "Lambda", "Lambda1", "0Lambda"],
    "lambda2": ["Lambda 2", "Lambda2"],
    # ThrotPos and EngCoolTemp are AiM's MaxxECU driver names, which is how
    # they reach a dash log; "Coolant temp" and "Throttle position" are the
    # MaxxECU's own log names. Matching is exact, case included.
    "throttle": ["Throttle Pos A", "Throttle Position", "Accel Pedal Pos", "Throttle1",
                 "ThrotPos", "Throttle position"],
    "throttle_b": ["Throttle Pos B", "TPS2"],
    "battery": ["Battery Volts", "Battery Voltage", "VBat", "ECU V BATT",
                "External Voltage", "VBatt"],
    "trim1": ["La 1 Short Trim", "La1 Short Term Trim", "LambSh1"],
    "trim2": ["La 2 Short Trim", "LambSh2"],
}


#: What a channel filling a ROLE must look like, in the role's natural unit
#: (temperatures in C). This is narrower than log_inventory.PLAUSIBLE on
#: purpose: that one asks "is this a temperature at all", this one asks "is this
#: COOLANT". A log in hand had an Engine Temp channel sitting at 290-402 F —
#: inside any sane band for "a temperature", nowhere near coolant — and it
#: produced a confident over-temperature finding until this gate existed.
ROLE_SANITY = {
    "rpm": (0, 20000), "oil_p": (-5, 250), "fuel_p": (-5, 300),
    "oil_t": (-40, 180), "coolant": (-40, 140),
    "lambda": (0.4, 2.0), "lambda2": (0.4, 2.0),
    "throttle": (-5, 105), "throttle_b": (-5, 105),
    "battery": (0, 32), "trim1": (-100, 100), "trim2": (-100, 100),
}


def _f_to_c(v):
    return (v - 32.0) * 5.0 / 9.0


#: unit a row may arrive in -> how to reach the role's natural unit. The roles
#: work in psi, C and V; an AiM log stores bar, C and mV (parsers/aim_xrk
#: STORED_UNIT), and a MoTeC one can carry F. Converting here means every
#: threshold below stays written in one unit, and a channel that arrives in
#: another is not silently compared against it — which is what happened while
#: an AiM oil pressure in bar was being read against a psi floor of 15: 4.4 bar
#: is 64 psi and would have read as a catastrophic loss of pressure.
TO_NATURAL = {
    "F": _f_to_c,
    "bar": lambda v: v * 14.5037738,
    "kPa": lambda v: v * 0.1450377,
    "mbar": lambda v: v * 0.01450377,
    "mV": lambda v: v / 1000.0,
}


def to_natural(row, v):
    """One value in the role's natural unit, by the row's own unit."""
    f = TO_NATURAL.get((row.get("unit") or "").strip())
    if f is None and (row.get("unit") or "").upper() == "F":
        f = _f_to_c
    return f(v) if f else v


def role_median(row):
    """A row's median in the role's natural unit."""
    v = row.get("p50")
    return None if v is None else to_natural(row, v)


def usable(rows):
    """({role: row}, {role: why not}) — what can be checked, and what cannot.

    A channel is rejected for being untrustworthy in general (the inventory's
    judgement) or for being implausible AS THIS ROLE (ROLE_SANITY). The second
    matters: a channel can be a perfectly good temperature and still not be the
    coolant temperature, and a check that runs anyway produces a confident
    finding about nothing.
    """
    bad = {r["name"] for r in rows
           if r.get("suspect") or r.get("implausible") or r.get("flat")
           or r.get("constant") or r.get("invalid_pct", 0) > 99 or not r.get("count")}
    by_name = {r["name"]: r for r in rows}
    out, refused = {}, {}
    for role, names in ROLES.items():
        for n in names:
            if n not in by_name:
                continue
            row = by_name[n]
            if n in bad:
                continue
            lo, hi = ROLE_SANITY.get(role, (float("-inf"), float("inf")))
            med = role_median(row)
            if med is not None and not (lo <= med <= hi):
                unit = {"F": "°C", "bar": "psi", "kPa": "psi", "mbar": "psi",
                        "mV": "V"}.get((row.get("unit") or "").strip(),
                                       row.get("unit") or "")
                refused[role] = (n, f"its median is {med:,.1f} {unit}, outside "
                                    f"{lo:g}..{hi:g} for {role}")
                continue
            out[role] = row
            break
    return out, refused


def _series(path, row):
    """One channel's samples, IN THE ROLE'S NATURAL UNIT.

    Converting here rather than at each call site is the whole point. Only the
    temperature checks used to convert, so when AiM logs arrived — storing
    pressure in bar and voltage in mV — the oil-pressure check compared 1.0 bar
    against a 15 psi floor and reported every sample of a healthy engine as a
    CRITICAL loss of oil pressure. A conversion that has to be remembered at
    ten call sites is a conversion that will be forgotten at one.
    """
    rows, _ = _read(path)
    for n, unit, freq, vals in rows:
        if n == row["name"] and not isinstance(vals, Exception):
            return [to_natural(row, v) for v in vals if v != -1], unit
    return [], ""


_CACHE = {}


def _read(path):
    """(rows, {name: times}) for a log, remembered so a report parses it once.

    Keyed by path, size and mtime, so a rebuilt fixture is a different key
    rather than a stale hit. One entry: a report reads one log.
    """
    f = pathlib.Path(path)
    s = f.stat()
    key = (str(f.resolve()), s.st_size, s.st_mtime_ns)
    if key not in _CACHE:
        _CACHE.clear()
        _log, rows, times = inv.read_series(f)
        _CACHE[key] = (rows, times)
    return _CACHE[key]


def _series_t(path, row):
    """(values, times) in the role's natural unit, invalid dropped from BOTH.

    Dropping from both is the point: `_series` filters -1 out of the values, and
    a times list that still carried them would be off by one from that sample
    onward — which is a worse pairing error than the one this exists to fix.
    """
    rows, times = _read(path)
    for n, unit, freq, vals in rows:
        if n == row["name"] and not isinstance(vals, Exception):
            ts = times.get(n) or []
            if len(ts) != len(vals):
                ts = []
            keep = [(v, ts[i] if ts else None)
                    for i, v in enumerate(vals) if v != -1]
            return ([to_natural(row, v) for v, _ in keep],
                    [x for _, x in keep] if ts else None)
    return [], None


def _paired(path, row_a, *others):
    """([(a, b, ...)], how) — samples of N channels describing the same MOMENT.

    Two is the common case; the fuel check wants three, because its floor
    depends on whether the engine is under load and that takes rpm AND throttle
    beside the pressure. Every series is matched against the FIRST one, so the
    result is a subsequence of row_a's samples and the tuples line up.

    Two channels are almost never sampled the same number of times. This paired
    them by index stride until 20 Aug 2026 — the i-th of one against the
    proportionally i-th of the other — which is exact only when both run at a
    constant rate for the same span. On the .xrk it is not: Lambda1 carried
    5,465 samples against Throttle1's 5,476 in one log, so the pairing drifted
    about a second apart by the end and matched a lambda reading against a
    throttle position from a second later. On a channel that swings 0-100%
    through a corner that manufactures lean-at-load samples, and it inflated
    that finding by about a third.

    So: nearest sample by TIME, kept only if the two are within one period of
    the slower channel — "the same moment" meaning closer together than the
    slower one can distinguish. Where a format records no times the old stride
    is used and said so, but both formats read here have them now, a .ld's being
    exact because its channels are flat arrays at a declared constant rate.
    """
    a, ta = _series_t(path, row_a)
    rest = [_series_t(path, r) for r in others]
    if not a or any(not v for v, _ in rest):
        return [], "none"
    if ta and all(ts for _, ts in rest):
        slower = min([row_a.get("freq") or 0]
                     + [r.get("freq") or 0 for r in others])
        tol = 1000.0 / slower if slower > 0 else 1000.0
        out = []
        for i, when in enumerate(ta):
            row = [a[i]]
            for vals, ts in rest:
                j = bisect.bisect_left(ts, when)
                best = None
                for k in (j - 1, j):
                    if 0 <= k < len(ts):
                        gap = abs(ts[k] - when)
                        if best is None or gap < best[0]:
                            best = (gap, k)
                if best is None or best[0] > tol:
                    row = None
                    break
                row.append(vals[best[1]])
            if row:
                out.append(tuple(row))
        return out, "timestamp"
    series = [a] + [v for v, _ in rest]
    n = min(len(s) for s in series)
    steps = [len(s) / n for s in series]
    return [tuple(s[int(i * st)] for s, st in zip(series, steps))
            for i in range(n)], "index"


def load_profile(car):
    """(profile, why) for a car id, or (None, why not).

    A profile is a set of limits for ONE engine, so applying one to the wrong
    car is worse than having none: it would state a threshold with a car's name
    on it that came from a different car. This repo has two E46 M3s in it, and
    they share no fact.

    So the caller passes the fingerprint result and the rule is deliberately
    dull: a profile loads only for a car that matched MOST of its own markers
    and strictly more than any other car did. One marker in common is not an
    identification - `Oil_Temp` is a name any AiM install could carry.
    """
    if not car:
        return None, "no car matched the log's channel names"
    f = ROOT / "cars" / car / "tools" / "log_profile.json"
    if not f.exists():
        return None, f"{car} has no tools/log_profile.json"
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except Exception as e:
        return None, f"{f.name} did not parse: {e}"
    limits = {k: v for k, v in (d.get("limits") or {}).items()}
    if not limits:
        return None, f"{car}'s profile declares no limits"
    return limits, f"cars/{car}/tools/log_profile.json"


def load_rates(car):
    """{channel name: Hz} a car's profile says its sensors are CONFIGURED to log
    at, or {}. Read only for a car the fingerprint already chose - see
    load_profile - and used by log_inventory.capabilities, which otherwise marks
    a check whose channel logs below the generic rate as too slow even though
    that rate is what the car is set up to record."""
    if not car:
        return {}
    f = ROOT / "cars" / car / "tools" / "log_profile.json"
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: float(v) for k, v in (d.get("sensor_rates") or {}).items()}


def car_for_profile(prints):
    """The car id a profile may be loaded for, or None. See load_profile."""
    if not prints:
        return None
    top = prints[0]
    if not top["hits"] or len(top["hits"]) * 2 <= top["of"]:
        return None
    if any(len(o["hits"]) >= len(top["hits"]) for o in prints[1:]):
        return None
    return top["car"]


def run(path, rows, profile=None):
    """Findings, most severe first. `rows` is analysis.log_inventory.summarise()."""
    p = {**DEFAULTS, **(profile or {})}
    stated = set(profile or {})
    have, refused = usable(rows)
    out = []

    def add(sev, title, detail, fix="", keys=()):
        """`keys` are the thresholds this finding actually used.

        Per finding and not per report, because a profile is allowed to state
        some limits and not others - this car's states four oil numbers and
        nothing else. Marking every finding as the car's own the moment ANY
        profile loaded is how a generic lean threshold comes to be printed under
        a car's name, which is the failure this module is arranged against.
        """
        loose = sorted(k for k in keys if k not in stated)
        if loose:
            detail += (" Threshold is a generic default, not this car's: "
                       + ", ".join(loose) + " — see log_checks.DEFAULTS.")
        out.append({"severity": sev, "title": title, "detail": detail, "fix": fix})

    # _series already returns the role's natural unit, so nothing here converts
    # a second time. Kept as a name because the temperature checks read better
    # for it, and as a marker that the conversion has one home now.
    def temp_c(row, vals):
        return vals

    # -- channels the report must not be read as having checked
    # A channel that never changes is NOT reported here. "Never changes" and
    # "decodes implausibly" are different statements, the capability table
    # already carries the first, and since the ECU stream was decoded this log
    # carries 26 channels the ECU is enabled to send and nothing feeds. Warning
    # about each of them as a decode fault would bury the two that are real.
    blocked = [r for r in rows
               if (r.get("suspect") or r.get("implausible"))
               and not (r.get("flat") or r.get("constant"))
               and any(r["name"] in names for names in ROLES.values())]
    for r in blocked:
        why = (r["implausible"][0] if r.get("implausible")
               else "decodes as a symmetric spread about zero")
        add("WARN", f'"{r["name"]}" could not be checked',
            f"It is one of the channels this report would use, but {why}. "
            f"Every check that needed it was skipped, not passed.",
            "Settle the decode or the sensor before trusting a quiet report.")

    for role, (name, why) in sorted(refused.items()):
        instead = have.get(role)
        add("WARN", f'"{name}" is not usable as {role}',
            f"It was the candidate channel for {role}, but {why}. "
            + (f'The checks that needed it used "{instead["name"]}" instead.'
               if instead else "The checks that needed it were skipped, not passed."),
            "Either the channel is mislabelled, the sensor is wrong, or the "
            "decode is — worth knowing which before reading a quiet report.")

    # -- oil pressure against engine speed
    if "oil_p" in have and "rpm" in have:
        pairs, _how = _paired(path, have["oil_p"], have["rpm"])
        n = len(pairs)
        if n:
            worst, bad, capped = None, 0, False
            for o, r in pairs:
                if r < p["running_rpm"]:
                    continue
                floor = max(p["oil_psi_floor"],
                            p["oil_psi_per_1000rpm"] * r / 1000.0)
                if p["oil_psi_ceiling"] is not None and floor > p["oil_psi_ceiling"]:
                    floor = p["oil_psi_ceiling"]
                    capped = True
                if o < floor:
                    bad += 1
                    if worst is None or o < worst[0]:
                        worst = (o, r, floor)
            if bad:
                pct = 100.0 * bad / max(1, n)
                add("CRIT" if pct > 1 else "WARN",
                    "Oil pressure below the floor while running",
                    f"{bad:,} samples ({pct:.1f}% of the log) are under the floor. "
                    f"Worst: {worst[0]:.1f} psi at {worst[1]:,.0f} rpm, where the "
                    f"floor is {worst[2]:.1f}.",
                    "Confirm the sender and the actual pressure before running again.",
                    keys=("oil_psi_floor", "oil_psi_per_1000rpm", "running_rpm")
                    + (("oil_psi_ceiling",) if capped else ()))

            # -- and the other half: an engine that never REACHES its plateau.
            # On the median, because a per-sample floor up here reports surge in
            # every long corner as a pressure loss.
            lo_rpm, want = p["oil_psi_plateau_rpm"], p["oil_psi_plateau_min"]
            if lo_rpm is not None and want is not None:
                up = sorted(o for o, r in pairs if r >= lo_rpm)
                if len(up) >= 100:
                    med = up[len(up) // 2]
                    if med < want:
                        add("WARN",
                            "Oil pressure does not reach its plateau at speed",
                            f"Above {lo_rpm:,} rpm the median is {med:.1f} psi, under the "
                            f"{want:.0f} psi this engine's relief valve should be holding "
                            f"({len(up):,} samples). The median rather than the minimum, so "
                            f"a corner's worth of surge does not read as a loss.",
                            "A plateau below the relief setting is a pump, a pickup or a "
                            "viscosity question, not a transient.",
                            keys=("oil_psi_plateau_rpm", "oil_psi_plateau_min"))

    # -- temperatures
    for role, key, label in (("coolant", "coolant_max_c", "Coolant"),
                             ("oil_t", "oil_max_c", "Oil")):
        if role not in have:
            continue
        vals, _ = _series(path, have[role])
        vals = temp_c(have[role], vals)
        if not vals:
            continue
        over = [v for v in vals if v > p[key]]
        peak = max(vals)
        if over:
            secs = len(over) / max(1e-9, have[role]["freq"] or 1)
            add("WARN", f"{label} temperature over limit",
                f"Peak {peak:.1f} °C, {secs:.0f} s above {p[key]:.0f} °C.",
                "Check the limit is right for this engine before acting on it.",
                keys=(key,))

    # -- fuel pressure
    #
    # This asked whether more than 2% of the WHOLE SESSION sat under the floor,
    # and that is the wrong shape for the thing it exists to catch. A rail does
    # not sag for a fifth of a session; it collapses for a second under load and
    # recovers. On the log that made this obvious the rail fell to 23.6 psi from
    # a 76 psi median, seven times, and the engine went lean at wide-open
    # throttle each time -- and this check said nothing, at ANY floor, because
    # the whole event was 0.76% of the samples. The lean check caught it, which
    # is luck: the two are meant to catch it from opposite ends.
    #
    # So: any sample under the floor while the engine is running is worth
    # reporting, and how long the longest unbroken run lasts decides how loudly.
    # One second is the same bar the lean check uses, for the same reason.
    # A rail has two floors, because a regulator referenced to the manifold
    # deliberately lets pressure fall at idle and must not at load. Where a car
    # states only one, the load floor is None and the base floor applies
    # throughout.
    if "fuel_p" in have and "rpm" in have:
        load_floor = p["fuel_psi_load_floor"]
        gate = "throttle" if (load_floor and "throttle" in have) else None
        rows_ = ([have["fuel_p"], have["rpm"], have["throttle"]] if gate
                 else [have["fuel_p"], have["rpm"]])
        pairs, _how = _paired(path, *rows_)
        running = [q for q in pairs if q[1] >= p["running_rpm"]]
        if running:
            def floor_for(q):
                if gate and q[2] > p["load_throttle_pct"]:
                    return load_floor
                return p["fuel_psi_floor"]
            breach = [q for q in running if q[0] < floor_for(q)]
            if breach:
                hz = have["fuel_p"]["freq"] or 1
                runs, cur = [], 0
                for q in running:
                    if q[0] < floor_for(q):
                        cur += 1
                    elif cur:
                        runs.append(cur)
                        cur = 0
                if cur:
                    runs.append(cur)
                longest = max(runs) / max(1e-9, hz)
                worst = min(breach, key=lambda q: q[0])
                used = ("%.0f psi at load and %.0f otherwise"
                        % (load_floor, p["fuel_psi_floor"]) if gate
                        else "%.0f psi" % p["fuel_psi_floor"])
                add("CRIT" if longest >= 1.0 else "WARN",
                    "Fuel pressure below floor",
                    f"{len(breach):,} samples ({100.0*len(breach)/len(running):.2f}% "
                    f"of the running log) under {used}, in {len(runs)} "
                    f"excursion(s); longest {longest:.1f} s, minimum "
                    f"{worst[0]:.1f} psi at {worst[1]:,.0f} rpm.",
                    "A rail that leaves its floor under load is a pump, a filter or "
                    "a regulator before it is a tune.",
                    keys=(("fuel_psi_floor", "running_rpm")
                          + (("fuel_psi_load_floor", "load_throttle_pct")
                             if gate else ())))

    # -- lean under load
    if "lambda" in have and "throttle" in have:
        pairs, _how = _paired(path, have["lambda"], have["throttle"])
        if pairs:
            lean = [(l, t) for l, t in pairs
                    if t > p["load_throttle_pct"] and l > p["lean_lambda"]]
            if lean:
                secs = len(lean) / max(1e-9, have["lambda"]["freq"] or 1)
                add("CRIT" if secs > 1.0 else "WARN", "Lean under load",
                    f"{len(lean):,} samples ({secs:.1f} s) above lambda "
                    f"{p['lean_lambda']:.2f} with throttle over "
                    f"{p['load_throttle_pct']:.0f}%. Leanest {max(l for l, _ in lean):.3f}.",
                    "Sustained lean at load is what damages pistons — investigate "
                    "before the next session.",
                    keys=("lean_lambda", "load_throttle_pct"))

    # -- closed-loop trims out of authority
    for role in ("trim1", "trim2"):
        if role not in have:
            continue
        vals, _ = _series(path, have[role])
        railed = [v for v in vals if abs(v) >= p["trim_rail_pct"]]
        if len(railed) > 0.10 * max(1, len(vals)):
            add("WARN", f'"{have[role]["name"]}" spends its time at the stop',
                f"{100.0*len(railed)/len(vals):.0f}% of samples at or beyond "
                f"±{p['trim_rail_pct']:.0f}%. The loop is out of authority, so the "
                f"table underneath it is wrong by more than the trim can absorb.",
                "Correct the fuel table rather than the trim.",
                keys=("trim_rail_pct",))

    # -- electrical. Percentiles, not min/max: one junk sample is not a sag,
    # and this check reported a -0.01 V "sag" from exactly that before.
    if "battery" in have:
        v, _ = _series(path, have["battery"])
        if v:
            v = sorted(v)
            lo, hi = v[int(0.01 * (len(v) - 1))], v[int(0.99 * (len(v) - 1))]
            if lo < p["battery_min_v"]:
                add("WARN", "Battery voltage sags",
                    f"Minimum {lo:.2f} V, below {p['battery_min_v']:.1f}.",
                    "Check charging and earths under load.",
                    keys=("battery_min_v",))
            if hi > p["battery_max_v"]:
                add("WARN", "Charging voltage high",
                    f"Peak {hi:.2f} V, above {p['battery_max_v']:.1f}.",
                    "An over-charging alternator cooks batteries and electronics.",
                    keys=("battery_max_v",))

    # -- redundant pair divergence
    if "throttle" in have and "throttle_b" in have:
        pairs, _how = _paired(path, have["throttle"], have["throttle_b"])
        if pairs:
            d = [abs(x - y) for x, y in pairs]
            worst = max(d)
            if worst > p["divergence_pct"]:
                bad = sum(1 for x in d if x > p["divergence_pct"])
                add("WARN", "Redundant throttle sensors disagree",
                    f"{have['throttle']['name']} and {have['throttle_b']['name']} "
                    f"differ by up to {worst:.1f}% ({bad:,} samples over "
                    f"{p['divergence_pct']:.0f}%).",
                    "A drifting tracking sensor is a limp-mode waiting to happen.",
                    keys=("divergence_pct",))

    order = {"CRIT": 0, "WARN": 1, "INFO": 2}
    return sorted(out, key=lambda f: order.get(f["severity"], 3))
