# docs/

Analysis and findings.

| File | What it covers |
|---|---|
| `M800_CHECKLIST.md` | **Generated** from `schematic/data/e35_map.json`. The controlled edits left to make in ECU Manager to finish the M800 IO map. Edit the JSON, not this. |
| `C1212_CHECKLIST.md` | **Generated** from `schematic/data/c1212_map.json`. Same, for the dash. Save 1 doubles as a format probe — do it before committing to the other three. |

The pinout, the config audit and the offset maps currently all render into
`schematic/z4_pinout_schematic.html`. Splitting the audit and the mapping method
into separate numbered docs is the next structural step, once the dash pass lands.
