# Unmapped terrain — table-shaped structures in `Z4 config 12_19_25test.e35`

Generated 2026-08-09 by `tools/e35_scan.py` — regenerate rather than edit. Everything below is OUTSIDE the mapped regions. Shape says these are tables and curves; only an ECU Manager screenshot (or a controlled edit) can say which. 'tuned' means the bytes differ from factory `Start.e35`.

## Repeated-row blocks — 6 found

| Offset | Row bytes | Repeats | First row (u16 head) | Range | Smells like | Tuned |
|---|---|---|---|---|---|---|
| `0x00488` | 20 | 4 | [0, 0, 0, 0, 0, 0] | 0-2460 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x08B7A` | 10 | 4 | [32768, 32768, 32768, 32768, 32768] | 32768-32768 | unclassified | yes |
| `0x08BFA` | 10 | 4 | [32767, 32767, 32767, 32767, 32767] | 32767-32767 | unclassified | yes |
| `0x0A38A` | 52 | 6 | [0, 0, 0, 0, 0, 0] | 0-20000 | unclassified | yes |
| `0x0A52A` | 52 | 3 | [0, 0, 0, 0, 0, 0] | 0-20000 | unclassified | yes |
| `0x0AA3C` | 52 | 4 | [0, 0, 0, 0, 0, 0] | 0-45536 | unclassified | yes |

## Ascending u16 runs (axis / curve candidates) — 13 found

| Offset | Sites | First | Last | Smells like | Tuned |
|---|---|---|---|---|---|
| `0x09FDA` | 11 | 0 | 4697 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0A010` | 20 | 0 | 4995 | 0-720 if x10 — crank-degrees-shaped | no |
| `0x0A044` | 20 | 0 | 4995 | 0-720 if x10 — crank-degrees-shaped | no |
| `0x0A1E4` | 20 | 0 | 4995 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0A65A` | 13 | 0 | 3900 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0B52E` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0B556` | 11 | 0 | 2500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0B56C` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0CFE8` | 7 | 0 | 10000 | RPM-shaped | yes |
| `0x0CFFE` | 7 | 0 | 10000 | RPM-shaped | yes |
| `0x0D1A0` | 11 | 0 | 10 | small numbers — percent, index or flag territory | no |
| `0x0D7F4` | 7 | 0 | 7000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0D802` | 6 | 0 | 400 | 0-720 if x10 — crank-degrees-shaped | yes |

## How to spend a screenshot

Open a named screen, screenshot it with axes visible, and the values pin the block — every table mapped so far cost exactly one screenshot. Highest value next: Ignition > Dwell Time, Fuel > Injection Timing, Ign > Compensations > Air Temp, the cranking/cold-start screens, and RPM Limit.
