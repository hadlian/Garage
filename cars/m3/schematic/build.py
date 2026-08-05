#!/usr/bin/env python3
"""
Ravin M3 — pinout schematic builder.

Reads the JSON data files in ./data/ and writes a self-contained HTML schematic.

    python3 build.py                        # -> ravin_m3_pinout_schematic.html
    python3 build.py --out my_schematic.html
    python3 build.py --date "14 Sep 2026"

To update the schematic, edit the JSON — you should never need to touch this file.

  data/m150.json           M150 connectors A–D, one entry per pin
  data/pdm32.json          PDM32 Black/Grey connectors, keypad, power feeds
  data/ecu_resources.json  M1 calibration: resource name -> assigned function

When data/ecu_resources.json has any assignments filled in, the M150 tables gain
an "ECU assignment" column and a reconciliation summary appears, automatically
flagging pins that are wired but unassigned, or assigned but unwired.
"""
import json, html, argparse, datetime, pathlib, re, sys

HERE = pathlib.Path(__file__).parent
DATA = HERE / "data"

# model.py is shared by every car and lives at the repo root — cars/<car>/schematic/
# is three levels down from it. Everything else here resolves from __file__ too, so
# the tree can be moved without editing anything.
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
import model

FLAG_ORDER = {"crit": 0, "warn": 1, "": 2}


# ---------------------------------------------------------------- data loading
def load():
    m150 = json.loads((DATA / "m150.json").read_text(encoding="utf-8"))
    pdm = json.loads((DATA / "pdm32.json").read_text(encoding="utf-8"))
    ecu_path = DATA / "ecu_resources.json"
    ecu = json.loads(ecu_path.read_text(encoding="utf-8")) if ecu_path.exists() else {}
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


def build(date_str=None, out=None):
    m150, pdm, ecu = load()
    has_ecu, findings = apply_ecu(m150, ecu)
    date_str = date_str or datetime.date.today().strftime("%d %b %Y").lstrip("0")

    l_light, l_dark = css_vars(m150["legend"], pdm["legend"])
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
                       f'<code>{esc(fw.get("source"))}</code> by '
                       f'<code>{esc(fw.get("read_by"))}</code>. An M1 package carries '
                       f'firmware only &mdash; the strategy and its table definitions &mdash; '
                       f'so it says what this ECU <i>can</i> do, not what it has been '
                       f'configured to do. The resource assignments are not in it and are '
                       f'not recoverable from any file on this car.</div>')
        recon = ('<h2>Harness ↔ ECU reconciliation</h2>' + fw_html + '<div class="note w">'
                 '<b>No calibration loaded.</b> Fill in <code>data/ecu_resources.json</code> — '
                 'map each M1 resource name to the function the calibration assigns it — then '
                 're-run <code>build.py</code>. The M150 tables gain an ECU column and every '
                 'wired-but-unassigned or assigned-but-unwired pin is listed here automatically.</div>')

    can_rows = [[c["bus"], c["pins"], c["device"], c["term"],
                 (c["status"], "crit") if "single-terminated" in c["status"] else c["status"]]
                for c in m150["can"]]
    feed_rows = [[f["pins"], f["circuit"], f["output"], f["rating"],
                  (f["trigger"], f["flag"])] for f in pdm["feeds"]]

    doc = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ravin M3 — MoTeC M150 &amp; AiM PDM32 pinout schematic</title>
<style>
:root{{color-scheme:light;--s1:#fcfcfb;--pg:#f9f9f7;--tp:#0b0b0b;--ts:#52514e;--tm:#898781;
--gl:#e1e0d9;--bl:#c3c2b7;--bd:rgba(11,11,11,.10);--crit:#d03b3b;--warn:#fab219;--good:#0ca30c;{l_light}}}
@media(prefers-color-scheme:dark){{:root:where(:not([data-theme=light])){{color-scheme:dark;
--s1:#1a1a19;--pg:#0d0d0d;--tp:#fff;--ts:#c3c2b7;--tm:#898781;--gl:#2c2c2a;--bl:#383835;
--bd:rgba(255,255,255,.10);{l_dark}}}}}
:root[data-theme=dark]{{color-scheme:dark;--s1:#1a1a19;--pg:#0d0d0d;--tp:#fff;--ts:#c3c2b7;
--tm:#898781;--gl:#2c2c2a;--bl:#383835;--bd:rgba(255,255,255,.10);{l_dark}}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--pg);color:var(--tp);
font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased}}
.wrap{{max-width:1400px;margin:0 auto;padding:32px 24px 64px}}
h1{{font-size:24px;margin:0 0 4px;letter-spacing:-.01em}}
.sub{{color:var(--ts);margin:0 0 4px}}
.meta{{color:var(--tm);font-size:12px;margin:0 0 24px}}
h2{{font-size:16px;margin:40px 0 12px;padding-bottom:6px;border-bottom:1px solid var(--gl)}}
.legend{{display:flex;flex-wrap:wrap;gap:6px 16px;padding:12px 14px;background:var(--s1);
border:1px solid var(--bd);border-radius:8px;margin-bottom:20px}}
.lg{{display:flex;align-items:center;gap:7px;font-size:12px;color:var(--ts);white-space:nowrap}}
.lg i{{width:11px;height:11px;border-radius:3px;flex:none}}
.cols{{display:grid;grid-template-columns:repeat(auto-fit,minmax({minw}px,1fr));gap:16px}}
.conn{{background:var(--s1);border:1px solid var(--bd);border-radius:8px;overflow:hidden;break-inside:avoid}}
.conn header{{padding:11px 14px;border-bottom:1px solid var(--gl)}}
.conn h3{{margin:0;font-size:14px}}
.conn header p{{margin:2px 0 0;font-size:11.5px;color:var(--tm)}}
.grid{{display:flex;flex-direction:column}}
.pin,.hd{{display:grid;grid-template-columns:{grid};gap:10px;
align-items:baseline;padding:5px 14px;font-size:12.5px;border-bottom:1px solid var(--gl)}}
.pin:last-child{{border-bottom:0}}
.hd{{font-size:10.5px;letter-spacing:.05em;text-transform:uppercase;color:var(--tm);
background:var(--pg);padding-top:6px;padding-bottom:6px}}
.pn{{font-variant-numeric:tabular-nums;color:var(--tm);text-align:right}}
.sw{{width:4px;height:11px;border-radius:2px;align-self:center}}
.ds{{font-weight:600;color:var(--tp)}}
.fn{{color:var(--ts);text-wrap:balance}}
.wc,.nt{{font-size:11px;color:var(--tm);line-height:1.3}}
.ec{{font-size:11.5px;color:var(--ts);line-height:1.3}}
.ec.v-unassigned,.ec.v-unwired{{color:var(--crit);font-weight:600}}
.ec.v-ok{{color:var(--ts)}}
.none{{color:var(--bl);font-weight:400}}
.f-crit{{background:color-mix(in srgb,var(--crit) 11%,transparent)}}
.f-warn{{background:color-mix(in srgb,var(--warn) 13%,transparent)}}
.f-crit .nt{{color:var(--crit);font-weight:600}}
.f-warn .nt{{color:var(--ts);font-weight:600}}
.note{{background:var(--s1);border:1px solid var(--bd);border-left:3px solid var(--crit);
border-radius:8px;padding:12px 15px;margin:0 0 16px;font-size:13px;color:var(--ts)}}
.note b{{color:var(--tp)}} .note.w{{border-left-color:var(--warn)}}
code{{font:11.5px ui-monospace,SFMono-Regular,Menlo,monospace;background:var(--pg);
padding:1px 5px;border-radius:4px;border:1px solid var(--gl)}}
table{{width:100%;border-collapse:collapse;background:var(--s1);border:1px solid var(--bd);
border-radius:8px;overflow:hidden;font-size:12.5px}}
th{{text-align:left;font-size:10.5px;letter-spacing:.05em;text-transform:uppercase;
color:var(--tm);padding:8px 12px;background:var(--pg);border-bottom:1px solid var(--gl)}}
td{{padding:5px 12px;border-bottom:1px solid var(--gl);color:var(--ts);vertical-align:top}}
td:first-child{{font-weight:600;color:var(--tp);white-space:nowrap}}
tr:last-child td{{border-bottom:0}}
.kp{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:8px}}
.k{{background:var(--s1);border:1px solid var(--bd);border-radius:6px;padding:8px 11px;font-size:12.5px}}
.k b{{display:block;font-size:11px;color:var(--tm);font-weight:600}}
footer{{margin-top:44px;padding-top:14px;border-top:1px solid var(--gl);font-size:11.5px;color:var(--tm)}}
@media print{{body{{background:#fff}}.wrap{{max-width:none;padding:0}}
.cols{{grid-template-columns:1fr 1fr}}.conn{{page-break-inside:avoid}}}}
</style></head><body><div class="wrap">

<h1>Ravin M3 — pinout schematic</h1>
<p class="sub">MoTeC M150 engine harness · AiM PDM32 power distribution</p>
<p class="meta">M150 side from {esc(m150['source'])} · PDM32 side decoded from
{esc(pdm['source'])} · Generated {esc(date_str)}</p>

<div class="note"><b>Two confirmed faults are marked in red below.</b>
PDM Grey 24/25 feeds MoTeC / coil / injector / VSS but its output is configured to switch on
when ignition is <b>OFF</b> — the inverse of the identical feeds on Grey 1/2 and Black 6/7.
PDM Black 12/23 drives the headlights at 20 A but its trigger is hard-coded to constant zero,
so the output can never turn on.</div>
<div class="note w"><b>Amber rows are items to verify.</b>
CAN3 (ECU ↔ PDM) is terminated only at the AiM end · CAN 2 accessories are fed from two
sources · brake/tail output is permanently on · the transponder feed is missing from the
layout sheet · keypad K11 “Compressor power” is not referenced by any output.</div>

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
designation and function in text, so nothing depends on colour alone. Palette validated for
colour-vision deficiency (worst adjacent ΔE 9.1 protan, normal-vision floor 19.6).
Prints to A4/Letter in two columns. Built by <code>build.py</code> from <code>data/*.json</code>.</footer>
</div></body></html>"""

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
