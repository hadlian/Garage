# The schema was in the tool all along — mining WinEMP.exe

Written 2026-08-09, the day the map stopped growing one screenshot at a time.
The full result is `formats/e35_schema.json`.

## The idea

ECU Manager draws every table screen, so it must know every table's offset,
dimensions and encoding. The question was never whether WinEMP.exe contains
the complete .e35 schema — it was whether the schema could be extracted
*safely*. The repo got burned once by trusting documentation-shaped data
(master.chl's channel names), and the rule since has been: no anchor, no name.

What changed is that this repo now holds **twelve anchors** — seven tables
and five axes whose offsets, dimensions and encodings were proven from
screenshots, logs and byte evidence. Twelve known answers are enough to
*validate* an extracted schema instead of trusting it.

## The find

Searching the binary for the twelve anchored offsets lit up a parameter
table: 24-byte records, `offset, cols, rows, min, max, f1, f2`, at
`0x34908C-0x34C3EC` (one of several copies — the others describe other ECU
models and older firmware layouts). The encoding formula fell out of the
anchors:

    scale     = (f1 >> 8) / 10^(f2 & 0xFF)
    cell size = f2 >> 8
    signed    = min < 0

Read off two anchors, it predicted the other ten — including the odd x0.5
and x0.2 encodings that had each been established cell-by-cell. **12/12
anchors validate on offset, columns, cell size and scale.**

## What it settles immediately

* **Ign Main allocates 55x35**, ending exactly at Injection Timing — the
  55-column stride found empirically was the allocation, confirmed.
* **Injection Timing is 20x11**, not 1-D: the long-mysterious 0x1FBA block
  ("10 ascending rows, owner unknown") is its rows 1-10. The map's oldest
  unowned structure, owned.
* **The comp tables allocate 26x11**: the two "shadow" 6-row blocks at
  0x2E24 and 0x2F42 are the unused rows 5-10 of Fuel AT and Fuel ET Comp.
  Two more mysteries closed by allocation arithmetic.
* ~~Ign AT Comp lives at 0x2FDE~~ — **withdrawn 2026-08-09.** The schema
  typed a 26x11 ±10.0° region at 0x2FDE and this doc *named* it by
  plausibility — the exact move the anchors exist to prevent, and it was
  wrong: checklist save 7's controlled edit put Ign AT Comp at **0x4461**.
  The 0x2FDE region stands typed and unnamed, like it should have all along.
* **Fuel Main allocates 40x24**, Lambda 20x11, Accel Clamp 20x11.

## What it deliberately does not do

The schema types 575 clean structures covering 58.6% of the file — shape,
size, scale, limits — and names **none** of them. Names still come the way they
always have: an ECU Manager screenshot of a named screen, matched to a typed
region, one at a time — except now every screenshot lands on a prepared
slot, and the min/max/scale come pre-validated.

25 extracted records are flagged `conflicts_anchor`: they collide with
anchor-proven spans and describe an older firmware's layout of the same
addresses (a 40x21 ignition table at 0x1072, for instance). The exe supports
many ECU versions; the anchors say which records are this car's.

## What's next for full coverage

1. Teach the reader to serve any schema record by offset (typed, unnamed).
2. Walk the named screens against the typed regions — each screenshot now
   fills a slot instead of hunting for one.
3. The remaining ~41% of the file is mostly the IO/comms region the
   checklist saves cover, smaller record families the extraction window may
   have missed, and genuine padding. A second mining pass for the axis-to-
   table linkage (which axis record belongs to which table record — the exe
   must know that too) would retire the last "which copy" ambiguities.
