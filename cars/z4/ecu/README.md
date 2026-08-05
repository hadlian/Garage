# ecu/

What the M800 is configured to do. The Z4's counterpart to `cars/m3/ecu/`, and
it exists for the same reason: the file cannot tell you.

| | |
|---|---|
| `resources.json` | What a human read off ECU Manager. Empty until someone does. |
| `build.py` | `python3 cars/z4/ecu/build.py` — renders `resources.html` |
| `resources.html` | **Generated.** Both sides per IO slot, side by side. |

## Two kinds of fact, kept apart

The page has a column for what is **in the file** and a column for what **ECU
Manager** says, because those are not the same kind of claim.

The bytes are parsed, through the offsets in `formats/e35_map.json` — the map
used as a reader rather than as documentation, so open a different tune and the
numbers follow. Before this existed the auxiliary table on the schematic was
typed HTML: correct, but it would have gone on reading `05 06 09 09 0B 03`
whatever file you opened.

The meanings are typed, because the M800 stores no names at all — not one
channel, sensor or output as text in 72 KB.

Where both sides are filled they go through `model.reconcile`, and a
disagreement is reported rather than resolved. Neither side wins automatically:
the decode rests on a single anchor, so the tool is usually right, but that is a
judgement for a person.

## The aux table, and why most of it says candidate

Each byte is a **1-based position in ECU Manager's function list** — not the
function number, which runs 0–9 then 101–129. Reading the manual and then the
bytes maps every output wrong.

Only **aux 5** is anchored, by a controlled edit that moved it from Fuel Pump to
Off. That is recorded as `anchored: [5]` on the field in `formats/e35_map.json`,
machine-readable so the page cannot present the difference as a matter of tone.

Everything else is `candidate` however plausible it reads — and it reads badly.
Aux 2 decodes to *Drive by Wire*, which ECU Manager states is Aux1-only, and
three of the six land on idle-control functions for one engine. One look at the
Aux Output Setup screen settles it. That is `M800_CHECKLIST.md`, save 3.

## Filling it in

Open the tune named in `../car.json` in ECU Manager 3.5. Sensor Setup and Input
Setup give the analog and digital assignments; Aux Output Setup gives the
auxiliary functions. Blank means Not in Use, which is meaningful rather than
missing.
