#!/usr/bin/env python3
"""
Ravin M3 — AiM RaceStudio 3 configuration audit.

Reads an AiM configuration archive (.zconfig / .zconf2) straight from source/,
decodes it, and reports what is configured, what is missing, and what a race
engineer should add before the car runs.

    python3 tools/aim_audit.py "source/M3 PDM32.zconf2"
    python3 tools/aim_audit.py source/*.zconf* --md docs/04-config-audit.md
    python3 tools/aim_audit.py "source/M3 PDM32.zconf2" --html audit.html
    python3 tools/aim_audit.py "source/M3 PDM32.zconf2" --json audit.json
    python3 tools/aim_audit.py "source/M3 PDM32.zconf2" --check   # exit 1 on CRIT

Nothing here is car-specific. Everything the audit compares against — redline,
which loads must be alarmed, which channels the car is expected to have — lives
in tools/audit_profile.json. Edit the profile, not this file.

WHAT IT DECODES
  .aimcfg    config identity, version history, flash state, full channel table
  .aimdev2   device type and which features are active
  pwrout     the 32 power outputs: load, current limit, protection, trigger logic
  mathchans  the trigger expressions themselves (AiM postfix formula -> infix)
  overlay    display pages and every channel bound to a field
  trmsgs     text alarms          tricons  warning icons
  troutcmds  triggered commands   trleds   triggered LEDs
  shlights   shift light and predictive-time LED thresholds
  can*       bus bitrates, 120R termination flags, transmitted frames
  smarty     which SmartyCam overlay functions are mapped

WHAT IT WILL NOT DO
  Guess. Anything it cannot decode is reported as "not decoded" with the raw
  expression, never as a conclusion. Findings say what is in the file; they do
  not claim anything about what is on the car.
"""
import argparse
import collections
import datetime
import html as _html
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).parent
REPO = HERE.parent
sys.path.insert(0, str(HERE.parents[2]))        # the repo root

# Reading a .zconf2 is a format problem and belongs to every car that has an AiM
# device; judging what it contains is this car's business and stays here.
from parsers.aim_zconf import Channels, parse, parse_date, sources

def _words(s, profile=None):
    stop = set((profile or {}).get("generic_words", []))
    return {w for w in re.split(r"[^A-Za-z]+", (s or "").lower())
            if len(w) >= 3 and w not in stop}


def related(label, channel, profile):
    """True if a label and a channel name plausibly describe the same thing.

    Word overlap first, then the profile's synonym groups — 'ALT OVER CHARGING'
    and 'ECU V BATT' share no letters but are obviously the same subject.
    """
    la, lb = _words(label, profile), _words(channel, profile)
    for a in la:
        for b in lb:
            if a.startswith(b[:4]) or b.startswith(a[:4]):
                return True
    groups = profile.get("synonyms", [])
    ga = {i for i, g in enumerate(groups) for w in la if any(w.startswith(x) for x in g)}
    gb = {i for i, g in enumerate(groups) for w in lb if any(w.startswith(x) for x in g)}
    return bool(ga & gb)


def unit_conflict(label, unit, profile):
    """The unit a label implies, when the channel behind it carries another."""
    for rule in profile.get("label_units", []):
        if re.search(rule["match"], label, re.I) and unit and unit not in rule["units"]:
            return rule["units"]
    return None


# -------------------------------------------------------------------- findings
def audit(cfg, profile):
    """Findings, most severe first. Every one cites what in the file caused it."""
    f = []

    def add(sev, title, detail, fix=""):
        f.append({"severity": sev, "title": title, "detail": detail, "fix": fix})

    # -- flash state
    mod = parse_date(cfg.get("modified"))
    last_tx = max((parse_date(h["date"]) for h in cfg["history"]
                   if (h.get("op") or "").lower().startswith("transmit") and parse_date(h["date"])),
                  default=parse_date(cfg.get("transmitted")))
    if mod and last_tx and mod > last_tx:
        add("WARN", "Config has been edited since it was last sent to the device",
            f'Last modified {mod:%d %b %Y}, last transmitted {last_tx:%d %b %Y}. '
            f"What is in this file is not what is running.",
            "Transmit in RaceStudio, or treat the device as the master record.")

    # -- power outputs
    on = [o for o in cfg["outputs"] if o["enabled"]]
    for o in on:
        if o["trigger_kind"] == "const" and "never" in o["trigger"]:
            add("CRIT", f'Output {o["id"]} "{o["name"]}" can never switch on',
                f'Enabled at {o["limit_a"]:.0f} A but its trigger is the constant 0 '
                f'({o["formula"]}), and nothing else drives it.',
                "Bind a trigger, or disable the output so it stops reading as live.")
    always = [o for o in on if o["trigger_kind"] == "const" and "always" in o["trigger"]]
    if always:
        add("WARN", f'{len(always)} output(s) are permanently on',
            ", ".join(f'{o["id"]} {o["name"]} ({o["limit_a"]:.0f} A)' for o in always)
            + ". Each is triggered by the constant 1, so it is live whenever the PDM has "
              "battery — ignition off, car parked, trailer.",
            "Correct for a true always-on circuit; a parasitic drain otherwise. Decide "
            "per circuit and move the rest onto the ignition feed.")

    ign = profile.get("ignition_channel", "IGNITION")
    inv = [o for o in on if re.search(rf"\b{re.escape(ign)}\b\s*==\s*OFF", o["trigger"])]
    ref = [o for o in on if re.search(rf"\b{re.escape(ign)}\b\s*==\s*ON", o["trigger"])]
    for o in inv:
        add("CRIT", f'Output {o["id"]} "{o["name"]}" switches on with ignition OFF',
            f'Trigger: {o["trigger"]}. '
            + (f'Sister feeds {", ".join(x["name"] for x in ref[:4])} use {ign} == ON.'
               if ref else "No other output uses the inverse sense."),
            f"Set the trigger to {ign} == ON unless this really is a key-out circuit.")

    ind = [o for o in on
           if o["name"].lower() in profile.get("inductive_loads", []) and not o["inductive"]]
    if ind:
        add("WARN", f'{len(ind)} motor/solenoid output(s) not flagged as inductive',
            ", ".join(f'{o["id"]} {o["name"]}' for o in ind)
            + ". Motors, pumps, fans and solenoids kick back when switched off; without "
              "the flag the PDM does not clamp the transient, and the spike goes onto a "
              "rail shared with the ECU.",
            "Tick 'inductive load' on each in RaceStudio.")

    nolatch = [o for o in on if o["ovc_retries"] == 0]
    if nolatch:
        add("INFO", f'{len(nolatch)} output(s) latch off on the first overcurrent',
            ", ".join(f'{o["id"]} {o["name"]}' for o in nolatch)
            + ". No retry is configured, so one nuisance trip kills the circuit until "
              "the key is cycled.",
            "Set 1–3 retries on anything whose loss ends the session; leave a latch on "
            "circuits where a repeat attempt is the more dangerous option.")

    undecoded = [o for o in on if o["trigger_kind"] == "partial"]
    if undecoded:
        add("INFO", f"{len(undecoded)} output triggers were not decoded",
            "They use arithmetic or state machinery this tool does not linearise: "
            + ", ".join(f'{o["id"]} {o["name"]}' for o in undecoded[:8]),
            "Read these in RaceStudio before trusting the trigger column.")

    # -- alarms
    have = [al for al in cfg["alarms"] if al["enabled"]]
    if not have:
        add("CRIT", "No alarms are enabled",
            "Nothing warns the driver about anything.",
            "See the recommended alarm set below.")
    for al in cfg["alarms"]:
        if al["enabled"] and not al["condition"]:
            add("WARN", f'Alarm "{al["label"]}" has no decodable condition',
                f'Bound to {al["channel"]} but no trigger expression was found.',
                "Open it in RaceStudio and confirm the condition survived the last edit.")
        if not (al["enabled"] and al["sources"]
                and al["kind"] in ("text message", "warning icon", "popup")):
            continue
        # A warning whose name promises volts and whose channel is in degrees is
        # not a naming quibble — it is the wrong row picked from a long list.
        # Every source has to miss, not just the first: "ENGINE RPM > 2500 AND
        # FUEL PRESS < 50 psi" is a pressure warning gated on revs, and was
        # flagged as the wrong quantity when only its first channel was read.
        units = al["units"] or [""]
        want = unit_conflict(al["label"], units[0], profile)
        if want and any(not unit_conflict(al["label"], u, profile) for u in units[1:]):
            want = None
        if want:
            add("CRIT", f'{al["kind"].capitalize()} "{al["label"]}" measures the wrong quantity',
                f'It is driven by {al["sources"][0]}, which is in {al["units"][0]}, '
                f'while the name says {"/".join(want)}. Condition: {al["condition"]}.',
                f'Rebind to a {"/".join(want)} channel. The threshold will be meaningless '
                f'against the present source, so the warning is effectively stuck.')
        elif not any(related(al["label"], s, profile) for s in al["sources"]):
            add("WARN", f'{al["kind"].capitalize()} "{al["label"]}" may watch the wrong channel',
                f'It is driven by {", ".join(al["sources"])} — {al["condition"]}. '
                f'Nothing in the source name relates to what the warning is called.',
                f'Confirm the binding, or rename the warning to match what it watches.')

    # -- display pages bound to channels nothing provides
    if not cfg["expansions"]:
        dead = collections.Counter()
        for pg in cfg["pages"]:
            for fld in pg["fields"]:
                for pat in profile.get("expansion_channels", []):
                    if re.search(pat["match"], fld["channel"]):
                        dead[(fld["channel"], pat["needs"])] += 1
        by_need = collections.defaultdict(list)
        for (chan, needs), n in sorted(dead.items()):
            by_need[needs].append(chan)
        for needs, chs in by_need.items():
            add("WARN", f"{len(chs)} display field(s) show channels no hardware supplies",
                f'{", ".join(chs)} — this configuration declares no expansions, and those '
                f"channels come from {needs}. The fields render empty.",
                f"Fit {needs}, or put a channel the car actually has in those positions. "
                f"Empty fields on a driver page are worse than no field: they read as a "
                f"failed sensor.")

    # An alarm tells the driver something is wrong. Without the number on a page
    # nobody can tell how wrong, how fast it got there, or whether it recovered.
    # Icons are excluded: an icon is itself the display for a state channel.
    # This is about numbers the driver is warned on and cannot read.
    shown = displayed(cfg)
    blind = sorted({s for al in cfg["alarms"] if al["enabled"]
                    and al["kind"] in ("text message", "popup")
                    for s in al["sources"]} - shown)
    if blind:
        add("WARN", f"{len(blind)} alarmed measurement(s) appear on no display page",
            ", ".join(blind) + ". The warning fires and the driver has no number to "
            "report, and no way to see whether it is drifting or recovering.",
            "Put each on the page that is up when it would fire — the race page for "
            "anything that ends a lap early, the in/out-lap page for the rest.")

    for pg in cfg["pages"]:
        blank = [x for x in pg["fields"] if x["unset"]]
        if blank:
            add("WARN", f'Page "{pg["name"]}" has {len(blank)} unbound field(s)',
                "Fields exist on the page with no channel assigned.",
                "Assign a channel or delete the field.")

    # -- shift lights
    sh = cfg.get("shift") or {}
    rpm_lists = [l for l in sh.get("lists", []) if l["kind"] == "ElencoShiftLights"]
    redline = profile.get("redline_rpm")
    if rpm_lists and redline:
        leds = rpm_lists[0]["leds"]
        first, last = leds[0]["on"], leds[-1]["on"]
        if first > redline:
            add("CRIT", "No shift light ever lights below the rev limit",
                f'First LED is at {first:.0f} rpm; the profile puts the limit at '
                f'{redline:.0f} rpm. The whole sequence sits above what the engine turns.',
                f"Rescale the sequence — a usual spread is {redline*0.88:.0f}–{redline:.0f} rpm.")
        elif last > redline * 1.05:
            add("WARN", "Shift light sequence runs past the rev limit",
                f'LEDs span {first:.0f}–{last:.0f} rpm against a {redline:.0f} rpm limit; '
                f"the top of the bar is unreachable.",
                f"Bring the last LED back to about {redline:.0f} rpm.")
    if sh and not sh.get("rpm_channel"):
        add("WARN", "Shift lights have no RPM channel bound", "", "Assign the ECU RPM channel.")

    # -- automation that depends on the ECU stream, with no way to see it
    #
    # An output triggered by an ECU channel is only as good as the ECU stream
    # arriving. If that same channel is on no display page, the failure is
    # silent in both directions: the output never fires, and there is nothing on
    # the dash to say why. That is an inspection problem, not a config bug, so
    # it is reported per channel rather than per output.
    shown = displayed(cfg)
    ecu_driven = {}
    for o in cfg["outputs"]:
        if not o["enabled"]:
            continue
        for src in (o.get("sources") or []):
            if re.match(r"(?i)^(ecu\b|rpm\b|water temp|oil (p|temp)|air temp)", src or ""):
                ecu_driven.setdefault(src, []).append(o["name"])
    for src, outs in sorted(ecu_driven.items()):
        if src in shown:
            continue
        names = ", ".join(sorted(set(outs)))
        add("WARN", f'"{src}" drives an output but appears on no display page',
            f"{names} switch on {src}, which arrives over the ECU CAN stream. It is "
            f"on none of the {len(cfg['pages'])} display pages, so if the stream stops "
            f"or the ECU protocol does not match, the output silently stops working "
            f"and the dash shows nothing about it.",
            f"Put {src} on a page before relying on the automation — it is also how "
            f"you bench-check that the ECU is really transmitting it.")

    # -- keypad
    for k in cfg["keypad"]["functions"]:
        if not k["used"]:
            add("WARN", f'Keypad button "{k["name"]}" does nothing',
                "The button is named, so the driver will expect it to work, but no "
                "output, alarm or command references it.",
                "Wire it to an output, or clear the label.")

    # -- CAN
    for b in cfg["can"]["buses"]:
        if b["terminated"] is False:
            add("INFO", f'{b["feature"]}: 120 Ω termination is off in the config',
                f'{b["bitrate"]/1000:.0f} kbit/s. Correct only if the bus is terminated '
                f"at both ends by other devices.",
                "Confirm against the physical bus — a bus terminated at one end passes "
                "on the bench and fails hot.")

    # -- SmartyCam
    sc = cfg["smartycam"]
    if sc["slots"] and sc["mapped"] < sc["slots"]:
        add("INFO", f'SmartyCam overlay: {sc["mapped"]} of {sc["slots"]} functions mapped',
            f'{sc["slots"] - sc["mapped"]} overlay slots have no channel behind them.',
            "Map the ones you review video for; leave the rest.")

    order = {"CRIT": 0, "WARN": 1, "INFO": 2}
    f.sort(key=lambda x: order[x["severity"]])
    return f



# ------------------------------------------------------------- recommendations
def recommend_alarms(cfg, profile):
    """Which of the profile's alarm set can be built today, and which cannot.

    An alarm counts as covered when an enabled alarm's decoded condition already
    names one of the channels it would be built on.
    """
    have = in_use(cfg)
    watched = {s for a in cfg["alarms"] if a["enabled"]
               and a["kind"] in ("text message", "warning icon", "popup")
               for s in a["sources"]}

    out = []
    for spec in profile.get("alarms", []):
        rx = re.compile(spec["channel_match"], re.I)
        src = next((c for c in sorted(have) if rx.search(c)), None)
        covered = any(rx.search(c) for c in watched)
        out.append({
            "name": spec["name"], "why": spec["why"], "priority": spec["priority"],
            "suggested": spec["suggested"],
            "channel": src or "",
            "status": "covered" if covered else ("buildable" if src else "needs channel"),
            "needs": spec.get("needs", ""),
        })
    rank = {"needs channel": 0, "buildable": 1, "covered": 2}
    out.sort(key=lambda x: (rank[x["status"]], x["priority"]))
    return out


def in_use(cfg):
    """Channels this configuration actually touches.

    The device's channel table lists every measurement AiM supports, so its
    presence there proves nothing. A channel someone has put on a page, built a
    trigger from, or set the device to log is one the car plausibly has.
    """
    have = {fl["channel"] for pg in cfg["pages"] for fl in pg["fields"]}
    for item in cfg["outputs"] + cfg["alarms"]:
        have |= set(item.get("sources") or [])
    have |= {c["name"].replace("_", " ") for c in cfg["logged"]}
    return {c for c in have if c}


def displayed(cfg):
    return {fl["channel"] for pg in cfg["pages"] for fl in pg["fields"]}


def pretty(rx):
    """A profile field pattern, made readable for a report."""
    return re.sub(r"\s+", " ", rx.replace(".?", " ").replace("\\b", "")
                  .replace("|", " / ").replace("(", "").replace(")", "")).strip()


def recommend_screens(cfg, profile):
    shown = displayed(cfg)
    out = []
    for scr in profile.get("screens", []):
        missing = [pretty(c) for c in scr["fields"]
                   if not any(re.search(c, s, re.I) for s in shown)]
        out.append({"name": scr["name"], "when": scr["when"], "why": scr["why"],
                    "fields": [pretty(c) for c in scr["fields"]], "missing": missing})
    return out


# ----------------------------------------------------------------- text report
def render_text(cfg, findings, alarms, screens, profile):
    L = []
    w = L.append

    def rule(t):
        w("")
        w(t)
        w("─" * max(28, len(t)))

    w(f'AiM configuration audit — {cfg["config_name"] or cfg["name"]}')
    w(f'{cfg["device"]}  ·  {cfg["channel_count"]} channels  ·  {cfg["name"]}')

    rule("Provenance")
    w(f'  created      {cfg["created"]}')
    w(f'  modified     {cfg["modified"]}')
    w(f'  transmitted  {cfg["last_tx"]}')
    for h in cfg["history"][-4:]:
        w(f'    {h["op"]:<14} {h["date"]:<22} RaceStudio {h["app"]}')

    rule("Completeness")
    for row in scorecard(cfg, alarms, screens):
        bar = "█" * int(row["pct"] / 10) + "·" * (10 - int(row["pct"] / 10))
        w(f'  {row["area"]:<22} {bar} {row["pct"]:>3.0f}%   {row["note"]}')

    if cfg["outputs"]:
        rule(f'Power outputs — {sum(1 for o in cfg["outputs"] if o["enabled"])} '
             f'of {len(cfg["outputs"])} enabled')
        w(f'  {"#":>3} {"load":<18} {"limit":>7} {"prot":<6} trigger')
        for o in cfg["outputs"]:
            if not o["enabled"]:
                continue
            prot = ("I" if o["inductive"] else "-") + ("R" if o["inrush"] else "-") + \
                   ("S" if o["soft_start"] else "-") + ("P" if o["pwm"] else "-")
            w(f'  {o["id"]:>3} {o["name"][:18]:<18} {o["limit_a"]:>5.0f} A {prot:<6} '
              f'{o["trigger"][:74]}')
        off = [o for o in cfg["outputs"] if not o["enabled"]]
        if off:
            w("  disabled: " + ", ".join(f'{o["id"]} {o["name"]}' for o in off))
        w("  prot: I inductive · R inrush · S soft-start · P PWM")

    rule(f'Alarms — {sum(1 for a in cfg["alarms"] if a["enabled"])} enabled')
    if not cfg["alarms"]:
        w("  none configured — see the recommended set below")
    for a in cfg["alarms"]:
        flag = " " if a["enabled"] else "×"
        w(f'  {flag} {a["kind"]:<13} {a["label"][:26]:<26} p{a["priority"]}  {a["condition"][:60]}')

    rule("Display pages")
    for pg in cfg["pages"]:
        w(f'  {pg["name"]:<16} {pg["size"]:<10} {len(pg["fields"])} channels · '
          + ", ".join(f"{k}×{v}" for k, v in sorted(pg["elements"].items())))
        for fl in pg["fields"]:
            w(f'      {fl["channel"]:<26} {fl["unit"]}')

    sh = cfg.get("shift") or {}
    if sh.get("lists"):
        rule("Shift lights")
        w(f'  source: {sh["rpm_channel"] or "— none —"}   '
          f'{sh["lists_used"]} of {sh["lists_available"]} sequences used')
        for l in sh["lists"]:
            label = {"ElencoShiftLights": "RPM", "ElencoLedPredTime": "predictive",
                     "ElencoSLAllBlink": "all-blink"}.get(l["kind"], l["kind"])
            vals = ", ".join(f'{x["on"]:.0f}' for x in l["leds"])
            w(f'  {label:<11} {vals}')

    rule("CAN")
    for b in cfg["can"]["buses"]:
        t = {True: "120 Ω on", False: "120 Ω off", None: "—"}[b["terminated"]]
        w(f'  {b["feature"][:36]:<36} {b["bitrate"]/1000:>6.0f} kbit/s  {t:<10} {b["frames"]} frame(s)')
    for t in cfg["can"]["transmitted"][:1]:
        ids = sorted({x["id"] for x in cfg["can"]["transmitted"]})
        w(f'  transmits CAN ID(s): {", ".join(ids)}')

    rule(f'Findings — {sum(1 for x in findings if x["severity"] == "CRIT")} critical, '
         f'{sum(1 for x in findings if x["severity"] == "WARN")} warnings')
    for x in findings:
        w(f'  [{x["severity"]}] {x["title"]}')
        if x["detail"]:
            for line in _wrap(x["detail"], 92):
                w(f'         {line}')
        if x["fix"]:
            for line in _wrap("→ " + x["fix"], 92):
                w(f'         {line}')
        w("")

    rule("Recommended alarms")
    w(f'  {"status":<13} {"alarm":<32}  {"source":<28}  suggested trigger')
    for a in alarms:
        w(f'  {a["status"]:<13} {a["name"][:32]:<32}  '
          f'{(a["channel"] or a["needs"])[:28]:<28}  {a["suggested"]}')
    w("")
    w("  needs channel = the measurement is not in this configuration yet.")
    w("  buildable     = the channel is here; the alarm is not.")
    w("  covered       = an enabled alarm already watches this channel.")

    rule("Recommended screens")
    for s in screens:
        w(f'  {s["name"]} — {s["when"]}')
        w(f'      {s["why"]}')
        w(f'      fields: {", ".join(s["fields"])}')
        if s["missing"]:
            w(f'      not currently displayed anywhere: {", ".join(s["missing"])}')
        w("")
    return "\n".join(L)


def _wrap(s, n):
    out, line = [], ""
    for word in s.split():
        if len(line) + len(word) + 1 > n:
            out.append(line)
            line = word
        else:
            line = (line + " " + word).strip()
    if line:
        out.append(line)
    return out


def scorecard(cfg, alarms, screens):
    """One row per subsystem. Anything the device does not have is left out
    rather than scored zero — a camera has no power outputs to get wrong."""
    rows = []

    def row(area, have, total, note):
        if total:
            rows.append({"area": area, "pct": 100 * have / total, "note": note})

    on = [o for o in cfg["outputs"] if o["enabled"]]
    good = [o for o in on if o["trigger_kind"] in ("simple", "latch")]
    row("Power outputs", len(good), len(on),
        f"{len(good)}/{len(on)} enabled outputs have a decodable trigger")

    cov = [a for a in alarms if a["status"] == "covered"]
    row("Alarm coverage", len(cov), len(alarms),
        f'{len(cov)}/{len(alarms)} of the recommended set exists')

    fields = sum(len(p["fields"]) for p in cfg["pages"])
    want = sum(len(s["fields"]) for s in screens)
    miss = sum(len(s["missing"]) for s in screens)
    row("Driver display", want - miss, want,
        f"{fields} bound fields on {len(cfg['pages'])} page(s); "
        f"{miss} recommended measurement(s) shown nowhere")

    kp = cfg["keypad"]["functions"]
    used = [k for k in kp if k["used"]]
    row("Keypad", len(used), len(kp), f"{len(used)}/{len(kp)} named buttons drive something")

    sc = cfg["smartycam"]
    row("SmartyCam feed", sc["mapped"], sc["slots"],
        f'{sc["mapped"]}/{sc["slots"]} overlay functions mapped')

    sh = cfg.get("shift") or {}
    if sh.get("lists"):
        row("Shift lights", 1 if sh.get("rpm_channel") else 0, 1,
            sh.get("rpm_channel") or "no RPM channel bound")
    return rows


# ------------------------------------------------------------ markdown / html
def render_md(cfg, findings, alarms, screens, profile, date_str):
    L = []
    w = L.append
    w(f'# AiM configuration audit — {cfg["config_name"] or cfg["name"]}')
    w("")
    w(f'`{cfg["name"]}` · {cfg["device"]} · {cfg["channel_count"]} channels · '
      f'last transmitted {cfg["last_tx"]} · generated {date_str}')
    w("")
    w("Produced by `tools/aim_audit.py` straight from the archive in `source/`. "
      "Findings describe the configuration file, not the car — a fault here is only "
      "on the car if this config is what was flashed.")
    w("")
    w("## Completeness")
    w("")
    w("| Area | Score | |")
    w("|---|---:|---|")
    for r in scorecard(cfg, alarms, screens):
        w(f'| {r["area"]} | {r["pct"]:.0f}% | {r["note"]} |')
    w("")
    w("## Findings")
    w("")
    for x in findings:
        w(f'### {x["severity"]} — {x["title"]}')
        w("")
        if x["detail"]:
            w(x["detail"])
            w("")
        if x["fix"]:
            w(f'**Fix:** {x["fix"]}')
            w("")
    w("## Power outputs")
    w("")
    w("| # | Load | Limit | Protection | Trigger |")
    w("|---:|---|---:|---|---|")
    for o in cfg["outputs"]:
        prot = " ".join(k for k, v in (("ind", o["inductive"]), ("inrush", o["inrush"]),
                                       ("soft", o["soft_start"]), ("pwm", o["pwm"])) if v) or "—"
        state = o["trigger"] if o["enabled"] else "_disabled_"
        w(f'| {o["id"]} | {o["name"]} | {o["limit_a"]:.0f} A | {prot} | {state} |')
    w("")
    w("## Alarms as configured")
    w("")
    w("| | Kind | Label | Priority | Condition |")
    w("|---|---|---|---:|---|")
    for a in cfg["alarms"]:
        w(f'| {"on" if a["enabled"] else "off"} | {a["kind"]} | {a["label"]} | '
          f'{a["priority"]} | {a["condition"]} |')
    w("")
    w("## Recommended alarms")
    w("")
    w("| Status | Alarm | Source | Suggested trigger | Why |")
    w("|---|---|---|---|---|")
    for a in alarms:
        w(f'| {a["status"]} | {a["name"]} | {a["channel"] or a["needs"]} | '
          f'{a["suggested"]} | {a["why"]} |')
    w("")
    w("## Recommended screens")
    w("")
    for s in screens:
        w(f'### {s["name"]}')
        w("")
        w(f'*{s["when"]}* — {s["why"]}')
        w("")
        w(f'Fields: {", ".join(s["fields"])}')
        w("")
        if s["missing"]:
            w(f'Not displayed anywhere today: **{", ".join(s["missing"])}**')
            w("")
    w("## Display pages as configured")
    w("")
    for pg in cfg["pages"]:
        w(f'**{pg["name"]}** ({pg["size"]}) — ' +
          ", ".join(f'{fl["channel"]}' + (f' [{fl["unit"]}]' if fl["unit"] else "")
                    for fl in pg["fields"]))
        w("")
    return "\n".join(L)


def render_html(cfg, findings, alarms, screens, profile, date_str):
    e = _html.escape
    sev = {"CRIT": "crit", "WARN": "warn", "INFO": "info"}
    rows = "".join(
        f'<tr><td>{r["area"]}</td><td class=n>{r["pct"]:.0f}%</td>'
        f'<td><i style="width:{r["pct"]:.0f}%"></i></td><td class=m>{e(r["note"])}</td></tr>'
        for r in scorecard(cfg, alarms, screens))
    find = "".join(
        f'<div class="f {sev[x["severity"]]}"><b>{x["severity"]} · {e(x["title"])}</b>'
        f'<p>{e(x["detail"])}</p>' + (f'<p class=fix>→ {e(x["fix"])}</p>' if x["fix"] else "")
        + "</div>" for x in findings)
    outs = "".join(
        f'<tr class="{"" if o["enabled"] else "off"}"><td class=n>{o["id"]}</td><td><b>{e(o["name"])}</b></td>'
        f'<td class=n>{o["limit_a"]:.0f} A</td><td class=m>{e(o["trigger"] if o["enabled"] else "disabled")}</td></tr>'
        for o in cfg["outputs"])
    recs = "".join(
        f'<tr><td class="s-{a["status"].split()[0]}">{e(a["status"])}</td><td><b>{e(a["name"])}</b></td>'
        f'<td class=m>{e(a["channel"] or a["needs"])}</td><td><code>{e(a["suggested"])}</code></td>'
        f'<td class=m>{e(a["why"])}</td></tr>' for a in alarms)
    scr = "".join(
        f'<div class=card><b>{e(s["name"])}</b><p class=m>{e(s["when"])} — {e(s["why"])}</p>'
        f'<p>{"".join(f"<span class=chip>{e(x)}</span>" for x in s["fields"])}</p>'
        + (f'<p class=fix>missing: {e(", ".join(s["missing"]))}</p>' if s["missing"] else "")
        + "</div>" for s in screens)
    def chips(items):
        return "".join(f"<span class=chip>{e(x)}</span>" for x in items)

    pages = "".join(
        f'<div class=card><b>{e(pg["name"])}</b> <span class=m>{e(pg["size"])}</span>'
        f'<p>{chips(fl["channel"] for fl in pg["fields"])}</p></div>'
        for pg in cfg["pages"])

    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ravin M3 — AiM configuration audit</title><style>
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
td.n{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}
td.m{{color:var(--tm);font-size:11.5px}}tr.off td{{opacity:.45}}
i{{display:block;height:7px;border-radius:4px;background:var(--good);min-width:2px}}
.f{{background:var(--s1);border:1px solid var(--bd);border-left:3px solid var(--tm);
border-radius:8px;padding:11px 14px;margin:0 0 10px}}
.f.crit{{border-left-color:var(--crit)}}.f.warn{{border-left-color:var(--warn)}}
.f p{{margin:4px 0 0;color:var(--ts);font-size:12.5px}}.fix{{color:var(--tm)!important}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:10px}}
.card{{background:var(--s1);border:1px solid var(--bd);border-radius:8px;padding:11px 14px}}
.card p{{margin:6px 0 0}}.m{{color:var(--tm);font-size:11.5px}}
.chip{{display:inline-block;background:var(--pg);border:1px solid var(--gl);border-radius:4px;
padding:1px 7px;margin:2px 3px 2px 0;font-size:11.5px;color:var(--ts)}}
.s-needs{{color:var(--crit);font-weight:600}}.s-buildable{{color:var(--warn);font-weight:600}}
.s-covered{{color:var(--good)}}code{{font:11.5px ui-monospace,Menlo,monospace}}
@media print{{body{{background:#fff}}.wrap{{padding:0}}}}
</style></head><body><div class=wrap>
<h1>AiM configuration audit</h1>
<p class=meta>{e(cfg["config_name"] or cfg["name"])} · {e(cfg["device"])} ·
{cfg["channel_count"]} channels · modified {e(cfg["modified"])} · last transmitted
{e(cfg["last_tx"])} · generated {e(date_str)}</p>
<h2>Completeness</h2><table><thead><tr><th>Area</th><th>Score</th><th style="width:22%"></th>
<th>Detail</th></tr></thead><tbody>{rows}</tbody></table>
<h2>Findings</h2>{find}
<h2>Power outputs</h2><table><thead><tr><th>#</th><th>Load</th><th>Limit</th>
<th>Trigger as configured</th></tr></thead><tbody>{outs}</tbody></table>
<h2>Recommended alarms</h2><table><thead><tr><th>Status</th><th>Alarm</th><th>Source</th>
<th>Suggested trigger</th><th>Why</th></tr></thead><tbody>{recs}</tbody></table>
<h2>Recommended screens</h2><div class=cards>{scr}</div>
<h2>Display pages as configured</h2><div class=cards>{pages}</div>
</div></body></html>"""


# ------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description="Audit an AiM RaceStudio configuration.")
    ap.add_argument("archive", nargs="+", help=".zconfig / .zconf2 file(s)")
    ap.add_argument("--profile", default=str(HERE / "audit_profile.json"))
    ap.add_argument("--md", help="write a Markdown report here")
    ap.add_argument("--html", help="write an HTML report here")
    ap.add_argument("--json", dest="js", help="write the decoded configuration here")
    ap.add_argument("--quiet", action="store_true", help="suppress the text report")
    ap.add_argument("--check", action="store_true", help="exit 1 if any CRIT finding")
    ap.add_argument("--date", help='date stamp, e.g. "14 Sep 2026"')
    a = ap.parse_args()

    for stream in (sys.stdout, sys.stderr):   # Windows consoles default to cp1252
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    profile = json.loads(pathlib.Path(a.profile).read_text(encoding="utf-8"))
    date_str = a.date or datetime.date.today().strftime("%d %b %Y").lstrip("0")

    texts, mds, htmls, blobs, crits = [], [], [], [], 0
    for path in a.archive:
        cfg = parse(path)
        findings = audit(cfg, profile)
        alarms = recommend_alarms(cfg, profile)
        screens = recommend_screens(cfg, profile)
        crits += sum(1 for f in findings if f["severity"] == "CRIT")
        texts.append(render_text(cfg, findings, alarms, screens, profile))
        mds.append(render_md(cfg, findings, alarms, screens, profile, date_str))
        htmls.append(render_html(cfg, findings, alarms, screens, profile, date_str))
        blobs.append({"config": cfg, "findings": findings,
                      "recommended_alarms": alarms, "recommended_screens": screens})

    if not a.quiet:
        print("\n\n".join(texts))
    for target, body in ((a.md, "\n\n---\n\n".join(mds)),
                         (a.html, "\n".join(htmls)),
                         (a.js, json.dumps(blobs if len(blobs) > 1 else blobs[0], indent=2))):
        if target:
            p = pathlib.Path(target)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8", newline="\n")
            print(f"wrote {p}", file=sys.stderr)

    if a.check and crits:
        print(f"{crits} critical finding(s)", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
