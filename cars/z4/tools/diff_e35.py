#!/usr/bin/env python3
"""
Locate settings inside a MoTeC M800 .e35 by comparing two tunes.

The .e35 has no labels, so the only reliable way to find where a setting lives
is a minimal pair: two files differing by exactly one deliberate change. Known
offsets live in e35_map.json and are annotated automatically, so each new diff
reports only what is genuinely new.

    Open a tune in ECU Manager, change something, File > Save As a NEW name.
    Do not send it to the ECU. Then:

        python3 diff_e35.py before.e35 after.e35
        python3 diff_e35.py before.e35 after.e35 --survey "C:/motec/M800-v35"
        python3 diff_e35.py before.e35 after.e35 --record "Dig In 1 = Gear Shift Up"

--record appends every unattributed run to e35_map.json as a candidate, with the
observed before/after bytes and your label, so the map grows instead of being
re-derived. Promote a candidate to confirmed by editing its status by hand once
you are sure which field it is.

Batching: change several fields in one save, giving each a DISTINCT value. The
diff shows one run per field and you match run to field by the value you typed.
That turns one save into ten mappings instead of one.
"""
import json, struct, argparse, pathlib, sys

EMPTY = 0x7FFF
HERE = pathlib.Path(__file__).parent
MAP_FILE = HERE.parents[2] / "formats" / "e35_map.json"   # overridden by --map

# used only if e35_map.json is missing
FALLBACK = [(0x0003A, 0x00139, "channel selection list"),
            (0x02C39, 0x02C6F, "config name string")]


def load_map():
    if not MAP_FILE.exists():
        return {"fields": [{"offset": hex(a), "end": hex(b), "name": n, "status": "confirmed"}
                           for a, b, n in FALLBACK]}, False
    return json.loads(MAP_FILE.read_text(encoding="utf-8")), True


def as_int(x, default=None):
    if x is None:
        return default
    return int(x, 16) if isinstance(x, str) and x.lower().startswith("0x") else int(x)


def table_regions(m):
    """The mapped calibration tables and their axes, as annotatable regions.

    Synthesized from calibration_tables.tables rather than duplicated into
    fields, so the table spec stays in one place. The values region is bounded
    by the y-axis WINDOW, not the used sites — a diff can land in a row the
    current axis does not reach (stale rows are real bytes too).
    """
    out = []
    for t in (m.get("calibration_tables") or {}).get("tables", []):
        base, stride = as_int(t["values_offset"]), as_int(t["row_stride"])
        out.append({"offset": t["values_offset"], "name": f"{t['name']} values",
                    "end": hex(base + stride * t["y_axis"]["window"] - 1),
                    "status": t.get("status"), "_table": t})
        for ax in ("x_axis", "y_axis"):
            a = t[ax]
            out.append({"offset": a["offset"], "status": a.get("status"),
                        "end": hex(as_int(a["offset"]) + a["window"] * 2 - 1),
                        "name": f"{t['name']} {a['name']} axis"})
    return out


def entries(m):
    """Mapped regions, most specific first — a field beats the section holding it."""
    return sorted(m.get("fields", []) + m.get("sections", []) + table_regions(m),
                  key=lambda f: (as_int(f.get("end"), as_int(f.get("offset"), 0)) or 0)
                  - (as_int(f.get("offset"), 0) or 0))


def lookup(m, start, end):
    """Return the mapped field or section overlapping [start, end], or None."""
    for f in entries(m):
        a = as_int(f.get("offset"))
        b = as_int(f.get("end"), a)
        if a is None:
            continue
        if start <= b and end >= a:
            return f
    return None


def decode_aux(m, value):
    """Stored byte -> ECU Manager function number and name, via the map's encoding.

    Corrected 2026-08-09: the byte IS the function number for 0-9 and function
    minus 90 for the 100-series; 0 is unconfigured, a selected Off stores 1.
    """
    enc = (m.get("encodings") or {}).get("aux_function")
    if not enc or value == 0:
        return None
    if value == 1:
        # AMBIGUOUS, and permanently so. 0x00 is reserved for never-configured,
        # so a selected Off lands on 0x01 — where function 1, Boost Control,
        # already sits. Checklist save 3 (AuxTest.e35, 2026-08-11) set aux 5 to
        # Boost Control and it stored 0x01, the same byte. Reporting only "Off"
        # here would state one of two readings as fact; see the map's
        # encodings.aux_function.closed_edge.
        return None, "Off (0) or Boost Control (1) — one byte, two functions"
    fn = value if value <= 9 else value + 90
    return fn, enc["names"].get(str(fn), "?")


def runs(a, b, join=8):
    out = []
    for i in range(min(len(a), len(b))):
        if a[i] == b[i]:
            continue
        if out and i <= out[-1][1] + join:
            out[-1][1] = i
        else:
            out.append([i, i])
    return out


# MoTeC Dash Manager regenerates every object GUID in the VIMCOM section on save,
# which on the C1212 produces ~166 runs of pure churn — enough to bury the one
# change you actually made. A run whose before and after are both nothing but
# GUID characters is that churn, never a setting.
GUID_CHARS = set(b"0123456789abcdefABCDEF-")


def is_guid_churn(a, b, s, e):
    if e - s + 1 < 8:
        return False
    return (all(c in GUID_CHARS for c in a[s:e + 1])
            and all(c in GUID_CHARS for c in b[s:e + 1]))


def axis_sites(d, ax):
    """Used sites of an axis: the strictly-ascending run from slot 0, or the
    map's default_raw / a lone site 0 when the allocation is all zero.

    Mirrors parsers/motec_e35._axis_sites; kept inline so this tool still runs
    as a bare script next to the two files it is diffing.
    """
    off = as_int(ax["offset"])
    vals = [struct.unpack_from("<h", d, off + 2 * i)[0]
            for i in range(ax["window"])]
    if not any(vals):
        vals = ax.get("default_raw", [0])
    else:
        n = 1
        for i in range(1, len(vals)):
            if vals[i] <= vals[i - 1]:
                break
            n += 1
        vals = vals[:n]
    return [v * ax.get("scale", 1) for v in vals]


def decode_cells(t, a, b, s, e):
    """Which cell of a mapped table a run is, by axis value, before -> after."""
    base, stride = as_int(t["values_offset"]), as_int(t["row_stride"])
    xs, ys, scale = axis_sites(a, t["x_axis"]), axis_sites(a, t["y_axis"]), t.get("scale", 1)
    esz = 1 if "8" in t.get("element", "s16") else 2   # comp tables are s8
    fmt = {"u16": "<H", "s16": "<h", "u8": "<B", "s8": "<b"}[t.get("element", "s16")]
    for o in range(s - ((s - base) % esz), e + 1, esz):
        x = struct.unpack_from(fmt, a, o)[0]
        y = struct.unpack_from(fmt, b, o)[0]
        if x == y:
            continue
        r, rem = divmod(o - base, stride)
        c = rem // esz
        yv = f"{t['y_axis']['name']} {ys[r]:g}" if r < len(ys) else f"stale row {r}"
        xv = f"{t['x_axis']['name']} {xs[c]:g}" if c < len(xs) else f"stale col {c}"
        print(f"      {t['name']} ({yv}, {xv}): {x * scale:g} -> {y * scale:g}"
              f" {t.get('unit', '')}")


def report(a, b, r, m, survey, aux_decode):
    s, e = r
    n = e - s + 1
    f = lookup(m, s, e)
    head = f"0x{s:05X}-0x{e:05X}  {n:>5} byte(s)"
    if f:
        print(f"  {head}   [{f.get('status','known')}: {f.get('name')}]")
        if aux_decode and "_table" in f:
            decode_cells(f["_table"], a, b, s, e)
        if aux_decode and f.get("encoding") == "aux_function":
            base = as_int(f["offset"])
            for o in range(s, e + 1):
                idx = o - base + int(f.get("index_base", 1))
                for tag, d in (("before", a), ("after", b)):
                    got = decode_aux(m, d[o])
                    if got:
                        fn = "function %s · " % got[0] if got[0] is not None else ""
                        print(f"      aux {idx} {tag:<6} 0x{d[o]:02X} -> {fn}{got[1]}")
                    else:
                        print(f"      aux {idx} {tag:<6} 0x{d[o]:02X} -> unconfigured")
        return None
    print(f"  {head}   *** not in the map ***")
    print(f"      before  {a[s:min(e+1, s+24)].hex(' ')}")
    print(f"      after   {b[s:min(e+1, s+24)].hex(' ')}")
    if n <= 8:
        lo = s - (s % 2)
        for o in range(lo, min(e + 1, lo + 8), 2):
            if o + 2 > len(a):
                break
            x = struct.unpack_from("<H", a, o)[0]
            y = struct.unpack_from("<H", b, o)[0]
            if x != y:
                print(f"      u16 @0x{o:05X}: {x} -> {y}")
    if survey:
        vals = {}
        for name, d in survey:
            vals.setdefault(bytes(d[s:e + 1]), []).append(name)
        verdict = ("varies freely elsewhere - may be incidental"
                   if len(vals) > max(2, len(survey) // 2) else "stable elsewhere")
        print(f"      across {len(survey)} other tune(s): {len(vals)} distinct value(s)"
              f"  <- {verdict}")
    return {"offset": f"0x{s:05X}", "end": f"0x{e:05X}", "length": n,
            "before": a[s:e + 1].hex(" "), "after": b[s:e + 1].hex(" ")}


def main():
    global MAP_FILE
    ap = argparse.ArgumentParser(description="Diff two MoTeC M800 .e35 tunes.")
    ap.add_argument("before")
    ap.add_argument("after")
    ap.add_argument("--map", metavar="JSON", default=str(MAP_FILE),
                    help="offset map to use (default e35_map.json; "
                         "pass c1212_map.json for the dash)")
    ap.add_argument("--record", metavar="LABEL",
                    help="append unattributed runs to the map as candidates")
    ap.add_argument("--survey", metavar="DIR",
                    help="cross-check each run against every .e35 in DIR")
    ap.add_argument("--join", type=int, default=8,
                    help="merge differing bytes closer than this into one run (default 8)")
    ap.add_argument("--show-guids", action="store_true",
                    help="do not suppress GUID-regeneration runs (C1212 saves rewrite them all)")
    ap.add_argument("--no-decode", action="store_true",
                    help="skip decoding known encodings such as aux functions")
    args = ap.parse_args()

    MAP_FILE = pathlib.Path(args.map)
    if not MAP_FILE.is_absolute() and not MAP_FILE.exists():
        MAP_FILE = HERE / args.map

    a = pathlib.Path(args.before).read_bytes()
    b = pathlib.Path(args.after).read_bytes()
    if len(a) != len(b):
        print(f"warning: sizes differ ({len(a)} vs {len(b)})", file=sys.stderr)

    m, have_map = load_map()
    if not have_map:
        print(f"note: {MAP_FILE.name} not found — using the built-in fallback\n",
              file=sys.stderr)

    survey = None
    if args.survey:
        keep = {pathlib.Path(args.before).name, pathlib.Path(args.after).name}
        survey = [(p.name, p.read_bytes())
                  for p in sorted(pathlib.Path(args.survey).glob("*.e35"))
                  if p.name not in keep]

    rs = runs(a, b, args.join)
    total = sum(r[1] - r[0] + 1 for r in rs)
    churn = [r for r in rs if is_guid_churn(a, b, r[0], r[1])]
    if churn and not args.show_guids:
        rs = [r for r in rs if r not in churn]
    print(f"{pathlib.Path(args.before).name}\n  vs {pathlib.Path(args.after).name}")
    if args.record:
        print(f"  change: {args.record}")
    print(f"  {total} byte(s) differ in {len(rs) + len(churn)} run(s)")
    if churn:
        cb = sum(r[1] - r[0] + 1 for r in churn)
        print(f"  {len(churn)} run(s) / {cb} byte(s) are GUID regeneration"
              + ("" if args.show_guids else " — suppressed, pass --show-guids to see them"))
        print(f"  {len(rs)} run(s) left to explain")
    print()

    fresh = [x for x in (report(a, b, r, m, survey, not args.no_decode) for r in rs) if x]

    print(f"\n{len(fresh)} run(s) not in the map."
          + ("  That is where your change lives." if len(fresh) == 1 else ""))

    if args.record and fresh and have_map:
        for x in fresh:
            x.update({"name": f"UNATTRIBUTED — {args.record}", "status": "candidate",
                      "element": "u8", "evidence": f"moved during: {args.record}"})
            m["fields"].append(x)
        m["fields"].sort(key=lambda f: as_int(f.get("offset")) or 0)
        MAP_FILE.write_text(json.dumps(m, indent=2) + "\n", encoding="utf-8",
                            newline="\n")
        print(f"recorded {len(fresh)} candidate(s) to {MAP_FILE.name} — "
              f"rename them and set status to 'confirmed' once attributed")
    elif args.record and not fresh:
        print("nothing new to record")


if __name__ == "__main__":
    main()
