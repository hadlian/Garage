# AiM configuration audit — RMOD 10 21 2026 

`M3 PDM32 2026-10-22.zconf2` · PDM32 · 574 channels · last transmitted 22 Oct 2026 · generated 23 Oct 2026

Produced by `tools/aim_audit.py` straight from the archive in `source/`. Findings describe the configuration file, not the car — a fault here is only on the car if this config is what was flashed.

## Completeness

| Area | Score | |
|---|---:|---|
| Power outputs | 77% | 20/26 enabled outputs have a decodable trigger |
| Alarm coverage | 70% | 7/10 of the recommended set exists |
| Driver display | 73% | 40 bound fields on 3 page(s); 6 recommended measurement(s) shown nowhere |
| Keypad | 100% | 9/9 named buttons drive something |
| SmartyCam feed | 71% | 22/31 overlay functions mapped |
| Shift lights | 100% | ENGINE RPM |

## Findings

### CRIT — Output 29 "Headlights" can never switch on

Enabled at 20 A but its trigger is the constant 0 (c0;), and nothing else drives it.

**Fix:** Bind a trigger, or disable the output so it stops reading as live.

### CRIT — No shift light ever lights below the rev limit

First LED is at 8200 rpm; the profile puts the limit at 7000 rpm. The whole sequence sits above what the engine turns.

**Fix:** Rescale the sequence — a usual spread is 6160–7000 rpm.

### WARN — Config has been edited since it was last sent to the device

Last modified 23 Oct 2026, last transmitted 22 Oct 2026. What is in this file is not what is running.

**Fix:** Transmit in RaceStudio, or treat the device as the master record.

### WARN — 5 output(s) are permanently on

16 Can2 AccPo (10 A), 17 Bk Tail (15 A), 19 transponde (10 A), 23 alternator (10 A), 25 Caveman Sw (15 A). Each is triggered by the constant 1, so it is live whenever the PDM has battery — ignition off, car parked, trailer.

**Fix:** Correct for a true always-on circuit; a parasitic drain otherwise. Decide per circuit and move the rest onto the ignition feed.

### WARN — 7 motor/solenoid output(s) not flagged as inductive

7 WiperHS, 8 WipeLS, 13 Rad Fan1, 14 Rad Fan2, 15 WiperPark, 18 Cabin Fan, 28 EPS1. Motors, pumps, fans and solenoids kick back when switched off; without the flag the PDM does not clamp the transient, and the spike goes onto a rail shared with the ECU.

**Fix:** Tick 'inductive load' on each in RaceStudio.

### WARN — Warning icon "High_Beam" may watch the wrong channel

It is driven by Cabin Fan — state selector: Cabin Fan == OFF. Nothing in the source name relates to what the warning is called.

**Fix:** Confirm the binding, or rename the warning to match what it watches.

### WARN — 4 display field(s) show channels no hardware supplies

Tire Pressure 1, Tire Pressure 2, Tire Pressure 3, Tire Pressure 4 — this configuration declares no expansions, and those channels come from an AiM TPMS receiver. The fields render empty.

**Fix:** Fit an AiM TPMS receiver, or put a channel the car actually has in those positions. Empty fields on a driver page are worse than no field: they read as a failed sensor.

### INFO — CAN Output2 KeyPad_20230405_130416: 120 Ω termination is off in the config

1000 kbit/s. Correct only if the bus is terminated at both ends by other devices.

**Fix:** Confirm against the physical bus — a bus terminated at one end passes on the bench and fails hot.

### INFO — SmartyCam overlay: 22 of 31 functions mapped

9 overlay slots have no channel behind them.

**Fix:** Map the ones you review video for; leave the rest.

## Power outputs

| # | Load | Limit | Protection | Trigger |
|---:|---|---:|---|---|
| 1 | CMPSR PMP | 35 A | ind | Power == ON |
| 2 | HBPO2 | 35 A | — | _disabled_ |
| 3 | LowPO5 | 10 A | — | _disabled_ |
| 4 | LowPO6 | 10 A | — | _disabled_ |
| 5 | Ign On2 | 15 A | — | Power == ON |
| 6 | Ign On 1 | 15 A | — | Power == ON |
| 7 | WiperHS | 10 A | — | Wiper == S2 |
| 8 | WipeLS | 10 A | — | Wiper == ON |
| 9 | LIFT PUMP 2 | 15 A | inrush | (ENGINE RPM > 50 rpm OR Fuel Pump == ON) OR surge tank switc > 1300 mV |
| 10 | LIFT PUMP | 15 A | inrush | (ENGINE RPM > 50 rpm OR Fuel Pump == ON) OR surge tank switc > 1300 mV |
| 11 | LowPO4 | 10 A | — | _disabled_ |
| 12 | Defrost | 10 A | — | Defroster == ON |
| 13 | Rad Fan1 | 15 A | inrush | latched — ON when WATER TEMP > 195 F OR Rad Fan == ON; OFF when WATER TEMP < 185 F AND Rad Fan == OFF |
| 14 | Rad Fan2 | 15 A | — | latched — ON when WATER TEMP > 195 F OR Rad Fan == ON; OFF when WATER TEMP < 185 F AND Rad Fan == OFF |
| 15 | WiperPark | 10 A | — | Wiper == OFF |
| 16 | Can2 AccPo | 10 A | — | always ON (constant 1) |
| 17 | Bk Tail | 15 A | — | always ON (constant 1) |
| 18 | Cabin Fan | 15 A | — | Cabin Air == ON |
| 19 | transponde | 10 A | — | always ON (constant 1) |
| 20 | LowPO9 | 10 A | — | _disabled_ |
| 21 | FUEL PUMP 1 | 15 A | inrush | ENGINE RPM > 31 rpm OR Fuel Pump == ON |
| 22 | FUEL PUMP 2 | 15 A | inrush | ENGINE RPM > 50 rpm OR Fuel Pump == ON |
| 23 | alternator | 10 A | — | always ON (constant 1) |
| 24 | EPSTrigger | 10 A | — | Power Steering == ON |
| 25 | Caveman Sw | 15 A | — | always ON (constant 1) |
| 26 | MidP11 | 15 A | — | _disabled_ |
| 27 | EPS2 | 20 A | ind | Power Steering == ON |
| 28 | EPS1 | 20 A | — | Power Steering == ON |
| 29 | Headlights | 20 A | ind | never ON (constant 0) |
| 30 | Starter | 20 A | ind | Start == ON |
| 31 | PCM12Vpwr2 | 35 A | ind | Power == ON |
| 32 | PCM 12VPWR | 35 A | — | Power == ON |

## Alarms as configured

| | Kind | Label | Priority | Condition |
|---|---|---|---:|---|
| on | text message | COOLANT TEMP HIGH | 6 | WATER TEMP > 212 F |
| on | text message | LOW  OIL PRESSURE | 5 | OIL PRESS < 15 psi AND ENGINE RPM > 1000 rpm |
| on | text message | BATTERY VOLTAGE LOW | 4 | BATTERY VOLT < 12.8 V AND ENGINE RPM > 2000 rpm |
| on | text message | OIL TEMP HOT | 3 | OIL TEMP > 250.0 F AND ENGINE RPM > 1000 rpm |
| on | text message | LOW FUEL PRESSURE | 2 | ENGINE RPM > 2500 rpm AND FUEL PRESS < 50.00 psi |
| on | text message | LOW FUEL LEVEL | 1 | FUEL LEVEL < 15 % AND SPEED > 25.0 mph |
| on | warning icon | Battery_Voltage | 1 | state selector: Ext Battery > 11.8 V |
| on | warning icon | High_Beam | 1 | state selector: Cabin Fan == OFF |
| on | warning icon | Oil_Pressure | 1 | state selector: OIL PRESS > 0.689474 |
| on | warning icon | Water_Temperature | 1 | state selector: WATER TEMP < 104 |
| on | warning icon | Wiper | 1 | state selector: WiperHS == OFF |
| off | warning icon | Ico_1 | 1 | state selector: CMPSR PMPCurrent > 1.0 A |
| off | warning icon | Ico_2 | 1 | state selector: FUEL PRESS < 2.000 psi |
| off | warning icon | Ico_3 | 1 | state selector: FUEL LEVEL < 10 % |
| off | warning icon | Ico_4 | 1 | state selector: surge tank switc > 1000 mV |
| off | warning icon | Ico_5 | 1 | c0;c0;g10139,42,1,0;c1;o40;c1;nop2;o61; |
| on | command | rear_camera | 3 | GEAR == 1 gear OR GEAR == R |
| on | command | Next_DisplayPage | 2 | NextDisplayPage == ON |

## Recommended alarms

| Status | Alarm | Source | Suggested trigger | Why |
|---|---|---|---|---|
| needs channel | PDM output tripped | output status channels enabled in the config | any output status == overcurrent, latched | The PDM already knows which circuit it shut down. Surfacing it turns 'the car died' into 'output 13 tripped at 14 A'. |
| needs channel | Air-shift supply pressure low | a pressure sensor on the shift air supply | Air P < 5 bar, latched | The car has a paddle shift and an AIR SHIFT COMP output. Losing bottle or accumulator pressure means the next upshift does not happen, and the driver should know before the corner rather than during it. |
| buildable | Lean under load | AFR | Lambda > 1.05 AND ECU THROTTLE > 70 %, 2 s delay, latched | A lean excursion at full throttle is the failure mode that follows every other fuel-system fault. Worth having even if the wideband is only there for tuning. |
| covered | Low oil pressure (RPM-gated) | OIL PRESS | Oil P < 1.0 bar AND RPM > 2000, 1 s delay, latched | The one alarm that saves an engine. Gate it on RPM so idle and cranking do not cry wolf; latch it so a momentary drop in a long corner is still there in the pits. |
| covered | Low fuel pressure | ECU FUEL P | Fuel P < 2.5 bar AND RPM > 2000, 1 s delay, latched | Catches a failing pump or a blocked filter before it leans the engine out under load. |
| covered | ECU communications lost | ENGINE RPM | RPM == 0 AND IGNITION == ON AND Ext Battery > 12 V, 3 s delay | If the ECU stream stops, every RPM-driven and temperature-driven output in this config silently reverts to its keypad fallback. That failure is invisible today. |
| covered | High coolant temperature | COOLANT PRESS | Water Temp > 105 °C, 3 s delay | Set it above the fan-on point so the fans get a chance to work before the driver is told anything. |
| covered | Charging fault / low battery | BATTERY VOLT | Ext Battery < 12.6 V AND RPM > 2000, 5 s delay, latched | With a PDM the whole car is downstream of this rail. A dead alternator shows here twenty minutes before anything else stops working. |
| covered | High oil temperature | OIL TEMP | Oil T > 130 °C, 5 s delay | Oil temperature climbs long after water on a track car and is the better indicator of whether the cooling package is actually sized. |
| covered | Low fuel level | FUEL LEVEL | Fuel Level < 10 %, 10 s delay | The PDM has an analog input already named Fuel_Level. Nothing is on it. |

## Recommended screens

### Driver — race

*the page that is up while the car is on track* — Everything the driver can act on in a braking zone and nothing else. Gear and RPM read without focus; the rest is peripheral vision, so it is there to be noticed, not read.

Fields: GEAR, RPM, Water Temp, Oil P, Ext Battery, Fuel Level, Lap Time, Predictive

Not displayed anywhere today: **Ext Battery**

### Driver — out lap / in lap

*pit lane, out lap, cool-down* — Temperatures and pressures that need to come up before the car is pushed, and the ones checked on the way back in. Different information from the race page, not a smaller version of it.

Fields: Water Temp, Oil T, Oil P, AFR / Lambda, Fuel Level, Speed

### Engineer — systems

*in the garage, engine running* — The electrical picture the PDM alone can give you: rail voltage, what each output is drawing, what has tripped. This is the page that turns an intermittent into a diagnosis.

Fields: Ext Battery, Status, Current, LoggerTemp

Not displayed anywhere today: **Ext Battery, Status, Current, LoggerTemp**

### Engineer — driveline

*shakedown and setup* — Shift quality and air supply for the paddle system, alongside the throttle trace. Only worth building once the air-shift pressure sensor exists.

Fields: GEAR, ECU THROTTLE, Air P / Shift P, RPM

Not displayed anywhere today: **Air P / Shift P**

## Display pages as configured

**Page 2** (1280x480) — ENGINE RPM [rpm], GEAR [gear], Tire Pressure 3 [psi], Tire Pressure 4 [psi], AFR [lambda], ECU THROTTLE [%], Tire Pressure 2 [psi], Tire Pressure 1 [psi], FUEL PRESS [psi], OIL TEMP [F], WATER TEMP [F], COOLANT PRESS [psi], FUEL LEVEL [%], OIL PRESS [psi], BATTERY VOLT [V], MAP [inHg], IAT [F], SPEED [mph], YawRate [deg/s], Latitude [deg], Sats Number [ ]

**Page 1** (1280x480) — ENGINE RPM [rpm], SPEED [mph], Best Time [ ], Predictive Time [ ], +- Ref Time [sec], Lap Time [ ], LAP [ ], FUEL PRESS [psi], Calculated Gear [#], ECU FUEL TIME [deg], ECU THROTTLE [%]

**Page 3** (1280x480) — SPEED [mph], LAP [ ], Best Time [ ], Predictive Time [ ], Lap Time [ ], ECU FUEL P [bar], GalMile [l/hkm], ECU THROTTLE [%]
