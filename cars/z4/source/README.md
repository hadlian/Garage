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
datalogging session, not how the car normally runs.

Seven of the sixteen distinct M800 files carry that region at all, and the
reason is descent, not independent configuration:

| File | Entries / sets | Why |
|---|---|---|
| `Z4 config 12_19_25test.e35` | 79 / 5 | the car's tracked file; the session itself |
| `Z4 LambdaChange.e35` | 79 / 5 | controlled edit **off** `12_19_25test` |
| `DigTest.e35`, `SensorTest.e35`, `save4.e35`, `IgnComps.e35` | 79 / 5 each | the checklist saves (9 Aug 2026), all chained off the same baseline |
| `Z4 config 2_1_25test.e35` | 64 / 4 | the earlier list, before set 3 was cleared and re-appeared as set 4 |

The other nine leave it empty. The checklist saves were archived on 9 Aug 2026
(`20fa9af` for `DigTest`, `SensorTest` and `save4`; `a04d5c3` for `IgnComps`)
and they *inherit* the list rather than setting one — a save made to move an IO
byte carries whatever the baseline had. Their 79/5 is evidence about
`12_19_25test`, not about them.

`m800-tunes/Z4 config 12_19_25test.e35` is a byte-identical copy of the tracked
file above, which is why sixteen files are seventeen paths.

Nothing else depends on it. The auxiliary output table reads `05 06 09 09 0B 03`
and the lambda byte reads `0x08` in *every* Z4 calibration from 2021 to 2025, test
or not — so the IO documentation holds whichever Z4 file you open. The one
exception proves it: `LambdaChange.e35` reads `0x00` for lambda, because zeroing
that byte is the entire purpose of the file.

If a different file is the one flashed to the car, change it in `../car.json`
and say so in the commit message with the date it was flashed. It used to say
edit `schematic/build.py`, which is a renderer and has no business knowing which
calibration a car runs.

## m800-tunes/

Sibling M800 calibrations, kept for differencing rather than as documentation
targets. Comparing them is what establishes that a region is user-configured
rather than fixed — the factory `Start.e35` is the baseline for "nothing set".

`Z4 LambdaChange.e35` is not a real tune: it is a controlled edit off
`Z4 config 12_19_25test.e35`. Don't use it as a baseline.

It holds **one** deliberate change, not two. Corrected 10 Aug 2026 — this file
used to say it carried an auxiliary output change as well, and it does not:
its aux table at `0x06F8E` reads `05 06 09 09 0b 03 00 00` in both files,
byte-identical. The whole diff is 21 bytes in three runs:

| Run | Before → after | What |
|---|---|---|
| `0x00330` | `1E` → `00` | unattributed; moves *with* the lambda edit — see `formats/e35_map.json` |
| `0x02C3C–0x02C4E` | `config 12_19_25test` → `LambdaChange` | the config name string |
| `0x0603E` | `08` → `00` | the lambda setting, and the point of the file |

`formats/e35_map.json` recorded the mirror-image error at `0x00330` — that it
did *not* move for the lambda-only edit. Both were fixed together; the byte is
still a candidate, but its zero state now looks tied to the lambda
configuration rather than to the aux table.
