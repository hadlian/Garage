#!/usr/bin/env python3
"""BMW Z4 — M800 IO map.

    python3 cars/z4/ecu/build.py
    python3 cars/z4/ecu/build.py --date "14 Sep 2026"

Puts what the calibration file says next to what ECU Manager says, per IO slot.

Those are different kinds of fact and the page keeps them apart. The bytes are
read from the .e35 through the offsets in formats/e35_map.json — the map used as
a reader rather than as documentation, so open a different tune and the numbers
follow. What each byte MEANS is another matter: only auxiliary output 5 is
anchored by a controlled edit, and the decode carries that confidence rather
than hiding it.

Everything the file cannot say — which analog input holds which sensor — is
typed from the vendor tool and marked entered. Where both sides exist they are
reconciled by model.reconcile, and a disagreement is reported, not resolved.
"""
import argparse, datetime, html, json, pathlib, sys

HERE = pathlib.Path(__file__).parent          # cars/z4/ecu/
CAR = HERE.parent                             # cars/z4/
ROOT = HERE.parents[2]                        # the repo root
sys.path.insert(0, str(ROOT))
import model
from render.page import document
from render.style import stylesheet
from parsers.motec_e35 import read_mapped, aux_function_names

LEGEND_LIGHT = "--c-p:#2a78d6;--c-e:#b8860b;"
LEGEND_DARK = "--c-p:#5fa0d8;--c-e:#e0ab2b;"

EXTRA_CSS = """
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(430px,1fr));gap:16px}
.grp{background:var(--s1);border:1px solid var(--bd);border-radius:8px;overflow:hidden;
break-inside:avoid;margin-bottom:16px}
.grp>b{display:block;padding:9px 14px;border-bottom:1px solid var(--gl);font-size:13px}
.grp>b span{float:right;font-weight:400;color:var(--tm);font-size:11.5px}
.io{display:grid;grid-template-columns:62px 62px minmax(0,1.3fr) minmax(0,1fr);gap:10px;
padding:4px 14px;font-size:12.5px;border-bottom:1px solid var(--gl);align-items:baseline}
.io:last-child{border-bottom:0}
.io .s{font-weight:600}
.io .raw{font:11px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--tm)}
.io .fromfile{color:var(--ts)}
.io .fromtool{color:var(--tm);text-align:right;font-size:11.5px}
.io.set .fromtool{color:var(--good);font-weight:600}
.io.clash{background:color-mix(in srgb,var(--crit) 11%,transparent)}
.io.clash .fromtool{color:var(--crit);font-weight:600}
.cf{font-size:10.5px;letter-spacing:.04em;text-transform:uppercase}
.cf-confirmed{color:var(--good);font-weight:600}
.cf-candidate{color:var(--tm)}
.hdr{display:grid;grid-template-columns:62px 62px minmax(0,1.3fr) minmax(0,1fr);gap:10px;
padding:6px 14px;font-size:10.5px;letter-spacing:.05em;text-transform:uppercase;
color:var(--tm);background:var(--pg);border-bottom:1px solid var(--gl)}
"""


def esc(s):
    return html.escape(str(s or ""))


def build(date_str=None, out=None):
    car = json.loads((CAR / "car.json").read_text(encoding="utf-8"))
    ecu = json.loads((HERE / "resources.json").read_text(encoding="utf-8"))
    src = CAR / "source" / car["devices"]["ecu"]["file"]
    if not src.exists():
        raise SystemExit(f"car.json names an ECU file that is not there: {src}")
    fields = read_mapped(src.read_bytes())
    order = aux_function_names()
    date_str = date_str or datetime.date.today().strftime("%d %b %Y").lstrip("0")

    aux = fields["Auxiliary output function"]
    aux_bytes = aux["values"] or []
    # Which aux entries a controlled edit pinned. From the map, not from this
    # file's opinion — the difference between confirmed and candidate is a fact
    # about the evidence and belongs with it.
    e35 = json.loads((ROOT / "formats" / "e35_map.json").read_text(encoding="utf-8"))
    aux_field = next(f for f in e35["fields"]
                     if f["name"] == "Auxiliary output function")
    anchored = set(aux_field.get("anchored", []))
    names = e35["encodings"]["aux_function"]["names"]

    def decode_aux(b, idx=None):
        """Byte -> function name, and how much to trust it.

        The byte is a 1-based position in ECU Manager's list, not the function
        number. Only aux 5 is anchored by a controlled edit, so everything else
        is candidate no matter how plausible it reads.
        """
        conf = "confirmed" if idx in anchored else "candidate"
        if b == 0:
            return "unconfigured", "confirmed"
        pos = b - 1
        if pos >= len(order):
            return f"position {pos} — past the known list", "candidate"
        return names.get(str(order[pos]), f"function {order[pos]}"), conf

    findings = []

    def row(slot, raw, parsed, parsed_conf, entered):
        """One IO slot. Both sides shown; a clash is reported, never resolved."""
        cls, note = "", ""
        if parsed and entered:
            claims = [model.Claim(f"z4.m800.{slot}", parsed,
                                  f"parsed/{parsed_conf}", source="calibration"),
                      model.Claim(f"z4.m800.{slot}", entered,
                                  "entered/candidate", source="ECU Manager")]
            _, _, found = model.reconcile(claims, comparable=True)
            if found:
                cls, note = " clash", " ✕"
                findings.append((slot, parsed, entered))
        elif entered:
            cls = " set"
        return (f'<div class="io{cls}"><span class="s">{esc(slot)}</span>'
                f'<span class="raw">{raw}</span>'
                f'<span class="fromfile">{esc(parsed) or "<span class=none>—</span>"}'
                + (f' <span class="cf cf-{parsed_conf}">{parsed_conf}</span>'
                   if parsed else "")
                + f'</span><span class="fromtool">'
                  f'{esc(entered) or "<span class=none>—</span>"}{note}</span></div>')

    hdr = ('<div class="hdr"><span>Slot</span><span>In file</span>'
           '<span>Decoded from the file</span><span>ECU Manager</span></div>')

    aux_rows = "".join(
        row(f"Aux {i}", f"{aux_bytes[i-1]:02X}" if i - 1 < len(aux_bytes) else "—",
            *decode_aux(aux_bytes[i-1], i) if i - 1 < len(aux_bytes) else ("", "candidate"),
            entered=(ecu.get("aux") or {}).get(str(i), ""))
        for i in range(1, 9))

    lam = fields["Lambda sensor setting, per sensor"]["values"] or []
    lam_rows = "".join(
        row(k, f"{lam[n]:02X}" if n < len(lam) else "—", "", "candidate",
            (ecu.get("lambda") or {}).get(k, ""))
        for n, k in enumerate(("LA1", "LA2")))

    def plain(title, block):
        rows = "".join(row(k, "—", "", "candidate", v) for k, v in block.items())
        done = sum(1 for v in block.values() if str(v).strip())
        return (f'<div class="grp"><b>{esc(title)}<span>{done}/{len(block)}</span></b>'
                f'{hdr}{rows}</div>')

    fill = lambda b: sum(1 for v in b.values() if str(v).strip())
    tot = sum(len(ecu[k]) for k in ("analog_voltage", "analog_temp", "digital", "lambda", "aux"))
    done = sum(fill(ecu[k]) for k in ("analog_voltage", "analog_temp", "digital", "lambda", "aux"))

    clash_html = ""
    if findings:
        clash_html = ('<div class="note"><b>' + str(len(findings)) +
                      ' slot(s) where the file and ECU Manager disagree.</b> ' +
                      "; ".join(f'{esc(s)}: file says {esc(p)}, tool says {esc(e)}'
                                for s, p, e in findings) +
                      '. Neither has been picked. The decode rests on one anchor, so the '
                      'tool is more likely right — but confirm before editing the map.</div>')

    body = f"""
<h1>BMW Z4 &mdash; M800 IO map</h1>
<p class="sub">MoTeC M800 &middot; {esc(car["devices"]["ecu"]["file"])}</p>
<p class="meta">Bytes read from the calibration through
<code>formats/e35_map.json</code>; meanings from <code>ecu/resources.json</code>
&middot; Generated {esc(date_str)}</p>

<div class="note w"><b>Two kinds of fact, kept apart.</b>
<i>In file</i> and <i>Decoded from the file</i> are parsed — open a different tune and they
follow. <i>ECU Manager</i> is typed by a human from the vendor tool, because the M800
carries not one channel, sensor or output name as text. {done} of {tot} slots have been
read off the tool so far.</div>
{clash_html}

<h2>Auxiliary outputs</h2>
<div class="note i">The one table the file does give up. Each byte is a 1-based position in
ECU Manager&rsquo;s function list &mdash; <b>not</b> the function number, which runs 0&ndash;9
then 101&ndash;129; reading the manual and then the bytes maps every output wrong.
<b>Only aux&nbsp;5 is anchored</b>, by a controlled edit that moved it from Fuel Pump to Off.
Everything else is marked candidate however plausible it reads, and it reads badly: aux 2
decodes to Drive by Wire, which ECU Manager states is Aux1-only. One look at the screen
settles it.</div>
<div class="grp"><b>Aux 1&ndash;8<span>{fill(ecu["aux"])}/8</span></b>{hdr}{aux_rows}</div>

<h2>Sensors and inputs</h2>
<div class="note i">None of this is in the file. The M800 stores no names at all, so every
row here has to come off a screen &mdash; Sensor Setup, Input Setup, Wide Band Lambda Setup.
The lambda rows show their bytes because those are located; what the bytes mean is not
established, which is why the decoded column is empty rather than guessed.</div>
<div class="cols">
{plain("Analogue voltage inputs", ecu["analog_voltage"])}
{plain("Analogue temperature inputs", ecu["analog_temp"])}
{plain("Digital and switch inputs", ecu["digital"])}
<div class="grp"><b>Wide band lambda<span>{fill(ecu["lambda"])}/2</span></b>{hdr}{lam_rows}</div>
</div>

<footer>Generated by <code>cars/z4/ecu/build.py</code>. Never hand-edit this file &mdash;
edit <code>ecu/resources.json</code> and rebuild. The pinout schematic is a separate page
covering the PDM, the dash and the rest of the M800.</footer>
"""
    css = stylesheet(LEGEND_LIGHT, LEGEND_DARK, EXTRA_CSS)
    out = pathlib.Path(out or (HERE / "resources.html"))
    out.write_text(document("BMW Z4 — M800 IO map", css, body),
                   encoding="utf-8", newline="\n")
    print(f"wrote {out}  ({done} of {tot} slots read, {len(findings)} disagreement(s))")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Render the Z4 M800 IO map.")
    ap.add_argument("--out", help="output HTML path")
    ap.add_argument("--date", help='date stamp, e.g. "14 Sep 2026"')
    a = ap.parse_args()
    build(a.date, a.out)
