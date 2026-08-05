#!/usr/bin/env python3
"""
Ravin M3 — compare two AiM configuration archives.

    python3 tools/aim_diff.py old.zconf2 new.zconf2
    python3 tools/aim_diff.py a.zconf2 b.zconf2 --md docs/05-config-diff.md
    python3 tools/aim_diff.py a.zconf2 b.zconf2 --html diff.html --quiet
    python3 tools/aim_diff.py a.zconf2 b.zconf2 --check   # exit 1 if anything differs

The question this answers is "what is on the device that is not in this file",
which the audit can only tell you exists. Export the live configuration from the
PDM next to the tracked one — CONVENTIONS.md says add alongside, never overwrite
— and diff them.

Decoding is entirely parsers/aim_zconf.py's. This module only compares two of its
results, so a trigger that reads "RPM 01 > 50 rpm OR Fuel Pump == ON" in the
audit reads the same here.
"""
import argparse
import datetime
import html as _html
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parents[3]))   # the repo root
from parsers.aim_zconf import parse

# What gets compared, and what a change to it means. Fields not listed are
# ignored — file paths, timestamps and internal UIDs differ on every export.
OUTPUT_FIELDS = [
    ("enabled", "enabled"), ("name", "load"), ("trigger", "trigger"),
    ("limit_a", "current limit A"), ("inductive", "inductive flag"),
    ("inrush", "inrush"), ("ovc_retries", "overcurrent retries"),
    ("soft_start", "soft start"), ("pwm", "PWM"),
]
ALARM_FIELDS = [("label", "name"), ("enabled", "enabled"), ("priority", "priority"),
                ("condition", "condition")]

SHIFT_LISTS = {"ElencoShiftLights": "RPM sequence",
               "ElencoLedPredTime": "predictive-time LEDs",
               "ElencoSLAllBlink": "all-blink"}


def _fmt(v):
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float):
        return f"{v:g}"
    return str(v) if v not in (None, "") else "—"


class Diff:
    def __init__(self):
        self.sections = []

    def section(self, name):
        self.sections.append({"name": name, "rows": []})
        return self.sections[-1]

    @property
    def changes(self):
        return sum(len(s["rows"]) for s in self.sections)


def _row(kind, key, field="", a="", b=""):
    return {"kind": kind, "key": key, "field": field, "a": _fmt(a), "b": _fmt(b)}


def _by(items, keyfn):
    return {keyfn(i): i for i in items}


def _relabel(a_map, b_map, labelfn):
    """Re-key two maps on a shared identifier to a human label.

    Outputs and alarms both carry a stable id underneath a name the engineer can
    change. Keying on the id means a rename is reported as one changed row
    rather than as an addition and a deletion that the reader has to pair up.
    """
    labels = {k: labelfn(a_map.get(k) or b_map[k]) for k in set(a_map) | set(b_map)}
    return ({labels[k]: v for k, v in a_map.items()},
            {labels[k]: v for k, v in b_map.items()})


def _compare_mapped(sec, a_map, b_map, *, fields, label):
    for key in sorted(set(a_map) | set(b_map), key=str):
        x, y = a_map.get(key), b_map.get(key)
        if x is None:
            sec["rows"].append(_row("added", key, label, "—", "present"))
            continue
        if y is None:
            sec["rows"].append(_row("removed", key, label, "present", "—"))
            continue
        for f, name in fields:
            if x.get(f) != y.get(f):
                sec["rows"].append(_row("changed", key, name, x.get(f), y.get(f)))


def compare(a, b):
    """Two parsed configurations in, a structured difference out."""
    d = Diff()

    sec = d.section("Identity")
    for f, name in [("device", "device"), ("config_name", "configuration name"),
                    ("modified", "last modified"), ("last_tx", "last transmitted"),
                    ("channel_count", "channels")]:
        if a.get(f) != b.get(f):
            sec["rows"].append(_row("changed", name, "", a.get(f), b.get(f)))

    sec = d.section("Power outputs")
    _compare_mapped(sec, *_relabel(_by(a["outputs"], lambda o: o["id"]),
                                   _by(b["outputs"], lambda o: o["id"]),
                                   lambda o: f'{o["id"]:02d} {o["name"]}'),
                    fields=OUTPUT_FIELDS, label="output")

    sec = d.section("Alarms")
    key = lambda x: x.get("uid") or f'{x["kind"]}:{x["label"]}'
    _compare_mapped(sec, *_relabel(_by(a["alarms"], key), _by(b["alarms"], key),
                                   lambda x: f'{x["kind"]}: {x["label"]}'),
                    fields=ALARM_FIELDS, label="alarm")

    sec = d.section("Display pages")
    a_pg = {p["name"]: {f["channel"] for f in p["fields"]} for p in a["pages"]}
    b_pg = {p["name"]: {f["channel"] for f in p["fields"]} for p in b["pages"]}
    for name in sorted(set(a_pg) | set(b_pg)):
        x, y = a_pg.get(name), b_pg.get(name)
        if x is None or y is None:
            sec["rows"].append(_row("added" if x is None else "removed", name, "page",
                                    "—" if x is None else "present",
                                    "present" if x is None else "—"))
            continue
        for ch in sorted(x - y):
            sec["rows"].append(_row("removed", name, "field", ch, "—"))
        for ch in sorted(y - x):
            sec["rows"].append(_row("added", name, "field", "—", ch))

    sec = d.section("Shift lights")
    sa, sb = a.get("shift") or {}, b.get("shift") or {}
    if sa.get("rpm_channel") != sb.get("rpm_channel"):
        sec["rows"].append(_row("changed", "RPM source", "",
                                sa.get("rpm_channel"), sb.get("rpm_channel")))

    def _leds(s):
        return {l["kind"]: [x["on"] for x in l["leds"]] for l in s.get("lists", [])}
    la, lb = _leds(sa), _leds(sb)
    for kind in sorted(set(la) | set(lb)):
        if la.get(kind) != lb.get(kind):
            sec["rows"].append(_row("changed", SHIFT_LISTS.get(kind, kind), "thresholds",
                                    ", ".join(f"{v:g}" for v in la.get(kind, [])) or "—",
                                    ", ".join(f"{v:g}" for v in lb.get(kind, [])) or "—"))

    sec = d.section("CAN")
    _compare_mapped(sec,
                    _by(a["can"]["buses"], lambda x: x["feature"]),
                    _by(b["can"]["buses"], lambda x: x["feature"]),
                    fields=[("bitrate", "bitrate"), ("terminated", "120 R termination"),
                            ("frames", "frames")], label="bus")

    sec = d.section("Keypad")
    _compare_mapped(sec,
                    _by(a["keypad"]["functions"], lambda x: x["name"]),
                    _by(b["keypad"]["functions"], lambda x: x["name"]),
                    fields=[("used", "drives something")], label="button")

    d.sections = [s for s in d.sections if s["rows"]]
    return d


# ------------------------------------------------------------------ rendering
def render_text(a, b, d):
    L = [f'Configuration comparison — {d.changes} difference(s)',
         f'  A  {a["name"]}   {a["device"]} · modified {a["modified"]}',
         f'  B  {b["name"]}   {b["device"]} · modified {b["modified"]}']
    if not d.sections:
        L.append("")
        L.append("  The two archives agree on everything this tool compares.")
        return "\n".join(L)
    mark = {"added": "+", "removed": "-", "changed": "~"}
    for s in d.sections:
        L += ["", s["name"], "─" * max(28, len(s["name"]))]
        for r in s["rows"]:
            head = f'  {mark[r["kind"]]} {r["key"][:30]:<30} {r["field"][:18]:<18}'
            if max(len(r["a"]), len(r["b"])) <= 30:
                L.append(f'{head} {r["a"]:<30} -> {r["b"]}')
            else:   # long values read better stacked than truncated
                L += [head.rstrip(), f'      was  {r["a"]}', f'      now  {r["b"]}']
    L += ["", "  + only in B   - only in A   ~ changed"]
    return "\n".join(L)


def render_md(a, b, d, date_str):
    L = [f'# Configuration comparison', "",
         f'**A** `{a["name"]}` — {a["device"]}, modified {a["modified"]}, '
         f'last transmitted {a["last_tx"]}  ',
         f'**B** `{b["name"]}` — {b["device"]}, modified {b["modified"]}, '
         f'last transmitted {b["last_tx"]}', "",
         f'{d.changes} difference(s) · generated {date_str}', "",
         "Produced by `tools/aim_diff.py`. Only decoded, meaningful fields are "
         "compared — file paths, internal UIDs and export timestamps differ on "
         "every export and are ignored.", ""]
    if not d.sections:
        L.append("The two archives agree on everything this tool compares.")
        return "\n".join(L)
    for s in d.sections:
        L += [f'## {s["name"]}', "", "| | Item | Field | A | B |", "|---|---|---|---|---|"]
        for r in s["rows"]:
            L.append(f'| {r["kind"]} | {r["key"]} | {r["field"]} | {r["a"]} | {r["b"]} |')
        L.append("")
    return "\n".join(L)


def render_html(a, b, d, date_str):
    e = _html.escape
    body = ""
    for s in d.sections:
        rows = "".join(
            f'<tr class="{r["kind"]}"><td class=k>{e(r["kind"])}</td><td><b>{e(r["key"])}</b></td>'
            f'<td class=m>{e(r["field"])}</td><td class=a>{e(r["a"])}</td>'
            f'<td class=b>{e(r["b"])}</td></tr>' for r in s["rows"])
        body += (f'<h2>{e(s["name"])}</h2><table><thead><tr><th></th><th>Item</th>'
                 f'<th>Field</th><th>A</th><th>B</th></tr></thead><tbody>{rows}</tbody></table>')
    if not d.sections:
        body = ("<p class=agree>The two archives agree on everything this tool "
                "compares.</p>")
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ravin M3 — configuration comparison</title><style>
:root{{color-scheme:light;--s1:#fcfcfb;--pg:#f9f9f7;--tp:#0b0b0b;--ts:#52514e;--tm:#898781;
--gl:#e1e0d9;--bd:rgba(11,11,11,.10);--crit:#d03b3b;--warn:#fab219;--good:#0ca30c}}
@media(prefers-color-scheme:dark){{:root{{color-scheme:dark;--s1:#1a1a19;--pg:#0d0d0d;--tp:#fff;
--ts:#c3c2b7;--tm:#898781;--gl:#2c2c2a;--bd:rgba(255,255,255,.10)}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--pg);color:var(--tp);
font:14px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}}
.wrap{{max-width:1100px;margin:0 auto;padding:32px 24px 64px}}
h1{{font-size:24px;margin:0 0 4px}}h2{{font-size:16px;margin:36px 0 12px;padding-bottom:6px;
border-bottom:1px solid var(--gl)}}.meta{{color:var(--tm);font-size:12px;margin:0 0 8px}}
table{{width:100%;border-collapse:collapse;background:var(--s1);border:1px solid var(--bd);
border-radius:8px;overflow:hidden;font-size:12.5px}}
th{{text-align:left;font-size:10.5px;letter-spacing:.05em;text-transform:uppercase;color:var(--tm);
padding:8px 12px;background:var(--pg);border-bottom:1px solid var(--gl)}}
td{{padding:6px 12px;border-bottom:1px solid var(--gl);color:var(--ts);vertical-align:top}}
td.k{{font-size:10.5px;text-transform:uppercase;letter-spacing:.04em;white-space:nowrap}}
td.m{{color:var(--tm);font-size:11.5px}}
tr.changed td.k{{color:var(--warn)}}tr.added td.k{{color:var(--good)}}tr.removed td.k{{color:var(--crit)}}
td.a{{color:var(--tm)}}td.b{{color:var(--tp);font-weight:600}}
.agree{{background:var(--s1);border:1px solid var(--bd);border-left:3px solid var(--good);
border-radius:8px;padding:12px 15px;color:var(--ts)}}
@media print{{body{{background:#fff}}.wrap{{padding:0}}}}
</style></head><body><div class=wrap>
<h1>Configuration comparison</h1>
<p class=meta><b>A</b> {e(a["name"])} — {e(a["device"])}, modified {e(a["modified"])},
last transmitted {e(a["last_tx"])}<br>
<b>B</b> {e(b["name"])} — {e(b["device"])}, modified {e(b["modified"])},
last transmitted {e(b["last_tx"])}<br>
{d.changes} difference(s) · generated {e(date_str)}</p>
{body}
</div></body></html>"""


def main():
    ap = argparse.ArgumentParser(description="Compare two AiM configurations.")
    ap.add_argument("a", help="the earlier / tracked archive")
    ap.add_argument("b", help="the later / exported archive")
    ap.add_argument("--md", help="write a Markdown report here")
    ap.add_argument("--html", help="write an HTML report here")
    ap.add_argument("--json", dest="js", help="write the structured diff here")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--check", action="store_true", help="exit 1 if anything differs")
    ap.add_argument("--date", help='date stamp, e.g. "14 Sep 2026"')
    args = ap.parse_args()

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    date_str = args.date or datetime.date.today().strftime("%d %b %Y").lstrip("0")
    a, b = parse(args.a), parse(args.b)
    if a["device"] != b["device"]:
        print(f'note: comparing a {a["device"]} against a {b["device"]} — '
              f"most sections will differ wholesale.", file=sys.stderr)
    d = compare(a, b)

    if not args.quiet:
        print(render_text(a, b, d))
    for target, body in ((args.md, render_md(a, b, d, date_str)),
                         (args.html, render_html(a, b, d, date_str)),
                         (args.js, json.dumps({"a": a["name"], "b": b["name"],
                                               "sections": d.sections}, indent=2))):
        if target:
            p = pathlib.Path(target)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8", newline="\n")
            print(f"wrote {p}", file=sys.stderr)

    return 1 if (args.check and d.changes) else 0


if __name__ == "__main__":
    sys.exit(main())
