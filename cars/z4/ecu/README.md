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
disagreement is reported rather than resolved. Neither side wins automatically —
with the aux decode fully anchored, a clash means a mistyped entry or a tune
newer than the evidence, and which is a judgement for a person.

## The aux table

Each byte stores the **function number** — directly for functions 0–9, the
function minus 90 for the 100-series (0x0B is 101, Fuel Pump). Zero is an
output never configured; a deliberately selected Off stores 1, which is also
what Boost Control (function 1) would store — the encoding's one open edge,
since no committed tune uses Boost.

All eight outputs are anchored: aux 5 by a controlled edit that moved it from
Fuel Pump to Off, the rest by the Auxiliary Output Functions submenu naming
every output's current function against the stored bytes (2026-08-09). That is
recorded as `anchored` on the field in `formats/e35_map.json`, machine-readable
so the page cannot present the difference as a matter of tone.

The old "1-based position in the function list" rule is retired — it fit aux 5
by numeric coincidence (101 is both the 11th list entry and 101−90=11), which
is why a single anchor could not tell the two rules apart.

## Filling it in

Open the tune named in `../car.json` in ECU Manager 3.5. Sensor Setup and Input
Setup give the analog and digital assignments; Aux Output Setup gives the
auxiliary functions. Blank means Not in Use, which is meaningful rather than
missing.
