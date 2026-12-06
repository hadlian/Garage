# Conventions

These apply to every car in `cars/`. Anything specific to one car lives in that
car's own `README.md`.

## One commit per real-world change

A commit should correspond to something that happened to a car or to a
document — not to an editing session. If you change a PDM trigger and also fix a
typo, that's two commits.

## Message format

```
<area>: <what changed on the car>

<why, and anything that has to happen next>
```

Areas: a car id (`m3`, `z4`) when the change is to one car; a device or subject
(`pdm`, `harness`, `ecu`, `can`, `schematic`, `docs`); or a shared layer by its
directory (`parsers`, `formats`, `sections`, `render`, `tools`, `garage`).

`tools` is for the things that read and render the rest — the audit, the diff,
the app. A change there is a change to how a car is *described*, never to the
car. `garage` is for the shared structure itself: the model, the parsers, the
layout.

When more than one car could be meant, say which in the first line.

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

When a configuration is flashed and a car is running on it, tag it — **with the
car in the tag name**, because there is more than one:

```
git tag -a m3-2026-09-14 -m "PDM config as flashed 14 Sep 2026"
git tag -a z4-2026-09-14 -m "M800 calibration as flashed 14 Sep 2026"
```

That gives you a way back to "what was actually on the M3 in September" without
reading through history.

## Regenerate generated files in the same commit

Some files here are output, committed deliberately because they're what you open
at the car — no toolchain, no network:

| Generated file | From | Rebuild with |
|---|---|---|
| `cars/m3/schematic/ravin_m3_pinout_schematic.html` | `cars/m3/car.json`, `cars/m3/data/*.json`, `cars/m3/ecu/resources.json` | `python3 cars/m3/schematic/build.py` |
| `cars/m3/ecu/resources.html` | `cars/m3/ecu/resources.json`, `cars/m3/data/m150.json`, `formats/m1_io_resources.json` | `python3 cars/m3/ecu/build.py` |
| `cars/m3/docs/04-config-audit.md` and `.html` | `cars/m3/source/M3 PDM32.zconf2`, `cars/m3/tools/audit_profile.json` | `python3 cars/m3/tools/aim_audit.py …` |
| `cars/m3/docs/html/*.html` | every `cars/m3/docs/*.md` except `04-config-audit.md`, which has its own page above | `python3 render/docs.py cars/m3/docs` |
| `cars/z4/schematic/z4_pinout_schematic.html` | `cars/z4/car.json`, `cars/z4/source/*`, `formats/*.json` | `python3 cars/z4/schematic/build.py` |
| `cars/z4/ecu/resources.html` | `cars/z4/ecu/resources.json`, `cars/z4/source/*.e35`, `formats/e35_map.json` | `python3 cars/z4/ecu/build.py` |
| `cars/z4/docs/M800_CHECKLIST.md`, `C1212_CHECKLIST.md` | `formats/e35_map.json`, `formats/c1212_map.json` | the same build |
| `cars/z4/docs/html/*.html` | every `cars/z4/docs/*.md` | `python3 render/docs.py cars/z4/docs` |
| `cars/fp-miata/docs/html/*.html` | every `cars/fp-miata/docs/*.md` | `python3 render/docs.py cars/fp-miata/docs` |
| `cars/maserati-biturbo/docs/html/*.html` | every `cars/maserati-biturbo/docs/*.md` | `python3 render/docs.py cars/maserati-biturbo/docs` |
| `cars/e46-canada/schematic/e46-canada_schematic.html` | `cars/e46-canada/car.json`, `cars/e46-canada/source/*`, `formats/*.json` | `python3 render/generic.py cars/e46-canada` — this car has no `build.py`, and that is what the default page means |
| `cars/e46-canada/docs/log-report-watkins-glen-0265.html` | the `.xrk` in `logs/` (**local only, not in the repo**), `cars/e46-canada/tools/log_profile.json`, `parsers/aim_xrk.py`, `analysis/log_*.py` | `python3 analysis/log_report.py "cars/e46-canada/logs/e46-canada_watkins-glen_2026-08-18_0265.xrk" --out cars/e46-canada/docs/log-report-watkins-glen-0265.html` |
| `index.html` (repo root) | `cars/*/car.json`, `cars/*/logs/index.json`, the pages on disk, `<car>-*` tags | any `python3 garage.py build`, or `python3 render/index.py` |

Change an input, rebuild the output, and put both in the same commit, so the
data and the drawing never disagree. Never hand-edit a generated file — the next
rebuild silently discards it.

The log report is the one row `build --all --check` cannot hold to that, and
deliberately: its input is a log, and logs are gitignored. So it is committed
output that a fresh clone cannot reproduce — rebuild it by hand, from the
machine that holds the log, whenever a parser, a check or the car's
`log_profile.json` moves under it. Everything else in the table rebuilds from
the repo alone, which is what `build --all --check` proves.

Every builder is deterministic: rebuilding without changing an input leaves the
tree clean. If `git status` is dirty after a rebuild you didn't intend, an input
moved and you want to know why.

## Don't edit source/

`cars/<car>/source/` holds the originals the data was transcribed or decoded
from. If a new harness revision or config export arrives, add it alongside with
the revision and date in the filename — don't overwrite. The old one is the
record of what was true before, and without it a diff of the data has nothing to
point back to.

## When an update arrives

An update — usually an email with a new export and a list of what changed —
goes through the same five steps every time, on every car. The email says what
was *meant* to change; the file is what *did*. Neither is taken on the other's
word.

**1. File it as it came.** In the car's drop folder beside the repo (see "Drop
folders beside the repo" in the README), one folder per update, named by date
and subject:

```
M3/2026-10-23 PDM update/
    email.txt              the message, verbatim
    <attachments>          names unchanged
```

Nothing in the repo moves yet.

**2. Check it against the tracked original.**

```
python3 garage.py diff <car> "<drop folder>/<export>"
```

Then go through the email item by item and give each one a verdict:

| Verdict | Means |
|---|---|
| **confirmed** | the diff shows the change, as described |
| **contradicted** | the diff shows something else, or nothing |
| **not checked** | the diff tool does not compare that part of the format — say what would check it |
| **unexplained** | a difference the email does not mention |

*Unexplained* is the important one. The tracked file is not always what was on
the device before the update (the M3's PDM32 archive was edited after it was
last transmitted), so a difference can be old drift rather than this update.
Name it; don't fold it into the update.

**3. Bring it in.** Rename the export to the existing pattern for that device,
with the date (`M3 PDM32 2026-10-23.zconf2`), then:

```
python3 garage.py add-source <car> "<renamed export>" --device <role> --as-current
```

`--as-current` only if the file is **on the device now**. If it is not, or
nobody can say, use `--sibling` — which needs a `siblings` directory declared
for that device in `car.json` first. Either way the old file stays; the tool
refuses to overwrite.

Attachments no parser reads and no device owns — a part drawing such as an
adapter flange — go to `cars/<car>/source/parts/`, dated in the filename,
copied by hand.

**4. Rebuild and commit.** Regenerate every output the new source feeds (the
table above), in the same commit. The message says whether it reached the
hardware and when (above); if a car is running on it, tag it `<car>-<date>`.

**5. Write up the check** as `cars/<car>/docs/NN-<device>-update-<date>.md`,
the next free number: the email's items, each with its verdict from step 2 and
the evidence for it, then the unexplained differences. Paraphrase the email
rather than pasting it, and leave out names — these pages are public. The
verbatim copy stays in the drop folder.

## Run the tests when you touch the merge

```bash
python3 garage.py test        # every suite below, discovered — not a list to maintain
```

It finds every `test_*.py` in the repo, so a new suite is run by existing it.
What they cover:

All twenty of them, which is the point of listing them: the runner discovers
suites, so a table that lags makes the repo look less tested than it is. This
one listed twelve until 25 Aug 2026 and omitted every parser and analysis suite
added after it was written.

| Suite | What it holds |
|---|---|
| `test_model.py` | the shared model — reconciliation and provenance |
| `cars/m3/schematic/test_apply_ecu.py` | the M3's harness ↔ ECU reconciliation |
| `cars/z4/schematic/test_input_pins.py` | the Z4's transcribed M800 pinout, against the arrays the calibration does carry |
| `parsers/test_m1pkg.py` | the M1 package reader |
| `parsers/test_c1212.py` | the dash reader: the layout gate, and the display-page decode |
| `parsers/test_e35.py` | the M800 reader, sweeping every committed tune |
| `parsers/test_aim_zconf.py` | the AiM archive, both trigger routes — the PDM's formulas and the MXG's condition tree |
| `parsers/test_aim_xrk.py` | the log reader: record walk, stream decode, and every named channel's evidence |
| `parsers/test_aim_xc1.py` | the encrypted stream definition — the cipher against FIPS-197 before any real file |
| `parsers/test_registry.py` | the format registry against the car manifests |
| `analysis/test_log_inventory.py` | what a log actually carries, before anything judges it |
| `analysis/test_log_checks.py` | the diagnostics, and the refusals that keep them off channels they cannot read |
| `analysis/test_tuning.py` | the tune-vs-log comparison |
| `render/test_generic.py` | the default page, every car |
| `render/test_index.py` | the library page — every link must resolve |
| `render/test_docs.py` | the markdown-to-HTML doc renderer |
| `render/test_palette.py` | the colour vocabulary, including its contrast floors |
| `test_garage.py` | the CLI: discovery, dates, intake, run data, staging |
| `test_garage_app.py` | the window's command lines, against `garage.py`'s own parser |
| `analysis/test_log_app.py` | the log-report window's one command line, against `log_report.py`'s own parser |

And the determinism convention above is its own command:

```bash
python3 garage.py build --all --check
```

`model.py` at the root decides what a field shows when several sources claim it,
and what to report when they disagree. No dependencies, no framework — failures
raise. Touching it without running these is how a reconciliation starts quietly
agreeing with itself.

`test_model.py` reads no car, on purpose: the shared model has to work before any
car exists, or it is not shared. A car's own reconciliation is tested beside that
car.

`motec_m1pkg.py` reads a binary container, so its tests build packages rather than
reading one. No suite needs a file from outside the repo.

## Statements belong next to their evidence

A claim about a car or a format goes in data — with the evidence that supports
it — not in the prose of a renderer. Prose written when something was true does
not re-check itself when the facts move, and both cars have already had claims
go stale that way: a dash section that said nothing in the file had been decoded
sitting above tables of decoded values, and a checklist asking for four
controlled edits that had already been made.

The offset maps show the pattern: `status`, `evidence`, `corrected` and
`open_question` per field, rendered from the JSON. Follow it.
