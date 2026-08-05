# source/

Originals. **Do not edit anything in here.**

These are the files the data under `schematic/data/` was transcribed or decoded
from. They are committed so that any figure in the schematic can be traced back
to the document it came from.

| File | What it is |
|---|---|
| `Ravin M3 harness pinout REV01 2026-01-18.pdf` | RMod Wiring & Fabrication engine harness pinout — M150 connectors A–D, 61-pin bulkhead, sub-connectors, CAN termination |
| `M3 PDM32.zconf2` | AiM RaceStudio configuration archive. A zip of XML and `.cff` files — output definitions, trigger math channels, keypad map, display pages |
| `GPRP Pro (M150) [01.06.0552, July 2022] T1 , FRANK M3 S54.m1pkg-archive` | The M1 package this ECU runs. Read by `parsers/motec_m1pkg.py`; identity lands in `schematic/data/ecu_resources.json`. Firmware only — see below |

## When a new revision arrives

Add it alongside the old one with the revision and date in the filename:

```
Ravin M3 harness pinout REV02 2026-11-03.pdf
M3 PDM32 2026-11-03.zconf2
```

Do not overwrite. The superseded file is the record of what was true before, and
without it a diff of `schematic/data/` has nothing to point back to.

Then update `schematic/data/*.json` to match, note the new source in that file's
`"source"` field, re-run `build.py`, and commit the whole lot together.

## The M1 package — what it is and is not

It was previously left out of the repo on the grounds that it held nothing
specific to this car. That is wrong, and the correction is worth stating because
the reasoning was reasonable and still misled. Parsed, the package names the car
itself: `Comment` is `FRANK M3 S54` and `VehicleId` is `T1` — Frank's M3 is this
car, and this is the ECU the harness drawing documents. It also fixes the
firmware the ECU is running, which nothing else in the repo recorded.

The other half of the old reasoning was a mix-up. The "generic four-cylinder
start file" is a **different** package — an M130 `GPR` package whose own comment
reads `Generic 4 cylinder`. It is not this one, and this one is an M150.

What the package genuinely does not hold is the **calibration**: no Input/Output
resource assignments, verified rather than assumed — see the `does_not_contain`
block in `formats/m1pkg_map.json`. So it tells you what this ECU *can* do, not what
it has been told to do. The assignments still have to be read off the ECU over
Ethernet with M1 Tune, into `schematic/data/ecu_resources.json`.
