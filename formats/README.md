# formats/

What has been located inside each undocumented file format, and the evidence for
every entry.

**These describe formats, not cars.** `e35_map.json` is the layout of ECU Manager
3.5's file and applies to any M800 in any vehicle; `c1212_map.json` likewise for
any C1212. That is the whole argument for one repo: kept in per-car folders they
get copied and drift, and the next car with one of these devices inherits nothing.
Kept here once, it inherits every controlled edit already paid for.

| File | Format | Status |
|---|---|---|
| `e35_map.json` | MoTeC M800 calibration, ECU Manager 3.5 | IO and comms mapped; eight calibration tables mapped, Fuel Main and Ign Main round-trip proven; boost and much else still not |
| `e35_schema.json` | MoTeC M800 — ECU Manager's own parameter table, mined from `WinEMP.exe` | 575 records typed; shape and scale, never meaning; 58.6% of the file |
| `c1212_map.json` | MoTeC C1212 dash | IO and CAN complete, including message byte layouts |
| `m1pkg_map.json` | MoTeC M1 package (`.m1pkg`, `.m1pkg-archive`) | container decoded; holds firmware only, not the pinout |
| `aim_xrk_map.json` | AiM RaceStudio 3 logged data (`.xrk`) | nine record layouts, all confirmed: channels, samples, batches, GPS, the group table; the file carries no per-channel scale factor, and the corpus behind it is not in the repo — see its `sample` note |
| `m800_channels.json` | MoTeC's master channel list, derived from `master.chl` | names trustworthy only to id 26 — see the file |
| `e35_names.json` | MoTeC M800 — ECU Manager's name vocabulary, mined from `WinEMP.exe` | 482 names in the tool's own order, and **no binding to `.e35` offsets**: joining the Nth name to the Nth record was tried and fails |
| `pdm_operators.json` | MoTeC PDM operator codes | 20 codes, 8 pinned by vendor samples, the rest interpolated |
| `m1_io_resources.json` | MoTeC M1 firmware — assignable IO parameters | keyed by firmware and version, not by hardware |

## Prose lives here too

The maps whose prose appears on a car's schematic carry a `narrative` block —
today `e35_map.json`, `c1212_map.json` and `pdm_operators.json`: the paragraphs
explaining what this format is and how it was worked out. They are
here rather than in a renderer for the same reason the evidence is — so a claim
sits next to what supports it. A paragraph written when something was true does
not re-check itself when the facts move, and this repo has had three claims go
stale exactly that way: a dash section insisting nothing in the file had been
decoded, above tables of decoded values; a pin inventory saying the connector
mapping was not recoverable, above the mapping; and a checklist asking for four
controlled edits that had already been made.

Placeholders in those strings are plain names like `{set_len}`, filled by the
builder. Keep them to format constants and to the few numbers that are facts
about one car's file. Anything that needs a real expression is a sign the
sentence is about a car, and it belongs with that car instead.

## How to read an entry

Every field carries a `status` and the `evidence` for it:

- `confirmed` — pinned by a controlled edit with a known before/after, or verified
  across every record
- `probable` — the location is solid, the meaning is inferred
- `candidate` — observed but not attributed to a specific field

Entries may also carry `corrected` (a previous reading that was wrong, and why),
`open_question`, and `cross_device_finding`. All of them render into the car's
schematic, so a claim never sits only in JSON where the page can disagree with it.

## How these were made

Two ways, and the difference matters.

**Controlled edit** — change one setting in the vendor tool, Save As a new name,
diff. That is how the M800 aux table and the C1212 alarm thresholds were pinned.
It needs a human at the vendor tool and it is the expensive route.

**A known answer in another file** — the C1212's CAN message layouts were decoded
without a single controlled edit, because the MoTeC PDM is XML and states which
channel it reads from which byte of `0x118`. Solving the dash's binary against
that gave the record layout, and three independent checks then agreed. Look for a
known answer in another device before booking a trip to the car.

## Adding a format

A new format map is only needed when a car brings a device nothing here reads. If
its file is structured — XML, JSON, a zip of either — expect an afternoon. If it
is an undocumented binary, expect the controlled-edit route and budget
accordingly. What governs the cost is structured versus opaque, not vendor.

The per-format checklists of edits still worth making are generated from these
maps into each car's `docs/`. Edit the JSON, never the generated markdown.
