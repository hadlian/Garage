# Ravin M3 — electrical documentation

BMW E46 · S52 · MoTeC M150 ECU · AiM PDM32 power distribution · paddle-shift sequential.

This repo tracks three things that drift apart from each other:

| | What it is | Where it lives here | Status |
|---|---|---|---|
| **The harness as built** | RMod engine harness, REV 01, 18 Jan 2026 | `schematic/data/m150.json` ← `source/…REV01….pdf` | Transcribed, complete |
| **The PDM32 configuration** | AiM RaceStudio config as flashed | `schematic/data/pdm32.json` ← `source/M3 PDM32.zconf2` | Decoded, complete |
| **The M150 calibration** | What the ECU actually assigns each resource | `schematic/data/ecu_resources.json` | **Empty template — not yet read out** |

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
  `ecu_resources.json` are `""`. Until they're filled in, the harness ↔ ECU
  reconciliation in the schematic stays dormant and `docs/03` cannot be trusted —
  see the open questions below.
- Nothing in this repo has been flashed to anything. The faults below are **documented,
  not fixed.**

## Confirmed faults

Two, both hard-flagged red in the data and in the schematic. Both are faults in the
**PDM32 configuration**, not in the harness. `source/M3 PDM32.zconf2` is the master
record — the schematic reports what that file contains, whether or not the circuit
is physically connected today.

### 1. PDM Grey 24/25 — MoTeC feed triggers on ignition OFF

`PCM12Vpwr2` (HBPO3, 35 A) feeds MOTEC / COIL / INJ / VSS, and its trigger is
configured to switch on when ignition is **OFF** — the exact inverse of its two
sister feeds on Grey 1/2 (`PCM 12VPWR`, HBPO1) and Black 6/7 (`Ign On 1/2`).
Whatever branch lands on Grey 24/25 is dead while the engine runs and hot with the
key out.

**Fix:** in RaceStudio, set HBPO3 trigger to `IGNITION == ON` to match HBPO1.
See `docs/02-full-wiring-analysis.md` §1.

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
- **Keypad K11 "Compressor power" does nothing** — the config never references it.
  Relabel or remove before a driver expects it to work.

## Open questions

In rough priority order. The first is the one everything else is queued behind.

1. **Read the M150 resource map out of the ECU.** Go online in M1 Tune →
   Input/Output Resources, copy each assignment into `ecu_resources.json`, and fill in
   `calibration` and `read_from`. The moment any value is non-empty the schematic grows
   an ECU column and auto-lists every wired-but-unassigned and assigned-but-unwired pin.
   **Fill it completely** — a blank means "not in use", so a partial map reports false
   discrepancies. This also settles whether the entire gearshift subsystem really is
   unassigned (`docs/03` found 11 unassigned resources, but against the wrong file).
2. **Which branch — MoTeC, coils, injectors, VSS — rides on which of the three PDM
   feeds?** The harness doc doesn't say, and fault-finding fault 1 needs it.
3. **Does the PDM's CAN1 ECU protocol match what the M150 actually transmits?** The
   PDM config predates the MoTeC swap. If it doesn't match, fuel pumps won't auto-prime
   on crank (RPM > 50) and rad fans won't auto-trigger (≥ 90.6 °C) — the keypad becomes
   the only path. Bench-verify RPM and coolant temp arrive at the PDM.
4. **Retire or annotate the old "M150 M3" sheet**, which says M150 CAN1 (D17/18) goes to
   the PDM. REV 01 reassigns D17/18 to the Racespec wideband and moves the PDM to CAN3.
5. **Normalise the aux naming** (A15 DIG2 = "Aux2", A16 DIG3 = "Aux4", spare-aux pin 4 =
   "Dig 4", B18 AV14 = "Aux 5"/"Avi 14") before it bites during troubleshooting.
6. **Palette collision:** PDM `pwr` (Battery power, Grey 23) and `hpo` (High power out)
   are both `#e34948`, so they're indistinguishable in the PDM legend. The CVD validation
   quoted in the footer predates the `pwr` entry. Give `pwr` its own colour and re-check.

## Layout

```
README.md            this file
CONVENTIONS.md       how to write commits here — read before committing
setup.ps1/.sh        one-time repo bootstrap
schematic/
  build.py           renderer — plain Python 3, no dependencies
  data/*.json        the editable truth: m150, pdm32, ecu_resources
  ravin_m3_pinout_schematic.html   generated, committed on purpose
source/              originals, never edited
docs/                analysis — start with 02
```

## Building

```
cd schematic
python3 build.py            # -> ravin_m3_pinout_schematic.html, prints "190 pins"
```

No dependencies. Regenerate and commit the HTML in the same commit as any
`schematic/data/` change — see `CONVENTIONS.md`.
