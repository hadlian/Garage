#!/usr/bin/env python3
"""Tests for the generic builder.

    python3 render/test_generic.py

The committed cars are the fixtures, as in test_registry.py — but nothing here
pins their content beyond what the builder itself promises: every device
present, parsed values anchored to what the parsers return (not to strings
typed into this file, which would go stale the day a config changes), honesty
blocks for the unreadable, and byte-identical rebuilds.

No framework. Failures raise.
"""
import json
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
import parsers
from render import generic
from render.generic import build_default

ROOT = pathlib.Path(__file__).parents[1]

ok = 0


def check(label, got, want=True):
    global ok
    if got != want:
        raise AssertionError(f"{label}\n  got  {got!r}\n  want {want!r}")
    ok += 1


with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)

    # ------------------------------------------------------------------ Z4
    z4 = build_default(ROOT / "cars/z4", date_str="10 Aug 2026",
                       out=td / "z4.html")
    page = z4.read_text(encoding="utf-8")
    check("Z4 page names the car", "BMW Z4" in page)
    for marker in ("Mapped fields", "Custom data sets", "Sibling tunes surveyed",
                   "CAN message templates", "main device", "expander",
                   "Input / output configuration", "Input filters",
                   "Input diagnostic limits"):
        check(f"Z4 page has {marker!r}", marker in page)

    # io semantics, not raw rows: the diag sentinels render as unset and the
    # filter table resolves a channel name the master list anchors
    check("Z4 page decodes the diag sentinels", "unset" in page)
    check("Z4 page names an anchored filter channel", "Lambda 1" in page)

    # self-anchored: the first PDM output the parser returns must be drawn
    z4_car = json.loads((ROOT / "cars/z4/car.json").read_text(encoding="utf-8"))
    pdm = parsers.parse(ROOT / "cars/z4/source" / z4_car["devices"]["pdm"]["file"])
    first_out = next(o["name"] for o in pdm["outputs"] if o["name"])
    check(f"Z4 page draws PDM output {first_out!r}", first_out in page)

    # the e35's config name, read from the file, must be drawn
    ecu = parsers.parse(ROOT / "cars/z4/source" / z4_car["devices"]["ecu"]["file"])
    check(f"Z4 page draws calibration name {ecu['name']!r}", ecu["name"] in page)

    # confidence must not be laundered: the map's statuses appear as classes,
    # and the legend explains the three words at the top of the page
    check("Z4 page carries confidence classes", 'class="st-confirmed"' in page)
    check("Z4 page carries the status legend",
          'class="legend"' in page and "location solid, meaning inferred" in page)

    # the signal classes the PDM/dash sections colour cells with must be
    # explained on-page, and the swatch colours defined
    check("Z4 page carries the signal legend",
          "Signal legend" in page and "Engine / driveline" in page)
    check("Z4 page carries the dash pin-kind legend", "Pin kinds" in page)
    check("Z4 page defines the swatch colours", "--c-eng:" in page)
    check("Z4 page draws classed cells as swatches", 'class="dot"' in page)
    check("Z4 page admits the unmapped remainder", "unmapped" in page)

    # ------------------------------------------------------------------ M3
    m3 = build_default(ROOT / "cars/m3", date_str="10 Aug 2026",
                       out=td / "m3.html")
    page = m3.read_text(encoding="utf-8")
    check("M3 page names the car", "BMW E46 M3" in page)
    check("M3 harness renders as hand-entered, not skipped",
          "Not parseable" in page and "hand-entered" in page)
    check("M3 page escapes the harness name",
          "Wiring &amp; Fabrication" in page)
    check("M3 page states the package is firmware only",
          "firmware only" in page)
    m3_car = json.loads((ROOT / "cars/m3/car.json").read_text(encoding="utf-8"))
    aim = parsers.parse(ROOT / "cars/m3/source" / m3_car["devices"]["pdm"]["file"])
    check(f"M3 page draws AiM config {aim['config_name']!r}",
          aim["config_name"] in page)

    # ---------------------------------------------------------- determinism
    again = build_default(ROOT / "cars/z4", date_str="10 Aug 2026",
                          out=td / "z4_again.html")
    check("rebuild is byte-identical",
          z4.read_bytes() == again.read_bytes())

    # ------------------------------------------------- the honest failures
    fake = td / "cars" / "fake"
    (fake / "source").mkdir(parents=True)
    (fake / "source" / "brain.xyz").write_bytes(b"\x00\x01")
    (fake / "car.json").write_text(json.dumps({
        "car": "Test Car",
        "devices": {
            "ecu": {"device": "Unknown ECU", "format": "acme_bin",
                    "file": "brain.xyz"},
            "harness": {"device": "Loom drawing", "format": None,
                        "file": "brain.xyz", "data": "data/loom.json"},
        }}), encoding="utf-8")
    page = build_default(fake, date_str="10 Aug 2026",
                         out=td / "fake.html").read_text(encoding="utf-8")
    check("unknown format is named, with the cost of reading one",
          "No parser reads" in page and "controlled edits" in page)
    check("format-less device renders its hand-entered note",
          "Not parseable" in page)

    (fake / "car.json").write_text(json.dumps({
        "car": "Test Car",
        "devices": {"ecu": {"format": "motec_e35", "file": "gone.e35"}}}),
        encoding="utf-8")
    try:
        build_default(fake, date_str="10 Aug 2026", out=td / "gone.html")
        raise AssertionError("a manifest naming a missing file must fail loudly")
    except SystemExit as e:
        check("missing file fails loudly, naming it", "gone.e35" in str(e))

    # The confidence legend explains a colour code, so it belongs on a page that
    # uses one. It printed unconditionally until 20 Aug 2026, and on two of the
    # three cars here nothing under it was ever coloured — three colour words
    # defining a code that never appears, which is worse than no legend, because
    # a reader looks for the colours and concludes they missed something.
    # The invariant, rather than a count that moves whenever a section grows a
    # status column: the legend is on the page exactly when the page colours
    # something. It printed unconditionally until 20 Aug 2026, and the Canada
    # car's page carried three colour words over a body that used none of them.
    for name in ("z4", "m3", "fake"):
        page = (td / f"{name}.html").read_text(encoding="utf-8")
        has_legend = 'class="legend"' in page
        in_body = page.count('class="st-') - (3 if has_legend else 0)
        check(f"{name}: the legend is there exactly when something is coloured",
              has_legend, in_body > 0)

    # A connector pinout is hand-transcribed from the manufacturer's sheet,
    # because a config export names the CHANNEL a sensor is on and never the pin
    # it lands on. car.json names the file; this renders it.
    (fake / "data").mkdir(exist_ok=True)
    (fake / "data" / "pins.json").write_text(json.dumps({
        "device": "Test Dash 1.2",
        "source": "Test sheet Ver. 9.9",
        "connectors": [{"id": "D3", "title": "3-pin", "sub": "test",
                        "pins": [{"pin": 1, "function": "Power"},
                                 {"pin": 2, "function": "Analog Input 1",
                                  "assigned": "Ch01 — Oil_Pressure"},
                                 {"pin": 3, "function": "GND",
                                  "note": "return for Analog Input 1"}]}],
        "channel_mapping": {"rule": "Ch0N is Analog Input N", "status": "probable",
                            "why": "by number"},
        "not_wired_here": ["Everything else."]}), encoding="utf-8")
    html = "".join(generic.pinout_block({"pinout": "data/pins.json"}, fake))
    check("the pinout names the device", "Test Dash 1.2" in html)
    check("...cites the sheet it came from", "Test sheet Ver. 9.9" in html)
    check("...renders the pin function", "Analog Input 1" in html)
    check("...and what this car has on it", "Ch01 — Oil_Pressure" in html)
    check("...colouring the mapping's confidence", 'class="st-probable"' in html)
    check("a device with no pinout renders none", generic.pinout_block({}, fake), [])
    # An expansion module's connector sits under the device that configures it,
    # so "pinout" may name several files; a caveat renders as a warning.
    (fake / "data" / "mod.json").write_text(json.dumps({
        "device": "Test Module 8", "source": "Module sheet Ver. 1.0",
        "caveat": "Model not named by the configuration.",
        "connectors": [{"id": "M2", "title": "2-pin",
                        "pins": [{"pin": 1, "function": "Power out 1"},
                                 {"pin": 2, "function": "GND"}]}]}), encoding="utf-8")
    both = "".join(generic.pinout_block(
        {"pinout": ["data/pins.json", "data/mod.json"]}, fake))
    check("a list renders every file, in order",
          both.index("Test Dash 1.2") < both.index("Test Module 8"))
    check("...and a caveat is a warning, under the sheet it qualifies",
          '<p class="meta">Module sheet Ver. 1.0</p><div class="note w">'
          'Model not named by the configuration.</div>' in both)
    try:
        generic.pinout_block({"pinout": "data/nope.json"}, fake)
        raise AssertionError("a named pinout that does not exist must fail loudly")
    except SystemExit as e:
        check("a missing pinout fails loudly, naming it", "nope.json" in str(e))

print(f"{ok} checks passed")
