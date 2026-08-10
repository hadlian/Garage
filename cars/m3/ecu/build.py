#!/usr/bin/env python3
"""Ravin M3 — ECU resource map.

Renders ecu/resources.json as a page you can work from.

    python3 cars/m3/ecu/build.py
    python3 cars/m3/ecu/build.py --date "14 Sep 2026"

This is a worksheet, not a report. Every assignment in it is currently empty
(the firmware identity beside it is parsed and populated), and
that is the point: it lays the 85 physical resources beside the harness pin that
carries each one, and the 333 assignable functions beside the space where their
binding goes, so reading the ECU is a matter of filling in a page rather than
inventing a format at the car.

It lives in ecu/ rather than schematic/ because it is about what the ECU is
configured to do, and the schematic is only one reader of that. It shares the
house style and nothing else with the pinout builder.
"""
import argparse, collections, datetime, html, json, pathlib, sys

HERE = pathlib.Path(__file__).parent          # cars/m3/ecu/
CAR = HERE.parent                             # cars/m3/
ROOT = HERE.parents[2]                        # the repo root
sys.path.insert(0, str(ROOT))
from render.page import document
from render.style import stylesheet
from parsers import motec_m1pkg

LEGEND_LIGHT = "--c-in:#2a78d6;--c-out:#c0492b;--c-none:#898781;"
LEGEND_DARK = "--c-in:#3987e5;--c-out:#e0704f;--c-none:#9a998f;"

EXTRA_CSS = """
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:16px}
.grp{background:var(--s1);border:1px solid var(--bd);border-radius:8px;overflow:hidden;
break-inside:avoid;margin-bottom:16px}
.grp>b{display:block;padding:9px 14px;border-bottom:1px solid var(--gl);font-size:13px}
.grp>b span{float:right;font-weight:400;color:var(--tm);font-size:11.5px}
.row{display:grid;grid-template-columns:minmax(0,1fr) 128px;gap:10px;padding:4px 14px;
font-size:12.5px;border-bottom:1px solid var(--gl)}
.row:last-child{border-bottom:0}
.row .b{color:var(--tm);text-align:right;font-size:11.5px}
.row.set .b{color:var(--good);font-weight:600}
.pinref{display:grid;grid-template-columns:46px minmax(0,1fr) minmax(0,1fr) 118px;gap:10px;
padding:4px 14px;font-size:12.5px;border-bottom:1px solid var(--gl)}
.pinref:last-child{border-bottom:0}
.pinref .p{font-variant-numeric:tabular-nums;color:var(--tm)}
.pinref .d{font-weight:600}
.pinref .h{color:var(--ts)}
.pinref .a{color:var(--tm);text-align:right;font-size:11.5px}
.bar{height:6px;background:var(--gl);border-radius:3px;overflow:hidden;margin:6px 0 18px}
.bar i{display:block;height:100%;background:var(--good)}
"""


def esc(s):
    return html.escape(str(s or ""))


def load():
    car = json.loads((CAR / "car.json").read_text(encoding="utf-8"))
    ecu = json.loads((HERE / "resources.json").read_text(encoding="utf-8"))
    m150 = json.loads((CAR / car["devices"]["harness"]["data"]).read_text(encoding="utf-8"))
    fw_key = (ecu.get("functions") or {}).get("from")
    fw = {}
    if fw_key:
        firmwares = json.loads((ROOT / "formats" / "m1_io_resources.json")
                               .read_text(encoding="utf-8"))["firmwares"]
        fw = firmwares.get(fw_key)
        if fw is None:
            raise SystemExit(f"ecu/resources.json names firmware {fw_key!r}, which "
                             f"formats/m1_io_resources.json does not describe")
        # The same check the schematic applies. A page that renders a parameter
        # the firmware does not have is worse than one that refuses to build.
        bad = motec_m1pkg.check_bindings(ecu["functions"]["bound"], fw["parameters"])
        if bad:
            raise SystemExit(f"ecu/resources.json disagrees with the {fw_key} parameter "
                             f"list: " + "; ".join(bad) +
                             ". Regenerate with parsers/motec_m1pkg.py --resources.")
    return car, ecu, m150, fw_key, fw


def build(date_str=None, out=None):
    car, ecu, m150, fw_key, fw = load()
    date_str = date_str or datetime.date.today().strftime("%d %b %Y").lstrip("0")

    # Which harness pin carries each physical resource. This is what makes the
    # page worth printing: you are reading the ECU, but the thing you check
    # against is the loom, and it is on the same row.
    pins = {p["resource"]: (c["id"], p["pin"], p.get("designation", ""),
                            (p.get("function") or "").strip())
            for c in m150["connectors"] for p in c["pins"] if p.get("resource")}

    assign = ecu.get("assignments") or {}
    bound = (ecu.get("functions") or {}).get("bound") or {}
    n_assigned = sum(1 for v in assign.values() if str(v).strip())
    n_bound = sum(1 for v in bound.values() if str(v).strip())

    groups = collections.OrderedDict()
    for name in sorted(bound):
        groups.setdefault(name.split(".")[0], []).append(name)

    def bar(done, total):
        pct = (100 * done // total) if total else 0
        return (f'<div class="bar"><i style="width:{pct}%"></i></div>')

    fn_html = ""
    for g, names in groups.items():
        done = sum(1 for n in names if str(bound.get(n, "")).strip())
        rows = "".join(
            f'<div class="row{" set" if str(bound.get(n, "")).strip() else ""}">'
            f'<span>{esc(n.split(".", 1)[1] if "." in n else n)}</span>'
            f'<span class="b">{esc(bound.get(n)) or "&mdash;"}</span></div>'
            for n in names)
        fn_html += (f'<div class="grp"><b>{esc(g)}'
                    f'<span>{done}/{len(names)}</span></b>{rows}</div>')

    res_rows = ""
    for r in sorted(assign, key=lambda r: (pins.get(r, ("", 0))[0], pins.get(r, ("", 0))[1])):
        conn, pin, desig, fn = pins.get(r, ("", 0, "", ""))
        res_rows += (f'<div class="pinref">'
                     f'<span class="p">{esc(conn)}{pin:02d}</span>'
                     f'<span class="d">{esc(desig)}</span>'
                     f'<span class="h">{esc(fn) or "<span class=none>not wired</span>"}</span>'
                     f'<span class="a">{esc(assign.get(r)) or "&mdash;"}</span></div>')

    fwline = ""
    if fw_key:
        fwline = (f'{esc(fw.get("hardware"))} &middot; {esc(fw_key)} &middot; '
                  f'{esc(fw.get("count"))} assignable parameters')

    body = f"""
<h1>Ravin M3 &mdash; ECU resource map</h1>
<p class="sub">{fwline}</p>
<p class="meta">From <code>ecu/resources.json</code>; parameter list from
<code>formats/m1_io_resources.json</code> &middot; Generated {esc(date_str)}</p>

<div class="note w"><b>This is a worksheet, and it is empty.</b>
{n_bound} of {len(bound)} functions are bound and {n_assigned} of {len(assign)} resources
are assigned. Neither can be recovered from any file on this car: the M1 package holds the
parameter list and an encrypted calibration, so the values have to be read off the ECU over
Ethernet with M1 Tune. Fill either side &mdash; they are the two directions of one map, and
the functions are the side M1 Tune shows you.</div>

<h2>Assignable functions &mdash; {n_bound} of {len(bound)} bound</h2>
{bar(n_bound, len(bound))}
<div class="note i">Every IO parameter this firmware exposes, grouped. The list is
<b>firmware</b> knowledge, not this car's &mdash; every M150 running
{esc(fw_key)} exposes the same {esc(fw.get("count"))}, which is why it lives once in
<code>formats/</code>. Put the physical resource each is bound to against it, or leave it
empty for Not in Use. Empty is meaningful here: it is the difference between a function
nobody has wired and one you have not got to yet, so finish the page rather than stopping
at the interesting rows.</div>
<div class="cols">{fn_html}</div>

<h2>Physical resources &mdash; {n_assigned} of {len(assign)} assigned</h2>
{bar(n_assigned, len(assign))}
<div class="note i">The other direction, and the one the pinout schematic joins onto. Each
row is an M1-assignable resource, the harness pin that carries it, and what the loom
drawing says is on that pin. When the right-hand column is filled in, the schematic gains
its ECU column and reports every pin that is wired but unassigned, or assigned with no
wire.</div>
<div class="grp"><b>M150 &mdash; harness pin &middot; designation &middot; harness function
<span>ECU assignment</span></b>{res_rows}</div>

<footer>Generated by <code>cars/m3/ecu/build.py</code> from
<code>ecu/resources.json</code>. Never hand-edit this file &mdash; edit the JSON and
rebuild. The pinout schematic is a separate page built from the same data plus the harness
and PDM.</footer>
"""
    css = stylesheet(LEGEND_LIGHT, LEGEND_DARK, EXTRA_CSS)
    doc = document("Ravin M3 — ECU resource map", css, body)
    out = pathlib.Path(out or (HERE / "resources.html"))
    out.write_text(doc, encoding="utf-8", newline="\n")
    print(f"wrote {out}  ({len(bound)} functions, {len(assign)} resources, "
          f"{n_bound} bound, {n_assigned} assigned)")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Render the M3 ECU resource map.")
    ap.add_argument("--out", help="output HTML path")
    ap.add_argument("--date", help='date stamp, e.g. "14 Sep 2026"')
    a = ap.parse_args()
    build(a.date, a.out)
