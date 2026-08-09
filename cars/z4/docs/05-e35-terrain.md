# Unmapped terrain — table-shaped structures in `Z4 config 12_19_25test.e35`

Generated 2026-08-09 by `tools/e35_scan.py` — regenerate rather than edit. Everything below is OUTSIDE the mapped regions. Shape says these are tables and curves; only an ECU Manager screenshot (or a controlled edit) can say which. 'tuned' means the bytes differ from factory `Start.e35`.

## Repeated-row blocks — 20 found

| Offset | Row bytes | Repeats | First row (u16 head) | Range | Smells like | Tuned |
|---|---|---|---|---|---|---|
| `0x00190` | 10 | 4 | [65437, 65437, 65437, 65437, 65437] | 65437-65437 | unclassified | yes |
| `0x00488` | 20 | 4 | [0, 0, 0, 0, 0, 0] | 0-2460 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x00884` | 40 | 5 | [100, 150, 200, 250, 330, 450] | 0-1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0095E` | 40 | 4 | [1000, 0, 0, 0, 0, 0] | 0-65532 | unclassified | yes |
| `0x0214A` | 80 | 5 | [1000, 1050, 1100, 1150, 1200, 1250] | 1000-2700 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x032BE` | 20 | 4 | [0, 0, 0, 768, 0, 0] | 0-768 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x03476` | 20 | 4 | [0, 0, 0, 768, 0, 0] | 0-768 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0362E` | 20 | 4 | [0, 0, 0, 768, 0, 0] | 0-768 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x044DC` | 52 | 3 | [25957, 25957, 25957, 1381, 1026, 1] | 1-65280 | unclassified | yes |
| `0x04602` | 26 | 5 | [4883, 3859, 1803, 3, 0, 0] | 0-10255 | RPM-shaped | yes |
| `0x07348` | 20 | 3 | [27020, 18005, 12855, 10285, 0, 0] | 0-64000 | unclassified | yes |
| `0x08B7A` | 10 | 4 | [32768, 32768, 32768, 32768, 32768] | 32768-32768 | unclassified | yes |
| `0x08BFA` | 10 | 4 | [32767, 32767, 32767, 32767, 32767] | 32767-32767 | unclassified | yes |
| `0x0968A` | 52 | 6 | [0, 0, 0, 0, 0, 0] | 0-1250 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0982A` | 52 | 3 | [0, 0, 0, 0, 0, 0] | 0-1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x09D3C` | 52 | 4 | [0, 0, 0, 0, 0, 0] | 0-45536 | unclassified | yes |
| `0x0A38A` | 52 | 6 | [0, 0, 0, 0, 0, 0] | 0-20000 | unclassified | yes |
| `0x0A52A` | 52 | 3 | [0, 0, 0, 0, 0, 0] | 0-20000 | unclassified | yes |
| `0x0AA3C` | 52 | 4 | [0, 0, 0, 0, 0, 0] | 0-45536 | unclassified | yes |
| `0x0CC7A` | 40 | 3 | [0, 0, 0, 0, 0, 0] | 0-8000 | RPM-shaped | yes |

## Ascending u16 runs (axis / curve candidates) — 147 found

| Offset | Sites | First | Last | Smells like | Tuned |
|---|---|---|---|---|---|
| `0x00762` | 7 | 5600 | 7899 | unclassified | yes |
| `0x00858` | 11 | 50 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0087E` | 12 | 0 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x008AA` | 10 | 40 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x008D2` | 10 | 40 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x008FA` | 10 | 40 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x00922` | 10 | 40 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0094A` | 10 | 40 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x00974` | 10 | 6 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0099C` | 10 | 6 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x009C4` | 10 | 6 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x009EC` | 10 | 6 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x00C90` | 6 | 400 | 65514 | unclassified | yes |
| `0x00C9C` | 6 | 0 | 71 | small numbers — percent, index or flag territory | yes |
| `0x01FBA` | 20 | 1100 | 3300 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x01FE2` | 20 | 1200 | 3600 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x0200A` | 20 | 1300 | 3900 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x02032` | 20 | 1400 | 4200 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x0205A` | 20 | 1500 | 4500 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x02082` | 20 | 1600 | 4800 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x020AA` | 20 | 1700 | 5100 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x020D2` | 20 | 1800 | 5400 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x020FA` | 20 | 1900 | 5700 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x02122` | 20 | 2000 | 6000 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x0214A` | 20 | 1000 | 2700 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x02172` | 20 | 1000 | 2700 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x0219A` | 20 | 1000 | 2700 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x021C2` | 20 | 1000 | 2700 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x021EA` | 20 | 1000 | 2700 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x02212` | 20 | 1000 | 2700 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x0223A` | 20 | 1000 | 2700 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x02262` | 20 | 1000 | 2700 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x0228A` | 20 | 1000 | 2700 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x022B2` | 20 | 1000 | 2700 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x022DA` | 20 | 1000 | 2700 | 1.0-7.0 ms if microseconds/10 — dwell or deadtime-shaped | yes |
| `0x06854` | 6 | 0 | 14387 | unclassified | yes |
| `0x092DA` | 11 | 0 | 3100 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x09FDA` | 11 | 0 | 4697 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0A010` | 20 | 0 | 4995 | 0-720 if x10 — crank-degrees-shaped | no |
| `0x0A044` | 20 | 0 | 4995 | 0-720 if x10 — crank-degrees-shaped | no |
| `0x0A1E4` | 20 | 0 | 4995 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0A65A` | 13 | 0 | 3900 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0B11C` | 6 | 0 | 1100 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0B186` | 13 | 0 | 6000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0B1BA` | 20 | 0 | 9500 | RPM-shaped | yes |
| `0x0B1E2` | 11 | 0 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0B1F8` | 20 | 0 | 9500 | RPM-shaped | yes |
| `0x0B220` | 11 | 0 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0B236` | 20 | 0 | 9500 | RPM-shaped | yes |
| `0x0B25E` | 11 | 0 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0B274` | 20 | 0 | 9500 | RPM-shaped | yes |
| `0x0B29C` | 11 | 0 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0B2B2` | 20 | 0 | 9500 | RPM-shaped | yes |
| `0x0B2DA` | 11 | 0 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0B2F0` | 20 | 0 | 9500 | RPM-shaped | yes |
| `0x0B318` | 11 | 0 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0B32E` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0B356` | 11 | 0 | 2500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0B36C` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0B394` | 11 | 0 | 2500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0B3AA` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0B3D2` | 11 | 0 | 2500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0B3E8` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0B410` | 11 | 0 | 2500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0B426` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0B44E` | 11 | 0 | 2500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0B464` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0B48C` | 11 | 0 | 2500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0B52E` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0B556` | 11 | 0 | 2500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0B56C` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0B610` | 20 | 0 | 9500 | RPM-shaped | no |
| `0x0B67E` | 11 | 0 | 1000 | 0-720 if x10 — crank-degrees-shaped | no |
| `0x0B92A` | 6 | 0 | 65436 | unclassified | yes |
| `0x0B936` | 13 | 0 | 1200 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0B974` | 6 | 0 | 65436 | unclassified | yes |
| `0x0B980` | 15 | 0 | 1400 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0BAA6` | 20 | 0 | 9500 | RPM-shaped | yes |
| `0x0BACE` | 11 | 0 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0BAE4` | 20 | 0 | 9500 | RPM-shaped | yes |
| `0x0BB0C` | 11 | 0 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0BB22` | 20 | 0 | 9500 | RPM-shaped | yes |
| `0x0BB4A` | 11 | 0 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0BB60` | 20 | 0 | 9500 | RPM-shaped | yes |
| `0x0BB88` | 11 | 0 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0BB9E` | 20 | 0 | 9500 | RPM-shaped | yes |
| `0x0BBC6` | 11 | 0 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0BBDC` | 20 | 0 | 9500 | RPM-shaped | yes |
| `0x0BC04` | 11 | 0 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0BC1A` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0BC42` | 11 | 0 | 2500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0BC58` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0BC80` | 11 | 0 | 2500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0BC96` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0BCBE` | 11 | 0 | 2500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0BCD4` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0BCFC` | 11 | 0 | 2500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0BD12` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0BD3A` | 11 | 0 | 2500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0BD50` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0BD78` | 11 | 0 | 2500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0C0CC` | 20 | 0 | 9000 | RPM-shaped | yes |
| `0x0C10A` | 20 | 0 | 9500 | RPM-shaped | yes |
| `0x0C248` | 8 | 0 | 10000 | RPM-shaped | no |
| `0x0C400` | 9 | 0 | 800 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0C43E` | 11 | 0 | 65071 | unclassified | yes |
| `0x0C454` | 26 | 0 | 65071 | unclassified | yes |
| `0x0C488` | 16 | 0 | 2060 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0C4A8` | 26 | 0 | 5000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0C4E6` | 9 | 0 | 8000 | RPM-shaped | yes |
| `0x0C818` | 8 | 0 | 6000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0CA44` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0CA6C` | 11 | 0 | 2500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0CA82` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0CAAA` | 11 | 0 | 2500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0CAC0` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0CAE8` | 11 | 0 | 2500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0CAFE` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0CB26` | 11 | 0 | 2500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0CB3C` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0CB64` | 11 | 0 | 2500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0CB7A` | 20 | 0 | 8000 | RPM-shaped | yes |
| `0x0CBA2` | 11 | 0 | 2500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0CC32` | 12 | 0 | 1500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0CC5E` | 12 | 0 | 1500 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0CC8C` | 11 | 0 | 8000 | RPM-shaped | yes |
| `0x0CCB4` | 11 | 0 | 8000 | RPM-shaped | yes |
| `0x0CCDC` | 11 | 0 | 8000 | RPM-shaped | yes |
| `0x0CD04` | 7 | 0 | 20000 | unclassified | yes |
| `0x0CD2C` | 12 | 0 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0CD52` | 8 | 0 | 7000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0CD6A` | 9 | 0 | 2800 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0CDD4` | 6 | 0 | 5 | small numbers — percent, index or flag territory | yes |
| `0x0CE00` | 9 | 0 | 300 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0CE6E` | 7 | 0 | 7000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0CE96` | 6 | 0 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0CEF2` | 8 | 0 | 1400 | 0-720 if x10 — crank-degrees-shaped | no |
| `0x0CF8C` | 8 | 0 | 1400 | 0-720 if x10 — crank-degrees-shaped | no |
| `0x0CFA6` | 7 | 0 | 300 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0CFBA` | 6 | 0 | 65436 | unclassified | yes |
| `0x0CFC6` | 11 | 0 | 65336 | unclassified | yes |
| `0x0CFDC` | 6 | 0 | 1000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0CFE8` | 7 | 0 | 10000 | RPM-shaped | yes |
| `0x0CFFE` | 7 | 0 | 10000 | RPM-shaped | yes |
| `0x0D1A0` | 11 | 0 | 10 | small numbers — percent, index or flag territory | no |
| `0x0D7F4` | 7 | 0 | 7000 | 0-720 if x10 — crank-degrees-shaped | yes |
| `0x0D802` | 6 | 0 | 400 | 0-720 if x10 — crank-degrees-shaped | yes |

## How to spend a screenshot

Open a named screen, screenshot it with axes visible, and the values pin the block — every table mapped so far cost exactly one screenshot. Highest value next: Ignition > Dwell Time, Fuel > Injection Timing, Ign > Compensations > Air Temp, the cranking/cold-start screens, and RPM Limit.
