# Ravin M3 — electrical documentation

BMW E46 · S52 or S54, unconfirmed (open question 7) · MoTeC M150 ECU ·
AiM PDM32 power distribution · paddle-shift sequential.

This repo tracks three things that drift apart from each other:

| | What it is | Where it lives here | Status |
|---|---|---|---|
| **The harness as built** | RMod engine harness, REV 01, 18 Jan 2026 | `data/m150.json` ← `source/…REV01….pdf` | Transcribed, complete |
| **The PDM32 configuration** | AiM RaceStudio config | `data/pdm32.json` ← `source/M3 PDM32 2026-10-22.zconf2` (current since 22 Oct 2026; the earlier `M3 PDM32.zconf2` is kept), and read directly by `tools/aim_audit.py` | Decoded — sent to the device 22 Oct 2026, but **edited after**: three alarms may not be on it, see below |
| **The M150 calibration** | What the ECU actually assigns each resource | `ecu/resources.json` | **Empty template — not yet read out** |

Which device is which file is declared in `car.json`; `build.py` reads it and
refuses to run if it names a file that is not there.

Two pages are built from this car. `schematic/ravin_m3_pinout_schematic.html`
is the pinout — what is wired. `ecu/resources.html` is the ECU resource map —
what the ECU is configured to do, and, while it is still empty, the worksheet
for reading it off the car.

The point of keeping all three is that a wire existing, a PDM output driving it, and
the ECU expecting a signal on it are three separate facts. Any two can agree while
the third is wrong. `schematic/build.py` renders them side by side into one page you
can open at the car.

## Current state

- **190 pins documented** — 120 on the M150 (connectors A–D), 70 on the PDM32 (Black/Grey).
- **The schematic builds and is committed.** `schematic/ravin_m3_pinout_schematic.html`
  is generated from the JSON and kept in the repo deliberately — it's the file you open
  in the garage, offline, and it prints two-up.
- **The ECU calibration has not been read out.** All 85 assignable M1 resources in
  `ecu/resources.json` are `""`. Until they're filled in, the harness ↔ ECU
  reconciliation in the schematic stays dormant and `docs/03` cannot be trusted —
  see the open questions below.
- **The PDM32 configuration was updated on 22 Oct 2026, and the file is not quite
  what is running.** `source/M3 PDM32 2026-10-22.zconf2` records itself as last sent
  to the device 22 Oct 2026 00:39, then modified 23 Oct 03:04. Three text alarms were
  created in that gap — **OIL TEMP HOT, LOW FUEL PRESSURE and LOW FUEL LEVEL** (02:11–02:16
  on 23 Oct, by their own IDs) — so **they may not be on the PDM until it is sent
  again.** Everything else in the update carries no creation time, so this file is
  the best record of the device there is, not proof of it. A fresh export off the PDM,
  diffed with `garage.py diff`, settles it. The update, item by item against the email
  that announced it: `docs/05-pdm-update-2026-10-22.md`. The file it replaced,
  `source/M3 PDM32.zconf2`, had the same problem (edited 1 Aug, last sent 25 Jul).
- **The configuration audits itself.** `tools/aim_audit.py` decodes the archive
  directly — output triggers, alarms, display pages, shift lights — into
  `docs/04-config-audit.md` and `.html`. `tools/ravin_app.py` (Desktop icon) drives it
  and the schematic from one window.
- Nothing in this repo has been flashed to anything. The 22 Oct 2026 PDM update was
  made and sent outside it, and it fixed fault 1 below; fault 2 is still **documented,
  not fixed.**

## Confirmed faults

Two found, one still open. Both are faults in the **PDM32 configuration**, not in
the harness. The current PDM32 file named in `car.json` is the master
record — the schematic reports what that file contains, whether or not the circuit
is physically connected today.

### 1. PDM Grey 24/25 — MoTeC feed triggers on ignition OFF — *fixed 22 Oct 2026*

**Fixed in the 22 Oct 2026 configuration.** The Ignition key became a Power key, and
all four MoTeC / coil / injector / VSS feeds — Black 6/7, Grey 1/2 and Grey 24/25 —
now switch on `Power == ON`. That also means the multimeter check below can no longer
be done the cheap way: with the trigger fixed, all three feeds switch together. Kept
for the record and for question 2.


`PCM12Vpwr2` (HBPO3, 35 A) feeds MOTEC / COIL / INJ / VSS, and its trigger is
configured to switch on when ignition is **OFF** — the exact inverse of its two
sister feeds on Grey 1/2 (`PCM 12VPWR`, HBPO1) and Black 6/7 (`Ign On 1/2`).
Whatever branch lands on Grey 24/25 is dead while the engine runs and hot with the
ignition off. There is no ignition key on this car — ignition is keypad button **K1**,
and the PDM itself is awake whenever the battery cutoff is on (Grey 23), so "ignition
off" still means a live PDM.

**Fix:** in RaceStudio, set HBPO3 trigger to `IGNITION == ON` to match HBPO1.
See `docs/02-full-wiring-analysis.md` §1.

⚠️ **Measure before you fix.** This fault is currently the only thing that makes the
three MoTeC feeds distinguishable — Grey 24/25 is the sole output live with K1
ignition off, so anything hot in that state is on it. That is what answers question 2, and
correcting the trigger destroys it. Ten minutes with a multimeter first; the pin list
and decision rule are in `docs/02` §1.

### 2. PDM Black 12/23 — headlights output can never turn on

`HighPO2` (20 A) is enabled but its trigger is hard-coded to constant `0`, and
nothing else drives the output. See `docs/02` §5.1.

**No load is currently wired to this output, so it has no effect on the car.** It stays
flagged because the configuration fault is real: the output would be dead the moment
headlights are connected. The same goes for the High Beam dash icon being bound to
channel 1037 (Cabin Fan) instead of 1048 (Headlights) — a genuine config error with
nothing on the end of it (`docs/02` §5.2).

## Confirmed and outstanding — CAN3 termination

**CAN3 (ECU ↔ PDM, M150 A28/A29) needs a 120 Ω terminator at the M150 end — and only
there.** The AiM/PDM end already carries its 120 Ω and must not get a second one. As
built the bus is terminated at one end only, making the most important bus in the car
the only single-terminated one — it can pass on the bench and fail hot. Confirmed, not
yet done. See `docs/02` §3.

## Items to verify

Amber rows in the schematic, none confirmed either way:

- **CAN2 accessories are dual-fed** — B20 (LowPO7) and Grey 17 (+Vb out) both power
  "CAN 2" devices. Pick one.
- **Brake/tail (B8) is permanently on** — correct for tail lamps, wrong if brake
  lamps share the circuit.
- **Transponder (Grey 6) is always-on and absent from the layout sheet.**
- ~~**Keypad K11 "Compressor power" does nothing**~~ — removed in the 22 Oct 2026
  configuration. The compressor output (Grey 34/35, now `CMPSR PMP`) switches on the
  Power key instead of battery voltage plus ignition.

## Configuration audit

`tools/aim_audit.py` reads the current archive (`source/M3 PDM32 2026-10-22.zconf2`) directly and reports the
configuration rather than a transcription of it — output triggers decoded to
readable text, alarms, display pages, shift lights, and the gaps. The current
output is `docs/04-config-audit.md` and `.html`; regenerate them, don't edit them.

```
python3 tools/aim_audit.py "source/M3 PDM32 2026-10-22.zconf2" \
    --md docs/04-config-audit.md --html docs/04-config-audit.html --quiet
```

Like the schematic, the HTML is committed on purpose — it's the copy you open at
the car with no toolchain and no network.

If you'd rather not type any of that, double-click `tools/Ravin M3.cmd`. Same
tools, same output paths, one window — see `tools/README.md`. It also compares
two archives, which is how you answer "what is on the device that is not in this
file": export the live configuration off the PDM alongside the tracked one and
diff them.

Run against the earlier `M3 PDM32.zconf2`, it re-derived both confirmed faults above
from the file, and added these, none of which were on this list before. What the
22 Oct 2026 update changed about each is in `docs/05`:

- **The "ECU Voltage Low" message is bound to `ECU IGN TIME`, not to a voltage.**
  It fires on ignition timing below 12000 °, which is every moment the engine
  runs. `ECU V BATT` exists and is already used correctly by the over-charge
  alarm next to it.
- **The shift lights run 8200 → 10000 rpm**, all-blink at 10000. Neither an S52
  nor an S54 reaches the first LED. The predictive-time LEDs are set sensibly at
  ±100 ms steps, so the RPM sequence looks like a leftover from another car.
- **Four tyre-pressure fields are on the dash pages and no TPMS receiver is
  declared** — the configuration declares no expansions at all. Those fields
  render empty, which reads to a driver as four failed sensors.
- **Nothing that raises a text warning is displayed.** Water Temp 01, Oil P 01
  and ECU V BATT each throw a message and appear on no page. The driver gets
  words and no number — no way to say how bad it is or whether it is recovering.
- **Two more permanently-on outputs** beyond the brake/tail and transponder feeds
  already listed: `Can2 AccPo` (10 A) and `Caveman Sw` (15 A), both triggered by
  a constant 1.
- **Five motor outputs are not flagged as inductive loads** — both wiper speeds,
  wiper park, cabin fan, and EPS1. EPS2 is flagged; EPS1 is not.
- The keypad check independently reproduces the "Compressor power does nothing"
  finding below, by reference counting rather than by reading.

The redline the shift-light check uses lives in `tools/audit_profile.json` and is
**not confirmed** — the RMod harness sheet's header says S52, and the MoTeC
package in `source/` is named for an S54. That is question 7 below.

## Open questions

In rough priority order. The first is the one everything else is queued behind.

1. **Read the M150 resource map out of the ECU.** *(14 Aug 2026: a map has been read
   out and filed — `source/m1-exports/M1 Tune wiring summary 2026-08-14.pdf`, M1 Tune's
   own Wiring Summary report, which lists pin numbers and is a far better artifact than
   screenshots. But it does not fit REV 01 — fuel on four peak-hold pins the loom does
   not wire, no drivers on coils 5 and 6, the throttle servo on the pin the loom uses for
   the compressor relay — and the package's Modified date is 7 Dec 2025, six weeks before
   REV 01. So either it was read from the package rather than the device, or the car does
   not run on this loom. `docs/03`'s banner has the evidence and the two questions that
   settle it. `resources.json` stays empty until then.)*

   Go online in M1 Tune →
   Input/Output Resources, copy each assignment into `ecu/resources.json`, and fill in
   `calibration` and `read_from`. The moment any value is non-empty the schematic grows
   an ECU column and auto-lists every wired-but-unassigned and assigned-but-unwired pin.
   **Fill it completely** — a blank means "not in use", so a partial map reports false
   discrepancies. This also settles whether the entire gearshift subsystem really is
   unassigned (`docs/03` found 11 unassigned resources, but against the wrong file).
2. **Which branch — MoTeC, coils, injectors, VSS — rides on which of the three PDM
   feeds?** Not answerable from paper, but no longer open-ended — see `docs/02` §1.
   All 20 pages of REV 01 were read for it on 12 Aug 2026: there is **no splice map and
   no branch table**, and p.9 labels all three feeds identically. The splice numbers in
   `pdm32.json` are pairing splices (the two halves of one output), not branch
   assignments. Re-reading the document will not answer this.

   What it *is* bounded by, given that the car runs: with the ignition on Grey 24/25 is
   off, so **everything the engine needs is on Black 6/7 and/or Grey 1/2**, and Grey 24/25
   is either an orphan feed or a parallel one. The second case means a branch running its
   full load on one feed with no redundancy and sitting at 12 V whenever the cutoff is on — and
   the car runs identically either way, so symptoms can't tell them apart.

   **A multimeter at the 61-pin bulkhead settles it in ten minutes** (pin list and
   decision rule in `docs/02` §1). *Overtaken 22 Oct 2026: the trigger was flipped in
   that update, so if the update is on the car the window below has closed and the
   mapping needs the loom traced.* Do it **before** flipping the HBPO3 trigger: the
   inverted fault is the only thing that currently makes the feeds distinguishable —
   Grey 24/25 is the sole output live with K1 off. Fix the trigger first and all
   three switch together, and the mapping can only be had by tracing the loom.
3. **Does the PDM's CAN1 ECU protocol match what the M150 actually transmits?** Still
   open, but the desk half is done — see `docs/02` §2. Decoded from the archive
   12 Aug 2026:
   - The dependency is now proven rather than inferred. Fuel Pump 1/2 trigger on
     **`RPM 01` (FID 15) > 50 rpm**; Rad Fan 1/2 latch on **`Water Temp 01` (FID 4241)
     > 90.556 °C, off < 85 °C**. Both channels belong to the **CAN1 Stream** feature —
     the ECU protocol — so if it doesn't match, both automations are dead and the keypad
     is the only path.
   - **The CAN IDs cannot be got from the file.** `can1_stream.c1.xml` exists in the
     archive only as `can1_stream.c1.xc1`, encrypted under a fixed vendor key (ECB,
     64-bit block — identical plaintext gives identical 8-byte ciphertext blocks; CAN1
     and CAN1V2 share 38 whole blocks). So the bench check can't be reduced to "look for
     ID 0x___"; the protocol name has to come from RaceStudio or the device.
   - **What to do at the car:** `RPM 01` is on two display pages, so crank and watch it.
     `Water Temp 01` is on **none** — the channel the fans depend on is invisible, so put
     it on a page first. `aim_audit.py` now raises that as a finding of its own.
4. **Retire or annotate the old "M150 M3" sheet** — done inside this repo, still open
   outside it. `docs/01` now carries a superseded banner and its CAN1→PDM row is struck
   through with the correction (REV 01 puts the Racespec wideband on D17/D18 and the PDM
   on CAN3, A28/A29); `data/m150.json` already had the right bus map. Done 12 Aug 2026.
   **What remains is not in this repo:** the "M150 M3" sheet itself lives in Google Drive
   and still says CAN1 → PDM. Annotate it there or delete it.
5. **Aux naming — resolved, and it was not what it looked like.** Recorded as an
   inconsistency to normalise; it is a consistent scheme nobody had written down.
   **"Aux N" is the pin number on the spare-aux 6-pin connector**, not the M150
   designation — Aux 2 = A15 DIG2, Aux 3 = B12 AV11, Aux 4 = A16 **DIG3**, Aux 5 = B18
   AV14, with pins 1 and 6 the 5 V reference and ground. Normalising would have destroyed
   that. The mapping is now on each pin in `data/m150.json` and tabulated in `docs/02` §6.
   Done 12 Aug 2026. Two things it turned up:
   - **The sheet's "Dig 4" is DIG3, not DIG4.** DIG4 (A17) is unused; connector A's sheet
     shows DIG3 = "Aux4" and DIG4 blank. That one would have cost a probing session.
   - **B12 AV11 had lost its aux number in transcription** — REV 01 reads "Aux 3 /
     steering wheel turn knob switch", the data said only "Steering wheel rotary knob".
6. **Palette — closed, both parts.** Done 12 Aug 2026.

   - **The collision.** `pwr` (Battery power) was `#e34948` in both legends, identical
     to `hpo` (High power out) at ΔE 0.00 in every theme and every vision. `pwr` is now
     plum (`#571a3f` / `#8f286d`), outside the `hpo → mpo → lpo → hbpo` power-rating
     ramp, which keeps red. The old check compared only **consecutive** legend entries,
     so it could never have found this — `hpo` is 1st in the PDM legend and `pwr` 8th.
   - **The repaint.** Both M3 legends now hold a worst pair of about **ΔE 9**, up from
     1.65; the Z4's signal legend about **18**, up from 1.12. Hues were locked — every
     class kept its identity, only lightness and chroma moved — because under these
     dichromacies hue is largely gone and lightness is what survives. The old palette's
     real fault was crowding: nine of thirteen classes sat inside seven points of L\*.
     `render/test_palette.py` fails the suite below ΔE 8.
   - **A correction.** The "several pairs are terrible under tritanopia" finding that
     used to sit here was **wrong, and it was published before it was checked**. The
     tritan simulation was using coefficients that, in this matrix, collapse red against
     green — the protan/deutan axis, not tritanopia's — so it reported unrelated warm
     colours as identical. Tritanopia is now not modelled rather than modelled badly,
     and `render/cvd.py` records why. The protan/deutan numbers were never affected, and
     the `pwr`/`hpo` collision was ΔE 0.00 under *normal* vision, so neither depended on
     the broken model.

   Also folded in: the Z4's palette was written out twice, in
   `cars/z4/schematic/build.py` and `render/generic.py`, with a comment asking for them
   to be kept in step. Repainting would have moved one and left the other. It has one
   definition now, `render/palette.py`, and a test that both readers use it.
7. **Which engine is in the car — S52 or S54?** The harness sheet header says S52; the
   MoTeC package in `source/` is named `…FRANK M3 S54.m1pkg-archive`. The answer sets `redline_rpm` in
   `tools/audit_profile.json`, which is what the shift-light finding is measured against.
   It falls out of open question 1 — read the calibration and the answer comes with it.

## Layout

```
README.md            this file
../../CONVENTIONS.md how to write commits here — read before committing
car.json             which device is which file; drives the build
setup.ps1/.sh        one-time repo bootstrap
data/
  m150.json          the harness as built — the editable truth
  pdm32.json         the PDM32 configuration, decoded
ecu/
  resources.json     what the ECU assigns each resource — the worksheet
  build.py           renders the worksheet
  resources.html     generated, committed on purpose
schematic/
  build.py           renderer — plain Python 3, no dependencies
  test_apply_ecu.py  the harness ↔ ECU reconciliation, 12 checks
  ravin_m3_pinout_schematic.html   generated, committed on purpose
tools/
  Ravin M3.cmd       double-click launcher for the app (Desktop icon points here)
  ravin_app.py       one window — pick an archive, build the pages, compare two
  aim_audit.py       decodes source/*.zconf* and audits the configuration
  aim_diff.py        compares two archives — the tracked one against the device
  audit_profile.json what this car should have — edit this, not the script
  make_shortcut.ps1  puts the Desktop shortcut back after moving the repo
  ravin.ico          the app icon
source/              originals, never edited
docs/                analysis — start with 02, then 04 for the configuration
```

## Building

```
cd schematic
python3 build.py            # -> ravin_m3_pinout_schematic.html, prints "190 pins"
```

No dependencies. Regenerate and commit the HTML in the same commit as any
`data/` or `ecu/` change — see `CONVENTIONS.md`.
