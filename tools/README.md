# tools/

| | |
|---|---|
| `Ravin M3.cmd` | double-click launcher for the app |
| `ravin_app.py` | one window: pick an archive, build the pages, compare two configs |
| `make_shortcut.ps1` | puts a Desktop shortcut to the launcher, with the icon |
| `ravin.ico` | the icon — a shift-light bar in the repo's palette |
| `aim_audit.py` | decodes an AiM archive and audits it |
| `aim_diff.py` | compares two archives |
| `audit_profile.json` | what this car should have — the only file with car knowledge in it |
| `m1pkg.py` | reads a MoTeC M1 package — what firmware an ECU is running |
| `m1pkg_map.json` | the M1 package container format, and the evidence for it |
| `test_m1pkg.py` | `python3 tools/test_m1pkg.py` — 16 checks, no framework |

## `m1pkg.py` — read a MoTeC M1 package

```
python3 tools/m1pkg.py "GPRP Pro (M150) [01.06.0552, July 2022] T1.m1pkg-archive"
python3 tools/m1pkg.py <file> --json
python3 tools/m1pkg.py <file> --tree 3
```

Reads both forms: a `.m1pkg` is the record tree directly, a `.m1pkg-archive`
wraps the same tree in a 20-byte header and a zlib stream. Out comes the
package identity — hardware, firmware, version, and whatever free text the
author left in `Comment` and `VehicleId`.

**It will not fill in `ecu_resources.json`, and that is not a limitation of the
parser.** An M1 package holds firmware: the strategy, its calibration table
definitions and the release notes. It does not hold Input/Output resource
assignments. That was checked rather than assumed — a fully decompressed 2.9 MB
M150 package contains no occurrence of `Resource`, `Pin`, `Analogue`,
`Half Bridge` or `Input`, and no nested compressed sections that could hide
them. The resource map has to be read off the ECU with M1 Tune.

This describes a **format, not a car** — any M1 package from any car reads with
it, which is why it sits here rather than in `schematic/data/`. Validated
against 17 packages spanning M130, M142, M150 and M182 hardware. The evidence
for every field is in `m1pkg_map.json`.

The car's own package is committed under `source/` — `FRANK M3 S54` is this
car, confirmed. Its identity is recorded in `schematic/data/ecu_resources.json`
and shown on the schematic. The tests still build packages rather than reading
it, so they stay fast and cannot break when a new package arrives.

## `ravin_app.py` — the app

```
python3 tools/ravin_app.py
```

Or double-click `tools/Ravin M3.cmd` — or the **Ravin M3** icon on the Desktop.
It finds the archives in `source/` automatically, newest first, and Browse takes
anything else.

To put that icon back, or after moving the repo:

```
powershell -ExecutionPolicy Bypass -File "tools\make_shortcut.ps1"
powershell -ExecutionPolicy Bypass -File "tools\make_shortcut.ps1" -Remove
```

The shortcut points at the `.cmd` rather than at `pythonw.exe` directly, so it
keeps working when Python is upgraded — the batch resolves Python off PATH every
time. It opens minimised so the console does not flash.

Tick what you want built — audit, schematic, or a comparison against a second
archive — press **Build**, and the pages open in your browser. Output goes to
the same paths the command line writes, so the app and the terminal are
interchangeable and the tree stays consistent either way.

It holds no knowledge of the car and does no decoding. It runs
`schematic/build.py`, `aim_audit.py` and `aim_diff.py` as subprocesses and shows
their output verbatim, including the exact command line — so anything it can do
you can do from a terminal, and a bug in the window cannot produce a wrong
report. Needs nothing beyond a stock Python 3; tkinter ships with the
python.org Windows installer.

## `aim_diff.py` — compare two archives

```
python3 tools/aim_diff.py "source/M3 PDM32.zconf2" "source/M3 PDM32 2026-09-14.zconf2"
python3 tools/aim_diff.py a.zconf2 b.zconf2 --md docs/05-config-diff.md --html docs/05-config-diff.html
python3 tools/aim_diff.py a.zconf2 b.zconf2 --check     # exit 1 if anything differs
```

The audit can tell you the file and the device disagree — it reads the transmit
date. This tells you *how*. Export the live configuration off the PDM alongside
the tracked one (`CONVENTIONS.md`: add, never overwrite) and diff them.

It compares outputs, alarms, display fields, shift-light thresholds, CAN
bitrate and termination, and keypad bindings. Decoding is entirely
`aim_audit.py`'s, so a trigger reads the same in both reports. Everything that
differs on every export — file paths, internal UIDs, export timestamps — is
ignored, so an unchanged configuration diffs to zero.

Outputs and alarms are keyed on their stable ids rather than their names, so
renaming a load reports one changed row instead of an addition and a deletion
you have to pair up yourself.

## `aim_audit.py` — AiM configuration audit

Reads an AiM RaceStudio 3 archive out of `source/` and reports what is
configured, what is missing, and what to add. No dependencies, plain Python 3,
same as `schematic/build.py`.

```
python3 tools/aim_audit.py "source/M3 PDM32.zconf2"
python3 tools/aim_audit.py "source/M3 PDM32.zconf2" --md docs/04-config-audit.md
python3 tools/aim_audit.py "source/M3 PDM32.zconf2" --html audit.html --quiet
python3 tools/aim_audit.py "source/M3 PDM32.zconf2" --json audit.json
python3 tools/aim_audit.py "source/M3 PDM32.zconf2" --check     # exit 1 on CRIT
```

It takes several archives at once and reports each in turn, so a `.zconf2` and
a `.zconfig` can be audited together.

### What it reads

A `.zconfig` / `.zconf2` is a zip of XML plus the firmware-side `.cff` files
RaceStudio compiles for the device. The tool reads both — XML for structure,
`.cff` for the things only the compiled form records, like CAN bitrate and the
120 Ω termination flag.

| In the archive | What comes out |
|---|---|
| `.aimcfg` | identity, version history, flash state, the channel table |
| `.aimdev2` | device type, which features are switched on |
| `pwrout.to.xml` | 32 power outputs: load, current limit, protection, trigger |
| the channel table | the trigger expressions, decoded to readable text |
| `overlay.ov3.xml` | display pages and every channel bound to a field |
| `trmsgs` `tricons` `trleds` `troutcmds` | alarms, icons, commands as configured |
| `shlights.sl.xml` | shift light and predictive-time LED thresholds |
| `*.cff` | bus bitrates, termination, transmitted frames |

### Trigger decoding

AiM stores triggers as a postfix expression: `g15,0,9,0;c50;o40;zv5515,1091,4,0;zcON;o54;o31;`
The tool resolves the channel references, substitutes the threshold the engineer
typed (in display units, taken from the configuration's own condition tree), and
prints `RPM 01 > 50 rpm OR Fuel Pump == ON`.

It recognises four shapes:

- **simple** — comparisons joined by AND/OR, fully decoded
- **const** — `c0;` or `c1;`, meaning the output is hard off or hard on
- **latch** — a set/reset pair, both halves decoded, as the rad fans use
- **partial** — arithmetic or state machinery it will not linearise

Anything **partial** is printed as the raw expression and flagged, never guessed
at. The completeness score counts only what was decoded, so the number goes down
when the tool is unsure rather than up.

### The profile

Every judgement about *this car* lives in `audit_profile.json`, not in the
script — the same split as `schematic/build.py` and `schematic/data/`:

- `redline_rpm` — what the shift-light check measures against
- `inductive_loads` — output names that should carry the inductive flag
- `expansion_channels` — channels that need hardware the config does not declare
- `label_units` — a warning called "Voltage" must be driven by something in volts
- `synonyms`, `generic_words` — so "ALT OVER CHARGING" on "ECU V BATT" is not
  reported as a mismatch, while "High_Beam" on "Cabin Fan" is
- `alarms` — the set worth having, with the channel each needs and a starting
  threshold
- `screens` — pages worth building and what belongs on each

Change the profile when the car changes. The script should not need editing.

### The three checks worth knowing about

**Wrong-channel warnings.** A warning whose name promises one quantity and whose
source channel carries another unit is reported CRIT — that is not a naming
quibble, it is the wrong row picked from a long list. Where the units agree but
the names do not, it drops to WARN.

**Dead keypad buttons.** Every keypad channel is referenced a fixed number of
times by the keypad's own state machine. Buttons still at their factory names
(`K01`, `K44`…) establish that baseline; a *renamed* button sitting at the
baseline has a label the driver will trust and nothing behind it.

**Alarmed but not displayed.** A measurement that raises an alarm and appears on
no page gives the driver a light and no number — no way to say how bad it is or
whether it is recovering.

### Limits

- It reports the **file**. A fault here is a fault on the car only if this
  configuration is what was flashed — which is why the flash-state check is the
  first thing it prints.
- Output IDs are the PDM's own numbering. It does not map them to connector
  pins; `schematic/data/pdm32.json` does that.
- Thresholds are shown in display units only where the configuration records
  what the engineer typed. Where it does not, the raw value is printed with no
  unit rather than a converted guess.
