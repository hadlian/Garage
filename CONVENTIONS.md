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

Areas: `pdm`, `harness`, `ecu`, `docs`, `schematic`, `tools`.

`tools` is for the things that read and render the other four — the audit, the
diff, the app. A change there is a change to how the car is *described*, never
to the car.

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

## Regenerate generated files in the same commit

Some files here are output, committed deliberately because they're what you open
at the car — no toolchain, no network:

| Generated file | From | Rebuild with |
|---|---|---|
| `schematic/ravin_m3_pinout_schematic.html` | `schematic/data/*.json` | `python3 schematic/build.py` |
| `docs/04-config-audit.md` and `.html` | `source/M3 PDM32.zconf2`, `tools/audit_profile.json` | `python3 tools/aim_audit.py …` |

Change an input, rebuild the output, and put both in the same commit, so the
data and the drawing never disagree. `tools/ravin_app.py` does the rebuilds if
you'd rather click than type. Never hand-edit a generated file — the next
rebuild silently discards it.

Both builders are deterministic: rebuilding without changing an input leaves the
tree clean. If `git status` is dirty after a rebuild you didn't intend, an input
moved and you want to know why.

## Run the tests when you touch the merge

```bash
python3 schematic/test_model.py
python3 tools/test_m1pkg.py
```

`schematic/model.py` decides what a field shows when several sources claim it,
and what to report when they disagree. No dependencies, no framework — failures
raise. Touching it without running these is how a reconciliation starts quietly
agreeing with itself.

`tools/m1pkg.py` reads a binary container, so its tests build packages rather
than reading one. Neither suite needs a file from outside the repo.

## Don't edit source/

`source/` holds the originals the data was transcribed from. If a new harness
revision or PDM export arrives, add it alongside with the revision and date in
the filename — don't overwrite. The old one is the record of what was true before.
