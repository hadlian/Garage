# Maserati Biturbo: findings report

As of 6 Dec 2026. A working draft; the findings come from the NSP and AiM reads
recorded in `cars/maserati-biturbo/source/` and checked by
`parsers/test_haltech_nsp.py` and `parsers/test_haltech_map_xml.py`.

## Summary

The Maserati runs a Haltech Elite 750 ECU with an AiM MXS 1.2 Strada dash, linked over CAN.

Unlike the FP Miata's, this map has been tuned. Fuel and ignition run on manifold pressure, with tables reaching into boost, and the O2 and idle controls have learned trims stored. Its description is still Haltech's "Elite 750 Default Map", it is named "Maserati Turbo", and the VIN is blank.

- **On:** RPM limiter, closed-loop O2 control with long-term trim, idle control, fuel pump, transient throttle and flat shift.
- **Off:** engine protection, boost control and overboost cut. The F4 list has no knock control function.
- **Not established:** whether this is the map the car runs now, or when it was flashed. The file was held under two names, one dated 28 Apr 2023.

## Sources

Two files, both read without changing them; the map's hash was checked before and after every session.

| File | What it is | How it was read |
| --- | --- | --- |
| dyno run.e750-3-07-1.nexmap | Haltech Elite 750 map, firmware 3.07.1 | Every page in Haltech NSP 1.48, including hidden pages of functions that are off; tables copied out of NSP |
| MXS 1.2 Strada 2024-06-26.zconfig | AiM MXS 1.2 Strada dash config (modified 26 Jun 2024) | Parsed directly |

50 of the tables copied out of NSP were also matched cell for cell against the map file itself, using an unlocked copy of the map.

A dyno sheet from May 2025 (242 whp, 279 lb-ft, 15.5 psi peak) exists but is not held here, and nothing ties that run to this map.

## How the engine is set up

Fuel is calculated by volumetric efficiency on manifold pressure; ignition also runs on manifold pressure.

| Area | Setting |
| --- | --- |
| Engine | 2495 cc, 6 cylinders, odd fire, firing order 1-6-2-5-3-4 |
| Trigger | 3-tooth crank trigger with a single-tooth home, reluctor sensors on both |
| Injection | Sequential, 6 outputs, timed to end of injection; flow rate 3.49 (NSP shows no unit) |
| Fuel pressure | 37.0 psi base, referenced to manifold pressure |
| Ignition | Direct fire, constant charge |
| Fuel load | Manifold pressure; Base Fuel 19 RPM × 16 load points, -14.5 to 14.5 psi |
| Ignition load | Manifold pressure; 19 × 22, -14.5 to 31.9 psi |
| Target lambda | 15 × 16, -14.5 to 29.0 psi; up to 0.93 off boost, 0.82–0.89 at 14.5 psi |
| Lambda | Wideband over CAN (Single Wideband Box), Bank 1 only |
| Drivetrain | Manual, rear-wheel drive, six-speed; gear detection off |

- Corrections on: coolant, air temperature, manifold pressure and post-start. Barometric correction is off.
- At 14.5 psi, ignition runs from about 13 ° at 5000 RPM to 15–16 ° at 7000–8000 RPM.

## Worth acting on

The first three items concern protection; the rest are settings or learned values that don't add up.

| # | Finding | What the map or dash shows | Why it matters |
| --- | --- | --- | --- |
| 1 | Shift lights above the rev limit | Main RPM Limiter on, soft ignition cut at 7000 RPM warm (5500 cold, 6000 at 248 °F). The dash's shift lights start at 8200 RPM and run to 10000 | The limiter cuts before the first shift light can come on |
| 2 | No engine protection | Engine Protection off, and off in the wideband settings. The oil pressure minimum check (4.4 psi at 500 RPM up to 43.5 psi from 4000 RPM) and the coolant maximum (244 °F) are on, but every fault severity is None | Low oil pressure, overheating or a lean condition triggers nothing. NSP's P1165 warning on the wideband box reads "No engine protection will occur." |
| 3 | No boost control or overboost cut | Boost Control off; Overboost Cut off, though set to cut fuel above 21.8 psi | Boost is set by the wastegate alone, and nothing on this map acts on overboost |
| 4 | Base Fuel stops at 14.5 psi | Base Fuel's load axis ends at 14.5 psi; ignition runs to 31.9 psi and target lambda to 29.0 | Above 14.5 psi the fuel table has no cells of its own. What the ECU does beyond the last column was not checked |
| 5 | Large learned O2 trims | O2 long-term trim is on and has learned: up to -13.2 % at 6000 RPM and 14.5 psi, -9.9 % at 5000 RPM, and -23.8 % at 1000 RPM and -8.7 psi | The base fuel table runs richer than target in those cells, and the trims hold it there. O2 control works with ±25 % authority and no throttle or boost limit |
| 6 | Idle trims and base output | Idle long-term trim has learned +46.9 % at 140 °F and -32.8 % at 176 °F. Base output drops to 0 % at 203 and 212 °F. The idle target table uses vehicle speed as an axis, and vehicle speed is off | Idle is being held by learned trims rather than its base table |
| 7 | No lambda in the ECU log | Internal datalog: starts at throttle above 50 %, 7 channels at 20 Hz, no lambda | Lambda is only on the dash |
| 8 | Dash warnings | The dash's only alarms are two coolant-temperature indicators, Run and Warmup | Nothing on the dash warns of low oil pressure, overheating, lean running or low battery |

## What to check at the car

One check per finding above, in the same order; tick each off as it is settled.

- [ ] Decide where the shift lights should sit, given the 7000 RPM limit, or confirm the limit.
- [ ] Decide on engine protection for low oil pressure, overheating and lean running, with fault severities above None.
- [ ] Decide whether to run boost control or overboost cut, and confirm the wastegate setting.
- [ ] Confirm how much boost the car makes, and extend Base Fuel if it goes past 14.5 psi.
- [ ] Fold the learned O2 trims into Base Fuel, or confirm they should stay.
- [ ] Look at the idle trims and the hot end of the idle base output.
- [ ] Add lambda to the ECU's internal log, or rely on the dash log.
- [ ] Set dash alarms for oil pressure, coolant temperature, lambda and battery.

## Dash (AiM)

- The Strada reads a custom Haltech CAN stream at 1 Mbit/s with 11 channels. Checked against Haltech's broadcast spec, 10 of the 11 match. Outside air temperature is scaled differently from the spec's kelvin-to-°F conversion; a CAN bus log would settle which is right.
- The dash also sends four frames of its own (0x600–0x603) at 100 Hz on its first CAN output; the second output is set up but sends nothing.
- Three display pages show RPM, wideband, oil pressure, coolant, boost and GPS speed among others.

## Smaller points

- Flat shift is on: timed, fuel cut and ignition retard on upshifts above 4000 RPM and 75 % throttle, with the retard itself set to 0 °. Gear detection is off.
- Decel fuel cut is on.
- The Reverse Switch carries NSP's red error marker: its Input Mode matches no valid option. The function is off.
- Functions that are off still hold leftovers: Boost Control's wiring names DPO 1 (pin A18), and the lambda fuel composition correction holds up to -0.03.
- Vehicle speed: the F4 list shows the drive-train sensor enabled, but the Vehicle Speed page itself is off and no input is wired.
- The Haltech CAN port is on the main connectors and OBDII is off; the FP Miata, also on this site, is the reverse.
- 27 of the 33 tables this map shares with the FP Miata's Elite 1000 map are cell-for-cell identical to it, most likely Haltech defaults in both.

## Coverage and open items

Every page NSP's tree shows has been read, plus every hidden page the F4 search turns up (boost, EVAP, launch, thermo fans and others).

- **Map cross-check:** 50 tables are placed in the map file and match NSP cell for cell. 28 could not be pinned down, mostly because their values are constant or all zero.
- **Pinout:** taken from Haltech's Elite 750 quick-start guide; the wire colours apply as stated by the owner (Haltech wiring), not as checked.

Open questions:

- Is this the map the car runs now, and when was it flashed?
- Is the dash config from June 2024 the one on the dash now?
- What are the engine, turbo, injector and wastegate details beyond what the map states?
