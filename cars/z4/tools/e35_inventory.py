#!/usr/bin/env python3
"""Everything the repo can read out of one M800 calibration, in one page.

The inventory answers "what do we actually know about the file in the car"
without opening ECU Manager: identity and lineage, every mapped field with its
value, both main tables in full, the data sets, the candidates — and then the
honest part, a byte-coverage figure saying how much of the file all of that
accounts for. The map is the spec; nothing here knows an offset the map does
not.

    python e35_inventory.py "C:/Motec/M800-v35/tune.e35" --tunes ../source/m800-tunes > out.md

Output is markdown so docs/build_docs.py can render it. The tables print in
ECU Manager's orientation via e35_tables.
"""
import argparse, hashlib, json, pathlib, sys
from datetime import date

HERE = pathlib.Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[3]))
sys.path.insert(0, str(HERE.parent))
from e35_tables import fmt_table
from parsers.motec_e35 import (ANCHOR_MAX, aux_function_names, parse_datasets,
                               parse_master_chl, read_mapped, read_tables)

FORMATS = HERE.parents[3] / "formats"


def as_int(x):
    return int(str(x), 16) if str(x).lower().startswith("0x") else int(x)


def lineage(data, tunes_dir):
    out = []
    for p in sorted(tunes_dir.glob("*.e35")) if tunes_dir and tunes_dir.is_dir() else []:
        d = p.read_bytes()
        if len(d) != len(data):
            continue
        n = sum(1 for i in range(len(d)) if d[i] != data[i])
        out.append((n, p.name))
    return sorted(out)


def coverage(spec):
    """Mapped intervals from fields + tables + axes, merged, as byte count."""
    iv = []
    for f in spec.get("fields", []):
        try:
            a = as_int(f["offset"])
        except (KeyError, ValueError):
            continue
        b = as_int(f["end"]) if f.get("end") else a + f.get("count", 1) * f.get("stride", 1) - 1
        iv.append((a, b))
    for t in (spec.get("calibration_tables") or {}).get("tables", []):
        a = as_int(t["values_offset"])
        iv.append((a, a + as_int(t["row_stride"]) * t["y_axis"]["window"] - 1))
        for ax in ("x_axis", "y_axis"):
            x = as_int(t[ax]["offset"])
            iv.append((x, x + t[ax]["window"] * 2 - 1))
    iv.sort()
    merged, total = [], 0
    for a, b in iv:
        if merged and a <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    total = sum(b - a + 1 for a, b in merged)
    return total, merged


def main():
    ap = argparse.ArgumentParser(description="Full inventory of an M800 .e35.")
    ap.add_argument("tune")
    ap.add_argument("--tunes", help="sibling tunes dir for lineage")
    args = ap.parse_args()

    path = pathlib.Path(args.tune)
    data = path.read_bytes()
    spec = json.loads((FORMATS / "e35_map.json").read_text(encoding="utf-8"))
    fields = read_mapped(data)
    tables = read_tables(data)
    sets = parse_datasets(data)
    chl = parse_master_chl()

    print(f"# M800 calibration inventory — {fields['Config name string']['values'][0]}")
    print()
    print(f"Generated {date.today().isoformat()} by `tools/e35_inventory.py` from "
          f"`{path}` — regenerate rather than edit.")
    print()
    print("## Identity")
    print()
    print(f"- file: `{path.name}`, {len(data)} bytes, md5 `{hashlib.md5(data).hexdigest()}`")
    print(f"- internal config name: **{fields['Config name string']['values'][0]}**")
    if args.tunes:
        lin = lineage(data, pathlib.Path(args.tunes))
        for n, name in lin[:4]:
            print(f"- vs `{name}`: {'identical' if n == 0 else f'{n} bytes differ'}")
    rev = fields.get("Rev limit (RPM)")
    if rev and rev["values"]:
        print(f"- rev limit: **{rev['values'][0]} RPM** *(status: {rev['status']})*")
    print()

    for name, t in tables.items():
        print(f"## {name}")
        print()
        st = t.get("status")
        print(f"*status: {st}; axes as recorded in the map — see calibration_tables*")
        print()
        print("```")
        print(fmt_table(name, t))
        print("```")
        print()

    print("## Mapped fields")
    print()
    print("| Field | Offset | Status | Value |")
    print("|---|---|---|---|")
    aux_order = aux_function_names()
    for fname, f in fields.items():
        if f["values"] is None or fname == "Config name string":
            continue
        vals = f["values"]
        if f.get("encoding") == "aux_function":
            # Only anchored entries get names — decoding the rest by the
            # position rule yields aux 2 = Drive by Wire on an output that
            # cannot be, which is the map's own warning. Raw bytes stand.
            names = json.loads((FORMATS / "e35_map.json").read_text(encoding="utf-8"))[
                "encodings"]["aux_function"]["names"]
            anchored = set(next(x for x in spec["fields"]
                                if x.get("encoding") == "aux_function").get("anchored", []))
            dec = []
            for i, v in enumerate(vals, 1):
                if i in anchored and 0 < v <= len(aux_order):
                    fn = aux_order[v - 1]
                    dec.append(f"aux{i}=0x{v:02X} → **{names.get(str(fn), '?')}** (anchored)")
                else:
                    dec.append(f"aux{i}=0x{v:02X}")
            show = ("; ".join(dec)
                    + " — bytes 1-4 and 6 undecoded on purpose; see the map's aux caution")
        else:
            show = " ".join(f"0x{v:02X}" if f["element"] == "u8" else str(v) for v in vals)
        print(f"| {fname} | `{f['offset']}` | {f['status']} | {show} |")
    print()

    print("## Custom data sets (channel selection)")
    print()
    total_ids = sum(len(s["ids"]) for s in sets)
    print(f"{total_ids} entries across {sum(1 for s in sets if s['ids'])} populated sets. "
          f"Names shown only where anchored (id ≤ {ANCHOR_MAX}); the log-derived "
          f"telemetry pairs in `formats/m800_channels.json` use a DIFFERENT id space "
          f"and deliberately do not name these.")
    print()
    for s in sets:
        if not s["ids"]:
            continue
        shown = [f"{i}·{chl[i]}" if 0 < i <= ANCHOR_MAX and i in chl else str(i)
                 for i in s["ids"]]
        print(f"- set {s['n']}: {', '.join(shown)}")
    print()

    print("## Candidates — located, not yet named")
    print()
    for f in spec.get("fields", []):
        if f.get("status") != "candidate":
            continue
        print(f"- `{f['offset']}` {f['name']}: {f.get('hypothesis', f.get('evidence', ''))}")
    print()

    n, merged = coverage(spec)
    mapped_tables = " and ".join(
        t["name"] for t in (spec.get("calibration_tables") or {}).get("tables", []))
    print("## Coverage — the honest number")
    print()
    print(f"Everything above accounts for **{n} of {len(data)} bytes "
          f"({100 * n / len(data):.1f}%)** in {len(merged)} mapped regions. "
          f"The remaining {100 * (1 - n / len(data)):.1f}% is readable bytes whose "
          f"meaning is unmapped — every table that is not {mapped_tables} "
          f"(compensations, accel/decel, the 0x01FBA block), the sensor "
          f"calibrations beyond the lambda block, and the IO the checklist saves "
          f"would pin. The file answers questions only where an anchor exists; "
          f"this section is what keeps that from being forgotten.")


if __name__ == "__main__":
    main()
