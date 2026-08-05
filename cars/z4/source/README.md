# source/

The configurations as exported from their MoTeC tools. Read-only inputs — the
pipeline never writes here. New revisions are added **alongside** the old with
revision and date in the filename, never overwritten.

Which file is which device is declared in `../car.json`, not in the builder.

| File | Device | Tool |
|---|---|---|
| `BMW_Z4_18_2026_01_01_diff-pump_reverse.pdm` | MoTeC PDM | PDM Manager 1.9 |
| `C1212 Alsense.c1212v64` | MoTeC C1212 dash + E888 expander | C1212 Dash Manager 6.4 |
| `Z4 config 12_19_25test.e35` | MoTeC M800 | ECU Manager 3.5 |

## File names name the owner, not the car

**Frank is the owner. The M3 and the Z4 are the cars.** A file called `Frank.e35`
therefore says whose it is and nothing about which vehicle it came off, and the
same name turns up in the other repo: the Ravin M3's MoTeC package is labelled
`FRANK M3 S54`. Two cars, one owner, and the two devices are not even the same —
the M3 runs an M150 and the Z4 an M800.

So never place a file by its name. `Frank.e35` is settled beyond doubt: it and
`Z4QRWTune.e35` differ by **nine bytes, all of them inside the config name
string** — `Fran2` against `Z4QRWTune` — and are byte-identical everywhere else.
It is not merely Z4-lineage; it is one particular Z4 tune saved twice under two
names. Had it been the M3's it would be an M150 file and would not open in ECU
Manager at all.

## Which M800 file is the car's

`Z4 config 12_19_25test.e35` is a **test save**, and one thing about it reflects
that: its channel selection list — 79 entries across 5 of the 8 sets — is a
datalogging session, not how the car normally runs. Every other Z4 tune except
`Z4 config 2_1_25test.e35` and `Z4 LambdaChange.e35` leaves that region empty.

Nothing else depends on it. The auxiliary output table reads `05 06 09 09 0B 03`
and the lambda byte reads `0x08` in *every* Z4 calibration from 2021 to 2025, test
or not — so the IO documentation holds whichever Z4 file you open.

If a different file is the one flashed to the car, change it in `../car.json`
and say so in the commit message with the date it was flashed. It used to say
edit `schematic/build.py`, which is a renderer and has no business knowing which
calibration a car runs.

## m800-tunes/

Sibling M800 calibrations, kept for differencing rather than as documentation
targets. Comparing them is what establishes that a region is user-configured
rather than fixed — the factory `Start.e35` is the baseline for "nothing set".

`Z4 LambdaChange.e35` is not a real tune: it is a controlled edit made to locate
two settings, and it holds both a lambda change and an auxiliary output change.
Don't use it as a baseline.
