# source/

Originals. **Do not edit anything in here.**

These are the files the data under `data/` and `ecu/` was transcribed or decoded
from. They are committed so that any figure in the schematic can be traced back
to the document it came from.

| File | What it is |
|---|---|
| `Ravin M3 harness pinout REV01 2026-01-18.pdf` | RMod Wiring & Fabrication engine harness pinout — M150 connectors A–D, 61-pin bulkhead, sub-connectors, CAN termination |
| `M3 PDM32 2026-10-22.zconf2` | **Current** PDM32 configuration (`car.json` names it). Sent to the device 22 Oct 2026, edited after — see `docs/05-pdm-update-2026-10-22.md`. Byte-identical to the file that arrived with the update; only the name changed, to this pattern |
| `M3 PDM32.zconf2` | The PDM32 configuration before the 22 Oct 2026 update. AiM RaceStudio configuration archive. A zip of XML and `.cff` files — output definitions, trigger math channels, keypad map, display pages. The parser tests are pinned to this file |
| `parts/ATL adapter flange 2026-10-23.stl` | Fuel-cell adapter flange, as a mesh (millimetres, inferred — STL carries no units). Arrived with the 22 Oct 2026 PDM update. No parser reads it; geometry in `docs/05` |
| `GPRP Pro (M150) [01.06.0552, July 2022] T1 , FRANK M3 S54.m1pkg-archive` | The M1 package this ECU runs. Read by `parsers/motec_m1pkg.py`; identity lands in `ecu/resources.json`. Firmware only — see below |

## When a new revision arrives

New exports land first in `M3/` beside the repo, the untracked drop folder (see
"Drop folders beside the repo" in the root README) and go through "When an
update arrives" in `CONVENTIONS.md`. Part drawings go to `parts/`. Add it alongside the old one with the revision and date in the filename:

```
Ravin M3 harness pinout REV02 2026-11-03.pdf
M3 PDM32 2026-11-03.zconf2
```

Do not overwrite. The superseded file is the record of what was true before, and
without it a diff of `data/` has nothing to point back to.

Then update `data/*.json` to match, note the new source in that file's
`"source"` field, re-run `build.py`, and commit the whole lot together.

## The M1 package — what it is and is not

It was previously left out of the repo on the grounds that it held nothing
specific to this car. That is wrong, and the correction is worth stating because
the reasoning was reasonable and still misled. Parsed, the package names the car
itself: `Comment` is `FRANK M3 S54` and `VehicleId` is `T1` — Frank's M3 is this
car, and this is the ECU the harness drawing documents. It also fixes the
firmware the ECU is running, which nothing else in the repo recorded.

The other half of the old reasoning was **not** a mix-up, and a note here
previously said it was. That is retracted. This package really does contain the
string, in a migration record: *"Auto Migration from Package 'GPRP Pro (M150)
[01.06.0523, July 2022] GPRP Pro - Generic 4 Cyl Start File - Non Turbo bench'"*.
The calibration was migrated from a generic four-cylinder start file and then
developed for this car. It is provenance, not the current tune's identity — but
the string is real and `docs/03` read it correctly.

What the package does not give you is the **calibration in readable form**. It
holds a parameter dictionary and a memory map — 333 IO resource parameters, their
types, addresses and help text — and separately an encrypted section that very
likely holds the values. Nothing readable in it says which resource is assigned
to which function. See `does_not_contain` and `ENCRYPTED_SECTION` in
`formats/m1pkg_map.json`. The assignments still have to be read off the ECU over
Ethernet with M1 Tune, into `ecu/resources.json`.
