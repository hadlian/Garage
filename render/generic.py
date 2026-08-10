#!/usr/bin/env python3
"""The garage's default page: any car, rendered from what its parsers read.

    python3 render/generic.py cars/<car>
    python3 render/generic.py cars/<car> --out foo.html --date "14 Sep 2026"

This is what "add a car and the pipeline documents it" means, and only this:
for every device car.json declares whose format the registry knows, parse it
and draw the sections that format's adapter emits. A device with no format
(the M3's harness PDF) is named as hand-entered; a device with a format
nothing has parsed is named as unread, with what reading one costs. Nothing
is silently skipped — a page that renders fine while missing whole sections
is the failure mode the existing builders were built to refuse.

The M3 and Z4 keep their bespoke builders; those pages carry car-specific
layout this one deliberately does not attempt. A new car starts here and
earns a bespoke build.py when it needs one.
"""
import argparse
import datetime
import html
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))

import parsers
import sections as sections_pkg
from render.page import document
from render.style import stylesheet


def esc(s):
    return html.escape(str(s or ""))


# The house components this page uses beyond the shared base: bordered tables,
# the label/value card grid, and the three confidence words in their semantic
# colours — the same meaning they carry on every other page.
EXTRA_CSS = """
table{width:100%;border-collapse:collapse;background:var(--s1);border:1px solid var(--bd);
border-radius:8px;overflow:hidden;font-size:12.5px;margin:0 0 16px}
.kp{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:8px;margin:0 0 16px}
.k{background:var(--s1);border:1px solid var(--bd);border-radius:6px;padding:8px 11px;font-size:12.5px}
.k b{display:block;font-size:11px;color:var(--tm);font-weight:600}
h3{font-size:13.5px;margin:20px 0 8px;color:var(--tp)}
.devmeta{color:var(--tm);font-size:12px;margin:-8px 0 14px}
.dot{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:7px;
vertical-align:-1px}
td.st-confirmed,.st-confirmed{color:var(--good)}
td.st-probable,.st-probable{color:var(--warn)}
td.st-candidate,.st-candidate{color:var(--crit)}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;padding:10px 14px;background:var(--s1);
border:1px solid var(--bd);border-radius:8px;font-size:12px;margin:0 0 16px}
.legend b{font-weight:600}
.legend span{color:var(--ts)}
"""

STATUSES = ("confirmed", "probable", "candidate")

# The signal palette behind the --c-<class> variables the section vocabulary
# names — same classes, labels and colours as the Z4 schematic's legends
# (cars/z4/schematic/build.py LEGEND / DASH_LEGEND), so an output reads the
# same colour on both pages. The classes come from the parsers; which of them
# a page explains is the sections' business, via the legend kind.
PALETTE = {
    "eng":   ("#c0492b", "#e0704f"),
    "fuel":  ("#b8860b", "#e0ab2b"),
    "abs":   ("#2f6fa8", "#5fa0d8"),
    "light": ("#7a5aa8", "#a98ad8"),
    "cab":   ("#2f8a68", "#4fbf94"),
    "in":    ("#6b6a63", "#9a998f"),
    "din":   ("#2f6fa8", "#5fa0d8"),
    "dspd":  ("#2f8a68", "#4fbf94"),
    "dout":  ("#c0492b", "#e0704f"),
}
SIG_LIGHT = "".join(f"--c-{k}:{v[0]};" for k, v in PALETTE.items())
SIG_DARK = "".join(f"--c-{k}:{v[1]};" for k, v in PALETTE.items())

# The three confidence words, in the same semantic colours they carry on every
# page, with the meanings the offset maps define — see e.g. formats/
# e35_map.json status_meaning. The legend renders once, at the top, because a
# status column whose colours go unexplained is a code the reader has to crack.
LEGEND = (
    ("confirmed", "proven by a controlled edit or an anchor"),
    ("probable", "location solid, meaning inferred"),
    ("candidate", "located, not proven"),
)


def status_legend():
    items = "".join(f'<span><b class="st-{k}">{k}</b> — {esc(v)}</span>'
                    for k, v in LEGEND)
    return f'<div class="legend">{items}</div>'


def _td(v):
    if isinstance(v, tuple):   # (text, class): a swatch in the class's colour
        text, key = v
        return (f'<td><i class="dot" style="background:var(--c-{esc(key)})">'
                f'</i>{esc(text)}</td>')
    cls = f' class="st-{v}"' if v in STATUSES else ""
    return f"<td{cls}>{esc(v)}</td>"


def _render(sec):
    if sec["kind"] == "note":
        tone = " w" if sec.get("tone") == "w" else ""
        return f'<div class="note{tone}">{esc(sec["text"])}</div>'
    if sec["kind"] == "legend":
        items = "".join(
            f'<span class="lg"><i style="background:var(--c-{esc(k)})"></i>'
            f'{esc(l)}</span>' for k, l in sec["items"])
        body = f'<h3>{esc(sec["title"])}</h3><div class="legend">{items}</div>'
        if sec.get("note"):
            body += f'<div class="note w">{esc(sec["note"])}</div>'
        return body
    if sec["kind"] == "kv":
        cards = "".join(f'<div class="k"><b>{esc(l)}</b>{esc(v)}</div>'
                        for l, v in sec["items"])
        body = f'<h3>{esc(sec["title"])}</h3><div class="kp">{cards}</div>'
    else:
        th = "".join(f"<th>{esc(h)}</th>" for h in sec["headers"])
        tr = "".join("<tr>" + "".join(_td(v) for v in r) + "</tr>"
                     for r in sec["rows"])
        body = (f'<h3>{esc(sec["title"])} <span class="devmeta">'
                f'({len(sec["rows"])})</span></h3>'
                f"<table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>")
    if sec.get("note"):
        body += f'<div class="note w">{esc(sec["note"])}</div>'
    return body


def device_block(role, dev, car_dir):
    """One device's heading, its car.json facts, and its sections."""
    f = car_dir / "source" / dev["file"]
    fmt = dev.get("format")
    head = (f'<h2>{esc(role)} — {esc(dev.get("device") or dev["file"])}</h2>'
            f'<p class="devmeta"><code>{esc(dev["file"])}</code>'
            + (f' · {esc(parsers.REGISTRY[fmt]["label"])}' if fmt in parsers.REGISTRY else "")
            + (f' · reflects {esc(dev["reflects"])}' if dev.get("reflects") else "")
            + (f' · origin {esc(dev["origin"])}' if dev.get("origin") else "") + "</p>")
    parts = [head]
    if dev.get("note"):
        parts.append(f'<div class="note">{esc(dev["note"])}</div>')

    if fmt is None:
        data = f' Its facts are hand-entered in <code>{esc(dev["data"])}</code>.' \
            if dev.get("data") else ""
        parts.append(f'<div class="note w">Not parseable — <code>{esc(dev["file"])}</code> '
                     f'carries facts no config export records, typed by a human and '
                     f'checked only against that document.{data} A bespoke builder is '
                     f'what renders them; this page shows only what parses.</div>')
        return parts

    if fmt not in parsers.REGISTRY:
        known = ", ".join(sorted(x for e in parsers.REGISTRY.values() for x in e["ext"]))
        parts.append(f'<div class="note">No parser reads <b>{esc(fmt)}</b>. The garage '
                     f'reads: {esc(known)}. A structured format (XML, zip) costs an '
                     f'afternoon; an opaque binary costs controlled edits — change one '
                     f'setting in the vendor tool, save under a new name, diff — '
                     f'whoever made it. See formats/README.md.</div>')
        return parts

    if parsers.sniff(f, fmt) is False:
        parts.append(f'<div class="note">The bytes of <code>{esc(f.name)}</code> do not '
                     f'look like {esc(parsers.REGISTRY[fmt]["label"])} — the extension '
                     f'or the manifest may be lying. Parsed anyway; treat with care.</div>')

    parsed = parsers.parse(f, fmt=fmt, car_dir=car_dir, device=dev)
    secs = sections_pkg.device_sections(fmt, f, parsed, dev)
    parts.extend(_render(s) for s in secs)
    return parts


def build_default(car_dir, date_str=None, out=None):
    car_dir = pathlib.Path(car_dir).resolve()
    car = json.loads((car_dir / "car.json").read_text(encoding="utf-8"))
    devices = car["devices"]
    missing = [f'{k}: source/{v["file"]}' for k, v in devices.items()
               if not (car_dir / "source" / v["file"]).exists()]
    if missing:
        raise SystemExit("car.json names files that do not exist:" + chr(10) +
                         chr(10).join("  " + m for m in missing))
    date_str = date_str or datetime.date.today().strftime("%d %b %Y").lstrip("0")

    body = [f'<h1>{esc(car["car"])} — devices as configured</h1>',
            f'<p class="sub">' + " · ".join(
                esc(v.get("device") or k) for k, v in devices.items()) + "</p>",
            f'<p class="meta">The garage\'s default page — every parseable device, '
            f'rendered from its export with no car-specific layout · '
            f'Generated {esc(date_str)}</p>',
            status_legend()]
    if car.get("not_established"):
        body.append(f'<div class="note w"><b>Not established:</b> '
                    f'{esc(car["not_established"])}</div>')

    n_secs = 0
    for role, dev in devices.items():
        parts = device_block(role, dev, car_dir)
        n_secs += len(parts) - 1
        body.extend(parts)

    body.append('<footer>Built by <code>render/generic.py</code> from '
                '<code>car.json</code> and the files it names, through '
                '<code>parsers/</code> and <code>sections/</code>. A car earns a '
                'bespoke builder when it needs one; until then this page is what '
                'its exports say.</footer>')

    doc = document(f'{esc(car["car"])} — garage default page',
                   stylesheet(SIG_LIGHT, SIG_DARK, EXTRA_CSS), chr(10).join(body))
    out = pathlib.Path(out or (car_dir / "schematic" /
                               f"{car_dir.name}_schematic.html"))
    out.parent.mkdir(exist_ok=True)
    out.write_text(doc, encoding="utf-8", newline="\n")
    print(f"wrote {out}  ({len(devices)} devices, {n_secs} blocks)")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Build the default page for any car.")
    ap.add_argument("car", help="the car's directory, e.g. cars/z4")
    ap.add_argument("--out", help="output HTML path")
    ap.add_argument("--date", help='date stamp, e.g. "14 Sep 2026"')
    a = ap.parse_args()
    build_default(a.car, a.date, a.out)
