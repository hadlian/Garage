# Ravin M3 — M150 Resource Map vs. RMod Harness REV 01

**Date:** 2026-08-01

> ## ⚠️ STATUS: the map is now read at pin level — whose map it is, is still open
>
> **Updated 14 Aug 2026.** The I/O map has been read out of M1 Tune and exported as a
> *Wiring Summary* report, filed at `source/m1-exports/M1 Tune wiring summary
> 2026-08-14.pdf`. That report lists M150 pin numbers, so §1–§5 below are no longer
> inferred from screenshots of an unidentified file — the content is known exactly.
> What is **not** settled is whether it is what the ECU contains.
>
> **What the map says, against REV 01:**
>
> | M150 pin | Loom (REV 01) | This calibration |
> |---|---|---|
> | C19–C22 `INJ_PH1–4` | *not wired* | Fuel cylinders 1–4 |
> | C23, B8 `INJ_LS1, LS5` | Injectors 1 and 5 | nothing |
> | C24, B9, B15, B14 | Injectors 2, 3, 4, 6 | Coolant fan, ECU relay, fuel pump, warning light |
> | C7, C8 `IGN_LS5/6` | Coils 5 and 6 | nothing |
> | B20/B21 `OUT_HB7/8` | DBW 1 and 2 | nothing |
> | **C1 `OUT_HB2`** | **Compressor relay trigger** | **Throttle servo motor** |
> | C16, C17 `AV3/AV4` | Gear 1, Gear 2 | Throttle pedal / servo position |
> | D8, D9 `UDIG3/4` | Down-shift, up-shift paddle | Inlet cam position, clutch switch |
>
> Crank (D1), cam (D2), coolant temp (D3) and coils 1–4 do agree — which is where
> MoTeC's defaults fall anyway, so it is weak evidence either way.
>
> **The decisive date.** The package's own *Modified* timestamp is **7 December 2025**.
> Harness REV 01 is dated **18 January 2026**. Whatever this calibration describes, it
> was last touched six weeks before the loom existed in its present form, so it cannot
> have been written for it.
>
> **Resolved 14 Aug 2026, and not the way the report suggests.** The owner confirms the
> car **starts and runs today**, and that M1 Tune was **online with the engine running**
> when this was captured. Those two facts cannot both hold alongside the map above: an
> inline six does not run on four ignition outputs, and it does not run on fuel routed to
> four peak-hold pins the loom leaves unwired. So whatever the connection state,
> **the report does not describe the calibration the engine is running on.**
>
> The likeliest mechanism is that it was produced from the package open in the workspace
> rather than from the device — the capture came from the *Open Package* dialog, which is
> the local library, and being online does not make a report about the loaded package
> into a report about the ECU. That is a claim about M1 Tune's behaviour, not something
> this repo can verify.
>
> **A decode attempt the same day rules out one shortcut.** The TuneConfig gives 140 IO
> resource parameters a real address, but nothing sits at those addresses in any readable
> payload — the values are in the encrypted section `formats/m1pkg_map.json` documents.
> M1 Tune decrypts its own format, so it will happily show these bindings from the
> package alone. **A report out of M1 Tune is therefore not, on its own, evidence about
> the ECU** — which is the trap this whole document exists to describe, hit a second time
> by a different route.
>
> **What would actually settle it:** with M1 Tune online, save the calibration *from the
> ECU* to a new package and send that file. Then it can be diffed against the one in
> `source/`, and a difference is proof of provenance in a way a report is not.
>
> Package identity, for whoever picks this up: firmware GPRP Pro (M150) 01.06.0552,
> `VehicleId` T1, a `Comment` naming the owner and the engine (exact string in
> `ecu/resources.json` — not reproduced on a public page), state *Matched ECU*,
> **ECU serial 25631**,
> imported into that M1 Tune installation 25 Jul 2026. Worth confirming the M150 in the
> car is serial 25631.
>
> `ecu/resources.json` is deliberately **still empty**. Filling it from a map that may
> not be the car's would make the schematic report roughly thirty false discrepancies.
>
> Findings that do **not** depend on this — the harness pinout itself, and all PDM32
> findings in the companion analysis — remain valid.

**Verdict on the file inspected: an unconfigured generic 4-cylinder start file, which would be unsafe to crank.**

**Sources**
- M1 Tune Input/Output Resources — Engine tab and Vehicle tab (screenshots, partial: see §6)
- `Ravin M3.pdf` — RMod Wiring & Fabrication engine harness pinout, REV 01, 1/18/26 (E46 / **S52** / M150 / AiM PDM32 / paddle shift / sequential)
- `GPRP Pro (M150) [01.06.0552, July 2022] T1 - M3 S54.m1pkg-archive` — internal strings include **"GPRP Pro - Generic 4 Cyl Start File - Non Turbo"**

---

## 1. Why this is a start file, not a calibration

| Evidence | Detail |
|---|---|
| Cylinder count | Fuel Cylinder **1–4** assigned, 5–12 Not in Use. Ignition Cylinder **1–4** assigned, 5–12 Not in Use. Knock Cylinder **1–4** assigned. S52 is an **inline-6**. |
| Package strings | `GPRP Pro - Generic 4 Cyl Start File - Non Turbo` embedded in the archive |
| Package name | "**S54**" in the filename; harness says engine is **S52** |
| Dates | Package July 2022; harness REV 01 is 1/18/26 |
| Injector type | Config drives **Peak Hold** injectors 1–4 (C19–C22, unwired). Harness runs six **Low Side** injectors. |

Every anomaly found in both tabs is explained by this single fact. Treat it as a from-scratch configuration job, not a list of patches.

## 2. Safety hazards if this is powered up or cranked

Ranked by real-world severity.

1. **Injectors driven by static on/off functions — the genuinely dangerous one.** Coolant Fan 1 → INJ LS2 (= Injector 2), ECU Power Relay → INJ LS3 (= Injector 3), Fuel Pump Main → INJ LS4 (= Injector 4), Warning Light → INJ LS6 (= Injector 6). Each grounds an injector **continuously** whenever the function is on. Raw fuel into the cylinder → hydrolock, bore wash, oil dilution, fire. **Nothing in the ECU protects against this** — these are valid output assignments as far as M1 is concerned.
2. **Cylinders 5 and 6 have no spark and no injection.** Ignition Cylinder 5/6 and Fuel Cylinder 5/6 are all Not in Use. Combined with item 1, unburnt fuel can reach the exhaust.
3. **No oil pressure protection.** Engine Oil Pressure Sensor = Not in Use, though the sensor is wired on A4 (AV16).
4. **Throttle servo motor on the wrong bridge.** Motor Output → Bridge Output 1 (HB1/HB2); **HB2 is the compressor relay**. Commanding throttle would drive the compressor relay output.
5. **Throttle pedal and servo read from unrelated sensors** — Pedal Main → AV3 (= Gear Position 1), Pedal Tracking → AV2 (= Steering Angle); Servo Pos Main → AV4 (= Gear Position 2), Tracking → AV5 (= ECT pressure).

   *Correction to an earlier assessment:* this is a **"will not work" fault, not a runaway-throttle risk**. M1 continuously cross-checks Main against Tracking on both the pedal and the servo. Gear position and steering angle will never track each other, so the implausibility check should fault immediately and disable throttle control. That check is doing its job — but it means the DBW system is inoperable, not that it is safe to run.

## 3. Engine tab — reconciliation

### 3a. Wrong pin (config points at a wire used for something else)

| Function | Config resource | Actual harness function at that pin | Consequence |
|---|---|---|---|
| Throttle Pedal Main | Analogue Voltage Input 3 | C16 AV3 = **Gear 1** | pedal reads gear sensor |
| Throttle Pedal Tracking | Analogue Voltage Input 2 | C15 AV2 = **Steering angle** | pedal reads steering |
| Throttle Servo Pos Main | Analogue Voltage Input 4 | C17 AV4 = **Gear 2** | TPS reads gear sensor |
| Throttle Servo Pos Tracking | Analogue Voltage Input 5 | C25 AV5 = **ECT press** | TPS reads coolant pressure |
| Throttle Servo Motor | Bridge Output 1 (HB1+HB2) | C18 HB1 blank / C1 HB2 = **Compressor relay** | drives compressor relay |
| Inlet Manifold Pressure (MAP) | Analogue Voltage Input 1 | C14 AV1 = **Brake press** | MAP reads brake pressure |
| Inlet Air Temp Bank 1 | Analogue Temperature Input 2 | D4 AT2 = **Oil temp** | IAT reads oil temp |
| Fuel Pressure Sensor | Analogue Voltage Input 10 | B11 AV10 = **TPS2** | fuel press reads throttle |
| Ambient Pressure Sensor | Analogue Voltage Input 9 | B10 AV9 = **TPS1** | ambient reads throttle |
| Inlet Camshaft Bank 1 Position | Universal Digital Input 3 | D8 UDIG3 = **Down shift paddle** | cam position reads paddle |
| Fuel Pump Main Output | Low Side Injector 4 | B15 = **Injector 4** | see §2.1 |
| Coolant Fan 1 Output | Low Side Injector 2 | C24 = **Injector 2** | see §2.1 |
| Fuel Temperature Sensor | Analogue Temperature Input 3 | D5 AT3 = blank | reads nothing |

### 3b. Correct as configured

| Function | Resource | Harness | |
|---|---|---|---|
| Coolant Temperature | Analogue Temperature Input 1 | D3 AT1 = Ect | OK |
| Engine Synchronisation | Universal Digital Input 2 | D2 UDIG2 = Cam sensor | OK |
| Ignition Cylinder 1–4 | Low Side Ignition 1–4 | C3–C6 = Coil 1–4 | OK |

### 3c. Wired but unassigned, or assigned to nothing

| Harness pin | Function | Config state |
|---|---|---|
| C7, C8 (IGN LS7/8… see note) | **Coil 5, Coil 6** | Ignition Cylinder 5/6 = Not in Use → **no spark** |
| C23, C24, B9, B15, B8, B14 | **Injector 1–6** (low side) | no Fuel Cylinder resource points here; four are hijacked (§2.1) |
| C19–C22 (INJ PH1–4) | not wired | Fuel Cylinder 1–4 assigned here → **dead outputs** |
| A4 AV16 | **Oil pressure** | Engine Oil Pressure Sensor = Not in Use |
| D4 AT2 | **Oil temp** | Engine Oil Temperature = Not in Use (and AT2 hijacked by IAT) |
| A5 AV17 | **MAP** | unassigned (MAP points at AV1 instead) |
| A3 AV15 | **Fuel press** | unassigned (fuel press points at AV10 instead) |
| A1 AT5 / A2 AT6 | **IAT plenum / IAT filter** | unassigned (IAT points at AT2 instead) |
| B10 AV9 / B11 AV10 | **TPS1 / TPS2** | unassigned |
| B16 AV12 / B17 AV13 | **APP1 / APP2** | unassigned |
| B20 HB7 / B21 HB8 | **DBW 1 / DBW 2** | unassigned |
| C31 HB3 | blank in harness | Inlet Cam Actuator (VANOS) assigned here — **VANOS not wired?** |
| Knock 1–4 | D7/D13/A13/A14 undocumented | all four cylinders share Differential Knock Input 2 — verify sensors exist |

Note: coil count. Harness lists Coil 1–6 on IGN LS1–LS6 (C3–C8). Config covers only LS1–LS4.

## 4. Vehicle tab — reconciliation

### 4a. Wrong pin

| Config resource | Assigned to | Harness function at that pin |
|---|---|---|
| ECU Power Relay | Low Side Injector 3 | B9 = **Injector 3** |
| Warning Light | Low Side Injector 6 | B14 = **Injector 6** |
| Clutch Switch | Universal Digital Input 4 | D9 = **Up shift paddle** |
| Driver Switch 2 | Universal Digital Input 8 | B3 = **VSS front** |

### 4b. Assigned to unwired pins

| Config resource | Assigned to | Harness |
|---|---|---|
| Auxiliary Output 1 | Half Bridge Output 4 | C32 blank |
| Brake Switch | Universal Digital Input 6 | D11 blank |
| Wheel Speed Front Drive | Universal Digital Input 5 | D10 blank |
| Driver Switch 1 | Universal Digital Input 12 | B7 blank |

### 4c. Wired but unassigned

| Harness pin | Function | Config state |
|---|---|---|
| B1 HB9 | **Alternator control** | Alternator Actuator Output = Not in Use |
| C34 HB6 | **KMP down valve** | no resource claims HB6 → **downshift has no driver** |
| C33 HB5 | **KMP up valve** | claimed by Auxiliary Output 2 — verify it's programmed as upshift |
| D8 UDIG3 | **Down shift paddle** | no paddle resource; pin hijacked by Inlet Cam Position |
| C16/C17 AV3/AV4 | **Gear 1 / Gear 2** (Variohm redundant) | Gear Position Sensor Main = Not in Use; pins hijacked by throttle pedal |
| D20 AV6 | **KMP pressure sensor** | Gear Shift Actuator Pressure Sensor = Not in Use → no air interlock |
| D21 AV7 | **Clutch pressure** | Clutch Pressure Sensor = Not in Use |
| B4 UDIG9 | **VSS rear** | Wheel Speed Rear Drive = Not in Use |
| C15 AV2 | **Steering angle** | Steering Angle Sensor = Not in Use; pin hijacked by Throttle Pedal Tracking |
| B12 AV11 | **Steering wheel rotary knob switch** ("Aux 3") | Driver Rotary Switch 1–8 all = Not in Use |

The **entire gearshift subsystem** is unassigned — now confirmed exhaustively across the complete Vehicle list: Gear Position Sensor Main, Gear Reverse Switch, Gear Neutral Switch, Gear Lever Force Sensor, Gear Paddle Position Sensor, Gear Shift Actuator Up, Gear Shift Actuator Down, Gear Shift Actuator Position Sensor, Gear Shift Actuator Pressure Sensor, Gear Shift Actuator Pump Relay Output, Gear Input Shaft Speed Sensor — **eleven resources, none assigned.**

Also unassigned and worth noting: Tachometer Output, Lap Main Input, Lap Split Input (lap timing presumably expected from the GPS on RS232), Steering Pressure Switch/Sensor.

**The Vehicle tab is now fully enumerated.** Only four resources on it are assigned to a pin the harness agrees with or leaves free: GPS Serial Port (RS232), Auxiliary Output 1 (HB4, unwired), Auxiliary Output 2 (HB5, KMP up valve — verify), and the four CAN-sourced wheel speeds. Every other assignment is either on the wrong wire or points at nothing.

### 4d. Plausible as-is

- GPS Serial Port → RS232 (A21/A22) — consistent with the harness
- Wheel Speed FL/FR/RL/RR → CAN 0 Offsets 0/2/4/6 — implies an ABS/DSC module broadcasting wheel speeds; **confirm that source exists on this car**, or all four read zero

## 5. Recommended path

1. **Do not crank.** Treat the current file as unsafe to run.
2. **Start from a correct base:** obtain/build a **6-cylinder** GPR Pro configuration. Confirm whether the target is S52 or S54 — cam control and VANOS strategy differ substantially.
3. **Re-pin the whole resource map** against RMod REV 01 in one deliberate pass, Engine tab then Vehicle tab. Patching individual rows will leave silent mismatches.
4. **Resolve the HB4/HB5/HB6 off-by-one** on the KMP valves — either the harness doc is one pin off or the config is. Two-minute output test.
5. **Confirm VANOS wiring** (HB3 / C31) — assigned in software, blank in the harness doc.
6. **Bench-test before first start:** output test every driver with injectors and coils disconnected; verify each analogue input reads its intended sensor; confirm crank/cam sync; verify oil pressure reads before enabling any run condition.
7. Only then revisit the PDM-side items (inverted `PCM12Vpwr2` feed, CAN3 termination, PDM ECU protocol match).

## 6. Not yet verified — remaining gaps

- **Engine Speed Reference (crank sensor) — highest priority open item.** No such resource appeared in the Engine list, which runs `Engine Piston Cooling Solenoid → Engine Speed **Redundant** Reference → Engine Synchronisation`. The primary reference should sit alongside those. Harness has crank on **D1 (UDIG1)**. Use the Resources search box (Ctrl+F) for `speed` to locate it and confirm the assignment — with no primary reference the engine has no crank signal at all.
- Engine tab: rows between Exhaust Temperature Cylinder 5 and Fuel Flow Return; rows after Turbocharger Bank 1 Speed Sensor
- Whether these screenshots reflect the file currently flashed to the ECU or a file open on the bench

**Closed:** Vehicle tab is now fully enumerated (§4).
