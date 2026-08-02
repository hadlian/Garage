# source/

Originals. **Do not edit anything in here.**

These are the files the data under `schematic/data/` was transcribed or decoded
from. They are committed so that any figure in the schematic can be traced back
to the document it came from.

| File | What it is |
|---|---|
| `Ravin M3 harness pinout REV01 2026-01-18.pdf` | RMod Wiring & Fabrication engine harness pinout — M150 connectors A–D, 61-pin bulkhead, sub-connectors, CAN termination |
| `M3 PDM32.zconf2` | AiM RaceStudio configuration archive. A zip of XML and `.cff` files — output definitions, trigger math channels, keypad map, display pages |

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

## Not committed

The MoTeC package archive (`GPRP Pro M150 … .m1pkgarchive`) is not kept here. It
is MoTeC's firmware rather than project data, contains nothing specific to this
car, and its bundled calibration is a generic four-cylinder start file that has
already caused one false alarm. The M150 calibration that matters lives in the
ECU — see `schematic/data/ecu_resources.json`.
