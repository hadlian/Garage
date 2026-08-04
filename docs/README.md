# docs/

Analysis and findings.

| File | What it covers |
|---|---|
| `00-multi-car-proposal.md` | **Proposed, not built.** One repo holding many cars, with parsers keyed to formats rather than cars. Supersedes the decision to keep `ravin-m3` and `ravin-z4` separate. Read before starting that refactor. |
| `01-model-provenance.md` | **Proposed, not built.** The normalised model both pipelines emit into, carrying origin and confidence per field. Solves the design problem `00` raises. |
| `M800_CHECKLIST.md` | **Generated** from `schematic/data/e35_map.json`. The controlled edits left to make in ECU Manager to finish the M800 IO map. Edit the JSON, not this. |
| `C1212_CHECKLIST.md` | **Generated** from `schematic/data/c1212_map.json`. Same, for the dash. The dash's IO and CAN are mapped; what remains is display paging, the template flag bits, and harvesting built-in channel ids. Only save 1 is worth a trip on its own. |

The pinout, the config audit and the offset maps currently all render into
`schematic/z4_pinout_schematic.html`. Splitting the audit and the mapping method
into separate numbered docs is the next structural step, once the dash pass lands.
