# docs/

Analysis and findings. Some of this is also mirrored in the **Ravin M3** Claude
project, which is where new sessions pick up context automatically. **If the two
disagree, this repo is canonical.**

That said the opposite until 25 Aug 2026 — "the Claude project copy is
canonical, it's the one that gets revised" — and it had to go, because the rest
of the repo is built on the reverse. `source/` holds the originals, `car.json`
records provenance per fact, the tests run against the committed files, and
`publish` refuses a dirty tree. None of that machinery can be authoritative if a
mirror nobody can diff outranks it. A copy that cannot be parsed, tested or
rebuilt is a convenience, not a source of truth.

| File | What it covers |
|---|---|
| [`02-full-wiring-analysis.md`](02-full-wiring-analysis.md) | Second pass, after the RMod harness pinout arrived. The inverted MoTeC feed and why it must be measured before it is fixed, CAN termination, the compressor architecture, the ECU-stream dependency behind the fan and pump automation, and the aux naming scheme. **Start here.** |
| [`05-pdm-update-2026-10-22.md`](05-pdm-update-2026-10-22.md) | The 22 Oct 2026 PDM32 update, item by item against the email that announced it: what is confirmed, what the file contradicts, what changed unannounced, and the three alarms that may not be on the device. Also the ATL adapter flange's geometry. |
| [`04-config-audit.md`](04-config-audit.md) · [`.html`](04-config-audit.html) | **Generated, not written.** `tools/aim_audit.py` decoding the current PDM32 archive, `source/M3 PDM32 2026-10-22.zconf2` — outputs and their triggers, alarms, display pages, shift lights, and what is missing. Regenerate both rather than editing either. The `.html` is the one to open at the car; it prints and reads on a phone, and it is the audit's own page rather than a rendering of the markdown. |
| [`01-pdm32-wiring-crosscheck.md`](01-pdm32-wiring-crosscheck.md) | First pass: PDM32 config vs. the layout spreadsheet and AiM schematic. Config bugs, undocumented circuits, duplication risks. **Partly superseded** — written before REV 01, so its ECU-side statements come from the old "M150 M3" sheet and the CAN1→PDM row is wrong. Banner at the top; the PDM findings are unaffected. |
| [`03-m150-resource-reconciliation.md`](03-m150-resource-reconciliation.md) | The M1 resource map investigation. Superseded in its conclusions — read the status banner at the top first. Kept because the method is reusable once the real calibration is available. |

Ordered by what to read, not by number: the current documents first, the two
superseded ones after. Everything here also renders to `html/` — one styled page
per doc, built by the shared `render/docs.py`, with `html/index.html` as the entry
point. The `.md` files remain the source of truth.

## A note on doc 03

It analyses a resource map that turned out to be MoTeC's generic four-cylinder
start file, not this car's calibration. The banner at the top says so. It is kept
rather than deleted because the reconciliation approach in it is exactly what to
re-run once the ECU calibration is read out — and because the reasoning trail is
worth having if the same confusion comes up again.
