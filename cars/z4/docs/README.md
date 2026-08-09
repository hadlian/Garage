# docs/

Analysis and findings.

| File | What it covers |
|---|---|
| [`00-multi-car-proposal.md`](00-multi-car-proposal.md) | **Proposed, not built.** One repo holding many cars, with parsers keyed to formats rather than cars. Supersedes the decision to keep `ravin-m3` and `ravin-z4` separate. Read before starting that refactor. |
| [`01-model-provenance.md`](01-model-provenance.md) | **Proposed, not built.** The normalised model both pipelines emit into, carrying origin and confidence per field. Solves the design problem `00` raises. |
| [`02-tuning-history.md`](02-tuning-history.md) | What each of the twelve M800 tunes changed in the fuel and ignition tables — lineage, the freeze since `2_1_25`, and the Stroker404 discrepancy that needs a which-engine answer. Written the day the tables became readable. |
| [`03-lambda-analysis.md`](03-lambda-analysis.md) | What the logs say about the fuel table: the 2024 WOT lean has closed, and the part-throttle lean at 5000–6000 RPM is bank-asymmetric — a garage job, not a table edit. |
| [`04-e35-inventory.md`](04-e35-inventory.md) | **Generated** by `tools/e35_inventory.py` from the file the car uses. Everything readable in the live calibration — identity, tables, fields, data sets, candidates — and the coverage figure saying how much of the file that is. |
| [`05-e35-terrain.md`](05-e35-terrain.md) | **Generated** by `tools/e35_scan.py`. Every table-shaped structure in the unmapped 90% of the calibration — offsets, shapes, value smells, tuned-vs-factory — and which screenshot would settle each. The farming checklist. |
| [`06-winemp-schema.md`](06-winemp-schema.md) | ECU Manager's own parameter table, mined out of WinEMP.exe and validated 12/12 against the repo's anchors — 498 typed structures covering 55.6% of the calibration, named one screenshot at a time. `formats/e35_schema.json` is the data. |
| [`M800_CHECKLIST.md`](M800_CHECKLIST.md) | **Generated** from `formats/e35_map.json`. The controlled edits left to make in ECU Manager to finish the M800 IO map. Edit the JSON, not this. |
| [`C1212_CHECKLIST.md`](C1212_CHECKLIST.md) | **Generated** from `formats/c1212_map.json`. Same, for the dash. The dash's IO and CAN are mapped; what remains is display paging, the template flag bits, and harvesting built-in channel ids. Only save 1 is worth a trip on its own. |

Everything here also renders to `html/` — one styled page per doc, built by
`tools/build_docs.py`, with `html/index.html` as the entry point. The `.md`
files remain the source of truth.

The pinout, the config audit and the offset maps currently all render into
`schematic/z4_pinout_schematic.html`. Splitting the audit and the mapping method
into separate numbered docs is the next structural step, once the dash pass lands.
