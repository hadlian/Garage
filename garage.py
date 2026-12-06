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
import hashlib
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
                [PY, str(ROOT / "render/docs.py"), str(car / "docs")],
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
    # The front page reads every car, so any build refreshes it — it must
    # never say something the pages beneath it stopped saying.
    print("-- index", flush=True)
    sys.path.insert(0, str(ROOT))
    from render.index import build_index
    build_index(date)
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
        logs = _catalog(car)["logs"]
        if logs:
            last = logs[-1]
            print(f"  logs      {len(logs)} cataloged, latest {last['file']} "
                  f"({last['date']})"
                  + ("" if (car / 'logs' / last['file']).is_file()
                     else " - data not on this machine"))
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


# ----------------------------------------------------------------- run data
# Logs live in cars/<car>/logs/, which .gitignore keeps local — run data is
# large and grows every session. What travels is the catalog, logs/index.json:
# name, hash, the log's own date, channel count. A clone knows what data
# exists and which bytes a report came from, without carrying the bytes.

def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _catalog(car):
    idx = car / "logs" / "index.json"
    if idx.exists():
        return json.loads(idx.read_text(encoding="utf-8"))
    return {"about": [
        "One entry per log in this folder. The data itself is local-only",
        "(.gitignore) - this index is what travels, so any clone knows what",
        "run data exists and which bytes produced a committed report."],
        "logs": []}


def _write_catalog(car, cat):
    (car / "logs").mkdir(exist_ok=True)
    (car / "logs" / "index.json").write_text(
        json.dumps(cat, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def log_name_warning(car_id, filename):
    """Does this log's name identify the vehicle, or whoever downloaded it?

    Returns a warning, or None. It does not try to decide whether a name is a
    person's - that cannot be done reliably, and a check that guessed at names
    would cry wolf on half of them. The rule is the positive one this repo
    already states: a log is named after the car it came off. A filename that
    does not carry the car id fails it, whatever else it contains.

    The reason to say so at the door, rather than leave it to judgement, is
    that a log's filename is NOT private. The bytes stay local and only
    logs/index.json travels - but the name inside that catalog is printed as
    the log report's page title, in the report's own header, and on the root
    index card, and all three are staged for the PUBLIC site. On 19 Aug 2026 a
    file downloaded under its driver's full name was cataloged, rendered and
    committed, and was three pages from being published before anyone looked.
    Nothing in the private/public boundary was watching: it guards sources,
    data and the log bytes, and then lets the file's NAME through in generated
    HTML.

    Renaming stays cheap, which is worth saying in the warning rather than
    leaving someone to fear it: the catalog identifies a log by sha256, so a
    rename moves one field and invalidates nothing.
    """
    fold = lambda t: re.sub(r"[^a-z0-9]+", "", t.lower())
    if fold(car_id) in fold(filename):
        return None
    ext = pathlib.Path(filename).suffix
    return chr(10).join([
        "WARNING: %r is not named after the car." % filename,
        "  A log's name is not private: it is printed as the report's page title,",
        "  in the report header and on the root index card, and all three are",
        "  staged for the PUBLIC site. An owner-named download publishes that",
        "  person's name.",
        "  Prefer %s_<track>_<date>_<session>%s. The catalog keys on sha256, so" % (car_id, ext),
        "  renaming later moves one field - but do it before you publish.",
    ])


def add_log(car, src):
    """One log into the car's local library, cataloged. Same door policy as
    add-source: validated by parsing before anything records it, rolled back
    whole on failure, and never overwriting - plus a content check, because
    the same session gets downloaded twice under two names.

    Which formats are run data comes from parsers.LOG_FORMATS rather than from
    an extension written out here. This door named ".ld" in its own code for as
    long as the .xrk reader existed, so a real AiM log could be inventoried but
    not cataloged.

    The duration is counted from decoded samples rather than read off the
    channel table, because only one of the two formats has a count there worth
    trusting. The .ld's is correct. The .xrk field at +16 that the format map
    calls a declared sample count reads 9 and 5 on a genuine 1,585 s session,
    which as a catalog duration would be 0.1 s. analysis.log_inventory is
    already the one place that turns any log format into decoded channels, so
    counting there is also what stops the catalog and the inventory disagreeing
    about how long a run was.
    """
    sys.path.insert(0, str(ROOT))
    import parsers
    from analysis.log_inventory import read_channels

    src = pathlib.Path(src)
    if not src.is_file():
        raise SystemExit(f"no such file: {src}")
    fmt = parsers.detect(src)
    if fmt not in parsers.LOG_FORMATS:
        exts = ", ".join(sorted(e for f in parsers.LOG_FORMATS
                                for e in parsers.REGISTRY[f]["ext"]))
        raise SystemExit(f"{src.name} is not logged data the garage reads "
                         f"({exts}) - add-log catalogs run data; configs go "
                         f"through add-source")
    label = parsers.REGISTRY[fmt]["label"]

    cat = _catalog(car)
    dest = car / "logs" / src.name
    if dest.exists():
        raise SystemExit(f"logs/{src.name} already exists - never overwritten. "
                         f"If this is a different session, put the date in the name.")
    sha = _sha256(src)
    dup = next((e for e in cat["logs"] if e["sha256"] == sha), None)
    if dup:
        raise SystemExit(f"these exact bytes are already cataloged as "
                         f"{dup['file']!r} - same session, different name")

    (car / "logs").mkdir(exist_ok=True)
    shutil.copy2(src, dest)
    try:
        log, rows = read_channels(dest)
        empty = parsers.sniff(dest) is False or not log["channels"]
    except Exception as exc:
        dest.unlink()
        raise SystemExit(f"{src.name} did not read as {label} ({exc}). "
                         f"Nothing was changed.")
    if empty:
        dest.unlink()
        raise SystemExit(f"{src.name} did not read as {label} (no channel "
                         f"list). Nothing was changed.")

    # A name in the file must not become a name in the catalog.
    #
    # The .xrk's <hRCR carries a person's name. Two routes take one onto a
    # published page: the LABEL, which goes into logs/index.json and from there
    # into the log report, and the FILENAME, which the report and the root index
    # both print. This car has already had a name reach the public pages by the
    # second route, and it had to be renamed out afterwards.
    #
    # Checked here and not at publish because this is where the log exists. A
    # fresh clone has no logs -- they are gitignored -- so publish cannot derive
    # this needle from anything it can see, which is also why site_leaks stores
    # no list of names and must not start.
    #
    # Word-wise and case-insensitively, so "Frank_McCleneghen" and
    # "frank-mccleneghen" are caught as readily as the plain string. That can
    # false-positive: a driver named Glen would make every Watkins Glen log
    # unfilable. The message names the word that matched so a person can decide,
    # and refusing a nameable log is the cheaper error of the two.
    who = ""
    for b in (log.get("meta_blocks") or []):
        who = b.get("recorded_by") or who
    if who:
        import re as _re
        parts = {w for w in _re.findall(r"[A-Za-z0-9]+", who.lower()) if len(w) > 2}
        for where, text in (("the label it would carry", log["label"]),
                            ("its filename", src.name)):
            hit = parts & set(_re.findall(r"[A-Za-z0-9]+", (text or "").lower()))
            if hit:
                dest.unlink()
                raise SystemExit(
                    f"{src.name} carries a person's name in its metadata "
                    f"(<hRCR), and {where} repeats it: {', '.join(sorted(hit))}. "
                    f"The catalog travels and the log report is published, so "
                    f"this would put a name on a public page. Rename the file "
                    f"after the CAR - see cars/{car.name}/logs/index.json for "
                    f"how the last one was handled. Nothing was changed.")

    # A log that can say when it ran should not be dated from a screenshot.
    # An .xrk states its date twice: <hTMD and <hTMT carry it as LOCAL time with
    # no zone, and the GPS records carry a week number and a time of week, which
    # together are an absolute instant. Recorded either way, so gps_utc is a
    # cross-check when the file states a date and the answer when it does not -
    # and the two agree to the second on both logs this garage holds.
    gps_utc = ""
    if fmt == "aim_xrk":
        from parsers import aim_xrk
        when = aim_xrk.session_utc(dest)
        if when:
            gps_utc = when.strftime("%Y-%m-%dT%H:%M:%SZ")
    date, time_s = log["date"], log["time"]
    if date or time_s:
        date_from = "the file's own date and time fields"
    elif gps_utc:
        date, time_s = gps_utc[:10], gps_utc[11:19] + " UTC"
        date_from = ("the log's own GPS records - a week number and a time of week "
                     "are an absolute instant. UTC and NOT local: the file does not "
                     "carry the circuit's offset, and deriving one from the "
                     "longitude would be inventing evidence to get a nicer string.")
    else:
        date_from = "nothing - the file states no date and carries no GPS fixes"

    entry = {
        "file": src.name, "format": fmt, "sha256": sha, "size": log["size"],
        "date": date, "time": time_s, "date_from": date_from,
        "gps_utc": gps_utc, "label": log["label"],
        "channels": len(log["channels"]),
        "duration_s": round(max((len(v) / f for _, _, f, v in rows
                                 if f and not isinstance(v, Exception)),
                                default=0), 1),
    }
    cat["logs"].append(entry)
    _write_catalog(car, cat)
    return entry


def compare_logs(car, log_names=None, min_n=25):
    """A car's run data against the tune it runs: the standing purpose.

    "The current tune" is what car.json names as the ECU file — the repo's
    definition of what is on the car (CONVENTIONS: the commit message carries
    the flashing date). Defaults to the most recently cataloged log. Writes a
    report into docs/, stamped with the exact bytes (hashes) of tune and logs,
    deterministic for the same inputs — so the report can be committed while
    the data stays local.
    """
    m = _manifest(car)
    ecu = m["devices"].get("ecu")
    if not ecu:
        raise SystemExit(f"cars/{car.name} has no ecu device in car.json")
    if ecu.get("format") != "motec_e35":
        raise SystemExit(
            f"log-vs-tune comparison exists for the M800 (.e35) only today — "
            f"{car.name}'s ecu is {ecu.get('format') or 'unparsed'}. The "
            f"comparison layer dispatches by format like everything else; a "
            f"new ECU costs its own correction tool.")

    cat = _catalog(car)
    if not cat["logs"]:
        raise SystemExit(f"no logs cataloged for {car.name} — "
                         f"python garage.py add-log {car.name} <log>")
    if log_names:
        entries = []
        for n in log_names:
            e = next((e for e in cat["logs"] if e["file"] == n), None)
            if not e:
                known = ", ".join(e["file"] for e in cat["logs"])
                raise SystemExit(f"{n!r} is not in the catalog. Cataloged: {known}")
            entries.append(e)
    else:
        entries = [cat["logs"][-1]]

    paths = []
    for e in entries:
        p = car / "logs" / e["file"]
        if not p.is_file():
            raise SystemExit(
                f"logs/{e['file']} is cataloged but not on this machine — run "
                f"data stays local. Copy the file into cars/{car.name}/logs/ "
                f"(sha256 {e['sha256'][:12]}… per the catalog).")
        if _sha256(p) != e["sha256"]:
            raise SystemExit(f"logs/{e['file']} does not match its cataloged "
                             f"hash — the file changed, or it is a different "
                             f"session under the same name.")
        paths.append(p)

    tune = car / "source" / ecu["file"]
    if not tune.is_file():
        raise SystemExit(f"car.json names an ECU file that is not there: {tune}")

    # The correction tool is format-level in its inputs (any .e35 + .ld), and
    # its QRW-era change markers are the Z4's own; for a second M800 car they
    # would mark against the wrong ancestor. One car with an M800 today.
    r = subprocess.run(
        [PY, str(ROOT / "cars/z4/tools/fuel_correction.py"), str(tune),
         *map(str, paths), "--min-n", str(min_n)],
        cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"fuel_correction failed ({r.returncode}):\n{r.stderr}")

    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", paths[0].stem).strip("_")
    report = car / "docs" / f"fuel-correction-{stem}.md"
    lines = [f"# Fuel correction — {m['car']}", "",
             f"Log{'s' if len(entries) > 1 else ''} against the tune the car "
             f"runs, by `cars/z4/tools/fuel_correction.py` via `garage.py "
             f"compare`. Regenerate rather than edit; same inputs, same report.", "",
             f"Tune: `{ecu['file']}` — sha256 `{_sha256(tune)[:16]}…`", ""]
    for e in entries:
        lines.append(f"Log: `{e['file']}` ({e['date']} {e['time']}, "
                     f"{e['channels']} channels, {e['duration_s']} s) — "
                     f"sha256 `{e['sha256'][:16]}…`")
    lines += ["", "The tool restates its own assumptions below — the load-axis "
              "assumption in particular is the report's biggest caveat.", "",
              "```", r.stdout.rstrip(), "```", ""]
    report.write_text(chr(10).join(lines), encoding="utf-8", newline="\n")
    return report


def cmd_add_log(car, src):
    e = add_log(car, src)
    print(f"cataloged logs/{e['file']}  ({e['date']} {e['time']}, "
          f"{e['channels']} channels, {e['duration_s']} s, "
          f"{e['size']:,} bytes)")
    warn = log_name_warning(car.name, e["file"])
    if warn:
        print(warn)
    print(f"the data stays local; logs/index.json travels — commit that")


def cmd_compare(car, log_names, min_n):
    report = compare_logs(car, log_names or None, min_n)
    print(f"wrote {report.relative_to(ROOT)}")
    print("commit it deliberately if it says something worth keeping"
          + (" — the next build renders it to docs/html"
             if (car / "docs" / "html").exists() else ""))


# ------------------------------------------------------------ diff + publish
# The diff tools are format-level in their inputs (two archives, two tunes)
# even though each lives in the car folder whose work produced it.
DIFF_TOOLS = {
    "aim_zconf": "cars/m3/tools/aim_diff.py",
    "motec_e35": "cars/z4/tools/diff_e35.py",
}


def diff_argv(car, src):
    """The right diff tool for a fresh export, against the car's tracked file
    of the same format. Returns (argv, role) — the caller runs it."""
    sys.path.insert(0, str(ROOT))
    import parsers

    src = pathlib.Path(src)
    if not src.is_file():
        raise SystemExit(f"no such file: {src}")
    fmt = parsers.detect(src)
    if fmt not in DIFF_TOOLS:
        raise SystemExit(
            f"diff reads {', '.join(sorted(x for f in DIFF_TOOLS for x in parsers.REGISTRY[f]['ext']))} "
            f"today — {src.name} is {fmt or 'not a format the garage reads'}. "
            f"A new format's diff costs its own tool.")
    m = _manifest(car)
    matches = [(r, d) for r, d in m["devices"].items() if d.get("format") == fmt]
    if not matches:
        raise SystemExit(f"no device in cars/{car.name} uses "
                         f"{parsers.REGISTRY[fmt]['label']} — nothing to diff against")
    if len(matches) > 1:
        raise SystemExit(f"cars/{car.name} has several {fmt} devices "
                         f"({', '.join(r for r, _ in matches)}) — this command "
                         f"cannot guess which; diff by hand with "
                         f"{DIFF_TOOLS[fmt]}")
    role, dev = matches[0]
    tracked = car / "source" / dev["file"]
    if not tracked.is_file():
        raise SystemExit(f"car.json names a file that is not there: {tracked}")
    return [PY, str(ROOT / DIFF_TOOLS[fmt]), str(tracked), str(src)], role


def cmd_diff(car, src):
    argv, role = diff_argv(car, src)
    print(f"tracked {role} configuration vs {pathlib.Path(src).name}:", flush=True)
    r = subprocess.run(argv, cwd=ROOT)
    if r.returncode:
        raise SystemExit(r.returncode)


# What gets published: the pages, laid out exactly as in the repo so every
# link keeps working, and nothing else. Each staged file is a byte-identical
# copy of a committed one — a published page can be verified against the repo
# by hash. Sources, data, parsers, logs: none of it leaves.
SITE_PATTERNS = ("index.html", "cars/*/schematic/*.html", "cars/*/ecu/*.html",
                 "cars/*/docs/*.html", "cars/*/docs/html/*.html")

# Files that belong to the SITE rather than to this build, and so must survive
# a restage: the repo itself, its line-ending rules, and the two files GitHub
# Pages reads (CNAME is a custom domain — deleting it takes the site off that
# domain, which is not something a rebuild should ever do).
SITE_KEEP = {".git", ".gitattributes", ".nojekyll", "CNAME", "LICENSE",
             "README.md"}


def stage_site(dest):
    """Copy the publishable pages into dest, preserving layout, and stamp
    VERSION with the commit they came from. Clears stale pages first, so a
    page deleted here disappears there — but never touches SITE_KEEP."""
    dest = pathlib.Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for p in dest.iterdir():
        if p.name in SITE_KEEP:
            continue
        shutil.rmtree(p) if p.is_dir() else p.unlink()

    staged = []
    for pat in SITE_PATTERNS:
        for f in sorted(ROOT.glob(pat)):
            rel = f.relative_to(ROOT)
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dest / rel)
            staged.append(rel)

    head = git_lines("rev-parse", "HEAD")
    when = git_lines("show", "-s", "--format=%ci", "HEAD")
    (dest / "VERSION").write_text(
        f"garage {head[0] if head else 'unknown'}\n"
        f"committed {when[0] if when else 'unknown'}\n"
        f"{len(staged)} pages. Generated HTML only; sources and run data "
        f"stay in the private repo.\n", encoding="utf-8")
    return staged


#: What the publish gate refuses, and what to do about each. Two sources of
#: forbidden text, one question: does a page about to leave the private repo
#: carry something the repo's own records say must not be published?
LEAK_FIX = {
    "log name":
        "A log's name is not private even though its bytes are: it is printed as "
        "the report's page title, in the report header and on the root index card. "
        "These names do not identify the car, so they most likely identify a "
        "person. Rename the file in logs/, set the 'file' field in logs/index.json "
        "to match (sha256 is unchanged, so nothing else moves), rebuild, commit.",
    "display override":
        "car.json declares a display name for this file so that what is printed "
        "does not carry what the real filename carries, and this is a word the "
        "override removes. Either a renderer is printing the raw filename instead "
        "of asking model.display_name, or a doc writes it out by hand. Fix the "
        "renderer, not the override.",
}


def site_leaks(root=None, cars=None):
    """[(kind, needle, cars, page)] — text a staged page must not carry.

    One scan over the publishable pages, because the two things worth refusing
    are the same question asked of two records:

    - a cataloged log whose filename does not name the car (log_name_warning's
      rule, applied at the boundary rather than at the door, because a log
      cataloged before that check existed walks straight past it), and
    - a word a `display` override removes (display, display_files, or a
      display_names label for a name inside a file), which is the override's
      whole reason for existing and holds only while every renderer asks
      model.display_name / model.relabel.

    Both needles are DERIVED, from the catalogs and the manifests. No list of
    anyone's name is stored anywhere to protect them, which is the point: a
    check that had to be fed people's names would be maintained by whoever is
    most likely to forget and would hold the very data it exists to keep off a
    public site.

    Matching is case-insensitive -- a name is a name however it is capitalised,
    and on this repo that is the difference between catching one occurrence and
    catching twenty. Override words shorter than three characters are not
    enforced: "a" is on every page ever written, and a gate that fires
    constantly gets switched off.
    """
    root = pathlib.Path(root) if root else ROOT
    words = lambda t: set(re.findall(r"[A-Za-z0-9]+", t.lower()))

    # needle -> (kind, the cars whose records forbid it). Collected first so the
    # pages are read once, and so one page carrying one needle is one finding
    # rather than one per car that happens to forbid the same text.
    # key is the lowercased needle; the value carries how to report it. The
    # stem alone, not the whole filename: any page printing the filename
    # contains the stem, so one needle catches both and reports once.
    forbidden = {}
    for car in (cars if cars is not None else discover_cars()):
        for e in _catalog(car)["logs"]:
            if log_name_warning(car.name, e["file"]):
                stem = pathlib.Path(e["file"]).stem
                forbidden.setdefault(stem.lower(),
                                     ["log name", set(), stem])[1].add(car.name)
        for dev in (_manifest(car).get("devices") or {}).values():
            pairs = []
            if dev.get("file") and dev.get("display"):
                pairs.append((dev["file"], dev["display"]))
            pairs += list((dev.get("display_files") or {}).items())
            # Names that live INSIDE a file (a dash stream credited to a
            # person, a configuration titled after its owner): model.relabel
            # replaces them on the page, so the same rule must hold here, or
            # a renderer that skips relabel publishes the name unnoticed.
            pairs += list((dev.get("display_names") or {}).items())
            for raw, shown in pairs:
                for w in words(raw) - words(shown):
                    if len(w) >= 3:
                        forbidden.setdefault(w, ["display override",
                                                 set(), w])[1].add(car.name)
    if not forbidden:
        return []

    out = []
    for pat in SITE_PATTERNS:
        for f in sorted(root.glob(pat)):
            low = f.read_text(encoding="utf-8", errors="replace").lower()
            for needle in sorted(forbidden):
                kind, who, shown_as = forbidden[needle]
                # A filename is matched whole and literally; an override word is
                # matched on word boundaries, so "personal" is not "person".
                hit = (needle in low if kind == "log name"
                       else re.search(rf"\b{re.escape(needle)}\b", low))
                if hit:
                    out.append((kind, shown_as, ",".join(sorted(who)),
                                f.relative_to(root)))
    return out


def cmd_publish(to=None):
    dirt = sorted(l for l in porcelain() if not l.startswith("??"))
    if dirt:
        raise SystemExit("publish refuses a dirty tree — commit or stash first:"
                         + chr(10) + chr(10).join("  " + l for l in dirt))
    print("-- checking nothing private reaches the site", flush=True)
    leaks = site_leaks()
    if leaks:
        msg = ["publish refuses: a page would publish something it should not."]
        for kind in sorted({k for k, _, _, _ in leaks}):
            msg.append("")
            msg.append(f"{kind}:")
            for _, needle, who, page in [l for l in leaks if l[0] == kind]:
                msg.append(f"  {needle!r} ({who}) in {page}")
            msg.append("  " + LEAK_FIX[kind])
        raise SystemExit(chr(10).join(msg))

    print("-- proving the tree rebuilds clean", flush=True)
    cmd_build(discover_cars(), check=True)

    dest = pathlib.Path(to) if to else ROOT / "site"
    staged = stage_site(dest)
    print(f"staged {len(staged)} pages -> {dest}")

    if (dest / ".git").exists():
        head = (git_lines("rev-parse", "--short", "HEAD") or ["?"])[0]
        for args in (["add", "-A"], ["commit", "-m", f"publish {head}"]):
            r = subprocess.run(["git", "-C", str(dest), *args],
                              capture_output=True, text=True)
            if r.returncode and "nothing to commit" not in r.stdout + r.stderr:
                raise SystemExit(f"git {' '.join(args)} in {dest} failed:\n{r.stderr}")
        r = subprocess.run(["git", "-C", str(dest), "push"],
                          capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(f"push failed:\n{r.stderr}")
        print(f"pushed publish {head}")
    else:
        print("site/ is not a git repo — one-time setup:")
        print("  create a PUBLIC repo (e.g. github.com/<you>/garage-site),")
        print("  git init site && git -C site remote add origin <url>")
        print("then publish again; it will commit and push the pages.")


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


def build_parser():
    """The command line, built but not parsed. Separate from main() so that
    what the arguments ARE can be inspected without running anything — which
    is how test_garage_app.py proves the window's command lines still match
    the flags this file accepts."""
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

    al = sub.add_parser("add-log", help="catalog a log into a car's local "
                        "library (data stays local; the catalog travels)")
    al.add_argument("car", help="car directory name, e.g. z4")
    al.add_argument("file", help="the log, wherever it was downloaded")

    cp = sub.add_parser("compare", help="a car's run data against the tune it "
                        "runs; writes a hash-stamped report into docs/")
    cp.add_argument("car", help="car directory name, e.g. z4")
    cp.add_argument("logs", nargs="*", help="cataloged log names "
                    "(default: the most recently cataloged)")
    cp.add_argument("--min-n", type=int, default=25,
                    help="minimum samples per cell (fuel_correction's default)")

    df = sub.add_parser("diff", help="a fresh export against the car's tracked "
                        "config, by the right tool for its format")
    df.add_argument("car", help="car directory name, e.g. z4")
    df.add_argument("file", help="the freshly exported config")

    pb = sub.add_parser("publish", help="stage the generated pages (and push, "
                        "once site/ is a git repo with a remote)")
    pb.add_argument("--to", help="staging directory (default: site/)")

    return ap


def main(argv=None):
    a = build_parser().parse_args(argv)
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
    elif a.cmd == "add-log":
        cmd_add_log(car_dir(a.car), a.file)
    elif a.cmd == "compare":
        cmd_compare(car_dir(a.car), a.logs, a.min_n)
    elif a.cmd == "diff":
        cmd_diff(car_dir(a.car), a.file)
    elif a.cmd == "publish":
        cmd_publish(a.to)


if __name__ == "__main__":
    main()
