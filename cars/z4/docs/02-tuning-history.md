# Z4 tuning history — what the twelve tunes actually changed

Written 2026-08-07, the day the fuel and ignition tables became readable
(`formats/e35_map.json`, `calibration_tables`). Everything below comes from
`parsers.motec_e35.read_tables` over `source/m800-tunes/`; reproduce any diff
with `tools/diff_e35.py`, which decodes table runs to cells. File timestamps
are useless (everything was copied into the repo on one day), so ordering rests
on names and whole-file byte distance — stated where it matters.

## Lineage

Two eras, joined in the middle, plus two files that are not this car's:

```
2016-dyno ──> QRWTune (= Frank, same bytes renamed) ──> QRW23 ──> QRW23-after
                                                                      │
                                                        ~424 bytes    ▼
              Stroker404 <── 2_1_25 ──> 2_1_25test ──> LambdaChange <──> 12_19_25test
                 (branch)                                            (21 bytes apart)
```

Foreign: `Mike Behrman...4.0` (different engine, different axes) and factory
`Start.e35`. Frank is the owner, not a car — `Frank.e35` is `Z4QRWTune.e35`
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
three calibration regions in total, not one: the six fuel cells, a descending
u8 curve at `0x057B4` (60→250 at its head — shaped like cranking/initial
fuel enrichment, which a bigger motor needs more of), and an 11-site axis at
`0x0BD8E` slid from 900–1800 down to 500–1500 (idle-region RPM sites, if
RPM). Both are recorded as candidates in the map.

**The fix exists:** `Z4\Z4 config 8_7_26 stroker merge.e35` is the current
tune with all three stroker regions copied in verbatim — the stroker's
calibration on top of the current IO and logging, built after verifying the
current tune still matched `2_1_25` byte-for-byte in every merge region. All
three regions went in together deliberately: merging only the fuel cells
would have produced a fuel/cranking combination no engine ever ran.
Reviewed-in-ECU-Manager and sent-to-ECU status: pending.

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

The first suggestion of the suggestions layer is delivered: the stroker merge
above, awaiting review in ECU Manager. Next candidates: naming the two
stroker-branch regions from the ECU Manager screens (they are candidates in
the map with hypotheses), and log-driven lambda-vs-aim corrections once MoTeC
log files are available.
