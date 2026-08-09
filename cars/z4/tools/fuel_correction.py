#!/usr/bin/env python3
"""Fuel Main corrections from logged lambda — the suggestions layer's first tool.

Reads M800 logs (.ld) and a tune (.e35), bins every usable sample onto the
Fuel Main grid, and reports the per-cell fuel correction the log asked for:

    correction % = La1 Short Term Trim + (Lambda 1 / La1 Aim - 1) * 100

The trim is fuel the closed loop was ALREADY adding when the sample was taken
(clamped at +/-5%), the lambda term is the error it still hadn't closed, and
fuel scales ~1/lambda, so their sum is the table error at that cell. A cell
whose mean lands at +4% wants 4% more fuel in the table.

A sample is used only when it says something about the steady table:
engine warm (above the session's 75th-percentile temp minus 10), RPM above
600, no fuel cut, no accel-enrichment pulse in flight, throttle moving less
than 2%/sample, lambda and aim both in believable range. Load axis: this
setup logs no MAP and no efficiency channel, so Efficiency % is taken as
Throttle Position — the M800's TP-based load with no further calibration,
which is an ASSUMPTION the printout restates.

Cells that differ between the QRW-era table and the tune being corrected are
marked '*'. The logs' own rev limit (Maximum RPM 8500 vs the QRW era's 8000)
says the 2_1_25-family table was already in the ECU when they were recorded,
so the corrections should apply as-is; the marker preserves the doubt anyway.

    python fuel_correction.py TUNE.e35 LOG.ld [LOG2.ld ...] [--min-n 25]
"""
import argparse, pathlib, statistics, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3]))
from parsers.motec_e35 import read_tables
from parsers.motec_ld import parse_log, values

QRW_ERA = pathlib.Path(__file__).resolve().parents[1] / "source" / "m800-tunes" / "Z4QRW23.e35AFTERCLASS.e35"


def channel_map(log, data):
    return {c["name"]: (c, values(data, c)) for c in log["channels"]}


def at(chv, _unused, j, base_hz):
    """Sample of a channel at timeline index j (base_hz), by rate ratio."""
    ch, v = chv
    i = j * ch["freq"] // base_hz
    return v[i] if i < len(v) else None


def collect(log_path, samples):
    log = parse_log(log_path)
    data = pathlib.Path(log_path).read_bytes()
    ch = channel_map(log, data)
    need = ["RPM", "Throttle Position", "Lambda 1", "La1 Aim Value",
            "La1 Short Term Trim", "Engine Temp"]
    missing = [n for n in need if n not in ch]
    if missing:
        print(f"  {log['file']}: missing channels {missing} — skipped")
        return
    # Logging setups differ per era — the 2026 setup drops the cut channels
    # and halves every rate. Optional channels degrade to "not filtering",
    # which is safe here only because the lambda window already rejects
    # overrun (an open-throttle cut pegs lambda at the sensor ceiling).
    cut_ch, acc_ch = ch.get("Fuel Cut Level Total"), ch.get("Fuel Accel")
    et_all = [x for x in ch["Engine Temp"][1] if x > 0]
    warm = sorted(et_all)[int(len(et_all) * 0.75)] - 10
    base = ch["La1 Short Term Trim"][0]  # slowest closed-loop channel = timeline
    n, hz = base["n"], base["freq"]
    used = 0
    for j in range(2, n):
        rpm = at(ch["RPM"], 0, j, hz)
        tp, tp_prev = at(ch["Throttle Position"], 0, j, hz), at(ch["Throttle Position"], 0, j - 1, hz)
        la, aim = at(ch["Lambda 1"], 0, j, hz), at(ch["La1 Aim Value"], 0, j, hz)
        stt = at(ch["La1 Short Term Trim"], 0, j, hz)
        et = at(ch["Engine Temp"], 0, j, hz)
        cut = at(cut_ch, 0, j, hz) if cut_ch else 0.0
        acc = at(acc_ch, 0, j, hz) if acc_ch else 0.0
        if None in (rpm, tp, tp_prev, la, aim, stt, et, cut, acc):
            continue
        if (rpm < 600 or et < warm or cut > 0.5 or abs(acc) > 0.05
                or abs(tp - tp_prev) > 2.0
                or not (0.6 <= la <= 1.5) or not (0.7 <= aim <= 1.2)):
            continue
        corr = stt + (la / aim - 1.0) * 100.0
        samples.append((rpm, tp, corr))
        used += 1
    print(f"  {log['file']} ({log['date']} {log['time']}): "
          f"{used}/{n} samples usable at {hz} Hz, warm threshold {warm:.0f}")


def main():
    ap = argparse.ArgumentParser(description="Per-cell Fuel Main corrections from lambda logs.")
    ap.add_argument("tune")
    ap.add_argument("logs", nargs="+")
    ap.add_argument("--min-n", type=int, default=25,
                    help="samples a cell needs before its mean is shown (default 25)")
    args = ap.parse_args()

    tune = pathlib.Path(args.tune).read_bytes()
    fuel = read_tables(tune)["Fuel Main"]
    rpm_sites, eff_sites = fuel["x"]["values"], fuel["y"]["values"]
    qrw = read_tables(QRW_ERA.read_bytes())["Fuel Main"]["rows"] if QRW_ERA.exists() else None

    print("Assumption on the load axis: Effcy % = Throttle Position (TP load, no MAP logged).")
    samples = []
    for lg in args.logs:
        collect(lg, samples)
    print(f"  {len(samples)} usable samples total\n")

    def nearest(v, sites):
        return min(range(len(sites)), key=lambda i: abs(sites[i] - v))

    cells = {}
    for rpm, tp, corr in samples:
        cells.setdefault((nearest(tp, eff_sites), nearest(rpm, rpm_sites)), []).append(corr)

    w = 8
    print(f"mean correction %  (n) — '*' cell differs from the QRW-era table")
    print(f"{'Effcy %':>8} " + "".join(f"{x:>{w}g}" for x in rpm_sites))
    for yi in range(len(eff_sites) - 1, -1, -1):
        row = f"{eff_sites[yi]:>8g} "
        for xi in range(len(rpm_sites)):
            cs = cells.get((yi, xi))
            star = "*" if qrw and qrw[yi][xi] != fuel["rows"][yi][xi] else ""
            if cs and len(cs) >= args.min_n:
                row += f"{statistics.mean(cs):+7.1f}{star:1}"
            else:
                row += f"{'.':>8}"
        print(row)

    print("\nsuggestions (|mean| >= 2%, n >= min-n), value -> value*(1+corr):")
    sug = []
    for (yi, xi), cs in sorted(cells.items()):
        if len(cs) < args.min_n:
            continue
        m = statistics.mean(cs)
        if abs(m) < 2.0:
            continue
        cur = fuel["rows"][yi][xi]
        sug.append((eff_sites[yi], rpm_sites[xi], m, len(cs), cur,
                    round(cur * (1 + m / 100), 1),
                    statistics.pstdev(cs)))
    for eff, rpm, m, n, cur, new, sd in sorted(sug, key=lambda s: -abs(s[2])):
        print(f"  Effcy {eff:>5g}, RPM {rpm:>5g}: {m:+5.1f}%  (n={n:>4}, sd {sd:4.1f})  "
              f"{cur:g} -> {new:g}")
    if not sug:
        print("  none above threshold")


if __name__ == "__main__":
    main()
