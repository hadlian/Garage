# Ravin M3 — pinout schematic builder

Regenerates the M150 / PDM32 pinout schematic from editable data files.
Nothing to install: plain Python 3, no dependencies, output is one
self-contained HTML file that works offline and prints two-up.

```
python3 build.py                      # -> ravin_m3_pinout_schematic.html
python3 build.py --out foo.html       # somewhere else
python3 build.py --date "14 Sep 2026" # override the date stamp
```

## Files

| File | What it holds |
|---|---|
| `build.py` | The renderer. You should never need to edit this. |
| `test_apply_ecu.py` | `python3 cars/m3/schematic/test_apply_ecu.py` — 12 checks on this car's reconciliation |

The data itself is no longer under here. `schematic/` is the builder and its
output; what it reads lives beside it, because the schematic is only one of its
readers:

| Path | What it holds |
|---|---|
| `../car.json` | Which device is which file, and which data file carries what was read out of it. This drives the build. |
| `../data/m150.json` | M150 connectors A–D — 120 pins, one entry each |
| `../data/pdm32.json` | PDM32 Black/Grey — 70 pins, plus keypad map and power feeds |
| `../ecu/resources.json` | What the ECU is configured to do. `assignments` is keyed by physical resource; `functions.bound` records what each assignable function is bound to |

## Provenance

Each data file declares, once at the top, where its contents came from:

```json
{ "source": "RMod ... REV 01, 18 Jan 2026", "provenance": "entered/confirmed" }
```

Two independent things, written `origin/confidence`. **Origin** is `parsed` (a
parser read it and re-running reproduces it), `entered` (a human typed it from a
document) or `inferred` (the pipeline computed it, so it is never authoritative
and always recomputed). **Confidence** is `confirmed`, `probable` or `candidate`.

They are not one axis: everything a binary parser emits is `parsed` and differs
only in how well the offset behind it is understood, while a wire colour typed
off the harness drawing is `entered` and may still be the most reliable fact on
the page. When sources disagree, confidence outranks origin.

A record overrides the file default only where it differs, and most never do:

```json
{ "pin": 1, "function": "IAT plenum", "prov": { "wire": "entered/candidate" } }
```

The full argument is in `../../z4/docs/01-model-provenance.md`.

## Updating the harness or PDM data

Edit the JSON. Each M150 pin looks like this:

```json
{ "pin": 1, "type": "hb", "designation": "OUT HB9",
  "function": "Alternator control", "wire": "Orange/blk",
  "note": "→ bulkhead A", "flag": "warn",
  "resource": "Half Bridge Output 9" }
```

- **`type`** picks the colour stripe. Valid values are the keys of the `legend`
  block at the top of the same file.
- **`flag`** is `""`, `"warn"` (amber row) or `"crit"` (red row).
- **`resource`** is the MoTeC M1 resource name for that pin. This is the join key
  to the calibration — leave it `""` for pins M1 can't assign (grounds, battery,
  CAN, Ethernet, sensor supplies).

PDM pins use `load`, `trigger` and `note` instead of `function`/`wire`. After a
RaceStudio change, update `trigger` for the outputs you altered and update
`"source"` at the top of the file so the schematic states which config it came from.

## Loading the ECU calibration — the part you're waiting on

`../ecu/resources.json` starts as a template with all 85 assignable M1 resources
and empty values:

```json
{ "source": "", "calibration": "", "read_from": "",
  "assignments": {
    "Analogue Temperature Input 1": "",
    "Analogue Voltage Input 1": "",
    "Half Bridge Output 9": "",
    ...
  } }
```

The list of assignable functions is **firmware** knowledge and lives once, in
`formats/m1_io_resources.json` — every M150 on GPRP Pro 01.06.0552 exposes the
same 333. This car records only what each is bound to, and `build.py` refuses to
run if the two disagree.

Go online to the M150 in M1 Tune, open **Input/Output Resources**, and copy each
resource's assignment into the matching value. A resource that M1 shows as
"Not in Use" stays `""` — that's meaningful, not missing.

Fill in `calibration` with the calibration name and `read_from` with e.g.
`"read from ECU 14 Sep 2026"`, so the schematic records its own provenance.

Then re-run `build.py`. The moment any assignment is non-empty the schematic:

- adds an **ECU assignment** column to all four M150 connector tables
- marks each pin `n/a` (not M1-assignable), the assigned function, or `not in use`
- adds a **Harness ↔ ECU reconciliation** section listing every disagreement

Two disagreements are detected automatically:

| Verdict | Meaning |
|---|---|
| wired, not assigned | The loom runs a wire to this pin, the calibration ignores it |
| assigned, no wire | The calibration expects a signal on a pin with nothing on it |

Pins where **both** sides are populated are shown side by side but not
auto-compared — "Gear 1" and "Gear Position Sensor Main" are the same thing under
different names, so that call stays with a human.

> **Fill the map in completely.** A blank value means "not in use", so a partly
> filled map will report every unfilled wired pin as a discrepancy.

## Where the current data came from

- **M150** — RMod Wiring & Fabrication engine harness pinout, REV 01, 18 Jan 2026
  (E46 / S52 / M150 / AiM PDM / paddle shift / sequential)
- **PDM32** — decoded from `M3 PDM32.zconf2`, the AiM RaceStudio configuration:
  output pins, current ratings, load names and the trigger logic behind each output
- Two faults are hard-flagged in the data: PDM Grey 24/25 (MoTeC feed triggered on
  ignition **OFF**) and PDM Black 12/23 (headlights trigger hard-coded to constant zero)

## Colour

Signal class is a scanning aid only — every pin carries its designation and
function as text, so nothing depends on colour. There is a dark mode.

The palette is checked for colour-vision deficiency by `render/cvd.py` — every
pair within a legend, both themes, protanopia and deuteranopia, CIEDE2000 over a
Viénot 1999 simulation. The figure in the page footer is computed at build time
from the JSON, so it cannot go stale; `render/test_palette.py` fails the suite if
a legend regresses.

Both legends were repainted on 12 Aug 2026 and now hold a worst pair of about
**ΔE 9**, up from 1.65. Hues were locked throughout — every class kept its
colour identity and only lightness and chroma moved — because under these two
dichromacies hue is largely gone and lightness is what survives. The classes were
also spread across the lightness band, which is what the old palette lacked: nine
of its thirteen sat inside seven points of L\*.

Two things this replaced, both worth remembering:

- The original check compared only *consecutive* legend entries, which is how
  `pwr` and `hpo` came to be the identical colour in the PDM32 legend without
  anything noticing — they are 1st and 8th in it.
- It then also modelled **tritanopia**, wrongly, and reported pairs as
  indistinguishable that are not. Those findings were published before the model
  was checked. `render/cvd.py` records what went wrong; tritanopia is now not
  modelled at all rather than modelled badly.
