#!/usr/bin/env python3
"""The garage's front page: every car, its pages, its data, its state.

    python3 render/index.py                  # -> index.html at the repo root
    python3 render/index.py --date "14 Sep 2026"

The library view. One card per car: the devices car.json declares, links to
every page the car has on disk, what run data is cataloged, and the last
flashed tag. garage.py build regenerates it after every build, so it cannot
drift from the cars — everything on it is read from the repo at build time,
nothing is registered by hand.

Two deliberate exclusions keep it deterministic enough to commit:

- No per-car git log. A "last worked on" line would change with every commit
  touching cars/, making every commit dirty the index. Flash TAGS are
  included — they are rare, deliberate acts, and recording one alongside the
  index it changes is exactly the commit discipline CONVENTIONS asks for.
- No run data. The logs line comes from the tracked catalog, never from the
  local files — two clones with different local data build the same page.
"""
import argparse
import datetime
import html
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))

import model
import parsers
from render.page import document
from render.style import stylesheet

DATE_RE = re.compile(r"[Gg]enerated (\d{1,2} \w{3} \d{4})")


def esc(s):
    # 0 is a value, not an absence. This collapsed every falsy value to ""
    # until 24 Aug 2026, which rendered a CAN start bit of 0 — the first
    # field of every frame — as an empty cell. None and False still blank.
    return "" if s is None or s is False else html.escape(str(s))


EXTRA_CSS = """
table{width:100%;border-collapse:collapse;background:var(--s1);border:1px solid var(--bd);
border-radius:8px;overflow:hidden;font-size:12.5px;margin:0 0 12px}
.car{background:var(--s1);border:1px solid var(--bd);border-radius:8px;padding:16px 18px;margin:0 0 20px}
.car h2{margin:0 0 2px;border:0;padding:0;font-size:17px}
.links{margin:10px 0 12px;display:flex;flex-wrap:wrap;gap:8px}
.links a{display:inline-block;background:var(--pg);border:1px solid var(--bd);border-radius:6px;
padding:5px 11px;font-size:12.5px;text-decoration:none;color:var(--tp);font-weight:600}
.links a:hover{border-color:var(--tm)}
.state{color:var(--tm);font-size:12px;margin:0}
"""

# Friendly names for the pages a car can hold, by where they sit. Everything
# else (a committed audit, a compare report rendered to html) is labelled by
# its own file name — discovered, not registered.
PAGE_LABELS = (
    ("schematic/*.html", "schematic"),
    ("ecu/*.html", "ECU resources"),
    ("docs/html/index.html", "docs"),
)


def car_pages(car):
    seen, out = set(), []
    for pat, label in PAGE_LABELS:
        for f in sorted(car.glob(pat)):
            seen.add(f)
            out.append((label, f))
    for f in sorted(car.glob("docs/*.html")):
        if f not in seen:
            out.append((f.stem, f))
    return out


def flashed_tag(car_id):
    """The latest <car>-* tag, or ''. Tolerates a missing git — the page must
    still build from a bare export of the tree."""
    try:
        r = subprocess.run(["git", "tag", "-l", f"{car_id}-*",
                            "--sort=creatordate"],
                           cwd=ROOT, capture_output=True, text=True)
        tags = [l for l in r.stdout.splitlines() if l.strip()]
        return tags[-1] if tags else ""
    except OSError:
        return ""


def car_card(car):
    m = json.loads((car / "car.json").read_text(encoding="utf-8"))
    rows = []
    for role, dev in m["devices"].items():
        fmt = dev.get("format")
        if fmt is None:
            kind = "not parseable — hand-entered facts"
        elif fmt in parsers.REGISTRY:
            kind = parsers.REGISTRY[fmt]["label"]
        else:
            kind = f"{fmt} — no parser"
        rows.append(f"<tr><td>{esc(role)}</td><td>{esc(dev.get('device'))}</td>"
                    f"<td>{esc(kind)}</td><td><code>"
                    f"{esc(model.display_name(m['devices'], dev['file']))}</code></td>"
                    f"<td>{esc(dev.get('reflects'))}</td></tr>")

    links = "".join(
        f'<a href="{esc(f.relative_to(ROOT).as_posix())}">{esc(label)}</a>'
        for label, f in car_pages(car))

    idx = car / "logs" / "index.json"
    if idx.exists():
        logs = json.loads(idx.read_text(encoding="utf-8"))["logs"]
        # "latest" has to mean the latest SESSION, not the latest entry. The
        # catalog is in the order logs were ADDED, and e46-canada's two arrived
        # out of order — the 09:21 session was cataloged after the 09:41 one —
        # so reading the end of the list put the earlier run on this page under
        # the word "latest". gps_utc is the only instant comparable across
        # entries and formats; where every entry carries one, sort by it, and
        # where they do not, say what the order actually is rather than implying
        # one the catalog does not have.
        stamped = [e for e in logs if e.get("gps_utc")]
        if logs and len(stamped) == len(logs):
            last, word = max(logs, key=lambda e: e["gps_utc"]), "latest"
        else:
            last, word = (logs[-1] if logs else None), "most recently cataloged"
        logline = (f"{len(logs)} log(s) cataloged, {word} {esc(last['file'])} "
                   f"({esc(last['date'])})" if last else "catalog empty")
    else:
        logline = "no run data cataloged"
    tag = flashed_tag(car.name)
    state = (f"run data: {logline} · flashed: "
             + (f"<code>{esc(tag)}</code>" if tag
                else "nothing recorded — no " + esc(car.name) + "-* tag"))

    return (f'<div class="car"><h2>{esc(m["car"])}</h2>'
            f'<p class="state">cars/{esc(car.name)}</p>'
            f'<div class="links">{links}</div>'
            f'<table><thead><tr><th>Role</th><th>Device</th><th>Format</th>'
            f'<th>File</th><th>Reflects</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>'
            f'<p class="state">{state}</p></div>')


def build_index(date_str=None, out=None):
    out = pathlib.Path(out or (ROOT / "index.html"))
    if not date_str and out.exists():
        m = DATE_RE.search(out.read_text(encoding="utf-8", errors="replace"))
        date_str = m.group(1) if m else None
    date_str = date_str or datetime.date.today().strftime("%d %b %Y").lstrip("0")

    cars = sorted((p.parent for p in (ROOT / "cars").glob("*/car.json")),
                  key=lambda p: p.name)
    body = ['<h1>The garage</h1>',
            f'<p class="sub">{len(cars)} cars, documented by reading the '
            f'devices in them</p>',
            f'<p class="meta">Everything below is read from the repo at build '
            f'time — car.json, the tracked log catalogs, the pages on disk, '
            f'the flash tags. Generated {esc(date_str)}</p>']
    body += [car_card(c) for c in cars]
    body.append('<footer>Built by <code>render/index.py</code>, rerun by every '
                '<code>garage.py build</code>. Run data stays local; these '
                'pages and the catalogs are what travel.</footer>')

    doc = document("The garage", stylesheet("", "", EXTRA_CSS), chr(10).join(body))
    out.write_text(doc, encoding="utf-8", newline="\n")
    print(f"wrote {out}  ({len(cars)} cars)")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Build the garage's front page.")
    ap.add_argument("--out", help="output HTML path")
    ap.add_argument("--date", help='date stamp, e.g. "14 Sep 2026"')
    a = ap.parse_args()
    build_index(a.date, a.out)
