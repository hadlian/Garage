#!/usr/bin/env python3
"""One HTML page for a log: what it contains, and what it says.

    python3 analysis/log_report.py <file.ld|file.xrk> [--out report.html]

House style, self-contained, opens with no toolchain and no network — the same
rule the schematics are built to, for the same reason: it gets read in a garage.

The order is deliberate. Findings first, because that is what someone opened the
file for. Then what could NOT be checked and why, because a short findings list
means nothing until you know what was skipped. Then the channel inventory, which
is the evidence for both.

What this is not: a tune analysis. Comparing logged lambda against the table
that produced it needs the table, and that is a per-car job — `garage.py
compare` does it for the M800, whose `.e35` is readable. An `.xrk` has no tune
at all: AiM is a logger, not an ECU. An M1 car's calibration is encrypted. So
this page answers what a log can answer on its own, and says so.
"""
import argparse
import html
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import log_checks, log_inventory as inv, tuning  # noqa: E402
from render.page import document  # noqa: E402
from render.style import stylesheet  # noqa: E402

CSS = """
.f{background:var(--s1);border:1px solid var(--bd);border-left:3px solid var(--bl);
border-radius:8px;padding:12px 15px;margin:0 0 10px}
.f.CRIT{border-left-color:var(--crit)} .f.WARN{border-left-color:var(--warn)}
.f h3{margin:0 0 4px;font-size:14px}
.f p{margin:0;font-size:13px;color:var(--ts)}
.f .fix{margin-top:6px;color:var(--tm);font-size:12px}
.sev{font-size:10.5px;letter-spacing:.05em;text-transform:uppercase;font-weight:600}
.sev.CRIT{color:var(--crit)} .sev.WARN{color:var(--warn)}
table{width:100%;border-collapse:collapse;background:var(--s1);border:1px solid var(--bd);
border-radius:8px;overflow:hidden;font-size:12.5px;margin-bottom:20px}
.ok{background:var(--s1);border:1px solid var(--bd);border-radius:8px;padding:14px 16px;
color:var(--ts);font-size:13px}
"""


def esc(s):
    return html.escape(str(s if s is not None else ""))


def table(headers, rows):
    th = "".join(f"<th>{esc(h)}</th>" for h in headers)
    tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>"


def build(path, out=None):
    path = pathlib.Path(path)
    log, rows, seconds = inv.summarise(path)
    prints = inv.fingerprint(rows)
    car = log_checks.car_for_profile(prints)
    caps = inv.capabilities(rows, log_checks.load_rates(car))
    profile, profile_src = log_checks.load_profile(car)
    findings = log_checks.run(path, rows, profile)

    body = []
    label = log.get("label") or ""
    body.append(f"<h1>{esc(path.name)}</h1>")
    body.append(f'<p class="sub">{esc(log.get("date", ""))} {esc(log.get("time", ""))}'
                + (f" · {esc(label)}" if label else "") + "</p>")
    body.append(f'<p class="meta">{len(rows)} channels · {seconds/60:.1f} min · '
                f'{log["size"]:,} bytes</p>')

    body.append("<h2>Findings</h2>")
    body.append('<p class="meta">Thresholds from <code>' + esc(profile_src) + '</code>.</p>'
                if profile else
                '<p class="meta">Generic thresholds — ' + esc(profile_src) + '. A limit is '
                'a fact about one engine; until a car states its own, every finding below '
                'says which value it used.</p>')
    if findings:
        for f in findings:
            sev = f["severity"]
            body.append(
                f'<div class="f {esc(sev)}"><span class="sev {esc(sev)}">{esc(sev)}</span>'
                f'<h3>{esc(f["title"])}</h3><p>{esc(f["detail"])}</p>'
                + (f'<p class="fix">{esc(f["fix"])}</p>' if f["fix"] else "")
                + "</div>")
    else:
        body.append('<div class="ok">Nothing flagged. Read that against the next '
                    'section before taking it as a clean bill of health — a check '
                    'that could not run is not a check that passed.</div>')

    # ---------------------------------------------------------------- tuning
    grid, meta = tuning.cells(path, rows)
    have = tuning.resolve(rows)
    body.append("<h2>Where the power is</h2>")
    curve, npulls = tuning.torque_curve(path, rows)
    if curve:
        peak_t = max(curve, key=lambda r: curve[r]["torque"])
        peak_p = max(curve, key=lambda r: curve[r]["power"])
        body.append(f'<p class="meta">From {npulls} wide-open-throttle pull(s). '
                    f'Shape only — no mass, no gearing, no dyno: this says where '
                    f'peak torque and peak power fall and how sharply it signs '
                    f'off, not how much of either.</p>')
        body.append(f"<p><b>Peak torque near {peak_t:,} rpm · peak power near "
                    f"{peak_p:,} rpm.</b></p>")
        body.append(table(["RPM", "Torque (rel)", "Power (rel)", "Samples"],
                          [(f"{rb:,}", f'{v["torque"]:.0f}', f'{v["power"]:.0f}',
                            f'{v["n"]:,}') for rb, v in curve.items()]))
    else:
        body.append('<div class="ok">No wide-open-throttle pull long enough to '
                    'measure. A power curve needs the engine accelerating against '
                    'its own load at full throttle for a sustained run; without '
                    'one, nothing here can say where the power is — and inventing '
                    'a curve from a few samples would be worse than saying so.</div>')

    body.append("<h2>How lean or rich</h2>")
    mix = tuning.mixture(grid) if grid else []
    if mix:
        body.append(f'<p class="meta">Lambda against a load-dependent target — '
                    f'about 1.00 off throttle, richening to 0.87 at full load. '
                    f'Worst cells first; load axis is {esc(meta.get("load_kind",""))}.</p>')
        if meta.get("lambda_caveat"):
            body.append(f'<div class="ok">{esc(meta["lambda_caveat"])}</div>')
        body.append(table(["RPM", "Load", "Lambda", "Target", "Off by", "Samples"],
                          [(f'{m["rpm"]:,}', f'{100*m["load_frac"]:.0f}%',
                            f'{m["lambda"]:.3f}', f'{m["target"]:.2f}',
                            ("<b>lean</b> " if m["delta"] > 0 else "rich ")
                            + f'{abs(m["pct"]):.1f}%', f'{m["n"]:,}')
                           for m in mix[:20]]))
    elif "lambda1" not in have:
        body.append('<div class="ok">No usable lambda channel, so nothing here can '
                    'say how lean or rich it is. This is the single most valuable '
                    'channel for tuning — a wideband per bank is the minimum, per '
                    'cylinder is better.</div>')
    else:
        body.append('<div class="ok">Lambda is present but no cell gathered enough '
                    'samples to judge.</div>')

    body.append("<h2>What is being lost</h2>")
    lost = tuning.losses(grid, path, rows) if grid else []
    if lost:
        body.append(table(["Where", "What", "Why it matters"],
                          [((f'{l["rpm"]:,} rpm' if l["rpm"] else "session")
                            + (f' · load bin {l["load_bin"]}' if l["load_bin"] is not None else ""),
                            f'<b>{esc(l["kind"])}</b> — {esc(l["detail"])}',
                            esc(l["why"])) for l in lost]))
    else:
        body.append('<div class="ok">Nothing obvious given up — no ignition retard '
                    'against the best that cell saw, no injector near its ceiling, '
                    'no fuel-pressure sag inside a pull. Read that against the '
                    'channel list: a loss cannot be seen without the channel that '
                    'shows it.</div>')

    egt = tuning.egt_balance(path, rows)
    if egt:
        body.append("<h2>Cylinder balance</h2>")
        body.append(f'<p class="meta">Exhaust gas temperature at the 90th percentile '
                    f'per runner. Spread {egt["spread"]:.0f}° between '
                    f'{esc(egt["hottest"])} (hottest) and {esc(egt["coldest"])}.</p>')
        body.append(table(["Cylinder", "EGT (p90)"],
                          [(esc(k), f"{v:,.0f}") for k, v in
                           sorted(egt["per_cylinder"].items(), key=lambda kv: -kv[1])]))

    if grid:
        body.append("<h2>Where the engine actually ran</h2>")
        body.append(f'<p class="meta">{len(grid)} RPM × load cells visited, on a '
                    f'{esc(meta.get("load_kind",""))} load axis'
                    + (f' ({esc(meta["load_name"])})' if meta.get("load_name") else "")
                    + '. A cell nobody drove is a cell no log can tune.</p>')
        if meta.get("load_caveat"):
            body.append(f'<div class="ok">{esc(meta["load_caveat"])}</div>')

    body.append("<h2>What could and could not be asked</h2>")
    rowsc = []
    for c in caps:
        if c["state"] == "yes":
            avail = "yes" + ("" if not c.get("notes") else
                             " — " + esc("; ".join(c["notes"])))
        elif c["state"] == "rate":
            avail = "<b>too slow</b> — " + esc("; ".join(c["slow"]))
        elif c["state"] == "broken":
            avail = "<b>no</b> — channel unusable: " + esc(", ".join(c["broken"]))
        else:
            avail = "<b>no</b> — missing " + esc(", ".join(c["missing"]))
        rowsc.append((esc(c["check"]), avail, esc(c["why"])))
    body.append(table(["Check", "Available", "What it is for"], rowsc))

    body.append("<h2>Which car is this?</h2>")
    body.append("<p class=\"meta\">Evidence, not a verdict — a log is named after "
                "whoever downloaded it, not the car it came off.</p>")
    body.append(table(["Car", "Markers matched", "On what basis"],
                      [(esc(p["car"]), f'{len(p["hits"])} of {p["of"]}'
                        + (" — " + esc(", ".join(p["hits"])) if p["hits"] else ""),
                        esc(p["note"])) for p in prints]))

    body.append("<h2>Every channel</h2>")
    body.append('<p class="meta">Percentiles rather than min/max: one junk sample '
                'sets a min, and invalid samples cluster at the extremes.</p>')
    ch = []
    for r in sorted(rows, key=lambda r: r["name"].lower()):
        if r.get("error"):
            ch.append((esc(r["name"]), esc(r["unit"]), f'{r["freq"]} Hz',
                       "—", "—", "—", "—", f'unreadable: {esc(r["error"])}'))
            continue
        note = "never changes" if (r["flat"] or r.get("constant")) else ""
        if r["invalid_pct"] > 99:
            note = "all invalid"
        if r.get("suspect"):
            note = (note + "; " if note else "") + "<b>decode suspect</b>"
        if r.get("implausible"):
            note = (note + "; " if note else "") + f'<b>{esc(r["implausible"][0])}</b>'
        cols = ((f'{r["p1"]:,.2f}', f'{r["p50"]:,.2f}', f'{r["p99"]:,.2f}')
                if r["p1"] is not None else ("—", "—", "—"))
        ch.append((esc(r["name"]), esc(r["unit"]), f'{r["freq"]} Hz',
                   f'{r["count"]:,}', *cols, f'{r["invalid_pct"]:.1f}%', note))
    body.append(table(["Channel", "Unit", "Rate", "Samples", "p1", "median", "p99",
                       "Invalid", "Note"], ch))

    body.append('<footer>Log-side diagnostics only — no tune was read. Comparing '
                'logged lambda against the table that produced it needs that table: '
                '<code>garage.py compare</code> does it for the M800. Thresholds are '
                'generic defaults unless a car profile says otherwise; each finding '
                'says which. Built by <code>analysis/log_report.py</code>.</footer>')

    page = document(f"Log report — {path.name}", stylesheet("", "", CSS),
                    "\n".join(body))
    out = pathlib.Path(out) if out else path.with_suffix(".report.html")
    out.write_text(page, encoding="utf-8", newline="\n")
    return out, findings, caps


def parser():
    """The command line this module accepts.

    Lifted out of main() so the window over it can be tested the way the window
    over garage.py is: analysis/test_log_app.py runs the argv log_app builds
    through this parser, so renaming a flag on one side and not the other fails
    a suite instead of failing in front of someone with a log to read.
    """
    ap = argparse.ArgumentParser(description="one HTML page for a log")
    ap.add_argument("log")
    ap.add_argument("--out")
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    out, findings, caps = build(a.log, a.out)
    crit = sum(1 for f in findings if f["severity"] == "CRIT")
    ran = sum(1 for c in caps if c["state"] == "yes")
    print(f"wrote {out}")
    print(f"{len(findings)} finding(s), {crit} critical · "
          f"{ran} of {len(caps)} checks could run")


if __name__ == "__main__":
    main()
