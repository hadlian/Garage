#!/usr/bin/env python3
"""
BMW Z4 — MoTeC electronics schematic builder.

Reads the three configuration files car.json names, from ../source/, and writes
one self-contained HTML schematic. Same house style as the Ravin M3 schematic:
plain Python 3, no dependencies, works offline, prints two-up.

    python3 build.py                  # -> z4_pinout_schematic.html
    python3 build.py --out foo.html
    python3 build.py --date "14 Sep 2026"

Sources, all read at build time — nothing is transcribed by hand:

  BMW_Z4_18_2026_01_01_diff-pump_reverse.pdm   MoTeC PDM config (XML, parsed)
  C1212 Alsense.c1212v64                       MoTeC C1212 dash (binary, strings)
  Z4 config 12_19_25test.e35                   MoTeC M800 calibration (binary, strings)

The .pdm is the only one with a documented structure, so it drives the pin
tables and the logic. The other two started as string scans and are no longer
only that: CAN ids and message byte layouts, pin-to-channel bindings, alarm
thresholds, the aux table and the custom data sets all decode as numbers now,
each carrying the confidence its evidence earned.

OPERATOR CODES: the .pdm stores comparison operators as bare integers with no
legend in the file. OPS comes from parsers.motec_pdm, which builds it from
formats/pdm_operators.json — recovered from the enum strings inside PDM
Manager.exe and the vendor's own sample configurations, not from inferring
operand context. Codes that could not be pinned down render raw as "op<n>".
"""
import re, html, json, argparse, datetime, pathlib, sys

# Everything the build reads lives inside the repo. Nothing here depends on a
# MoTeC install, a drive letter or a machine — clone it anywhere and it renders
# byte-identically. Reference data that started life inside MoTeC's software has
# been derived into formats/*.json and committed; see formats/m800_channels.json.
HERE = pathlib.Path(__file__).parent          # cars/z4/schematic/
ROOT = HERE.parent                            # cars/z4/ — this car
GARAGE = HERE.parents[2]                      # the repo root, shared by every car
sys.path.insert(0, str(GARAGE))

# The parsers are keyed to formats, not to this car, and live at the root. This
# file is now what remains once they are taken out: the house style, and the
# things that are true of the Z4 in particular.
import model
from render import palette
from render.page import document
from render.style import stylesheet
from parsers.motec_pdm import parse_pdm, OPS, OPS_SOURCE, SYMBOL, UNARY_TEXT
from parsers.motec_c1212 import parse_dash
from parsers.motec_e35 import parse_ecu, ANCHORS, DSET_COUNT, DSET_LEN
SOURCE = ROOT / "source"
DOCS = ROOT / "docs"
# Offset maps describe FORMATS, not cars: e35_map.json is the layout of ECU
# Manager 3.5's file and applies to any M800 in any vehicle. They live once, at
# the root, so the next car with one of these devices inherits every controlled
# edit already paid for.
FORMATS = GARAGE / "formats"
# Read before the narratives below, because they are relabelled as they load
# and the labels are the CAR's fact. car.json is read again further down for
# the device table; this is the same file and deliberately not cached, so
# there is one source of truth and no order dependency to get wrong later.
_DEVICES = json.loads((ROOT / "car.json").read_text(encoding="utf-8"))["devices"]
# Prose about a FORMAT belongs with the evidence for it, not in a renderer.
# A paragraph written when something was true does not re-check itself when the
# facts move, and this repo has been bitten by that three times.
def _relabel_all(o):
    """Apply the car's display overrides through a loaded structure.

    Offset maps describe formats and name the files their evidence was won
    from, which is exactly what makes the evidence checkable — and also puts a
    source filename into a public page. The file keeps its name; only what is
    printed changes. Done at the load points so nothing downstream has to
    remember, and applied to keys as well as values because a map keyed by
    filename renders its keys.
    """
    if isinstance(o, str):
        return model.relabel(o, _DEVICES)
    if isinstance(o, list):
        return [_relabel_all(x) for x in o]
    if isinstance(o, dict):
        return {_relabel_all(k): _relabel_all(v) for k, v in o.items()}
    return o


def _narrative(name):
    return _relabel_all(
        json.loads((FORMATS / name).read_text(encoding="utf-8"))["narrative"])


PDM_NARR = _narrative("pdm_operators.json")
DASH_NARR = _narrative("c1212_map.json")
ECU_NARR = _narrative("e35_map.json")

# Which device is which file is the CAR's fact, not the builder's. It lives in
# car.json so that changing the calibration this car runs on does not mean
# editing a renderer — which is what source/README used to tell you to do.
CAR = json.loads((ROOT / "car.json").read_text(encoding="utf-8"))
DEVICES = CAR["devices"]
PDM_FILE = DEVICES["pdm"]["file"]
DASH_FILE = DEVICES["dash"]["file"]
ECU_FILE = DEVICES["ecu"]["file"]
TUNES = SOURCE / DEVICES["ecu"]["siblings"]   # sibling calibrations, for differencing

# A manifest that names a file nobody has is worse than no manifest: the parsers
# would return empty and the page would render, missing whole sections, looking
# fine. Fail here instead, naming what is absent.
_missing = [f'{k}: {v["file"]}' for k, v in DEVICES.items()
            if not (SOURCE / v["file"]).exists()]
if _missing:
    raise SystemExit("car.json names files that are not in source/:" + chr(10) +
                     chr(10).join("  " + m for m in _missing))


# Labels are this car's; the colours are the house palette, defined once in
# render/palette.py and read by the default car page too. Keeping them here as
# literals meant two copies with a comment asking for them to be kept in step,
# and a repaint would have moved one and left the other.
LEGEND = {k: {"label": lbl, "light": palette.ALL[k][0], "dark": palette.ALL[k][1]}
          for k, lbl in (("eng", "Engine / driveline"), ("fuel", "Fuel"),
                         ("abs", "ABS"), ("light", "Lighting"),
                         ("cab", "Cabin / body"), ("in", "Hardwired input"))}
DASH_LEGEND = {k: {"label": lbl, "light": palette.ALL[k][0], "dark": palette.ALL[k][1]}
               for k, lbl in (("din", "Analog / digital input"),
                              ("dspd", "Speed input"), ("dout", "Output"))}
KIND_CLS = {"input": "din", "speed": "dspd", "output": "dout"}








# ------------------------------------------------------------------- rendering
def esc(s):
    return html.escape(str(s or ""))


# --------------------------------------------------------- offset maps + lists
MAPS = [("e35_map.json", "M800 calibration", "M800_CHECKLIST.md"),
        ("c1212_map.json", "C1212 dash", "C1212_CHECKLIST.md")]


def render_input_pins():
    """The pinout. The pin column is DECODED from the calibration.

    It was transcription from photographs until 2026-08-11, and that went wrong
    in the way transcription does: the photographs were of a test save whose
    pins had been reassigned, and sixteen channels were written down as the
    car's. The pins now come out of the file itself, so the page cannot be
    wrong about which calibration it is describing. What is still read off a
    screen is the calibration NAME, the default and the warn thresholds.
    """
    p = ROOT / "data" / "m800_input_pins.json"
    if not p.exists():
        return ""
    d = json.loads(p.read_text(encoding="utf-8"))
    order = [("engine", "Engine"), ("dbw_servo", "DBW / Servo"), ("user", "User"),
             ("egt", "EGT"), ("speed", "Speed"), ("other", "Other")]
    body = ""
    for key, label in order:
        for c in d["tabs"].get(key, []):
            pin = c.get("pin")
            cell = (f'<code>{esc(pin)}</code>' if pin
                    else '<span class=none>not configured</span>')
            def col(v, suffix=""):
                if v is None:
                    return '<span class=none>&mdash;</span>'
                if isinstance(v, (int, float)) and abs(v) > 1000:
                    return '<span class=none>off</span>'
                return esc(f"{v}{suffix}")
            body += (f'<tr><td>{esc(label)}</td><td>{esc(c["channel"])}'
                     f' <span class=m>({esc(c.get("short",""))})</span></td>'
                     f'<td>{cell}</td>'
                     f'<td class=m>{esc(c.get("calibration") or "") or "&mdash;"}</td>'
                     f'<td class=m>{col(c.get("filter"))}</td>'
                     f'<td class=m>{col(c.get("diag_lo"))} / {col(c.get("diag_hi"))}</td>'
                     f'</tr>')
    dbl = d.get("double_assignments") or {}
    warn = (f'<div class="note w"><b>{esc(dbl.get("what",""))}</b> '
            f'{esc(dbl.get("why_it_matters",""))}</div>') if dbl else ""
    x = d.get("cross_check") or {}
    return (f'<h3 class="sec">Input pinout &mdash; which pin carries which sensor</h3>'
            f'<div class="note i"><b>The pin column is decoded, not transcribed.</b> '
            f'{esc(d.get("source",""))}</div>'
            f'<div class="note i"><b>What corroborates it.</b> {esc(x.get("filter_column",""))} '
            f'{esc(x.get("diag_columns",""))} <b>{esc(x.get("what_it_does_NOT_prove",""))}</b></div>'
            + warn +
            '<table><thead><tr><th>Tab</th><th>Channel</th><th>Pin</th>'
            '<th>Calibration</th><th>Filter</th><th>Diag lo / hi</th></tr></thead>'
            f'<tbody>{body}</tbody></table>')


def load_maps():
    out = []
    for fn, label, mdname in MAPS:
        p = FORMATS / fn
        if p.exists():
            try:
                out.append((fn, label, _relabel_all(
                    json.loads(p.read_text(encoding="utf-8"))), mdname))
            except ValueError:
                pass
    return out


def render_map(fn, label, m):
    rows = ""
    for f in m.get("sections", []) + m.get("fields", []):
        span = esc(f.get("offset", ""))
        if f.get("end") and f["end"] != f.get("offset"):
            span += "&ndash;" + esc(f["end"])
        detail = esc(f.get("evidence") or f.get("note") or f.get("hypothesis") or "")
        # A correction or an open question that lives only in the JSON is a way
        # for the data and the drawing to disagree. Both belong on the page.
        for k, lbl in (("corrected", "Corrected"), ("open_question", "Open question"),
                       ("unknown", "Not established")):
            if f.get(k):
                detail += f'<br><b>{lbl}:</b> {esc(f[k])}'
        rows += (f'<tr><td><code>{span}</code></td><td>{esc(f.get("name"))}</td>'
                 f'<td class="cf-{f.get("status","candidate")}">{esc(f.get("status"))}</td>'
                 f'<td class=m>{detail}</td></tr>')
    extra = ""
    for key, title in (("record_layouts", "Record layouts"),
                       ("encodings", "Encodings")):
        blk = m.get(key) or {}
        for name, v in blk.items():
            bits = []
            for k in ("status", "base", "stride", "encoding", "description",
                      "evidence", "result", "limitation", "known_defect",
                      "cross_device_finding", "open_question"):
                if v.get(k):
                    bits.append(f"<b>{esc(k.replace('_',' '))}:</b> {esc(v[k])}")
            for line in v.get("layout", []) + v.get("fields", []) + v.get("objects", []):
                bits.append(f"<code>{esc(line)}</code>")
            extra += (f'<div class=card><b>{esc(title)} &mdash; {esc(name)}</b>'
                      f'<p class=m>{"<br>".join(bits)}</p></div>')
    oq = m.get("open_questions") or []
    oq_html = ("<div class='note w'><b>Open questions</b><br>"
               + "<br>".join("&bull; " + esc(q) for q in oq) + "</div>") if oq else ""
    return (f'<h3 class="sec">{esc(label)} &mdash; <code>{esc(fn)}</code></h3>'
            f'<p class="meta">{esc(" ".join(m.get("about", [])))}</p>'
            f'<table><thead><tr><th>Offset</th><th>Field</th><th>Status</th>'
            f'<th>Evidence</th></tr></thead><tbody>{rows}</tbody></table>'
            + (f'<div class=cards>{extra}</div>' if extra else "") + oq_html)


def write_checklist_md(fn, m, out):
    """Also emit the checklist as markdown, so the JSON stays the only source."""
    c = m.get("checklist")
    if not c:
        return None
    L = [f"# {c['title']}", ""]
    L += [p + "\n" for p in c.get("intro", [])]
    # An agenda over the items, not an item. A checklist read at the car on a
    # phone needs to say which few things are worth the trip, and the items
    # themselves cannot say that about each other.
    nt = c.get("next_trip")
    if nt:
        L += [f"## {nt['title']}", "", nt.get("note", ""), ""]
        cols = nt.get("columns", [])
        L += ["| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
        L += ["| " + " | ".join(r) + " |" for r in nt.get("rows", [])]
        for a in nt.get("after", []):
            L += ["", f"→ {a}"]
        L += [""]
    L += ["## Protocol", ""]
    L += [f"{i}. {x}" for i, x in enumerate(c.get("protocol", []), 1)]
    if c.get("command"):
        L += ["", "After each save:", "", "```bash", c["command"], "```"]
    for s in c["saves"]:
        L += ["", "---", "", f"## {'Save' if s.get('filename') else 'Item'} {s['n']} — {s['title']}", "",
              f"**Screens:** {s['screens']}", ""]
        # An item can be partly settled by evidence that arrived some other way
        # — the tables were pinned by screenshots, not by this checklist's save.
        # BOTH keys are handled. `done` was written into the dash map on 12 Aug
        # and rendered NOWHERE, because only `done_partially` was read here: the
        # map said a save was finished while the page still asked for it. A
        # checklist asking for an edit already made is the defect this repo's
        # cleanup began on, so a done marker that silently does not render is
        # worse than none.
        if s.get("done"):
            L += [f"**Done.** {s['done']}", ""]
        if s.get("done_partially"):
            L += [f"**Partly done.** {s['done_partially']}", ""]
        L += [s.get("note", ""), ""]
        cols = s.get("columns", [])
        L += ["| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
        L += ["| " + " | ".join(r) + " |" for r in s.get("rows", [])]
        # Not every item is a save. The cheapest thing on a checklist can be a
        # reading that needs no file at all, and a renderer that always prints
        # "Save as" cannot express that.
        if s.get("filename"):
            L += ["", f"Save as `{s['filename']}`."]
        for a in s.get("after", []):
            L += ["", f"→ {a}"]
    if c.get("footnotes"):
        L += ["", "---", ""] + [f"**Note.** {f}" for f in c["footnotes"]]
    L += ["", f"<!-- generated from {fn} — edit that, not this -->"]
    (DOCS / out).write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")
    return out


def render_checklist(label, m):
    c = m.get("checklist")
    if not c:
        return ""
    out = [f'<h3 class="sec">{esc(c.get("title", label))}</h3>']
    for p in c.get("intro", []):
        out.append(f'<p class="meta">{esc(p)}</p>')
    nt = c.get("next_trip")
    if nt:
        head = "".join(f"<th>{esc(h)}</th>" for h in nt.get("columns", []))
        body = "".join("<tr>" + "".join(f"<td>{esc(v)}</td>" for v in r) + "</tr>"
                       for r in nt.get("rows", []))
        out.append(f'<div class="save"><b>{esc(nt["title"])}</b>'
                   f'<p class=m>{esc(nt.get("note", ""))}</p>'
                   f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'
                   + "".join(f'<p class=m>&rarr; {esc(x)}</p>' for x in nt.get("after", []))
                   + "</div>")
    if c.get("protocol"):
        out.append('<div class="note i"><b>Protocol</b><ol style="margin:6px 0 0;'
                   'padding-left:18px">'
                   + "".join(f"<li>{esc(x)}</li>" for x in c["protocol"])
                   + "</ol></div>")
    if c.get("command"):
        out.append(f'<p class="meta">After each save:</p>'
                   f'<pre class="cmd">{esc(c["command"])}</pre>')
    for s in c.get("saves", []):
        cols = s.get("columns", [])
        head = "".join(f"<th>{esc(h)}</th>" for h in cols)
        body = "".join("<tr>" + "".join(
            f'<td>{esc(v) if v else "<span class=none>&nbsp;</span>"}</td>' for v in r)
            + "</tr>" for r in s.get("rows", []))
        out.append(
            f'<div class="save"><b>{"Save" if s.get("filename") else "Item"} {s.get("n")} &mdash; {esc(s.get("title"))}</b>'
            f'<p class=m><b>Screens:</b> {esc(s.get("screens"))}</p>'
            + (f'<p class=m><b>Done.</b> {esc(s["done"])}</p>'
               if s.get("done") else "")
            + (f'<p class=m><b>Partly done.</b> {esc(s["done_partially"])}</p>'
               if s.get("done_partially") else "")
            + f'<p class=m>{esc(s.get("note"))}</p>'
            f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'
            + (f'<p class=m>Save as <code>{esc(s.get("filename"))}</code></p>' if s.get("filename") else "")
            + "".join(f'<p class=m>&rarr; {esc(x)}</p>' for x in s.get("after", []))
            + "</div>")
    for f in c.get("footnotes", []):
        out.append(f'<div class="note i">{esc(f)}</div>')
    return "".join(out)


def chips(items):
    return "".join(f"<span class=chip>{esc(i)}</span>" for i in items)


def trigger_html(groups, unresolved):
    if not groups:
        return '<span class="never">no condition — output can never switch on</span>'
    body = "".join(
        f'<span class=grp>{"<em>or</em>" if i else ""}{esc(x)}</span>'
        for i, x in enumerate(groups))
    if unresolved:
        body += ' <span class="q" title="contains an operator code this build could not resolve">?</span>'
    return body


EXTRA_CSS = """
h3.sec{font-size:13px;margin:20px 0 8px;color:var(--tm);font-weight:600;
letter-spacing:.04em;text-transform:uppercase}
.conn{background:var(--s1);border:1px solid var(--bd);border-radius:8px;overflow:hidden;
break-inside:avoid;margin-bottom:16px}
.pin,.hd{display:grid;
grid-template-columns:30px 4px minmax(104px,148px) 52px 82px minmax(0,1fr);
gap:10px;align-items:start;padding:6px 14px;font-size:12.5px;border-bottom:1px solid var(--gl)}
.grid.inp .pin,.grid.inp .hd{grid-template-columns:30px 4px minmax(104px,148px) minmax(0,1fr)}
.grid.pins .pin,.grid.pins .hd{grid-template-columns:30px 4px 104px minmax(0,1.3fr) minmax(0,.9fr) minmax(0,1.1fr)}
.pin.sp .ds,.pin.sp .fn{opacity:.5}
.sw{width:4px;border-radius:2px;align-self:stretch;min-height:12px}
.hd .sw{background:none!important}
.ds{font-weight:600;color:var(--tp);overflow-wrap:anywhere}
.fn{color:var(--ts)}
.am{font-variant-numeric:tabular-nums;color:var(--ts);text-align:right;white-space:nowrap}
.rt{font-size:11px;color:var(--tm);white-space:nowrap;font-variant-numeric:tabular-nums}
.tg{font-size:11.5px;color:var(--ts);line-height:1.5;min-width:0;overflow-wrap:anywhere}
.grp{display:block}
.grp+.grp{margin-top:2px}
.grp em{font-style:normal;font-size:9.5px;letter-spacing:.08em;color:var(--tm);
font-weight:700;margin-right:6px;text-transform:uppercase}
.never{color:var(--crit);font-weight:600}
.q{display:inline-block;width:14px;height:14px;line-height:14px;text-align:center;
border-radius:50%;background:var(--gl);color:var(--tm);font-size:10px;font-weight:700;cursor:help}
.note.i{border-left-color:var(--tm)}
.f{background:var(--s1);border:1px solid var(--bd);border-left:3px solid var(--tm);
border-radius:8px;padding:11px 14px;margin:0 0 10px}
.f.crit{border-left-color:var(--crit)}
.f.warn{border-left-color:var(--warn)}
.f p{margin:4px 0 0;color:var(--ts);font-size:12.5px}
.fix{color:var(--tm)!important}
table{width:100%;border-collapse:collapse;background:var(--s1);border:1px solid var(--bd);
border-radius:8px;overflow:hidden;font-size:12.5px;margin-bottom:10px}
td.m{color:var(--tm);font-size:11.5px;font-weight:400}
.cf-structural{color:var(--good)}
.cf-strong{color:var(--good)}
.cf-weak{color:var(--warn)}
.cf-none{color:var(--crit);font-weight:600}
.cf-confirmed{color:var(--good);font-weight:600}
.cf-probable{color:var(--warn)}
.cf-candidate{color:var(--tm)}
pre.cmd{background:var(--s1);border:1px solid var(--bd);border-radius:8px;padding:10px 13px;
font:11.5px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--ts);overflow-x:auto;
white-space:pre-wrap;overflow-wrap:anywhere;margin:0 0 14px}
.save{background:var(--s1);border:1px solid var(--bd);border-radius:8px;padding:12px 15px;
margin:0 0 12px;break-inside:avoid}
.save>b{font-size:13px}
.save table{margin-top:8px}
.save p{margin:5px 0 0}
.kp{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:8px}
.k{background:var(--s1);border:1px solid var(--bd);border-radius:6px;padding:8px 11px;
font-size:12px;color:var(--ts);line-height:1.5}
.k b{display:block;font-size:11px;color:var(--tp);font-weight:600;margin-bottom:2px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:10px}
.card{background:var(--s1);border:1px solid var(--bd);border-radius:8px;padding:11px 14px}
.card p{margin:6px 0 0}
.m{color:var(--tm);font-size:11.5px}
.chip{display:inline-block;background:var(--pg);border:1px solid var(--gl);border-radius:4px;
padding:1px 7px;margin:2px 3px 2px 0;font-size:11.5px;color:var(--ts)}
@media print{body{background:#fff}.wrap{max-width:none;padding:0}.conn{page-break-inside:avoid}}
"""


def build(date_str=None, out=None):
    pdm = parse_pdm(SOURCE / PDM_FILE)
    dash = parse_dash(SOURCE / DASH_FILE)
    ecu = parse_ecu(SOURCE / ECU_FILE, TUNES)
    date_str = date_str or datetime.date.today().strftime("%d %b %Y").lstrip("0")

    allleg = {**LEGEND, **DASH_LEGEND}
    l_light = "".join(f"--c-{k}:{x['light']};" for k, x in allleg.items())
    l_dark = "".join(f"--c-{k}:{x['dark']};" for k, x in allleg.items())

    # ---- derived findings
    dead = [o for o in pdm["outputs"] if not o["groups"]]
    used = " ".join(x for o in pdm["outputs"] for x in o["groups"]) + \
           " ".join(x for c in pdm["conditions"] for x in c["groups"])
    rx_unused = [c["chan"] for c in pdm["can_rx"]
                 if c["chan"].startswith("CDL3.") and c["chan"] not in used]
    pins = {o["pin"] for o in pdm["outputs"]}
    gaps = [p for p in range(0, max(pins) + 1) if p not in pins]
    inductive = [o["name"] for o in pdm["outputs"]
                 if any(w in o["name"] for w in ("fan", "pump", "wiper", "blower", "starter"))]

    findings = []
    if dead:
        findings.append(("crit",
            f"{len(dead)} output(s) are enabled with no trigger at all",
            ", ".join(f'pin {o["pin"]} “{o["name"]}” ({o["amps"]} A)' for o in dead)
            + ". The condition array is empty — not a constant zero, no operations "
              "whatsoever — so these can never energise. Pin 5 “ABS power 40/1”, "
              "the sister feed, does have logic.",
            "Bind a trigger, or remove the channel so the pin does not read as a live feed on "
            "the layout sheet."))
    if rx_unused:
        findings.append(("warn",
            f"CAN channel {', '.join(rx_unused)} is received but never used",
            "It is decoded off 0x118 alongside RPM and engine temp, and no condition or "
            "output references it. The diff pump runs purely on ignition + RPM ≥ 1.",
            "Either gate the diff pump on diff temperature — which is presumably why the "
            "channel is decoded — or drop the channel."))
    findings.append(("warn",
        "Fuel pump 1 and fuel pump 2 do not have symmetrical logic",
        "fuel pump1 has a third OR group (ign sw is OFF AND “fuel pump 1 & 2 pause” "
        "toggled) that fuel pump2 does not. On the shared-pump selection both run; on the "
        "pause path only pump 1 does.",
        "Confirm this is deliberate. If the pause path is meant to keep pressure up with the "
        "key off, one pump doing it and not the other is a surprising split."))
    if inductive:
        findings.append(("info",
            "Motor and pump outputs carry no inductive-load flag in this file",
            ", ".join(sorted(set(inductive))) + ". The PDM config schema exposes no such "
            "field, unlike the AiM PDM32 on the Ravin car — noted here only so the "
            "comparison is not read as a missing setting.",
            "Nothing to change in the config. Verify clamping is handled by the PDM hardware "
            "for these channels."))
    # dash: a short name reused across two different channels is always a mistake
    byshort = {}
    for long, short in dash["pairs"]:
        if short:
            byshort.setdefault(short, []).append(long)
    dupes = {s: n for s, n in byshort.items() if len(n) > 1}
    if dupes:
        findings.append(("warn",
            f"Dash: {len(dupes)} short name{'s are' if len(dupes)>1 else ' is'} used by "
            "more than one channel",
            "; ".join(f'“{s}” is on {" and ".join(n)}' for s, n in dupes.items())
            + ". The short name is what appears on the dash and in the log tree, so two "
              "channels are indistinguishable wherever it is used.",
            "Rename the duplicate in the C1212 config. Check the sensor is on the corner the "
            "long name claims before assuming it is only a labelling slip."))

    findings.append(("info",
        "No output uses StayAlive, MasterShutdown, AlwaysRetry or LinkedOutput",
        "All 29 outputs leave the four flags clear, and the MasterRetry / MasterShutdown "
        "channels at the top of OutputPins are both empty.",
        "Expected on a simple car. Worth a second look for the fuel pumps and the ECU feed, "
        "which are the usual StayAlive candidates."))
    if gaps:
        findings.append(("info",
            f"Output pin index {', '.join(map(str,gaps))} is absent from the file",
            f"The array holds {len(pdm['outputs'])} outputs, indices 0–"
            f"{max(pins)} with {', '.join(map(str,gaps))} missing entirely — not present "
            "and disabled, but not written.",
            "Normal if that pin does not exist on this PDM variant. Confirm against the "
            "hardware pinout before anyone plans to use it."))

    # cross-file: the PDM names its engine feed CDL3 — resolved by decoding the
    # dash's own template ids, which is why this reads as info rather than warn
    tx = next((c for c in dash["can"] if "to PDM" in c["name"]), None)
    rx_ids = {int(r["id"], 16) for r in pdm["can_rx_ids"] if r["id"].startswith("0x")}
    if any(c["chan"].startswith("CDL3.") for c in pdm["can_rx"]) and tx:
        match = tx["id"] in rx_ids
        findings.append(("info" if match else "warn",
            "The PDM's “CDL3” channels are fed by the C1212, not by a CDL3",
            f'Every channel the PDM decodes off 0x118 is named CDL3.something, but the dash '
            f'in this car is a C1212. Decoding the dash\'s own template ids settles it: '
            f'"{tx["name"]}" transmits on 0x{tx["id"]:03X}, which is '
            + ("exactly an id the PDM listens on. The C1212 is the source; the CDL3 names are "
               "stale labels carried over from a previous dash."
               if match else
               "NOT among the ids the PDM listens on — so something else is feeding it."),
            "Rename the PDM channels from CDL3.* to something that names the C1212, so the "
            "next person reading that config is not looking for a dash the car does not have."
            if match else
            "Find what is actually transmitting on 0x118 before trusting those channels."))

    spare = [(i, sum(1 for p in d["pins"] if not p["cal"]), len(d["pins"]))
             for i, d in enumerate(dash["devices"])]
    tot_spare = sum(s for _, s, _ in spare)
    if tot_spare:
        findings.append(("info",
            f"Dash: {tot_spare} of "
            f"{sum(t for _, _, t in spare)} pin objects carry no calibration",
            "; ".join(f"device {i+1}: {s} of {t}" for i, s, t in spare)
            + ". An uncalibrated pin is unconfigured, so this is the spare capacity in the "
              "logging hardware as the config stands.",
            "Nothing to fix. Useful when the next sensor needs somewhere to go — and worth "
            "checking against the harness, since a wired-but-uncalibrated pin reads as a "
            "dead channel."))

    findings.sort(key=lambda f: {"crit": 0, "warn": 1, "info": 2}[f[0]])
    fin_html = "".join(
        f'<div class="f {k}"><b>{k.upper()} · {esc(t)}</b>'
        f'<p>{esc(body)}</p><p class=fix>→ {esc(fix)}</p></div>'
        for k, t, body, fix in findings)

    # ---- tables
    in_rows = "".join(
        f'<div class="pin"><span class="pn">{p["pin"]}</span>'
        f'<span class="sw" style="background:var(--c-in)"></span>'
        f'<span class="ds">{esc(p["name"])}</span>'
        f'<span class="fn">{esc(p["name"])}.Voltage</span></div>'
        for p in pdm["inputs"])

    out_rows = ""
    for o in pdm["outputs"]:
        klass = "pin" + (" f-crit" if not o["groups"] else "")
        cls = o["cls"] or "in"
        out_rows += (
            f'<div class="{klass}"><span class="pn">{o["pin"]}</span>'
            f'<span class="sw" style="background:var(--c-{cls})"></span>'
            f'<span class="ds">{esc(o["name"])}</span>'
            f'<span class="am">{o["amps"]} A</span>'
            f'<span class="rt">{o["retries"]}× / {o["delay"]}</span>'
            f'<span class="tg">{trigger_html(o["groups"], o["unresolved"])}</span></div>')

    cond_rows = "".join(
        f'<div class="k"><b>{esc(c["name"])}</b>'
        f'{trigger_html(c["groups"], c["unresolved"])}</div>'
        for c in pdm["conditions"])

    rxid_rows = "".join(
        f'<tr><td>{esc(r["slot"])}</td><td>{esc(r["id"])}</td>'
        f'<td>{esc(r["type"])}</td><td>{esc(r["timeout"])}</td></tr>'
        for r in pdm["can_rx_ids"])

    keypad_bits = [c for c in pdm["can_rx"] if c["chan"].startswith("Input.Keypad.")]
    data_bits = [c for c in pdm["can_rx"] if not c["chan"].startswith("Input.Keypad.")]
    rx_rows = "".join(
        f'<tr><td>{esc(c["chan"])}</td><td>msg {esc(c["msg"])}</td>'
        f'<td>byte {esc(c["offset"])}</td><td>0x{c["mask"]:02X}</td>'
        f'<td>{esc(c["timeout"])}</td></tr>'
        for c in data_bits + keypad_bits)

    tx_cards = "".join(
        f'<div class=card><b>{esc(m["name"])}</b> '
        f'<span class=m>{esc(m["rate"])} Hz</span><p>{chips(m["chans"])}</p></div>'
        for m in pdm["can_tx"])

    kp_cards = "".join(
        f'<div class="k"><b>node {esc(k["node"])}</b>buttons {esc(k["buttons"])} · '
        f'LEDs {esc(k["leds"])} · brightness {esc(k["bright"])}</div>'
        for k in pdm["keypads"])

    used_codes = pdm["used_operators"]
    op_rows = "".join(
        f'<tr><td><code>{c}</code></td><td>{esc(n)}</td>'
        f'<td class=m>{esc(SYMBOL.get(c, UNARY_TEXT.get(c, render)))}</td>'
        f'<td class="cf-{conf}">{conf}</td><td class=m>{esc(why)}</td>'
        f'<td class=m>{"yes" if c in used_codes else "—"}</td></tr>'
        for c, (n, render, conf, why) in sorted(OPS.items(), key=lambda x: int(x[0])))

    keypad_names = [c["chan"].split(".", 3)[-1].replace(".Status", "")
                    for c in keypad_bits]

    # ---- dash pin inventory
    def dev_title(i, dev):
        n = len(dev["pins"])
        if i == 0:
            return ("C1212 &mdash; main device", f"{n} pin objects")
        tc = any("E888" in p["sensor"] for p in dev["pins"])
        return ("Expander &mdash; slave device" + (" (E888)" if tc else ""),
                f"{n} pin objects" + (", identified from its thermocouple "
                                      "calibration name" if tc else ""))

    dev_sections = ""
    for i, dev in enumerate(dash["devices"]):
        title, note = dev_title(i, dev)
        rows = ""
        for p in dev["pins"]:
            spare = not p["cal"]
            rows += (
                f'<div class="pin{" sp" if spare else ""}">'
                f'<span class="pn">{p["n"]}</span>'
                f'<span class="sw" style="background:var(--c-{KIND_CLS[p["kind"]]})"></span>'
                f'<span class="ds">{esc(p["conn"]) or esc(p["kind"])}</span>'
                + (f'<span class="fn"><b>{esc(p["chan"])}</b></span>' if p["chan"]
                   else '<span class="fn"><span class=none>unbound</span></span>')
                + f'<span class="fn">{esc(p["cal"]) or "<span class=none>no calibration</span>"}</span>'
                + f'<span class="fn">{esc(p["sensor"]) or "<span class=none>—</span>"}</span></div>')
        used = sum(1 for p in dev["pins"] if p["cal"])
        dev_sections += (
            f'<section class="conn"><header><h3>{title}</h3>'
            f'<p>{note} &middot; {used} calibrated, {len(dev["pins"]) - used} spare</p></header>'
            f'<div class="grid pins"><div class="hd"><span class="pn">#</span>'
            f'<span class="sw"></span><span class="ds">Connector</span>'
            f'<span class="fn">Channel</span>'
            f'<span class="fn">Calibration</span><span class="fn">Sensor</span></div>'
            f'{rows}</div></section>')

    # ---- M800 channel selection list
    ecu_rows = ""
    for c in ecu["channels"]:
        label = ('<span class=none>0 &mdash; not established</span>' if c["zero"]
                 else esc(c["name"]) if c["name"]
                 else '<span class=none>not resolved</span>')
        ecu_rows += (f'<tr><td class=n>{c["n"]}</td><td>{c["id"]}</td>'
                     f'<td>{label}</td><td class=m>set {c["set"]}</td></tr>')

    peers = ecu["peers"]
    this_n = len(ecu["channels"])
    empties = [p for p in peers if p["n"] == 0]
    filled = [p for p in peers if p["n"] > 0]
    def peer_note(p):
        if not p["n"]:
            return "region empty"
        return "sets " + ", ".join(str(i) for i, s in enumerate(p["sets"]) if s)

    peer_rows = "".join(
        f'<tr><td>{esc(model.display_name(_DEVICES, p["file"]))}</td>'
        f'<td class=n>{p["n"] or "—"}</td>'
        f'<td class=m>{peer_note(p)}</td></tr>'
        for p in peers)
    # How this file's sets relate to a shorter sibling's. Set-aware on purpose:
    # read as one flat list, a set that moved is indistinguishable from an
    # append, which is the error this section used to state as fact.
    mine_sets = {t["n"]: t["ids"] for t in ecu["sets"] if t["ids"]}
    rel = "The lists differ between configs."
    for p in filled:
        peer_sets = {i: s for i, s in enumerate(p["sets"]) if s}
        if peer_sets == mine_sets or not peer_sets:
            continue
        same = [i for i in peer_sets if mine_sets.get(i) == peer_sets[i]]
        moved = [(i, j) for i in peer_sets if i not in same
                 for j in mine_sets if mine_sets[j] == peer_sets[i]]
        added = [j for j in mine_sets if j not in same and j not in [m[1] for m in moved]]
        if not moved and not added:
            continue
        bits = [f'sets {", ".join(str(i) for i in sorted(same))} are identical'] if same else []
        bits += [f'its set {i} re-appears unchanged as set {j} here'
                 for i, j in sorted(moved)]
        bits += [f'set {j} ({len(mine_sets[j])} entries) is new'
                 for j in sorted(added)]
        rel = (f'Against <code>{esc(model.display_name(_DEVICES, p["file"]))}</code>: ' + "; ".join(bits) +
               '. Read as one flat list that looks like a plain append, which is '
               'what the set boundaries correct.')
        break

    # ---- system CAN topology, cross-referenced across all three files
    topo = [
        ("M800 &rarr; C1212", "the dash carries a receive template named "
         "<code>MoTeC M800 (V3.3+) Set 1</code>",
         "C1212 config &mdash; CAN template list"),
        ("C1212 &harr; PDM", "templates <code>Transmitt to PDM</code>, "
         "<code>PDM Output Status</code>, <code>Status from PDM</code>, "
         "<code>Display buttons PDM</code>",
         "C1212 config &mdash; CAN template list"),
        ("&rarr; PDM", "0x118 carries RPM, engine temp, diff temp and reverse gear; "
         "the PDM names them <code>CDL3.*</code>",
         "PDM config &mdash; CAN receive"),
        ("Keypads &rarr; PDM", "0x11A, 15 button bits; 4 keypads at nodes 10&ndash;13",
         "PDM config &mdash; CAN receive / keypads"),
        ("PDM &rarr; bus", f"standard telemetry at {pdm['std']['base']}, "
         f"{pdm['std']['rate']} Hz, plus 4 custom messages at 50 Hz",
         "PDM config &mdash; CAN transmit"),
        ("ABS &rarr; C1212", "templates <code>ABS_M4_0x24A Receive</code> and "
         "<code>Bosch M4 ABS Rx 0x5C0</code>, with per-wheel quality and "
         "diagnostic enums", "C1212 config"),
        ("Tyre temps &rarr; C1212", "16 messages, 0x310&ndash;0x313 / 0x330&ndash;0x333 / "
         "0x350&ndash;0x353 / 0x370&ndash;0x373, 16 channels each",
         "C1212 config &mdash; CAN template list"),
    ]
    topo_rows = "".join(f"<tr><td>{a}</td><td>{b}</td><td class=m>{c}</td></tr>"
                        for a, b, c in topo)

    # dash CAN templates: the id is self-checking wherever the name states one
    can_rows_dash = ""
    for c in dash["can"]:
        stated = f"0x{c['id']:03x}" in c["name"].lower()
        n_tx = sum(1 for e in c["chans"] if e["src"])
        n_rx = sum(1 for e in c["chans"] if e["dst"] and not e["src"])
        which = ", ".join(x for x in (f"{n_tx} sent" if n_tx else "",
                                      f"{n_rx} received" if n_rx else "") if x)
        can_rows_dash += (
            f'<tr><td>{esc(c["name"])}</td><td><code>0x{c["id"]:03X}</code></td>'
            f'<td class=m><code>0x{c["raw"]:08X}</code>'
            f'{" &middot; flagged" if c["flagged"] else ""}</td>'
            f'<td class=m>{"yes &mdash; matches" if stated else "&mdash;"}</td>'
            f'<td class=m>{which or "&mdash;"}</td></tr>')

    # Per-template byte maps, for the templates that bind a channel at all.
    layout_rows = ""
    for c in dash["can"]:
        if not any(e["chan"] for e in c["chans"]):
            continue
        def cell_label(e):
            if e["label"]:
                return esc(e["label"])
            return f'<span class=none>id {e["chan"]}</span>'

        cells = "".join(
            f'<tr><td class=n>{e["pos"]}</td><td>{cell_label(e)}</td>'
            f'<td class=m>{e["dir"] or "&mdash;"}</td></tr>'
            for e in c["chans"] if e["chan"])
        layout_rows += (f'<div class=card><b>{esc(c["name"])} &mdash; '
                        f'<code>0x{c["id"]:03X}</code></b>'
                        f'<table style="margin-top:8px"><thead><tr><th>Byte</th>'
                        f'<th>Channel</th><th>Dir</th></tr></thead>'
                        f'<tbody>{cells}</tbody></table></div>')

    # Cross-check across two independently parsed files: every byte the PDM
    # reads off an id the dash transmits must be a byte the dash actually
    # writes. One the PDM reads and the dash never writes is a live fault.
    slot_id = {s["slot"].split()[-1]: s["id"] for s in pdm["can_rx_ids"]}
    dash_tx = {c["id"]: {e["pos"] for e in c["chans"] if e["src"]}
               for c in dash["can"]}
    can_gaps = []
    for r in pdm["can_rx"]:
        sid = slot_id.get(str(r["msg"]).strip())
        if not sid:
            continue
        idn = int(sid, 16)
        if not dash_tx.get(idn):
            continue
        if int(r["offset"]) not in dash_tx[idn]:
            can_gaps.append((sid, r["offset"], r["chan"]))
    gap_html = ""
    if can_gaps:
        gap_html = (
            '<div class="note"><b>The PDM reads '
            + ("a byte" if len(can_gaps) == 1 else f"{len(can_gaps)} bytes")
            + ' the dash never writes.</b> '
            + "; ".join(f'<code>{esc(c)}</code> is read from <code>{sid}</code> '
                        f'byte&nbsp;{off}' for sid, off, c in can_gaps)
            + '. The dash&rsquo;s transmit template for that id binds a channel to '
            + ", ".join(f'byte&nbsp;{p}' for p in
                        sorted(dash_tx[int(can_gaps[0][0], 16)]))
            + ' and to nothing else, so that input can only ever read whatever the '
              'message pads with. Found by cross-checking the PDM XML against the '
              'dash binary &mdash; neither file is wrong on its own.</div>')

    event_rows = "".join(
        f'<tr><td>{esc(e["name"])}</td>'
        f'<td>{esc(e["value"]) or "&mdash;"}</td>'
        f'<td class=m><code>{e["raw"]}</code> @ <code>0x{e["offset"]:06X}</code></td></tr>'
        for e in dash["events"])

    maps = load_maps()
    maps_html = "".join(render_map(fn, label, m) for fn, label, m, _ in maps)
    lists_html = "".join(render_checklist(label, m) for _, label, m, _ in maps)
    written_md = [x for x in (write_checklist_md(fn, m, md) for fn, _, m, md in maps) if x]

    doc = document("BMW Z4 &mdash; MoTeC PDM, C1212 dash &amp; M800 configuration",
                   stylesheet(l_light, l_dark, EXTRA_CSS),
                   f"""
<h1>BMW Z4 &mdash; MoTeC configuration schematic</h1>
<p class="sub">MoTeC PDM (type {esc(pdm['pdmtype'])}, serial {esc(pdm['serial'])}) &middot;
MoTeC C1212 dash logger &middot; MoTeC M800 engine calibration</p>
<p class="meta">PDM decoded from <code>{esc(PDM_FILE)}</code> &middot;
dash from <code>{esc(DASH_FILE)}</code> &middot;
ECU from <code>{esc(ECU_FILE)}</code> &middot; generated {esc(date_str)}</p>

<div class="note"><b>{len(dead)} outputs can never switch on.</b>
Pin 6 &ldquo;ABS power 40/2&rdquo; and pin 7 &ldquo;ABS power 25&rdquo; are configured at 25 A
each with a completely empty condition array &mdash; no operations, not even a constant.
Their sister feed on pin 5 is driven by <code>kill sw is ON</code>. Rows marked in red below.</div>
<div class="note i">{PDM_NARR['resolved']}</div>

<h2>Signal legend</h2>
<div class="legend">{''.join(f'<span class="lg"><i style="background:var(--c-{k})"></i>{esc(x["label"])}</span>' for k, x in LEGEND.items())}</div>

<h2>PDM &mdash; hardwired inputs</h2>
<section class="conn"><header><h3>Input pins</h3>
<p>{len(pdm['inputs'])} of the available pins are named. Each also exposes a
<code>.Voltage</code> channel used by the wiper park logic.</p></header>
<div class="grid inp"><div class="hd"><span class="pn">Pin</span><span class="sw"></span>
<span class="ds">Channel</span><span class="fn">Also provides</span></div>
{in_rows}</div></section>

<h2>PDM &mdash; power outputs</h2>
<section class="conn"><header><h3>Output pins</h3>
<p>{len(pdm['outputs'])} outputs. Retry column reads <i>count</i> &times; <i>delay</i>.
Groups are OR&rsquo;d; terms inside a group are AND&rsquo;d.</p></header>
<div class="grid"><div class="hd"><span class="pn">Pin</span><span class="sw"></span>
<span class="ds">Load</span><span class="am">Limit</span><span class="rt">Retry</span>
<span class="tg">Trigger as configured</span></div>
{out_rows}</div></section>

<h2>PDM &mdash; named conditions</h2>
<p class="meta">{len(pdm['conditions'])} intermediate channels the output triggers are built
from. <code>toggles</code> marks a latch flipped by a momentary press.</p>
<div class="kp">{cond_rows}</div>

<h2>PDM &mdash; operator legend</h2>
<p class="meta">Resolved against {esc(OPS_SOURCE[0])} &mdash; {esc(OPS_SOURCE[1])}.</p>
{'<table><thead><tr><th>Code</th><th>Operator</th><th>Shown as</th><th>Confidence</th><th>Basis</th><th>In this config</th></tr></thead><tbody>' + op_rows + '</tbody></table>'}
<div class="note i">{PDM_NARR['legend_footnote']}</div>
<div class="note w">{PDM_NARR['hysteresis']}</div>

<h2>PDM &mdash; CAN receive</h2>
<h3 class="sec">Message slots</h3>
<table><thead><tr><th>Slot</th><th>CAN ID</th><th>Format</th><th>Msg timeout</th></tr></thead>
<tbody>{rxid_rows}</tbody></table>
<h3 class="sec">Decoded channels</h3>
<table><thead><tr><th>Channel</th><th>Slot</th><th>Offset</th><th>Mask</th>
<th>Ch. timeout</th></tr></thead><tbody>{rx_rows}</tbody></table>
<div class="note i">{PDM_NARR['timeouts']}</div>

<h2>PDM &mdash; CAN transmit</h2>
<div class="note i"><b>Standard telemetry set</b> at base {esc(pdm['std']['base'])}
({esc(pdm['std']['type'])}), {esc(pdm['std']['rate'])} Hz.
Enabled: {esc(', '.join(pdm['std']['on']))}. Disabled: {esc(', '.join(pdm['std']['off']))}.</div>
<div class="cards">{tx_cards}</div>

<h2>PDM &mdash; keypads</h2>
<p class="meta">{len(pdm['keypads'])} keypads declared. Buttons arrive on slot 2 (0x11A) and
are decoded bit-by-bit in the receive table above.</p>
<div class="kp">{kp_cards}</div>
<p style="margin-top:10px">{chips(keypad_names)}</p>

<h2>Findings</h2>
{fin_html}

<h2>C1212 dash logger &mdash; {esc(dash['name'])}</h2>
<p class="meta">{dash['size']:,} bytes. Binary, no published schema. Much of what follows is
still the embedded string tables read literally, but no longer all of it: the CAN ids, the
alarm thresholds and their per-channel scaling, the pin-to-channel bindings and the CAN
message byte layouts are decoded, each against an anchor stated where it is claimed. Every
section below says which it is, and the offset map records the evidence.</p>

<h3 class="sec">Pin inventory
({sum(len(d['pins']) for d in dash['devices'])} across {len(dash['devices'])} devices)</h3>
<div class="note w">{DASH_NARR['pin_ordinals']}</div>
<div class="legend">{''.join(f'<span class="lg"><i style="background:var(--c-{k})"></i>{esc(x["label"])}</span>' for k, x in DASH_LEGEND.items())}</div>
{dev_sections}
<div class="note i">{DASH_NARR['pin_calibration']}</div>

<h3 class="sec">CAN templates ({len(dash['can'])})</h3>
<div class="note i">{DASH_NARR['can_ids']}</div>
<table><thead><tr><th>Template</th><th>CAN id</th><th>Raw at +0x1FB4</th>
<th>Name states it</th><th>Channels</th></tr></thead><tbody>
{can_rows_dash}
</tbody></table>

<h3 class="sec">CAN message layouts</h3>
<div class="note i">{DASH_NARR['can_layouts']}</div>
{gap_html}
<div class=cards>{layout_rows}</div>
<div class="note w">{DASH_NARR['can_unsettled']}</div>
<h3 class="sec">User channel list ({len(dash['channels'])})</h3>
<p>{chips(dash['channels'])}</p>
<h3 class="sec">Display screens ({len(dash['screens'])})</h3>
<div class="note i">{DASH_NARR['display_screens'].format(screens=len(dash['screens']))}</div>
<div class="cards">
{''.join(f'<div class=card><b>Screen {i+1}</b> <span class=m>{len(sc)} fields</span>'
         f'<p>{chips(sc)}</p></div>' for i, sc in enumerate(dash['screens']))}
</div>
<p class="meta" style="margin-top:12px">{len(dash['fields'])} distinct labels across all
screens &mdash; several repeat, which is why the totals differ.</p>
<div class="cards">
<div class=card><b>Alarms &amp; buttons</b><table style="margin-top:6px"><thead><tr><th>Name</th><th>Threshold</th><th>Raw</th></tr></thead><tbody>{event_rows}</tbody></table></div>
<div class=card><b>Sensor calibrations referenced</b><p>{chips(dash['cals'])}</p></div>
<div class=card><b>Display</b><p>{chips([dash['display']])}</p></div>
</div>

<h2>M800 calibration &mdash; {esc(ecu['name'])}</h2>
<p class="meta">{ecu['size']:,} bytes, fixed size. Tables are packed 16-bit data with no
axis labels in the file.</p>

<div class="note w"><b>This file is a test configuration, and one section of it reflects that.</b>
<code>{esc(ECU_FILE)}</code> is byte-identical to the copy in the ECU Manager folder, so it is
the file it claims to be &mdash; but it is a &ldquo;test&rdquo; save, and that matters for
exactly one thing. The <b>channel selection list is populated only in test configs</b> ({this_n}
here, {next((p["n"] for p in peers if p["n"] and p["n"] != this_n), 0)} in the February save,
empty in every other Z4 tune), so that section describes a
datalogging session rather than how the car normally runs. Everything else is common
property: the auxiliary output table reads <code>05 06 09 09 0B 03</code> and the lambda
byte reads <code>0x08</code> in <i>every</i> Z4 calibration from 2021 to 2025, test or not.
The IO mapping below does not depend on which Z4 file was opened.</div>

<div class="note">{ECU_NARR['no_pinout'].format(size=f"{ecu['size']:,}")}</div>

{render_input_pins()}

<h3 class="sec">Custom data sets &mdash; {this_n} entries across
{len(mine_sets)} of {DSET_COUNT} sets</h3>
<div class="note i">{ECU_NARR['data_sets'].format(set_len=DSET_LEN, set_count=DSET_COUNT)}</div>
<div class="note i"><b>What this region is, is now settled by evidence rather than shape.</b>
Comparing the {len(peers)} tunes in the ECU Manager folder: the factory
<code>Start.e35</code> and {len(empties) - 1} others leave the region empty, and {len(filled)}
populate it &mdash; the two &ldquo;test&rdquo; saves, plus
<code>Z4 LambdaChange.e35</code>, which was derived from one of them and carries its sets
unchanged. {rel}
A region that is blank in the factory file, filled in only on test tunes, and edited a set
at a time is a user-built channel selection &mdash; a logging or telemetry set. It
is not fixed data. The region is bounded exactly: <code>Z4 config 2_1_25.e35</code> and
<code>Z4 config 2_1_25test.e35</code> are byte-identical apart from
<code>0x3A&ndash;0xB9</code>, the config-name string, and one byte at
<code>0x6FE6</code> &mdash; the same tune with logging configured, and nothing else
touched.</div>
<table><thead><tr><th>File</th><th>Channels</th><th></th></tr></thead>
<tbody>{peer_rows}</tbody></table>

<div class="note w">{ECU_NARR['channel_names'].format(n_anchors=len(ANCHORS), anchor_max=26, anchor_list=esc(', '.join(f'{k}={v}' for k, v in sorted(ANCHORS.items()))))}</div>
<table><thead><tr><th>#</th><th>ID</th><th>Channel</th><th></th></tr></thead>
<tbody>{ecu_rows}</tbody></table>

<h3 class="sec">Located by controlled edit &mdash; lambda sensor setup</h3>
<div class="note i">{ECU_NARR['lambda_edit']}</div>

<h3 class="sec">Located by controlled edit &mdash; auxiliary output table</h3>
<div class="note i">{ECU_NARR['aux_edit']}</div>
<div class="note i">{ECU_NARR['aux_encoding']}</div>
<div class="note w">{ECU_NARR['aux_caution']}</div>

<h3 class="sec">Readable text</h3>
<div class="cards">
<div class=card><b>Calibration notes, verbatim</b>
<p class=m>{'<br>'.join(esc(n) for n in ecu['notes'])}</p></div>
<div class=card><b>Other identifiers found</b><p>{chips(ecu['other'])}</p>
<p class=m>Both are user-nameable table labels, not channels.</p></div>
</div>

<h3 class="sec">CAN interface</h3>
<p class="meta">What the ECU puts on the bus, according to the devices that consume it.
This is the part of the M800 configuration that is verifiable from the files present.</p>
<table><thead><tr><th>Link</th><th>Evidence</th><th>Source</th></tr></thead>
<tbody>{topo_rows}</tbody></table>

<h3 class="sec">To go further &mdash; two screens in ECU Manager</h3>
<div class="note i">Both remaining gaps close by opening
<code>{esc(ECU_FILE)}</code> in <code>ECU Manager 3.5</code>, and
neither can be closed by more work on the binary.
<b>Both were opened on 11 Aug 2026, and both closed.</b> The Custom Data Sets
screen confirmed the channel list and its zero-based ids; the Input Pins Setup screens gave
the pinout &mdash; and then the pinout turned out to be in the file all along, one byte per
channel at <code>0x08932</code>, so this section is now rebuilt from the calibration rather
than from either screen. What remains needs neither: id&nbsp;391 is past the end of the
extracted name run, and the digital/switch input FUNCTION table has no known offset, since
the save that was thought to have located it was reassigning pins instead.</div>
<div class="note w">{ECU_NARR['why_not_differencing']}</div>

<h2>Binary offset maps</h2>
<p class="meta">What has been located inside the two undocumented binaries, and the evidence
for each entry. <code>confirmed</code> = pinned by a controlled edit or verified across every
record; <code>probable</code> = location solid, meaning inferred; <code>candidate</code> =
observed but not attributed. Rendered from the JSON maps, which
<code>diff_e35.py</code> reads and grows.</p>
{maps_html}

<h2>Mapping checklists</h2>
<div class="note i">{ECU_NARR['minimal_pair']}</div>
{lists_html}

<footer>Colour marks the signal class and is a scanning aid only &mdash; every pin carries
its designation and function in text, so nothing depends on colour alone. The PDM section is
parsed from the XML and is complete. The dash and ECU sections come from undocumented
binaries and are partial: part string extraction, part decoded structure, with each decode
stated where it is claimed and evidenced in the offset map. Absence of an item still means
it was not readable, not that it is absent from the configuration.
Built by <code>build.py</code> from the three source files in this directory.
</footer>
""")

    out = pathlib.Path(out or (HERE / "z4_pinout_schematic.html"))
    out.write_text(doc, encoding="utf-8", newline="\n")
    print(f"wrote {out}  ({len(pdm['outputs'])} outputs, {len(pdm['inputs'])} inputs, "
          f"{len(pdm['conditions'])} conditions, {len(findings)} findings, "
          f"{len(maps)} offset map(s))")
    for md in written_md:
        print(f"wrote {DOCS / md}")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Build the BMW Z4 MoTeC schematic.")
    ap.add_argument("--out", help="output HTML path")
    ap.add_argument("--date", help='date stamp, e.g. "14 Sep 2026"')
    a = ap.parse_args()
    build(a.date, a.out)
