#!/usr/bin/env python3
"""Everything the repo can read out of one M800 calibration, in one page.

The inventory answers "what do we actually know about the file in the car"
without opening ECU Manager: identity and lineage, every mapped field with its
value, both main tables in full, the data sets, the candidates — and then the
honest part, a byte-coverage figure saying how much of the file all of that
accounts for. The map is the spec; nothing here knows an offset the map does
not.

    python e35_inventory.py "C:/Motec/M800-v35/tune.e35" --tunes ../source/m800-tunes > out.md

Output is markdown so tools/build_docs.py can render it. The tables print in
ECU Manager's orientation via e35_tables.
"""
import argparse, hashlib, json, pathlib, sys
from datetime import date

HERE = pathlib.Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[3]))
sys.path.insert(0, str(HERE.parent))
from e35_tables import fmt_table
from parsers.motec_e35 import (aux_function_names, block_state, channel_name,
                               load_schema, parse_datasets,
                               read_block, read_mapped, read_tables)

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

    # The documented invocation is a shell redirect, and on Windows that hands
    # stdout the console codepage and CRLF. This tool did not merely mojibake:
    # it CRASHED on the first non-cp1252 character (a '<=' in the coverage
    # section), leaving a truncated doc. Declared here so the documented
    # command produces the committed bytes on any platform.
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")

    path = pathlib.Path(args.tune)
    data = path.read_bytes()
    spec = json.loads((FORMATS / "e35_map.json").read_text(encoding="utf-8"))
    fields = read_mapped(data)
    tables = read_tables(data)
    sets = parse_datasets(data)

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
        print(f"*status: {st}*")
        print()
        # A table's status is not its axes' status, and for the compensation
        # tables the difference is the whole story: the values were pinned by a
        # controlled edit while which of four identical-looking axis copies each
        # one reads took another two days. Printing the axis line here is what
        # makes that visible outside the JSON.
        spec_t = next((x for x in spec["calibration_tables"].get("tables", [])
                       if x["name"] == name), None)
        if spec_t:
            for ax in ("x_axis", "y_axis"):
                a = spec_t.get(ax) or {}
                got = t.get(ax[0]) or {}
                sites = len(got.get("values") or [])
                print(f"- {ax[0]} axis **{a.get('name','?')}** at `{a.get('offset','?')}`, "
                      f"{sites} sites, source *{got.get('source','?')}* "
                      f"— attribution *{a.get('status','?')}*")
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
            # Corrected rule (all eight anchored 2026-08-09): byte = function
            # number for 0-9, function - 90 for the 100-series; 0 unset, 1 Off.
            names = spec["encodings"]["aux_function"]["names"]
            dec = []
            for i, v in enumerate(vals, 1):
                if v == 0:
                    dec.append(f"aux{i}: unset")
                elif v == 1:
                    dec.append(f"aux{i}: Off")
                else:
                    fn = v if v <= 9 else v + 90
                    dec.append(f"aux{i}: **{names.get(str(fn), '?')}**")
            show = "; ".join(dec)
        else:
            show = " ".join(f"0x{v:02X}" if f["element"] == "u8" else str(v) for v in vals)
        print(f"| {fname} | `{f['offset']}` | {f['status']} | {show} |")
    print()

    print("## Custom data sets (channel selection)")
    print()
    total_ids = sum(len(s["ids"]) for s in sets)
    print(f"{total_ids} entries across {sum(1 for s in sets if s['ids'])} populated sets. "
          f"Ids are ZERO-BASED into ECU Manager's own channel list "
          f"(`formats/e35_names.json`) — id 0 is RPM. Ids past the end of that "
          f"run stay bare rather than being guessed at.")
    print()
    for s in sets:
        if not s["ids"]:
            continue
        shown = [f"{i}·{channel_name(i)}" if channel_name(i) else str(i)
                 for i in s["ids"]]
        print(f"- set {s['n']}: {', '.join(shown)}")
    print()

    schema = load_schema()
    if schema:
        named = {int(t["values_offset"], 16): t["name"]
                 for t in spec["calibration_tables"].get("tables", [])}
        for f in spec.get("fields", []):
            try:
                named.setdefault(int(str(f.get("offset")), 16), f["name"])
            except (TypeError, ValueError):
                pass
        factory = None
        if args.tunes:
            fp = pathlib.Path(args.tunes) / "Start.e35"
            factory = fp.read_bytes() if fp.exists() else None
        rows_out, states = [], {"zero": 0, "uniform": 0, "flat-rows": 0, "shaped": 0}
        for r in schema:
            st = block_state(read_block(data, r))
            states[st] += 1
            a, b = r["e35"], r["e35"] + r["cols"] * r["rows"] * r["size"]
            tuned = bool(factory) and data[a:b] != factory[a:b]
            if st in ("shaped", "flat-rows") or tuned:
                rows_out.append((a, r, st, tuned))
        print("## Schema-typed structures — the exe's map of this file")
        print()
        print(f"{len(schema)} records from `formats/e35_schema.json` "
              f"({states['zero']} zero, {states['uniform']} uniform, "
              f"{states['flat-rows']} flat-rows, {states['shaped']} shaped). "
              f"Typed, not named — the table below lists only records holding "
              f"shaped data or differing from factory, which is where the "
              f"remaining meaning lives. Read any of them with "
              f"`e35_tables.py --block <offset>`.")
        print()
        print("| Offset | Shape | Scale | State | Tuned | Name (if mapped) |")
        print("|---|---|---|---|---|---|")
        for a, r, st, tuned in sorted(rows_out, key=lambda x: x[0]):
            print(f"| `0x{a:05X}` | {r['cols']}x{r['rows']}x{r['size']}B "
                  f"| {r['scale']:g} | {st} | {'yes' if tuned else 'no'} "
                  f"| {named.get(a, '')} |")
        print()

    print("## Candidates — located, not yet named")
    print()
    for f in spec.get("fields", []):
        if f.get("status") != "candidate":
            continue
        print(f"- `{f['offset']}` {f['name']}: {f.get('hypothesis', f.get('evidence', ''))}")
    print()

    n, merged = coverage(spec)
    iv = [list(x) for x in merged]
    for r in load_schema():
        iv.append([r["e35"], r["e35"] + r["cols"] * r["rows"] * r["size"] - 1])
    iv.sort()
    un = []
    for a, b in iv:
        if un and a <= un[-1][1] + 1:
            un[-1][1] = max(un[-1][1], b)
        else:
            un.append([a, b])
    total = sum(b - a + 1 for a, b in un)
    print("## Coverage — the honest numbers")
    print()
    print(f"NAMED regions — the map's fields, tables and axes — account for "
          f"**{n} of {len(data)} bytes ({100 * n / len(data):.1f}%)**. Adding the "
          f"schema's typed-but-unnamed records brings the structurally understood "
          f"share to **{total} bytes ({100 * total / len(data):.1f}%)**. The rest "
          f"is the IO/comms region the checklist saves cover, record families the "
          f"schema extraction window missed, and padding. Typed is not named: a "
          f"schema record answers 'what shape and scale', a name still needs a "
          f"screenshot or an edit.")


if __name__ == "__main__":
    main()
