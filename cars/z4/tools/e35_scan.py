#!/usr/bin/env python3
"""Terrain scan: every table-shaped structure in the parts of the .e35 the
map has not named.

Two detectors, both shape-only:

  * ascending u16 runs of six or more — axis candidates, and 1-D curves;
  * repeated-row blocks — a chunk of bytes equal to the chunk `stride` bytes
    later, which is what a table with duplicated rows looks like. Tables here
    duplicate rows constantly (every comp table, half of Ign Main), so this
    catches most of them.

Each find is tagged with whether the same bytes differ from the factory
Start.e35 — "tuned" bytes are calibration nearly by definition — and with a
guess at what the value range smells like. Guesses are labelled guesses; the
point of the catalog is to say which ECU Manager screenshot would settle each
block, not to name blocks from shape. That move is banned in this repo for
good reason (see m800_channels.json).

    python e35_scan.py "tune.e35" [--factory START.e35] > ../docs/05-e35-terrain.md
"""
import argparse, json, pathlib, struct, sys
from datetime import date

HERE = pathlib.Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[3]))
sys.path.insert(0, str(HERE.parent))
from e35_inventory import coverage
from parsers.motec_e35 import load_schema

FORMATS = HERE.parents[3] / "formats"


def mapped_intervals():
    """Named map regions PLUS schema-typed records — the scan now reports
    only the residue neither the map nor the exe's own schema accounts for."""
    spec = json.loads((FORMATS / "e35_map.json").read_text(encoding="utf-8"))
    _, merged = coverage(spec)
    iv = [list(x) for x in merged]
    for r in load_schema():
        iv.append([r["e35"], r["e35"] + r["cols"] * r["rows"] * r["size"] - 1])
    iv.sort()
    out = []
    for a, b in iv:
        if out and a <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def in_mapped(merged, a, b):
    return any(x <= b and y >= a for x, y in merged)


def ascending_runs(d, minlen=6):
    out, i = [], 0
    n = len(d) // 2
    vals = struct.unpack(f"<{n}H", d[:n * 2])
    start = 0
    for i in range(1, n + 1):
        if i == n or vals[i] <= vals[i - 1]:
            if i - start >= minlen:
                out.append((start * 2, i - start, vals[start], vals[i - 1]))
            start = i
    return out


def repeated_blocks(d, strides=(10, 20, 26, 40, 52, 80, 110)):
    """(offset, stride, n_rows) where >= 3 consecutive stride-sized rows repeat
    with at most small drift — table bodies. Greedy, largest stride first, no
    overlaps."""
    taken = []
    out = []
    for s in sorted(strides, reverse=True):
        o = 0
        while o < len(d) - 3 * s:
            if any(a <= o < b for a, b in taken):
                o += s
                continue
            rows = 1
            while (o + (rows + 1) * s <= len(d)
                   and d[o + (rows - 1) * s:o + rows * s] == d[o + rows * s:o + (rows + 1) * s]):
                rows += 1
            if rows >= 3 and len(set(d[o:o + s])) > 1:   # one repeated byte is filler, not a table
                # extend upward through non-identical but plausible rows is out
                # of scope; record the repeated core only
                out.append((o, s, rows))
                taken.append((o, o + rows * s))
                o += rows * s
            else:
                o += 2
    return sorted(out)


def smell(lo, hi):
    if hi <= 120:
        return "small numbers — percent, index or flag territory"
    if 500 <= lo and hi <= 2000:
        return "0.500-2.000 if x1000 — lambda-shaped"
    if 800 <= lo and hi <= 7000:
        return "1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped"
    if hi <= 7200:
        return "0-720 if x10 — crank-degrees-shaped"
    if hi <= 10500 and lo < 1000:
        return "RPM-shaped"
    return "unclassified"


def main():
    ap = argparse.ArgumentParser(description="Catalog unmapped table-shaped structures.")
    ap.add_argument("tune")
    ap.add_argument("--factory", default=str(HERE.parents[1] / "source" / "m800-tunes" / "Start.e35"))
    args = ap.parse_args()

    d = pathlib.Path(args.tune).read_bytes()
    factory = pathlib.Path(args.factory).read_bytes() if pathlib.Path(args.factory).exists() else None
    merged = mapped_intervals()

    print(f"# Unmapped terrain — table-shaped structures in `{pathlib.Path(args.tune).name}`")
    print()
    print(f"Generated {date.today().isoformat()} by `tools/e35_scan.py` — regenerate rather "
          f"than edit. Everything below is OUTSIDE the mapped regions. Shape says these are "
          f"tables and curves; only an ECU Manager screenshot (or a controlled edit) can say "
          f"which. 'tuned' means the bytes differ from factory `Start.e35`.")
    print()

    blocks = [(o, s, r) for o, s, r in repeated_blocks(d)
              if not in_mapped(merged, o, o + s * r - 1)]
    print(f"## Repeated-row blocks — {len(blocks)} found")
    print()
    print("| Offset | Row bytes | Repeats | First row (u16 head) | Range | Smells like | Tuned |")
    print("|---|---|---|---|---|---|---|")
    for o, s, r in blocks:
        head = [struct.unpack_from('<H', d, o + 2 * i)[0] for i in range(min(6, s // 2))]
        allv = [struct.unpack_from('<H', d, o + 2 * i)[0] for i in range(s // 2)] if s >= 2 else []
        lo, hi = (min(allv), max(allv)) if allv else (0, 0)
        tuned = "yes" if factory and d[o:o + s * r] != factory[o:o + s * r] else "no"
        print(f"| `0x{o:05X}` | {s} | {r} | {head} | {lo}-{hi} | {smell(lo, hi)} | {tuned} |")
    print()

    runs = [(o, n, lo, hi) for o, n, lo, hi in ascending_runs(d)
            if not in_mapped(merged, o, o + n * 2 - 1)]
    print(f"## Ascending u16 runs (axis / curve candidates) — {len(runs)} found")
    print()
    print("| Offset | Sites | First | Last | Smells like | Tuned |")
    print("|---|---|---|---|---|---|")
    for o, n, lo, hi in runs:
        tuned = "yes" if factory and d[o:o + n * 2] != factory[o:o + n * 2] else "no"
        print(f"| `0x{o:05X}` | {n} | {lo} | {hi} | {smell(lo, hi)} | {tuned} |")
    print()
    print("## How to spend a screenshot")
    print()
    print("Open a named screen, screenshot it with axes visible, and the values pin the "
          "block — every table mapped so far cost exactly one screenshot. Highest value "
          "next: Ignition > Dwell Time, Fuel > Injection Timing, Ign > Compensations > "
          "Air Temp, the cranking/cold-start screens, and RPM Limit.")


if __name__ == "__main__":
    main()
