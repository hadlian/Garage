# source/

The configurations as exported from their MoTeC tools. Read-only inputs — the
pipeline never writes here. New revisions are added **alongside** the old with
revision and date in the filename, never overwritten.

| File | Device | Tool |
|---|---|---|
| `BMW_Z4_18_2026_01_01_diff-pump_reverse.pdm` | MoTeC PDM | PDM Manager 1.9 |
| `C1212 Alsense.c1212v64` | MoTeC C1212 dash + E888 expander | C1212 Dash Manager 6.4 |
| `Z4 config 12_19_25test.e35` | MoTeC M800 | ECU Manager 3.5 |

## Which M800 file is the car's

`Z4 config 12_19_25test.e35` is a **test save**, and one thing about it reflects
that: its 77-entry channel selection list is a datalogging session, not how the
car normally runs. Every other Z4 tune leaves that region empty.

Nothing else depends on it. The auxiliary output table reads `05 06 09 09 0B 03`
and the lambda byte reads `0x08` in *every* Z4 calibration from 2021 to 2025, test
or not — so the IO documentation holds whichever Z4 file you open.

If a different file is the one flashed to the car, change `ECU_FILE` in
`schematic/build.py` and note it here with the date it was flashed.

## m800-tunes/

Sibling M800 calibrations, kept for differencing rather than as documentation
targets. Comparing them is what establishes that a region is user-configured
rather than fixed — the factory `Start.e35` is the baseline for "nothing set".

`Z4 LambdaChange.e35` is not a real tune: it is a controlled edit made to locate
two settings, and it holds both a lambda change and an auxiliary output change.
Don't use it as a baseline.
