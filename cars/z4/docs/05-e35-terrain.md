# Unmapped terrain — table-shaped structures in `Z4 config 12_19_25test.e35`

Generated 2026-08-10 by `tools/e35_scan.py` — regenerate rather than edit. Everything below is the RESIDUE: outside the named regions of `formats/e35_map.json` AND outside every record the exe's own schema types in `formats/e35_schema.json`. It is not a survey of the unmapped bulk — the schema types 58.6% of the file on its own, unnamed — which is why this list is short. Shape says these are tables and curves; only an ECU Manager screenshot (or a controlled edit) can say which. 'tuned' means the bytes differ from factory `Start.e35`.

## Repeated-row blocks — 4 found

| Offset | Row bytes | Repeats | First row (u16 head) | Range | Smells like | Tuned |
|---|---|---|---|---|---|---|
| `0x00488` | 20 | 4 | [0, 0, 0, 0, 0, 0] | 0-2460 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0A38A` | 52 | 6 | [0, 0, 0, 0, 0, 0] | 0-20000 | unclassified | yes |
| `0x0A52A` | 52 | 3 | [0, 0, 0, 0, 0, 0] | 0-20000 | unclassified | yes |
| `0x0AA3C` | 52 | 4 | [0, 0, 0, 0, 0, 0] | 0-45536 | unclassified | yes |

## Ascending u16 runs (axis / curve candidates) — 7 found

| Offset | Sites | First | Last | Smells like | Tuned |
|---|---|---|---|---|---|
| `0x09FDA` | 11 | 0 | 4697 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0A010` | 20 | 0 | 4995 | 0-720 if x10 — crank-degrees-shaped | no |
| `0x0A044` | 20 | 0 | 4995 | 0-720 if x10 — crank-degrees-shaped | no |
| `0x0A1E4` | 20 | 0 | 4995 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0A65A` | 13 | 0 | 3900 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0D7F4` | 7 | 0 | 7000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0D802` | 6 | 0 | 400 | 0-720 if x10 — crank-degrees-shaped | yes |

## How to spend a screenshot

Open a named screen, screenshot it with axes visible, and the values pin the block — every table mapped so far cost exactly one screenshot. Highest value next: Ignition > Dwell Time, which would settle the 0x01FBA block (dwell-vs-battery-voltage is its last live hypothesis); the cranking/cold-start screens; RPM Limit, which would say whether the 8500 at 0x00002 is the fuel-cut or the ignition-cut limit; and Fuel > Overall Trim, Second Load Table, Secondary Injection or Bank Trims, one of which should name the unidentified table at 0x057B4 — the half of the stroker merge that could not be shipped.
