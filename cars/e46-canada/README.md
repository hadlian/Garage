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
against and refuses. Of the 11 checks in the diagnostics layer, 3 can run
against this log; the rest are missing channels, not missing analysis.

**There is no ECU on this car — the dash measures everything itself**, through
an RPM input, an analogue TPS and four analogue sensors. The config corroborates
the first part: all 61 of its channels are the dash's own (feature type 1), none
is fed by an ECU stream (type 14), and it declares no expansions.

**The tracked config is not the one that produced the log.** It has the RPM
channel disabled and declares no throttle and no lambda channel at all, while
the log carries 6,634 RPM, 6,616 Throttle1 and 6,637 Lambda1 samples; it was
last sent to the device in 2018 and last modified on the day of this session.
It is trusted for one thing — the four analogue sensors' units, verified against
RaceStudio at two cursors — and its channel counts describe the file, not the car.

The log carries a second block of 40 values (`)(G` records) that the channel
table does not describe. Their names are AiM's standard set — RPM, Gear,
VehSpd, EngTmp — which an MXG exposes whether or not anything feeds them, which
is why most of them are dead. **4 of the 40 are identified** — RPM, Throttle1,
Lambda1 and ChargeT — each anchored on a RaceStudio screenshot of this session.
Of the other 36, **25 hold a single constant** for the whole 10.6 minutes (17
of them flat zero), so no amount of analysis of this log will name them. The
remaining **11 vary and are unnamed**: their signatures are distinctive, and one
more RaceStudio screenshot showing those channels at any cursor would name them
all. Until then they are reported as `stream <group>/<slot>` rather than
guessed at — one that *was* guessed had to be withdrawn, see
`parsers/aim_xrk.py`.
