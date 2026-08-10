#!/usr/bin/env python3
"""garage — one command for the whole repo.

    python3 garage.py build z4            # one car, all its builders
    python3 garage.py build --all         # every car
    python3 garage.py build --all --check # ...and verify nothing moved
    python3 garage.py test                # every suite in the repo
    python3 garage.py status              # every car: files, tags, dirt
    python3 garage.py status m3

Orchestration only. This file contains no knowledge of any car and no
decoding: it discovers what exists — a car is a directory under cars/ with a
car.json; a builder is that car's own build.py; a suite is any test_*.py —
and runs it, so anything it does you can also do by hand, and a bug here
cannot produce a wrong page. The GUI wraps these functions and nothing else,
for the same reason (the ravin_app.py rule).

Dates: every page embeds a "Generated <date>" stamp, and the builders default
that stamp to today — which would make every rebuild a change. build reuses
the date already in each committed page unless --date says otherwise, so
rebuilding without changing an input leaves the tree clean on any day, and
moving the visible date becomes a deliberate act.

--check is the repo's determinism test as one command: git status before and
after, and any file the rebuild changed is a failure. Pre-existing dirt is
reported but tolerated — someone else's work in progress is not this build's
failure.
"""
import argparse
import json
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).parent
CARS = ROOT / "cars"
PY = sys.executable

# Both casings are in the wild: the M3 stamps "Generated", the Z4 "generated".
DATE_RE = re.compile(r"[Gg]enerated (\d{1,2} \w{3} \d{4})")


def discover_cars():
    """A car is a directory under cars/ with a car.json. Nothing is registered
    anywhere else, so nothing can be forgotten anywhere else."""
    return sorted((p.parent for p in CARS.glob("*/car.json")),
                  key=lambda p: p.name)


def car_dir(name):
    d = CARS / name
    if not (d / "car.json").exists():
        known = ", ".join(c.name for c in discover_cars())
        raise SystemExit(f"no car {name!r} — cars/ holds: {known}")
    return d


def embedded_date(page_dir):
    """The date stamp already in a directory's generated page, if any."""
    for f in sorted(page_dir.glob("*.html")):
        m = DATE_RE.search(f.read_text(encoding="utf-8", errors="replace"))
        if m:
            return m.group(1)
    return None


def builders_for(car):
    """One car's build steps, in dependency order, each (label, run) where run
    takes the date override and does the work.

    schematic before docs because the Z4's schematic build regenerates the
    checklist .md files the docs render reads. A car with no build.py of its
    own gets the generic page — that is the whole meaning of "default".
    """
    steps = []

    def script(sub):
        b = car / sub / "build.py"

        def run(date):
            argv = [PY, str(b)]
            d = date or embedded_date(car / sub)
            if d:
                argv += ["--date", d]
            r = subprocess.run(argv, cwd=ROOT)
            if r.returncode:
                raise SystemExit(f"{car.name}/{sub}/build.py failed ({r.returncode})")
        return run

    for sub in ("schematic", "ecu"):
        if (car / sub / "build.py").exists():
            steps.append((f"{car.name}/{sub}", script(sub)))

    if not any(lbl.endswith("/schematic") for lbl, _ in steps):
        def run_generic(date):
            sys.path.insert(0, str(ROOT))
            from render.generic import build_default
            build_default(car, date or embedded_date(car / "schematic"))
        steps.append((f"{car.name}/schematic (default page)", run_generic))

    # Rendered docs are opt-in: rebuild docs/html where it exists, never
    # create it — a build that leaves new files behind fails --check.
    if (car / "docs" / "html").exists():
        def run_docs(date):
            r = subprocess.run(
                [PY, str(ROOT / "cars/z4/tools/build_docs.py"), str(car / "docs")],
                cwd=ROOT)
            if r.returncode:
                raise SystemExit(f"docs render for {car.name} failed ({r.returncode})")
        steps.append((f"{car.name}/docs", run_docs))
    return steps


def porcelain():
    r = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                       capture_output=True, text=True)
    return set(r.stdout.splitlines())


def git_lines(*args):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return [l for l in r.stdout.splitlines() if l.strip()]


# ------------------------------------------------------------------ commands
def cmd_build(cars, check=False, date=None):
    before = porcelain() if check else set()
    for car in cars:
        for label, run in builders_for(car):
            # flush, or the label lands after the subprocess's own output
            print(f"-- {label}", flush=True)
            run(date)
    if not check:
        return
    new = porcelain() - before
    if new:
        raise SystemExit(
            "NOT deterministic — the rebuild changed:" + chr(10) +
            chr(10).join("  " + l for l in sorted(new)) + chr(10) +
            "An input moved, or a builder is stamping something fresh. "
            "If the change is intended, commit input and output together.")
    dirt = sorted(l for l in before if not l.startswith("??"))
    print("deterministic: the rebuild changed nothing"
          + (f" ({len(dirt)} pre-existing modified file(s) tolerated)" if dirt else ""))


def cmd_test():
    suites = sorted(p for p in ROOT.rglob("test_*.py")
                    if "__pycache__" not in p.parts)
    for s in suites:
        print(f"-- {s.relative_to(ROOT)}", flush=True)
        r = subprocess.run([PY, str(s)], cwd=ROOT)
        if r.returncode:
            raise SystemExit(f"{s.relative_to(ROOT)} failed ({r.returncode})")
    print(f"all {len(suites)} suites passed")


def cmd_status(cars):
    sys.path.insert(0, str(ROOT))
    import json
    import parsers

    dirt = porcelain()
    for car in cars:
        meta = json.loads((car / "car.json").read_text(encoding="utf-8"))
        print(f"{meta['car']}  (cars/{car.name})")

        for role, dev in meta["devices"].items():
            f = car / "source" / dev["file"]
            fmt = dev.get("format")
            if not f.exists():
                state = "MISSING"
            elif fmt is None:
                state = "not parseable (hand-entered facts)"
            elif fmt not in parsers.REGISTRY:
                state = f"format {fmt!r} has NO PARSER"
            else:
                s = parsers.sniff(f, fmt)
                state = parsers.REGISTRY[fmt]["label"] + \
                    {True: "", None: "", False: " — BYTES DISAGREE with the format"}[s]
            print(f"  {role:<9} {dev['file']}")
            print(f"  {'':<9} {state}"
                  + (f" - reflects {dev['reflects']}" if dev.get("reflects") else ""))

        for sub in ("schematic", "ecu"):
            d = embedded_date(car / sub)
            if d:
                print(f"  {sub:<9} page dated {d}")
        tags = git_lines("tag", "-l", f"{car.name}-*", "--sort=creatordate")
        print(f"  flashed   {tags[-1] if tags else 'no ' + car.name + '-* tag — nothing recorded as on the car'}")
        last = git_lines("log", "-1", "--date=short",
                         "--format=%h %ad %s", "--", f"cars/{car.name}")
        if last:
            print(f"  last work {last[0]}")
        local = sorted(l for l in dirt if f"cars/{car.name}/" in l)
        if local:
            print(f"  UNCOMMITTED ({len(local)}):")
            for l in local:
                print(f"    {l}")
        print()


# ------------------------------------------------------------------- intake
def _manifest(car):
    return json.loads((car / "car.json").read_text(encoding="utf-8"))


def _write_manifest(car, m):
    (car / "car.json").write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n",
                                  encoding="utf-8")


def scaffold(cars_root, car_id, name):
    """A new car: the folders and a manifest with no devices. Deliberately
    guesses nothing — devices arrive one add-source at a time, each validated
    by parsing, which is how the existing cars' manifests stayed honest."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", car_id):
        raise SystemExit(f"car id {car_id!r} — lowercase letters, digits and "
                         f"dashes only; it becomes the folder and the tag prefix")
    car = pathlib.Path(cars_root) / car_id
    if (car / "car.json").exists():
        raise SystemExit(f"cars/{car_id} already exists")
    for sub in ("source", "data", "docs"):
        (car / sub).mkdir(parents=True, exist_ok=True)
    _write_manifest(car, {
        "car": name,
        "about": [
            "Which device is which file - the car's own fact, and what drives its build.",
            "Devices are added by garage.py add-source, which validates each file by",
            "parsing it before the manifest names it."],
        "provenance": "parsed/confirmed",
        "devices": {},
        "not_established":
            "No device here records whether its file matches what is on the "
            "hardware; reflects is 'as-exported' because that is all an export "
            "supports. CONVENTIONS.md asks the commit message to carry the "
            "flashing date, and the tag name to carry the car.",
    })
    (car / "README.md").write_text(
        f"# {name}\n\nScaffolded by `garage.py new`. See `car.json` for which "
        f"device is which file; conventions are the repo's `CONVENTIONS.md`.\n",
        encoding="utf-8")
    return car


def add_source(car, src, role, device_name="", mode=None):
    """One export into a car: copy under source/, validate by parsing, record
    in car.json. Returns what happened, for the caller to print.

    Never overwrites — a name collision is refused, per CONVENTIONS ("the old
    one is the record of what was true before"). A second export for a device
    the manifest already names needs an explicit decision: --as-current
    repoints the manifest (say the date in the commit message), --sibling
    files it beside the device's other exports without touching the manifest.
    A file whose parse fails is rolled back entirely: an export the garage
    cannot read must not become a file the build trips over.
    """
    sys.path.insert(0, str(ROOT))
    import parsers
    import sections as sections_pkg

    src = pathlib.Path(src)
    if not src.is_file():
        raise SystemExit(f"no such file: {src}")
    m = _manifest(car)
    dev = m["devices"].get(role)

    dest_dir = car / "source"
    if dev is not None and mode is None:
        raise SystemExit(
            f"{role!r} already names {dev['file']!r}. Say what this new export is:\n"
            f"  --as-current   the car now runs on it - car.json is repointed, and\n"
            f"                 the commit message must say when it reached the device\n"
            f"  --sibling      file it beside the others"
            + ("" if dev.get("siblings") else
               " (declare a siblings dir in car.json first)"))
    if dev is None and mode is not None:
        raise SystemExit(f"{role!r} is not in car.json yet — a first export "
                         f"needs no flag")
    if mode == "sibling":
        if not (dev or {}).get("siblings"):
            raise SystemExit(f"{role!r} declares no siblings dir in car.json")
        dest_dir = car / "source" / dev["siblings"]

    dest = dest_dir / src.name
    if dest.exists():
        raise SystemExit(
            f"{dest.relative_to(car)} already exists — never overwritten. Put "
            f"the revision and date in the new file's name and add it alongside "
            f"(CONVENTIONS.md).")

    fmt = parsers.detect(src)
    dest_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)

    items, sniff_warn = [], False
    if fmt is not None:
        sniff_warn = parsers.sniff(dest, fmt) is False
        try:
            parsed = parsers.parse(dest, fmt=fmt, car_dir=car, device=dev or {})
            secs = sections_pkg.device_sections(fmt, dest, parsed, dev or {})
            kv = next((s for s in secs if s["kind"] == "kv"), None)
            items = kv["items"] if kv else []
        except Exception as e:
            dest.unlink()
            raise SystemExit(
                f"{src.name} did not parse as {parsers.REGISTRY[fmt]['label']} "
                f"({e}). Nothing was changed. If the export is genuine, the "
                f"parser has a gap — see parsers/README.md.")

    if dev is None:
        entry = {"device": device_name, "format": fmt, "file": src.name,
                 "reflects": "as-exported"}
        if fmt is None:
            entry["origin"] = "entered"
            entry["note"] = ("No parser reads this format. Its facts must be "
                             "entered by hand under data/, or a parser written "
                             "in parsers/ — structured formats cost an "
                             "afternoon, opaque binaries cost controlled "
                             "edits. See formats/README.md.")
        else:
            entry["origin"] = "parsed"
        m["devices"][role] = entry
        _write_manifest(car, m)
        action = "added to car.json"
    elif mode == "current":
        dev["file"] = src.name
        _write_manifest(car, m)
        action = ("car.json repointed — say in the commit message when this "
                  "reached the device")
    else:
        action = f"filed beside the device's other exports ({dev['siblings']}/)"

    return {"dest": dest, "fmt": fmt, "items": items,
            "sniff_warn": sniff_warn, "action": action}


def cmd_new(car_id, name):
    car = scaffold(CARS, car_id, name)
    print(f"scaffolded cars/{car.name}/ for {name}")
    print(f"next:")
    print(f"  python garage.py add-source {car.name} <export> --device pdm|ecu|dash|... ")
    print(f"  python garage.py build {car.name}     # the default page, from what parses")


def cmd_add_source(car, src, role, device_name, mode):
    sys.path.insert(0, str(ROOT))
    import parsers
    r = add_source(car, src, role, device_name, mode)
    print(f"copied to {r['dest'].relative_to(ROOT)}")
    if r["fmt"] is None:
        print("no parser for this format — kept, and marked as such in car.json:")
        print("  a structured format (XML, zip) costs an afternoon; an opaque")
        print("  binary costs controlled edits. See formats/README.md.")
    else:
        label = parsers.REGISTRY[r["fmt"]]["label"]
        if r["sniff_warn"]:
            print(f"WARNING: the bytes do not look like {label} — parsed anyway")
        facts = " - ".join(f"{l}: {v}" for l, v in r["items"][:6])
        print(f"parsed as {label}" + (f" - {facts}" if facts else ""))
    print(r["action"])


def main(argv=None):
    ap = argparse.ArgumentParser(description="One command for the whole garage.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="run a car's builders (or every car's)")
    b.add_argument("car", nargs="?", help="car directory name, e.g. z4")
    b.add_argument("--all", action="store_true", help="build every car")
    b.add_argument("--check", action="store_true",
                   help="fail if the rebuild changes any file")
    b.add_argument("--date", help='override every page\'s date stamp, e.g. "14 Sep 2026"')

    sub.add_parser("test", help="run every test suite in the repo")

    s = sub.add_parser("status", help="cars, devices, dates, tags, dirt")
    s.add_argument("car", nargs="?", help="one car only")

    n = sub.add_parser("new", help="scaffold a car: folders and an empty manifest")
    n.add_argument("id", help="folder and tag prefix, e.g. e90")
    n.add_argument("--name", required=True, help='display name, e.g. "BMW E90 335i"')

    ad = sub.add_parser("add-source",
                        help="copy an export into a car, validate it by parsing, "
                             "record it in car.json")
    ad.add_argument("car", help="car directory name, e.g. z4")
    ad.add_argument("file", help="the export, wherever the vendor tool left it")
    ad.add_argument("--device", required=True, metavar="ROLE",
                    help="which device this is: pdm, ecu, dash, harness, ...")
    ad.add_argument("--name", default="", help='display name for a NEW device, '
                    'e.g. "MoTeC M800"')
    what = ad.add_mutually_exclusive_group()
    what.add_argument("--as-current", action="store_true",
                      help="the car now runs on this export; repoint car.json")
    what.add_argument("--sibling", action="store_true",
                      help="file it beside the device's other exports")

    a = ap.parse_args(argv)
    if a.cmd == "build":
        if bool(a.car) == a.all:
            raise SystemExit("say which car, or --all")
        cmd_build(discover_cars() if a.all else [car_dir(a.car)],
                  check=a.check, date=a.date)
    elif a.cmd == "test":
        cmd_test()
    elif a.cmd == "status":
        cmd_status([car_dir(a.car)] if a.car else discover_cars())
    elif a.cmd == "new":
        cmd_new(a.id, a.name)
    elif a.cmd == "add-source":
        mode = "current" if a.as_current else "sibling" if a.sibling else None
        cmd_add_source(car_dir(a.car), a.file, a.device, a.name, mode)


if __name__ == "__main__":
    main()
