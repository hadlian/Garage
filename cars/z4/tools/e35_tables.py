#!/usr/bin/env python3
"""
Read — and carefully write — the M800's main fuel and ignition tables.

The offsets live in formats/e35_map.json (calibration_tables.tables), anchored
by ECU Manager screenshots on 2026-08-07; this tool just gives them a command
line. Values print in ECU Manager's own orientation, highest load/efficiency
row at the top, so a printout and a screenshot read the same way up.

    python e35_tables.py "tune.e35"                          # both tables, to the terminal
    python e35_tables.py "tune.e35" --csv outdir             # one CSV per table
    python e35_tables.py --all "tunes-dir" --csv outdir      # every tune in a directory

Writing changes exactly one cell, addressed by axis values, and only ever to a
NEW file — the tool refuses to overwrite anything, the same rule as the
checklist's "Save As a new filename":

    python e35_tables.py "tune.e35" --set "Fuel Main" --at 0 0 --value 17.0 --out "new.e35"

--at is y then x (load/effcy site, then RPM site) and must hit a site exactly;
there is no interpolation because a near miss would tune the wrong cell.
Verify a written file the same way any controlled edit is verified:

    python diff_e35.py "tune.e35" "new.e35"

which should report exactly one run, inside the table you named.
"""
import argparse, csv, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3]))
from parsers.motec_e35 import (block_state, load_schema, read_block, read_tables,
                               schema_record, set_config_name, write_table_cell)


def fmt_table(name, t):
    lines = [f"{name} ({t['unit']})  —  {len(t['y']['values'])} x "
             f"{len(t['x']['values'])} sites"]
    if t["warnings"]:
        lines += [f"  ! {w}" for w in t["warnings"]]
        return "\n".join(lines)
    w = 7
    dec = 2 if t.get("scale", 0.1) < 0.1 else 1   # lambda wants 0.88, not 0.9
    lines.append(" " * 9 + f"{t['x']['name']:>{w}}")
    lines.append(f"{t['y']['name']:>8} " +
                 "".join(f"{x:>{w}g}" for x in t["x"]["values"]))
    for yi in range(len(t["y"]["values"]) - 1, -1, -1):
        lines.append(f"{t['y']['values'][yi]:>8g} " +
                     "".join(f"{v:>{w}.{dec}f}" for v in t["rows"][yi]))
    return "\n".join(lines)


def write_csv(path, name, t):
    """ECU Manager orientation: header is the RPM axis, top row is the top row."""
    out = path / f"{path_safe(name)}.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        dec = 2 if t.get("scale", 0.1) < 0.1 else 1
        wr.writerow([f"{t['y']['name']} \\ {t['x']['name']}"]
                    + [f"{x:g}" for x in t["x"]["values"]])
        for yi in range(len(t["y"]["values"]) - 1, -1, -1):
            wr.writerow([f"{t['y']['values'][yi]:g}"]
                        + [f"{v:.{dec}f}" for v in t["rows"][yi]])
    return out


def path_safe(s):
    return "".join(c if c.isalnum() or c in " ._-" else "_" for c in s).strip()


def dump(tune, csv_dir):
    data = tune.read_bytes()
    tables = read_tables(data)
    print(f"=== {tune.name} ===")
    for name, t in tables.items():
        print()
        print(fmt_table(name, t))
        if csv_dir and not t["warnings"]:
            sub = csv_dir / path_safe(tune.stem)
            sub.mkdir(parents=True, exist_ok=True)
            print(f"  -> {write_csv(sub, name, t)}")
    print()


def main():
    ap = argparse.ArgumentParser(
        description="Read or edit the M800 main fuel/ignition tables.")
    ap.add_argument("tune", nargs="?", help="an .e35 file")
    ap.add_argument("--all", metavar="DIR", help="read every .e35 in DIR instead")
    ap.add_argument("--csv", metavar="DIR", help="also write CSVs under DIR")
    ap.add_argument("--blocks", action="store_true",
                    help="list every schema-typed structure with its state")
    ap.add_argument("--block", metavar="OFFSET",
                    help="print one schema block by its e35 offset, e.g. 0x1FBA")
    ap.add_argument("--set", metavar="TABLE", dest="table",
                    help='"Fuel Main" or "Ign Main"')
    ap.add_argument("--at", nargs=2, type=float, metavar=("Y", "X"),
                    help="cell address by axis values: load/effcy site, RPM site")
    ap.add_argument("--value", type=float, help="new value in display units")
    ap.add_argument("--out", help="file to write; must not exist")
    args = ap.parse_args()

    csv_dir = pathlib.Path(args.csv) if args.csv else None
    if args.blocks or args.block:
        if not args.tune:
            ap.error("--blocks/--block need a tune file")
        data = pathlib.Path(args.tune).read_bytes()
        if args.block:
            off = int(args.block, 16)
            rec = schema_record(off)
            if not rec:
                # not a record start — find the record CONTAINING the offset,
                # so "--block 0x1FBA" answers with the Inj Timing region it
                # lives inside rather than a shrug
                rec = next((r for r in load_schema()
                            if r["e35"] <= off < r["e35"] + r["cols"] * r["rows"] * r["size"]),
                           None)
            if not rec:
                ap.error(f"no schema record contains 0x{off:05X}")
            if rec["e35"] != off:
                print(f"(0x{off:05X} is inside the record at 0x{rec['e35']:05X})")
            rows = read_block(data, rec)
            dec = max(0, len(str(rec["scale"]).split(".")[-1]) if rec["scale"] < 1 else 1)
            print(f"schema block 0x{rec['e35']:05X}: {rec['cols']}x{rec['rows']} "
                  f"cells of {rec['size']} byte(s), scale {rec['scale']:g}, "
                  f"display {rec['min']*rec['scale']:g}..{rec['max']*rec['scale']:g} "
                  f"— typed by the exe schema, UNNAMED")
            for ri, row in enumerate(rows):
                print(f"  r{ri:2d}: " + " ".join(f"{v:.{dec}f}".rstrip("0").rstrip(".")
                                                 if dec else f"{v:g}" for v in row))
        else:
            named = {}
            import json as _json
            spec = _json.loads((pathlib.Path(__file__).resolve().parents[3]
                                / "formats" / "e35_map.json").read_text(encoding="utf-8"))
            for t in (spec.get("calibration_tables") or {}).get("tables", []):
                named[int(t["values_offset"], 16)] = t["name"]
            for f in spec.get("fields", []):
                try:
                    named.setdefault(int(str(f.get("offset")), 16), f["name"])
                except (TypeError, ValueError):
                    pass
            for rec in load_schema():
                rows = read_block(data, rec)
                state = block_state(rows)
                nm = named.get(rec["e35"], "")
                print(f"0x{rec['e35']:05X}  {rec['cols']:>2}x{rec['rows']:<2} "
                      f"x{rec['size']}B  scale {rec['scale']:<5g} {state:9s} {nm}")
        return
    if args.table:
        if not (args.tune and args.at and args.value is not None and args.out):
            ap.error("--set needs a tune, --at Y X, --value and --out")
        out = pathlib.Path(args.out)
        if out.exists():
            ap.error(f"{out} already exists — this tool never overwrites")
        data = pathlib.Path(args.tune).read_bytes()
        new, old = write_table_cell(data, args.table, args.at[0], args.at[1],
                                    args.value)
        # ECU Manager's title bar shows the INTERNAL config name, not the
        # filename. A written file keeping the source's name is on-screen
        # indistinguishable from the source, which already cost one wrong-file
        # reading — so the name always follows the output filename.
        new = set_config_name(new, out.stem)
        out.write_bytes(new)
        print(f"{args.table} ({args.at[0]:g}, {args.at[1]:g}): "
              f"{old:g} -> {args.value:g}\nwrote {out}  "
              f"(config name set to \"{out.stem}\")")
        return

    tunes = (sorted(pathlib.Path(args.all).glob("*.e35")) if args.all
             else [pathlib.Path(args.tune)] if args.tune else None)
    if not tunes:
        ap.error("give a tune file or --all DIR")
    for tune in tunes:
        dump(tune, csv_dir)


if __name__ == "__main__":
    main()
