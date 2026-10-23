# Ravin Z4 — MoTeC documentation

Configuration documentation for the BMW Z4. Sibling to [`m3`](../m3) under the
same roof, sharing the repo's `CONVENTIONS.md`, its parsers and its house
style — a different car with entirely different electronics, but no longer a
separate repo. (It was one until the merge; that is why the offset maps live
at the root, keyed to formats rather than to either car.)

| | Ravin M3 | Z4 |
|---|---|---|
| ECU | MoTeC M150 | MoTeC M800 (ECU Manager 3.5) |
| Power | AiM PDM32 | MoTeC PDM |
| Dash / logger | — | MoTeC C1212 + E888 expander |

The two cars share no device, but they now share every parser: `parsers/` at the
repo root reads AiM `.zconf2` for the M3 and the three MoTeC formats for this
car. Nothing in `cars/z4/` parses a device format for the page — the builder
only renders what `parsers/` returns. The mapping tools are the exception and
say so: `tools/diff_e35.py` and `tools/e35_scan.py` read bytes directly,
because locating a field is what they are for.

## Build

```bash
cd schematic && python3 build.py
```

Plain Python 3, no dependencies. **Everything the build reads lives in this repo** —
no MoTeC install, no drive letter, no machine assumptions. Clone it anywhere and it
renders the same. Reference data that originated inside MoTeC's software has been
derived into `formats/` and committed; see `formats/m800_channels.json` for how
and the limits on it.

## Layout

| Path | What it is |
|---|---|
| `car.json` | Which device is which file. The car's own fact, and the only thing here that makes this folder about a Z4. |
| `source/` | The configs, as exported. Read-only inputs — never edited in place. |
| `source/m800-tunes/` | Sibling M800 calibrations, kept for differencing. This is what proves a region is user-configured rather than fixed. |
| `schematic/build.py` | The renderer. Reads `car.json` and `source/`, writes the schematic and the generated docs. It refuses to run if the manifest names a file `source/` does not have. |
| `formats/` (repo root) | The offset maps, the operator legend and the derived channel reference — plus the prose about them. Shared: they describe formats, not this car. |
| `parsers/` (repo root) | The readers for `.pdm`, `.c1212v64` and `.e35`. Shared for the same reason. |
| `schematic/z4_pinout_schematic.html` | **Generated.** The pinout — open this at the car. |
| `ecu/` | What the M800 is configured to do, and the worksheet for reading it off ECU Manager. |
| `docs/` | Analysis and findings, numbered. Some generated, marked as such. |
| `tools/diff_e35.py` | Locates settings in an undocumented binary by comparing two configs. |
| `tmp/` | Scratch. Not tracked. |

`Z4/` alongside the repo is the untracked drop folder for new exports, the same
way `M3/` is the M3's (see "Drop folders beside the repo" in the root README). Copy into `source/` to
track a revision — add alongside the old with revision and date in the filename,
never overwrite.

## State of play

**PDM — done.** Fully parsed from XML: 8 inputs, 29 outputs with limits, retries
and trigger logic, 29 named conditions, CAN receive and transmit, 4 keypads. The
operator codes were recovered from PDM Manager 1.9 and every code the config uses
is accounted for.

**C1212 dash — in progress.** Out of the binary so far: 63 pins with types and
calibrations, 113 named channels, 3 alarms, the tagged section layout, and **all 28 CAN
template ids**. The id decode is self-checking — 17 templates state their id in
their own name and the offset matches all 17, which is what licenses reading the
ids off the ones that don't.

That closed an open question from the PDM work: `Transmitt to PDM` is `0x118`,
exactly the id the PDM decodes as `CDL3.*`. The C1212 is the source and those
`CDL3` names are stale labels from a previous dash.

**Channel-to-pin binding is solved.** Each VIMCOM pin object holds a `u16`
channel id into the `CHANL_D` table, so the schematic now shows which channel
sits on which pin — 15 bound pins across the two devices. Every one is
corroborated by the calibration already on that pin: the Eclipse 100mm pins bind
to the front shock pots, the 150mm pins to the rears, the six E888 thermocouple
pins to TC1–TC6. Alarm thresholds are decoded too.

**Connector mapping is solved too.** Fourteen VIMCOM ordinals are joined to real
connector names — AV 1-6, AT1-2 and the six E888 thermocouple inputs, with their
pin numbers — read off the Dash Manager pin list and matched by channel name.
It is a lookup, not a formula: ordinal 5 is skipped between AV 4 and AV 5.

Still open: which display field sits on which page. See `docs/C1212_CHECKLIST.md`.

**M800 — IO partly mapped.** No pinout exists in the file as text. The auxiliary
output table and the channel selection list were located by controlled edit; see
`docs/M800_CHECKLIST.md` for what is left.

## Reading the confidence markers

Both the schematic and the maps label every claim. `confirmed` means pinned by a
controlled edit or verified across every record. `probable` means the location is
solid but the meaning is inferred. `candidate` means observed and not yet
attributed. Nothing is asserted that rests on a guess — where the evidence stops,
the document says so rather than filling the gap.
