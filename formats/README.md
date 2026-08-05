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
| `e35_map.json` | MoTeC M800 calibration, ECU Manager 3.5 | IO and comms mapped; fuel/ignition tables deliberately not |
| `c1212_map.json` | MoTeC C1212 dash | IO and CAN complete, including message byte layouts |
| `m1pkg_map.json` | MoTeC M1 package (`.m1pkg`, `.m1pkg-archive`) | container decoded; holds firmware only, not the pinout |
| `m800_channels.json` | MoTeC's master channel list, derived from `master.chl` | names trustworthy only to id 26 — see the file |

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
