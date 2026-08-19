# Z4 tuning history — what the twelve tunes actually changed

> **On the count.** `source/m800-tunes/` holds **19** `.e35` files as of
> 12 Aug 2026, and the number keeps moving. Twelve are calibrations and are
> what this doc analyses — the ten in the lineage below plus the two foreign
> files. The other seven (`DigTest`, `SensorTest`, `IgnComps`, `save4`,
> `AuxTest`, `AxisAttrib`, `CommsTest`) are controlled edits for the IO and
> format map, not tuning: Fuel Main and Ign Main are byte-identical to the
> current tune in all seven, checked, so nothing in this doc moves when another
> one arrives.
> `LambdaChange` is a controlled edit too, but it predates this doc and sits in
> the lineage diagram, so it is counted among the twelve.

Written 2026-08-07, the day the fuel and ignition tables became readable
(`formats/e35_map.json`, `calibration_tables`). Everything below comes from
`parsers.motec_e35.read_tables` over `source/m800-tunes/`; reproduce any diff
with `tools/diff_e35.py`, which decodes table runs to cells. File timestamps
are useless (everything was copied into the repo on one day), so ordering rests
on names and whole-file byte distance — stated where it matters.

## Lineage

Two eras, joined in the middle, plus two files that are not this car's:

```
2016-dyno ──> QRWTune (= the owner-named tune, same bytes renamed) ──> QRW23 ──> QRW23-after
                                                                      │
                                                        ~424 bytes    ▼
              Stroker404 <── 2_1_25 ──> 2_1_25test ──> LambdaChange <──> 12_19_25test
                 (branch)                                            (21 bytes apart)
```

Foreign: `Mike Behrman...4.0` (different engine, different axes) and factory
`Start.e35`. That tune is named after the owner, not after a car — `Frank.e35` is `Z4QRWTune.e35`
with nine bytes of name changed.

## The one-line history

**The tuning has been frozen since `2_1_25`.** Fuel and ignition in the
current tune (`12_19_25test`) are byte-identical to `Z4 config 2_1_25.e35`;
every save since — `2_1_25test`, `LambdaChange`, `12_19_25test` — changed IO,
logging and sensor setup, never a table cell. Ignition has been touched **once
in the car's recorded life**.

## Fuel Main, transition by transition

| Transition | Cells | Where | What |
|---|---|---|---|
| 2016-dyno → QRWTune | 95 | everywhere, worst 2000–3500 RPM mid/high load | the big rich-up: +10 to +12.6 %IJPU around 2000–2500 RPM, mean +3.6 |
| QRWTune → QRW23 | 37 | 2000–7500 RPM, load 30+ | refinement pass, everything within ±2 |
| QRW23 → 2_1_25 | 71 | mostly 3500–5000 RPM high load | power-band enrichment, +3 to +6 at load 80–100 |
| 2_1_25 → current | 0 | — | identical |
| 2_1_25 → Stroker404 | 6 | 1500–2500 RPM, Effcy 0–5 | see below |

## Ign Main

Identical from `2016-dyno` all the way through `QRW23-after`. One 23-cell
pass entering `2_1_25`: ±1° shuffling at load 50–100 between 5500 and
9000 RPM (28↔29 territory). Nothing since, including the Stroker file.

## The Stroker404 discrepancy — worth a decision

`Z4-3.4Stroker404whp` is not a different calibration: it is `2_1_25` with
**six fuel cells raised** in the low-load 1500–2500 RPM region, and its
centerpiece is (Effcy 5, RPM 2000): **12.5 → 16.2 %IJPU (+3.7)**.

That cell is a pothole in the current tune: its neighbours read 16.9 (at
1500 RPM) and 13.5 (at 2500 RPM), and 12.5 sits below both — the current
table's sharpest low-load kink (2nd difference +5.4). The Stroker edit fills
exactly that hole.

**Answered 2026-08-07: the car has the 3.4 stroker.** So the current tune
really was running pre-stroker fuel in that region — the stroker branch never
made it back into the `2_1_25`-descended line. The stroker branch changed
three calibration regions in total, not one — but those three are **two
things, not three**:

* **Group 1:** the six Fuel Main cells.
* **Group 2:** a **table and its own axis**, which is one edit stored in two
  places. The u8 curve at `0x057B4` (head 6.0 → 25.0, decaying with RPM) is
  the table; the run at `0x0BD8E` is its RPM axis, and the stroker slid it
  from 900–1800 (10 sites) down to 500–1500 (11 sites). They were originally
  written up here as independent candidates with separate guesses —
  "cranking/initial enrichment" for the one and "idle-region RPM sites" for
  the other. They are not independent: the exe schema types `0x0BD8E` as a
  20×1 axis, its used-site count tracks the table's used-cell count on both
  the current line (10 and 10) and the stroker branch (11 and 11), and the
  map now records it at status `probable` as that table's axis. Because they
  pair, they can only move together — stroker values on current breakpoints
  would be a mismatch.

**What Group 2 is not:** it is *not* accel enrichment. That name was a guess
from the table's shape plus the Fuel > Accel Enrichment menu, and it was
**retracted on 9 Aug 2026** (`d91a3f8`) after all seven Fuel Accel/Decel
screens were opened and checked — Accel Clamp, Accel Clamp Comp, Accel Decay,
Accel Sens and the three Decel tables — and none matches this table's values
or its 500–1500 stroker axis. It was the second wrong name for the region
(the first was "cranking curve"). It stands as **unidentified**; the screens
not yet checked are Fuel > Overall Trim, Second Load Table, Secondary
Injection and Bank Trims.

**The fix that was built:** `Z4\Z4 config 8_7_26 stroker merge.e35` — the
current tune with all three stroker regions copied in verbatim, on top of the
current IO and logging, built after verifying the current tune still matched
`2_1_25` byte-for-byte in every merge region. All three regions went in
together deliberately: merging only the fuel cells would, on the reasoning of
the time, have produced a fuel/cranking combination no engine ever ran.

**Reviewed 9 Aug 2026 in ECU Manager, and the plan was reversed** (`d91a3f8`).
The review split the merge in two and shipped only half:

* **Group 1 — the six off-idle Fuel Main cells.** Verified byte-exact in ECU
  Manager. A clean fix, and the one that answers the pothole above.
* **Group 2 — the `0x057B4` table and its `0x0BD8E` axis.** Held back. The
  screens the "accel enrichment" guess predicted were opened and none of them
  matched, so the table is **unidentified** — and an unidentified table is not
  something to send to an engine, however good the values look. See the
  Stroker404 section above.

So the shipped artefact became **`Z4 config 8_9_26 offidle only.e35`**: Group 1
alone, none of Group 2. The reasoning that "merging only the fuel cells would
produce a combination no engine ever ran" did not survive the review — it
rested on Group 2 being cranking enrichment, which it is not known to be.

> **Neither file is on disk.** Searched 10 Aug 2026: `..\..\..\Z4\`,
> `C:\Motec\M800-v35\`, this repo, and the user's Documents/Desktop/Downloads.
> Nothing anywhere named `8_7_26 stroker merge` or `8_9_26 offidle only`.
> **Not retained**, and no record survives of whether the off-idle file was
> ever sent to the ECU. Neither was ever added under `source/`, which is why
> nothing caught it: the repo's rule is that files arrive through
> `garage.py add-source`, and these were written beside ECU Manager instead.
>
> **A third file went the same way, and it was evidence rather than tuning.**
> `AxisCount2.e35` — checklist save 8, 9 Aug 2026 — is what confirmed the Fuel
> Main RPM axis, by moving the top breakpoint from 9000 to 9500 and watching
> exactly one slot move. That single save is why that axis reads *confirmed*
> rather than *probable*, and the file is gone too. What survives is the byte
> values written into `formats/e35_map.json`; the save itself cannot be
> re-diffed, re-checked, or used to answer anything it was not asked at the
> time. Three losses now, all the same shape: made in the ECU Manager folder,
> never taken in through `add-source`.
>
> The habit is still live, and checking it paid immediately. On 11 Aug the ECU
> Manager folder held two files this repo had never seen, both chained off
> `IgnComps.e35`. Looking before deleting was the whole point: `garbage.e35`
> was that file with only its config name changed and was deleted, while
> **`CommsTest.e35` turned out to be a fuller save 4 than the one committed** —
> it moves CAN 0's address to `0x7A0` *and* two bytes nothing had ever touched,
> which are very likely the Data-selector and Transfer Rate the map has had
> open since 9 Aug. It is archived under `source/` (12 Aug). Neither looked
> like evidence from its name; neither did `AxisCount2.e35`.
> Group 1 is reproducible — it is six Fuel Main cells copied from
> `Z4-3.4Stroker404whp.e35TC.e35` into the current tune, and
> `tools/e35_tables.py --set` can rebuild it — so this costs a rebuild, not a
> finding. If a rebuilt file is what goes on the car, add it under `source/`
> and say the flash date in the commit message.

## Current-table quality notes

* **Fuel, 4000–4500 RPM, load 70–100:** an abrupt +7 to +8 ridge at 4500
  RPM followed by a drop (2nd diff −10 at load 90). This region is exactly
  what the QRW23 → 2_1_25 dyno pass shaped, so it is probably deliberate
  (S54 airflow dip), but it is the roughest part of the table.
* **Fuel, mild non-monotonicity:** at 1500 RPM fuel *falls* as Effcy rises,
  50→60→70 reads 42.0 → 41.4 → 40.6; same at 2500 RPM for 90→100
  (49.0 → 48.8). Under 1.5 %IJPU each — noted, not alarming.
* **Ignition shape:** the 11→15 step off the 0-RPM column is cranking vs
  running timing, and the 12→19→31 sweep at 2000–3000 RPM low load is the
  idle-to-midrange transition — normal M800 furniture, listed here so nobody
  "smooths" it by accident.
* **Ignition, load 110–200:** flat 20/22° defaults, never tuned. The engine
  never sees those loads naturally; only relevant if boost ever happens.

## What this sets up

The first suggestion of the suggestions layer was delivered and then **reviewed
and cut down** — which is the layer working, not failing. The stroker merge
went into ECU Manager on 9 Aug 2026 as three regions and came out as one:
Group 1 shipped, Group 2 held back because its table has no name. The next
step is not a bigger merge but a screenshot — Fuel > Overall Trim, Second Load
Table, Secondary Injection or Bank Trims, one of which should be the `0x057B4`
table. Also outstanding: rebuilding the off-idle file, which was not retained
(see above), and log-driven lambda-vs-aim corrections now that
`tools/fuel_correction.py` and `garage.py compare` exist.
