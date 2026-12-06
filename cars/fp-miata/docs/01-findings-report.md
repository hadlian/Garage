# FP Miata: findings report

As of 6 Dec 2026. A working draft that will be polished; the findings come from
the NSP and AiM reads recorded in `cars/fp-miata/source/` and checked by
`parsers/test_haltech_nsp.py` and `parsers/test_haltech_map_xml.py`.

## Summary

The FP Miata races in SCCA F Production on a Haltech Elite 1000 ECU, with an AiM Solo 2 DL logger and a SmartyCam camera.

This map reads as close to Haltech's base map, with almost every control and safety function switched off. Its description is still Haltech's "Elite 1000 Default Map", the vehicle name and VIN are blank, and every learned trim (O2, idle, knock) is zero.

- **Off:** rev limiter, engine protection, idle control, fuel pump control, knock control, closed-loop O2 control and all four thermo fans.
- **Defaults:** 27 of the 33 tables that also exist on the Maserati's Elite 750 map (another car on this site) are cell-for-cell identical to it, most likely Haltech defaults in both.
- **Not established:** whether this is the map the car runs now, or when it was flashed.

## Sources

Three files, all read without changing them; the map's hash was checked before and after every session.

The car runs in SCCA's F Production class (FP), which is what "F Prod" in the file names refers to.

| File | What it is | How it was read |
| --- | --- | --- |
| F Prod Miata.e1000-3-01-2.nexmap | Haltech Elite 1000 map, firmware 3.01.2 | Every page in Haltech NSP 1.48, including hidden pages of functions that are off; tables copied out of NSP |
| F Prod Car 01 01.zconfig | AiM Solo 2 DL logger config (modified 5 Aug 2024) | Parsed directly |
| F Prod Car.zconfig | AiM SmartyCam GP HD 2.2 camera config (modified 27 Jul 2023) | Parsed directly |

37 of the 50 tables copied out of NSP were also matched cell for cell against the map file itself, using a temporary decrypted copy that was deleted afterwards.

## How the engine is set up

Fuel and ignition both run on throttle position (alpha-N), with no manifold-pressure or barometric fuel correction.

| Area | Setting |
| --- | --- |
| Engine | 2.0 L, 4 cylinders, firing order 1-3-4-2 |
| Trigger | Generic full-cycle sync, Hall sensors on both, TDC 70° |
| Injection | Sequential, timed to end of injection; 3.80 gal/hr injectors (about 240 cc/min), high impedance |
| Fuel pressure | 43.5 psi base, referenced to manifold pressure |
| Ignition | Direct fire, constant charge |
| Fuel load | Throttle position; Base Fuel in gal/hr, 19 RPM × 21 load points |
| Ignition load | Throttle position; 19 × 20 |
| Lambda | Wideband over CAN (Single Wideband Box); O2 control and lambda corrections off |
| Drivetrain | Manual, rear-wheel drive, six-speed; gear detection off |

- 11 of Base Fuel's 21 load columns sit past 100 % throttle (the axis runs 1.3–301.3 %), so they can never be reached.
- Only the intake-air-temperature correction responds to air density; nothing compensates for altitude.
- With O2 control off, fuelling is open loop only.

## Worth acting on

The first two items leave the engine with no rev limit and no protection on this map; the rest are wiring or settings that don't add up.

| # | Finding | What the map shows | Why it matters |
| --- | --- | --- | --- |
| 1 | No rev limiter | Main RPM Limiter off; its tables hold 5500 RPM cold up to 7000 RPM warm | Nothing on this map stops over-rev. The AiM shift lights run 7000–8100 RPM |
| 2 | No engine protection | Off on its own page and in the wideband settings; every sensor fault severity is None | Low oil pressure or a lean condition triggers nothing, even though the oil pressure minimum check is enabled |
| 3 | No fuel pump control | Fuel Pump off, yet its page still holds the relay output on DPO 5 (pin A24) | The pump must be powered some other way; worth confirming how |
| 4 | Knock sensor wired, knock control off | KNOCK 1 assigned at pin B21; detection and control off; learned trims zero | The sensor does nothing until the function is enabled and set up |
| 5 | No idle valve | Idle Control off, nothing wired to it; its long-term trim switch is still on | Idle speed comes from the throttle stop |
| 6 | No ECU fan control | Thermo fans 1–4 off, none wired; fan 1 would switch on at 185 °F but its duty table starts at 194 °F | Fans are controlled elsewhere; if turned on, fan 1's table needs a look |
| 7 | CAN port setting | Haltech CAN port None, OBDII on the main connectors (the Maserati is the reverse), yet the wideband box, I/O expander and tyre sensors are CAN devices | Unexplained; WBC-1 and the I/O expander are off but alert at Level 1 (NSP's U1828 and P1165 warnings) |
| 8 | No lambda in the ECU log | Internal datalog: starts at throttle above 50 %, 8 channels at 20 Hz | Lambda is only on the AiM logger |

## What to check at the car

One check per finding above, in the same order; tick each off as it is settled.

- [ ] Decide on a rev limit: enable the Main RPM Limiter, or confirm another limit is in place.
- [ ] Decide on engine protection for low oil pressure and lean running, with fault severities above None.
- [ ] Confirm how the fuel pump is powered, then use or clear the DPO 5 assignment.
- [ ] Decide whether to run knock control on the wired KNOCK 1 sensor.
- [ ] Confirm how the radiator fans are switched.
- [ ] Find which port the CAN devices sit on, and match the Haltech CAN port setting to it.
- [ ] Add lambda to the ECU's internal log, or rely on the AiM log.
- [ ] Set AiM alarms for oil pressure, coolant temperature, lambda and battery.

## Dash (AiM)

Neither AiM config sets any alarm: not oil pressure, coolant, lambda or battery.

- The two configs belong to two devices, a Solo 2 DL logger and a SmartyCam camera, both reading the same custom Haltech CAN stream (1 Mbit/s).
- The wideband channel is labelled A/F but scaled as lambda.
- The camera overlay takes several readings from unlikely channels: water and oil temperature from EGT, brake and throttle from manifold pressure, steering from ignition angle.
- Logging starts at RPM above 3000 and GPS speed above 50 mph.
- All 11 ECU signals that could be checked against Haltech's broadcast spec match. EGT, oil temperature, gear oil, steering, tyres and the brake/analog frames could not be checked.

## Smaller points

- Decel fuel cut is on, with the same settings as the Maserati's.
- Every Electrical, Transmission, Vehicle Function and Generic function is off.
- Tyre monitoring (TMS-4) is on at 36 psi front and rear, with only the air-leak and low-battery alerts enabled.
- The vehicle speed sensor is off, but its page still holds pin B8, and the idle target table uses vehicle speed as an axis.
- 17 of the 25 tables on hidden pages match the Maserati's cell for cell. The idle long-term trim differs: zero here, learned values on the Maserati.

## Coverage and open items

Every page NSP's tree shows has been read, plus the hidden pages for the limiters, fuel pump, idle control, knock and thermo fans.

- **Not opened:** Boost, EVAP, Launch, Nitrous, Water Injection Advanced and the hidden Generics pages.
- **Map cross-check:** 37 tables are placed in the map file and match NSP cell for cell. 13 could not be pinned down, mostly because their values are all zero or appear in several places.
- **No pinout sheet:** there is no Elite 1000 pinout on file, so pins come from NSP's IO Report.

Open questions:

- Is this the map the car runs now, and when was it flashed?
- Which AiM configs are on the devices now?
- What are the engine, injector and harness details beyond what the map states?
