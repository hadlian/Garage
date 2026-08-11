#!/usr/bin/env python3
"""Mine ECU Manager's own name strings out of WinEMP.exe.

What this produces is a VOCABULARY, not a decode. It answers "which tables and
channels does ECU Manager believe exist, and how exactly are they spelled" —
and deliberately answers nothing about where any of them live in the .e35.

That restraint is the whole point. The obvious next step from here is to bind
the Nth name to the Nth record of the parameter table `e35_schema.py` mines
from the same binary, which would name several hundred typed-but-unnamed
records at a stroke. It does not work. Anchored on a confirmed record the
walk stays correct for three entries and then drifts, contradicting four
offsets that controlled edits had already pinned. The failure is written up in
formats/e35_map.json under `winemp_name_list`, and one name reached the map on
that reasoning before it was caught. Read that before trying it again.

So the names here are stored WITHOUT offsets, and nothing downstream may join
them to one. What they are good for is the work that remains: the map is
finished one ECU Manager screenshot at a time, and knowing the exact set of
screen names — that there is a `Fuel FT Comp` distinct from a `Fuel FP Comp`,
that `Ign Overall Trim` sits between the EMAP and Comp entries, that there are
twelve `Ign N Indiv Trim` tables — tells you which screens are worth opening
and lets a screenshot be matched by exact string rather than by eye.

    python winemp_names.py [--exe C:/Motec/M800-v35/WinEMP.exe] \
        > ../../../formats/e35_names.json

The exe is not in the repo and is not required to build anything: the JSON is
committed, and this script exists so the JSON can be re-derived and audited
rather than trusted.
"""
import argparse, json, pathlib, re, sys

DEFAULT_EXE = "C:/Motec/M800-v35/WinEMP.exe"

# Seeds, not addresses. Each is a string that appears inside the run we want;
# the run is then grown outwards until the bytes stop looking like one. Hard
# offsets would rot the moment MoTeC shipped a rebuild, and this way a changed
# exe either still finds the run or fails loudly instead of reading garbage.
#
# Both seeds land in the SAME run, and that is reported rather than papered
# over: what the exe stores is one contiguous blob per copy, concatenating
# several logical lists (display units, then parameter names, then channel
# names, then GPS). Growing from either seed therefore yields the whole blob.
# Splitting it back into logical lists would need boundaries this tool cannot
# see, so it does not guess at them — landmarks below say where known members
# fall, as observations, and the caller decides.
SEEDS = [b"Fuel AT Comp", b"Manifold Pressure"]

# Strings whose index is worth recording, because they mark where one logical
# list gives way to the next. Purely informational.
LANDMARKS = [b"RPM", b"Fuel Base Pulse W", b"Fuel AT Comp", b"Ign AT Comp",
             b"Manifold Pressure", b"Exhaust Gas Temp 1", b"GPS Altitude"]

MIN_RUN = 50          # a real list is hundreds long; a chance pair is not
MAX_STR = 48


def _plausible(s):
    return 1 <= len(s) <= MAX_STR and all(32 <= c < 127 for c in s)


def grow_run(d, seed_off):
    """Extend a NUL-separated printable-string run both ways from a seed."""
    lo = seed_off
    while lo > 0:
        p = d.rfind(b"\0", 0, lo - 1)
        if p < 0:
            break
        if not _plausible(d[p + 1:lo].rstrip(b"\0")):
            break
        lo = p + 1
    hi, out = seed_off, []
    while hi < len(d):
        e = d.find(b"\0", hi)
        if e < 0 or not _plausible(d[hi:e]):
            break
        hi = e + 1
    o = lo
    while o < hi:
        e = d.find(b"\0", o)
        out.append(d[o:e].decode("latin1"))
        o = e + 1
    return lo, hi, out


def harvest(d, seeds):
    """Every distinct run reachable from any seed, deduped by content.

    The exe keeps more than one copy of these blobs — the same way it keeps
    more than one copy of the parameter table, because it supports several ECU
    versions. Copies with identical content are collapsed; copies that DIFFER
    are all returned, because a difference between them is a fact about the
    format and not something to silently pick a winner from.
    """
    seen, out = {}, []
    for seed in seeds:
        for m in re.finditer(re.escape(b"\0" + seed + b"\0"), d):
            lo, hi, run = grow_run(d, m.start() + 1)
            if len(run) < MIN_RUN:
                continue
            key = tuple(run)
            if key in seen:
                at = f"0x{lo:06X}"
                # Reaching the same span from a second seed is not a second copy.
                if not seen[key]["exe_span"].startswith(at) and at not in seen[key]["also_at"]:
                    seen[key]["also_at"].append(at)
                continue
            rec = {"exe_span": f"0x{lo:06X}-0x{hi:06X}", "also_at": [],
                   "count": len(run), "names": run}
            seen[key] = rec
            out.append(rec)
    return sorted(out, key=lambda r: r["exe_span"])


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--exe", default=DEFAULT_EXE)
    args = ap.parse_args()

    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    p = pathlib.Path(args.exe)
    if not p.exists():
        sys.exit(f"{p} not found — this tool needs the ECU Manager install, "
                 f"not the repo. The committed formats/e35_names.json is the output.")
    d = p.read_bytes()

    runs = harvest(d, SEEDS)
    if not runs:
        sys.exit(f"no run of >={MIN_RUN} strings around any of {SEEDS} — the "
                 f"exe layout has moved; re-derive rather than trusting this.")
    for r in runs:
        r["landmarks"] = {m.decode(): r["names"].index(m.decode())
                          for m in LANDMARKS if m.decode() in r["names"]}
    vocab = sorted({n for r in runs for n in r["names"]})

    out = {
        "format": "MoTeC M800 — ECU Manager 3.5 name vocabulary",
        "source": {
            "exe": args.exe,
            "method": "NUL-separated string runs in .data, grown outward from a "
                      "seed string. There is no pointer array indexing them — "
                      "searched, and none exists — so they are walked by index.",
            "derived_by": "cars/z4/tools/winemp_names.py",
        },
        "WARNING": "These are NAMES ONLY, in ECU Manager's order, with NO binding "
                   "to .e35 offsets. Binding the Nth name to the Nth record of the "
                   "parameter table was tried and FAILS — it matched three "
                   "controlled-edit anchors and then contradicted four. See "
                   "formats/e35_map.json, winemp_name_list. Do not join this file "
                   "to an offset without an independent anchor for that offset.",
        "channels_caveat": "The channel list is a DIFFERENT REVISION from the id "
                           "space .e35 selection ids use: it inserts 'Vertical G "
                           "Force' at id 17 and expands the two obsolete Exhaust "
                           "Temp entries into eight. It agrees with the repo's "
                           "Z4.cml anchors at ids 1,3,4,5,6 and disagrees at 26. "
                           "Use parsers/motec_e35.parse_master_chl for channel "
                           "names; this list is here to document the divergence.",
        "blob_note": "A 'run' is one contiguous storage blob, concatenating several "
                     "logical lists (display units, parameter names, channel names, "
                     "GPS). The tool does not guess where one list ends and the next "
                     "begins — `landmarks` gives the index of a few known members so "
                     "a reader can see the structure without a boundary being asserted.",
        "runs": runs,
        "vocabulary": vocab,
    }
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
