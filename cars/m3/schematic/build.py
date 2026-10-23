#!/usr/bin/env python3
"""
Ravin M3 — pinout schematic builder.

Reads the JSON data files the car's car.json names, from ../data/ and ../ecu/,
and writes a self-contained HTML schematic.

    python3 build.py                        # -> ravin_m3_pinout_schematic.html
    python3 build.py --out my_schematic.html
    python3 build.py --date "14 Sep 2026"

To update the schematic, edit the JSON — you should never need to touch this file.

  ../data/m150.json     M150 connectors A–D, one entry per pin
  ../data/pdm32.json    PDM32 Black/Grey connectors, keypad, power feeds
  ../ecu/resources.json M1 calibration — what the ECU is configured to do, kept
                        apart from the harness because it is a different fact
                        about the car and this builder is only one of its readers

When ../ecu/resources.json has any assignments filled in, the M150 tables gain
an "ECU assignment" column and a reconciliation summary appears, automatically
flagging pins that are wired but unassigned, or assigned but unwired.
"""
import json, html, argparse, datetime, pathlib, re, sys

HERE = pathlib.Path(__file__).parent
CAR = HERE.parent                             # cars/m3/
DATA = CAR / "data"                           # what is wired: harness and PDM
ECU = CAR / "ecu"                             # what the ECU is configured to do

# model.py is shared by every car and lives at the repo root — cars/<car>/schematic/
# is three levels down from it. Everything else here resolves from __file__ too, so
# the tree can be moved without editing anything.
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
import model
from render import cvd
from render.page import document
from render.style import stylesheet
from parsers import motec_m1pkg

FLAG_ORDER = {"crit": 0, "warn": 1, "": 2}


# ---------------------------------------------------------------- data loading
def load():
    # car.json says which device is which file. Driving the build off it rather
    # than off hard-coded names means the manifest cannot quietly describe a
    # different car from the one being rendered.
    car = json.loads((CAR / "car.json").read_text(encoding="utf-8"))
    devices = car["devices"]
    missing = [f'{k}: source/{v["file"]}' for k, v in devices.items()
               if not (CAR / "source" / v["file"]).exists()]
    missing += [f'{k}: {v["data"]}' for k, v in devices.items()
                if v.get("data") and not (CAR / v["data"]).exists()]
    if missing:
        raise SystemExit("car.json names files that do not exist:" + chr(10) +
                         chr(10).join("  " + m for m in missing))

    m150 = json.loads((CAR / devices["harness"]["data"]).read_text(encoding="utf-8"))
    pdm = json.loads((CAR / devices["pdm"]["data"]).read_text(encoding="utf-8"))
    ecu_path = CAR / devices["ecu"]["data"]
    ecu = json.loads(ecu_path.read_text(encoding="utf-8")) if ecu_path.exists() else {}
    # The list of assignable functions is firmware knowledge and lives once, in
    # formats/. The car records only which resource each is bound to. Checked
    # rather than trusted: nothing else would notice the two drifting apart.
    fw_key = (ecu.get("functions") or {}).get("from")
    if fw_key:
        fw = json.loads((ROOT / "formats" / "m1_io_resources.json")
                        .read_text(encoding="utf-8"))["firmwares"].get(fw_key)
        if fw is None:
            raise SystemExit(f"ecu/resources.json names firmware {fw_key!r}, which "
                             f"formats/m1_io_resources.json does not describe")
        bad = motec_m1pkg.check_bindings(ecu["functions"]["bound"], fw["parameters"])
        if bad:
            raise SystemExit(f"ecu/resources.json disagrees with the {fw_key} parameter "
                             f"list: " + "; ".join(bad) +
                             ". Regenerate with parsers/motec_m1pkg.py --resources.")
    return m150, pdm, ecu


def apply_ecu(m150, ecu):
    """Reconcile the harness drawing against the M1 calibration, pin by pin.

    Thin now. The merging and the reporting are model.reconcile(), which knows
    nothing about pins, harnesses or MoTeC — it takes several sources' claims
    about one field and says what disagreed. What stays here is the vocabulary:
    which source is which, and that a pin the harness populates and the
    calibration does not is called "wired, not assigned".

    comparable=False is the substantive call. The two sides name the same pin in
    different vocabularies — "IAT plenum" against "Analogue Temperature Input 5"
    — so presence reconciles and wording does not. Comparing the strings would
    report every populated pin as a conflict.

    Returns (has_ecu, findings). Mutates pins in place, adding:
      p['ecu']       assigned M1 function, or ''
      p['verdict']   'ok' | 'unassigned' | 'unwired' | ''
      p['prov']      provenance of the value shown, as 'origin/confidence'
    """
    assign = {k: v.strip() for k, v in (ecu.get("assignments") or {}).items()}
    has = any(assign.values())
    # Declared once per source and defaulted down; a pin overrides only where it
    # differs. The harness side is a printed drawing at a stated revision, so it
    # is entered and confirmed — typed, but not thereby weak.
    harness_prov = m150.get("provenance") or "entered/confirmed"
    ecu_prov = ecu.get("provenance") or "parsed/confirmed"

    # Verdict is this repo's name for a generic finding. `unmatched` means one
    # source populated the field and another that speaks to it did not; which
    # side is blank is what picks the word.
    VERDICT = {"harness": "unassigned", "calibration": "unwired"}

    findings = []
    for conn in m150["connectors"]:
        for p in conn["pins"]:
            p["ecu"], p["verdict"], p["prov"] = "", "", ""
            res = p.get("resource", "")
            if not has or not res:
                continue
            path = f'm3.m150.{conn["id"]}.{p["pin"]:02d}.function'
            claims = [model.Claim(
                path, p.get("function"),
                model.field_provenance(p, "function", harness_prov),
                source="harness")]
            # The calibration speaks about every resource it lists, and a listed
            # resource with no function is it saying "nothing here" — which is
            # the finding, not the absence of one. A resource it does not list
            # at all leaves it silent, and silence reconciles with anything.
            if res in assign:
                claims.append(model.Claim(path, assign[res], ecu_prov,
                                          source="calibration"))
            p["ecu"] = assign.get(res, "")
            _, prov, found = model.reconcile(claims, comparable=False)
            p["prov"] = "/".join(prov)
            unmatched = [f for f in found if f.kind == "unmatched"]
            if not unmatched:
                p["verdict"] = "ok" if (p["ecu"] and (p.get("function") or "").strip()) else ""
                continue
            p["verdict"] = VERDICT.get(unmatched[0].have.source, "")
            if not p.get("flag"):
                p["flag"] = "warn"
            findings.append({
                "pin": f'{conn["id"]}{p["pin"]:02d}', "resource": res,
                "harness": (p.get("function") or "").strip() or "—",
                "ecu": p["ecu"] or "— not in use —",
                "verdict": p["verdict"],
            })
    return has, findings


# ------------------------------------------------------------------- rendering
def esc(s):
    return html.escape(str(s or ""))


def cell(v, cls):
    return f'<span class="{cls}">{esc(v) if v else "<span class=none>—</span>"}</span>'


def pin_rows(pins, cols, has_ecu):
    out = []
    for p in pins:
        klass = "pin" + (" f-" + p["flag"] if p.get("flag") else "")
        r = [f'<div class="{klass}">',
             f'<span class="pn">{p["pin"]}</span>',
             f'<span class="sw" style="background:var(--c-{p["type"]})"></span>',
             f'<span class="ds">{esc(p["designation"])}</span>']
        for key, cls in cols:
            r.append(cell(p.get(key), cls))
        if has_ecu:
            v = p.get("verdict", "")
            if not p.get("resource"):
                body = '<span class=none>n/a</span>'   # not an M1-assignable pin
            elif p.get("ecu"):
                body = esc(p["ecu"]) + (" ✕" if v in ("unassigned", "unwired") else "")
            else:
                body = '<span class=none>not in use</span>' + (" ✕" if v == "unassigned" else "")
            r.append(f'<span class="ec v-{v}">{body}</span>')
        r.append("</div>")
        out.append("".join(r))
    return "".join(out)


def connector(c, cols, has_ecu, headers):
    hd = ('<div class="hd"><span class="pn">Pin</span><span class="sw"></span>'
          '<span class="ds">Designation</span>'
          + "".join(f'<span class="{cls}">{h}</span>' for (_, cls), h in zip(cols, headers))
          + ('<span class="ec">ECU assignment</span>' if has_ecu else "") + "</div>")
    return (f'<section class="conn"><header><h3>{esc(c["title"])}</h3>'
            f'<p>{esc(c["sub"])}</p></header><div class="grid">{hd}'
            f'{pin_rows(c["pins"], cols, has_ecu)}</div></section>')


def legend(d):
    return "".join(f'<span class="lg"><i style="background:var(--c-{k})"></i>{esc(v["label"])}</span>'
                   for k, v in d.items())


def css_vars(*legends):
    seen, light, dark = set(), [], []
    for lg in legends:
        for k, v in lg.items():
            if k in seen:
                continue
            seen.add(k)
            light.append(f"--c-{k}:{v['light']};")
            dark.append(f"--c-{k}:{v['dark']};")
    return "".join(light), "".join(dark)


def shown(filename):
    """What a page prints for a source file. The data keeps the real name and
    only the rendering changes — see model.display_name for why the file is not
    renamed instead. Resolves by filename, so a provenance string read out of
    ecu/resources.json gets the same label as car.json's own field."""
    devices = json.loads((CAR / "car.json").read_text(encoding="utf-8"))["devices"]
    return model.display_name(devices, filename)


def table(headers, rows, widths=None):
    th = "".join(f"<th>{esc(h)}</th>" for h in headers)
    tr = ""
    for r in rows:
        cells = ""
        for v in r:
            if isinstance(v, tuple):
                val, fl = v
                style = ' style="color:var(--crit);font-weight:600"' if fl == "crit" else ""
                cells += f"<td{style}>{esc(val)}</td>"
            else:
                cells += f"<td>{esc(v)}</td>"
        tr += f"<tr>{cells}</tr>"
    return f"<table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>"


EXTRA_CSS = """
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(__MINW__px,1fr));gap:16px}
.conn{background:var(--s1);border:1px solid var(--bd);border-radius:8px;overflow:hidden;break-inside:avoid}
.pin,.hd{display:grid;grid-template-columns:__GRID__;gap:10px;
align-items:baseline;padding:5px 14px;font-size:12.5px;border-bottom:1px solid var(--gl)}
.sw{width:4px;height:11px;border-radius:2px;align-self:center}
.ds{font-weight:600;color:var(--tp)}
.fn{color:var(--ts);text-wrap:balance}
.wc,.nt{font-size:11px;color:var(--tm);line-height:1.3}
.ec{font-size:11.5px;color:var(--ts);line-height:1.3}
.ec.v-unassigned,.ec.v-unwired{color:var(--crit);font-weight:600}
.ec.v-ok{color:var(--ts)}
.none{color:var(--bl);font-weight:400}
.f-crit .nt{color:var(--crit);font-weight:600}
.f-warn .nt{color:var(--ts);font-weight:600}
table{width:100%;border-collapse:collapse;background:var(--s1);border:1px solid var(--bd);
border-radius:8px;overflow:hidden;font-size:12.5px}
.kp{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:8px}
.k{background:var(--s1);border:1px solid var(--bd);border-radius:6px;padding:8px 11px;font-size:12.5px}
.k b{display:block;font-size:11px;color:var(--tm);font-weight:600}
@media print{body{background:#fff}.wrap{max-width:none;padding:0}
.cols{grid-template-columns:1fr 1fr}.conn{page-break-inside:avoid}}
"""


def build(date_str=None, out=None):
    m150, pdm, ecu = load()
    has_ecu, findings = apply_ecu(m150, ecu)
    date_str = date_str or datetime.date.today().strftime("%d %b %Y").lstrip("0")

    l_light, l_dark = css_vars(m150["legend"], pdm["legend"])

    # Measured here rather than asserted in the footer prose: the figure that used
    # to be quoted was computed by a method that compared only *consecutive*
    # legend entries, which is why it never caught `pwr` and `hpo` being the same
    # colour — they sit 1st and 8th in the PDM legend. render/cvd.py compares every
    # pair, and render/test_palette.py fails the suite if a legend regresses.
    def closest(which, lg):
        d, vision, k1, k2 = cvd.floor(lg)
        return (f"on the {which} legend “{lg[k1]['label']}” and “{lg[k2]['label']}”, "
                f"ΔE {d:.1f} under {cvd.VISION_NAMES[vision]}")

    palette_note = (
        "Every pair of legend colours is checked at build time for colour-vision "
        "deficiency — CIEDE2000 over a Viénot 1999 simulation of protanopia and "
        "deuteranopia, the two that between them affect about one man in twelve. "
        f"The closest pair is {closest('M150', m150['legend'])}; "
        f"{closest('PDM32', pdm['legend'])}.")
    m_cols = [("function", "fn"), ("wire", "wc"), ("note", "nt")]
    m_head = ["Function", "Wire", "Note"]
    p_cols = [("load", "fn"), ("trigger", "wc"), ("note", "nt")]
    p_head = ["Load", "Trigger", "Note"]

    grid = ("32px 4px 106px minmax(140px,1.35fr) 92px minmax(90px,.95fr)"
            + (" minmax(150px,1.2fr)" if has_ecu else ""))
    minw = 760 if has_ecu else 600

    # -- reconciliation block
    recon = ""
    if has_ecu:
        findings.sort(key=lambda f: (f["verdict"], f["pin"]))
        na = sum(1 for f in findings if f["verdict"] == "unassigned")
        nu = sum(1 for f in findings if f["verdict"] == "unwired")
        rows = [[f["pin"], f["resource"], f["harness"], f["ecu"],
                 "wired, not assigned" if f["verdict"] == "unassigned" else "assigned, no wire"]
                for f in findings]
        cal = ecu.get("calibration") or "unnamed calibration"
        src = ecu.get("read_from") or ecu.get("source") or ""
        recon = (f'<h2>Harness ↔ ECU reconciliation</h2>'
                 f'<div class="note w"><b>{len(findings)} discrepancies</b> — '
                 f'{na} wired but not assigned, {nu} assigned with no wire. '
                 f'Calibration: <b>{esc(cal)}</b>{" · " + esc(src) if src else ""}. '
                 f'Pins where both sides are populated are shown in the tables above for '
                 f'human review — the names rarely match exactly, so they are not auto-compared.</div>'
                 + (table(["Pin", "M1 resource", "Harness function", "ECU assignment", "Verdict"], rows)
                    if rows else ""))
    else:
        # The firmware is parsed and the calibration is not, and the difference
        # matters: knowing the package tells you what the ECU can do, not what
        # it has been told to do. Both belong here, labelled.
        # The assignable-function list, parsed out of the M1 package. Counted
        # rather than asserted, so the page cannot claim a number the data does
        # not have.
        bound = (ecu.get("functions") or {}).get("bound") or {}
        fn_total = len(bound)
        fn_filled = sum(1 for v in bound.values() if str(v).strip())
        groups = sorted({k.split(".")[0] for k in bound})
        fn_groups = len(groups)
        fn_top = groups[:3]
        fw = ecu.get("firmware") or {}
        fw_html = ""
        if fw:
            bits = " · ".join(x for x in (
                esc(fw.get("firmware")), esc(fw.get("version")),
                esc(fw.get("version_name")),
                f'system {esc(fw["system_version"])}' if fw.get("system_version") else "",
                f'vehicle {esc(fw["vehicle_id"])}' if fw.get("vehicle_id") else "") if x)
            fw_html = (f'<div class="note"><b>ECU firmware: {esc(fw.get("hardware"))} '
                       f'running {bits}.</b> Read from '
                       f'<code>{esc(shown(fw.get("source")))}</code> by '
                       f'<code>{esc(fw.get("read_by"))}</code>. An M1 package carries '
                       f'firmware only &mdash; the strategy and its table definitions &mdash; '
                       f'so it says what this ECU <i>can</i> do, not what it has been '
                       f'configured to do. The resource assignments are not in it and are '
                       f'not recoverable from any file on this car.</div>')
        recon = ('<h2>Harness ↔ ECU reconciliation</h2>' + fw_html + '<div class="note w">'
                 '<b>No calibration loaded.</b> Fill in <code>ecu/resources.json</code> — '
                 'map each M1 resource name to the function the calibration assigns it — then '
                 're-run <code>build.py</code>. The M150 tables gain an ECU column and every '
                 'wired-but-unassigned or assigned-but-unwired pin is listed here automatically.'
                 + (f' The <b>{fn_total} assignable functions</b> this firmware exposes are '
                    f'listed under <code>functions.bound</code>, parsed out of the package '
                    f'rather than typed, across {fn_groups} groups '
                    f'({esc(", ".join(fn_top))}, …). That is the screen you read in M1 Tune, '
                    f'so filling that side and inverting it is less error-prone than working '
                    f'from the resource names. {fn_filled} of them are filled in.'
                    if fn_total else "") + '</div>')

    can_rows = [[c["bus"], c["pins"], c["device"], c["term"],
                 (c["status"], "crit") if "single-terminated" in c["status"] else c["status"]]
                for c in m150["can"]]
    feed_rows = [[f["pins"], f["circuit"], f["output"], f["rating"],
                  (f["trigger"], f["flag"])] for f in pdm["feeds"]]

    doc = document(f"Ravin M3 — MoTeC M150 &amp; AiM PDM32 pinout schematic",
                   stylesheet(l_light, l_dark,
                              EXTRA_CSS.replace("__GRID__", grid)
                                       .replace("__MINW__", str(minw))),
                   f"""
<h1>Ravin M3 — pinout schematic</h1>
<p class="sub">MoTeC M150 engine harness · AiM PDM32 power distribution</p>
<p class="meta">M150 side from {esc(m150['source'])} · PDM32 side decoded from
{esc(pdm['source'])} · Generated {esc(date_str)}</p>

<div class="note"><b>One confirmed fault is marked in red below.</b>
PDM Black 12/23 drives the headlights at 20 A but its trigger is hard-coded to constant zero,
so the output can never turn on. The second, Grey 24/25 switching on with ignition <b>OFF</b>,
is gone as of the 22 Oct 2026 configuration: all four MoTeC / coil / injector / VSS feeds
now switch on the Power key.</div>
<div class="note w"><b>Amber rows are items to verify.</b>
CAN3 (ECU ↔ PDM) is terminated only at the AiM end · CAN 2 accessories are fed from two
sources · brake/tail output is permanently on · the transponder feed is missing from the
layout sheet · the alternator output (Grey 7) is now enabled, while the field is on M150 HB9 ·
new fuel pump 1 (Grey 4) starts at 31 rpm, its pair at 50.</div>
<div class="note w"><b>This configuration was edited after it was last sent to the PDM.</b>
Three text alarms added on 23 Oct 2026 — OIL TEMP HOT, LOW FUEL PRESSURE and LOW FUEL LEVEL —
may not be on the device until it is sent again.</div>

<h2>M150 — signal legend</h2>
<div class="legend">{legend(m150['legend'])}</div>
<div class="cols">{''.join(connector(c, m_cols, has_ecu, m_head) for c in m150['connectors'])}</div>

{recon}

<h2>M150 — CAN bus topology</h2>
{table(["Bus","M150 pins","Device","Termination","Status"], can_rows)}

<h2>AiM PDM32 — output legend</h2>
<div class="legend">{legend(pdm['legend'])}</div>
<div class="cols">{''.join(connector(c, p_cols, False, p_head) for c in pdm['connectors'])}</div>

<h2>PDM32 — power feeds to the MoTeC side</h2>
{table(["PDM pins","Circuit","Output","Rating","Trigger as configured"], feed_rows)}

<h2>PDM32 — CAN keypad map</h2>
<div class="kp">{''.join(f'<div class="k"><b>{esc(k["key"])}</b>{esc(k["function"])}</div>' for k in pdm['keypad'])}</div>

<footer>Colour marks the signal class and is a scanning aid only — every pin carries its
designation and function in text, so nothing depends on colour alone. {esc(palette_note)}
Prints to A4/Letter in two columns. Built by <code>build.py</code> from <code>data/*.json</code>.</footer>
""")

    out = pathlib.Path(out or (HERE / "ravin_m3_pinout_schematic.html"))
    out.write_text(doc, encoding="utf-8", newline="\n")
    n = sum(len(c["pins"]) for c in m150["connectors"]) + sum(len(c["pins"]) for c in pdm["connectors"])
    print(f"wrote {out}  ({n} pins"
          + (f", {len(findings)} ECU discrepancies)" if has_ecu else ", no calibration loaded)"))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Build the Ravin M3 pinout schematic.")
    ap.add_argument("--out", help="output HTML path")
    ap.add_argument("--date", help='date stamp, e.g. "14 Sep 2026"')
    a = ap.parse_args()
    build(a.date, a.out)
