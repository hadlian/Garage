# Conventions

## One commit per real-world change

A commit should correspond to something that happened to the car or to a
document — not to an editing session. If you change a PDM trigger and also fix a
typo, that's two commits.

## Message format

```
<area>: <what changed on the car>

<why, and anything that has to happen next>
```

Areas: `pdm`, `harness`, `ecu`, `docs`, `schematic`.

Good:

```
pdm: PCM12Vpwr2 (HB3, Grey 24/25) now triggers on ignition ON

Was inverted — MoTeC/coil/inj/VSS feed was dead with the ignition on and
live with it off. Flashed to the device 14 Sep 2026.
```

```
ecu: resource map read from ECU, calibration "M3 S52 street v4"

Read online over Ethernet. 6 wires the loom runs that the calibration
does not use — see the reconciliation section of the schematic.
```

Bad: `updated json`, `fixes`, `wip`.

## Say when it reached the hardware

Config that exists in a file and config that is flashed to the device are
different things. If a change has been sent to the PDM or the ECU, say so in the
message with the date. If it hasn't, say that too.

## Tag what's on the car

When a configuration is flashed and the car is running on it:

```
git tag -a car-2026-09-14 -m "PDM config as flashed 14 Sep 2026"
```

That gives you a way back to "what was actually on the car in September" without
reading through history.

## Regenerate the schematic in the same commit

`schematic/ravin_m3_pinout_schematic.html` is committed deliberately — it's the
file you open at the car. When you change anything under `schematic/data/`, run
`python3 build.py` and include the regenerated HTML in the same commit, so the
data and the drawing never disagree.

## Don't edit source/

`source/` holds the originals the data was transcribed from. If a new harness
revision or PDM export arrives, add it alongside with the revision and date in
the filename — don't overwrite. The old one is the record of what was true before.
