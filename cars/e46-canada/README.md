# BMW E46 M3 (Canada)

Two files, and that is the whole car: an AiM MXG 1.2 dash configuration and one
session log from Watkins Glen.

`cars/m3` is also an E46 M3. **This is a different vehicle and nothing travels
between them.** That car has a harness drawing, a PDM32 and an M150; this one has
a dash and a log. If a statement here cannot be traced to
`source/MXG 1.2.zconfig` or to the cataloged `.xrk`, it does not belong on this
page.

## What the two files establish

| | |
|---|---|
| Dash | AiM MXG 1.2, 61 channels, 18 of them logged, 10 alarms, 4 display pages |
| Log | Watkins Glen, "Generic testing", 6 laps, best 1:59.518, 10.6 min |
| Vehicle | `E46 M3` — the string the log records, and the only vehicle fact either file gives |

The alarms are the useful part of the configuration: water temperature, oil
temperature, oil pressure, fuel pressure and battery, each guarded by an engine
speed condition. `schematic/` renders them from the file.

## What is NOT known here

The engine, the ECU, the harness, the wiring, and who owns or drives it. The
log's own metadata names no driver and no owner — a person's name appeared only
in the downloaded filename, which is a label and not evidence, and the file was
renamed because that name reached the published pages.

There is no ECU export, so `garage.py compare` has nothing to compare a log
against and refuses. Of the 11 checks in the diagnostics layer, 4 can run
against this log; the other 7 are missing channels, not missing analysis.
