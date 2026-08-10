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
import pathlib
import re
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


if __name__ == "__main__":
    main()
