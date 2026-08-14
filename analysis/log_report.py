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

from analysis import log_checks, log_inventory as inv  # noqa: E402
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
    caps = inv.capabilities(rows)
    prints = inv.fingerprint(rows)
    findings = log_checks.run(path, rows)

    body = []
    label = log.get("label") or ""
    body.append(f"<h1>{esc(path.name)}</h1>")
    body.append(f'<p class="sub">{esc(log.get("date", ""))} {esc(log.get("time", ""))}'
                + (f" · {esc(label)}" if label else "") + "</p>")
    body.append(f'<p class="meta">{len(rows)} channels · {seconds/60:.1f} min · '
                f'{log["size"]:,} bytes</p>')

    body.append("<h2>Findings</h2>")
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

    body.append("<h2>What could and could not be asked</h2>")
    rowsc = []
    for c in caps:
        if c["state"] == "yes":
            avail = "yes"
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


def main(argv=None):
    ap = argparse.ArgumentParser(description="one HTML page for a log")
    ap.add_argument("log")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    out, findings, caps = build(a.log, a.out)
    crit = sum(1 for f in findings if f["severity"] == "CRIT")
    ran = sum(1 for c in caps if c["state"] == "yes")
    print(f"wrote {out}")
    print(f"{len(findings)} finding(s), {crit} critical · "
          f"{ran} of {len(caps)} checks could run")


if __name__ == "__main__":
    main()
