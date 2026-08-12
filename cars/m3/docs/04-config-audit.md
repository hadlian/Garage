# AiM configuration audit — M3 PDM32 

`M3 PDM32.zconf2` · PDM32 · 567 channels · last transmitted 25 Jul 2026 · generated 12 Aug 2026

Produced by `tools/aim_audit.py` straight from the archive in `source/`. Findings describe the configuration file, not the car — a fault here is only on the car if this config is what was flashed.

## Completeness

| Area | Score | |
|---|---:|---|
| Power outputs | 78% | 18/23 enabled outputs have a decodable trigger |
| Alarm coverage | 30% | 3/10 of the recommended set exists |
| Driver display | 50% | 40 bound fields on 3 page(s); 11 recommended measurement(s) shown nowhere |
| Keypad | 90% | 9/10 named buttons drive something |
| SmartyCam feed | 29% | 9/31 overlay functions mapped |
| Shift lights | 100% | RPM 01 |

## Findings

### CRIT — Output 29 "Headlights" can never switch on

Enabled at 20 A but its trigger is the constant 0 (c0;), and nothing else drives it.

**Fix:** Bind a trigger, or disable the output so it stops reading as live.

### CRIT — Output 31 "PCM12Vpwr2" switches on with ignition OFF

Trigger: IGNITION == OFF. Sister feeds AIR SHIFT COMP, Ign On2, Ign On 1, PCM 12VPWR use IGNITION == ON.

**Fix:** Set the trigger to IGNITION == ON unless this really is a key-out circuit.

### CRIT — Text message "ECU Voltage Low" measures the wrong quantity

It is driven by ECU IGN TIME, which is in deg, while the name says V/mV. Condition: ECU IGN TIME < 12000 deg.

**Fix:** Rebind to a V/mV channel. The threshold will be meaningless against the present source, so the warning is effectively stuck.

### CRIT — No shift light ever lights below the rev limit

First LED is at 8200 rpm; the profile puts the limit at 7000 rpm. The whole sequence sits above what the engine turns.

**Fix:** Rescale the sequence — a usual spread is 6160–7000 rpm.

### WARN — Config has been edited since it was last sent to the device

Last modified 01 Aug 2026, last transmitted 25 Jul 2026. What is in this file is not what is running.

**Fix:** Transmit in RaceStudio, or treat the device as the master record.

### WARN — 4 output(s) are permanently on

16 Can2 AccPo (10 A), 17 Bk Tail (15 A), 19 transponde (10 A), 25 Caveman Sw (15 A). Each is triggered by the constant 1, so it is live whenever the PDM has battery — ignition off, car parked, trailer.

**Fix:** Correct for a true always-on circuit; a parasitic drain otherwise. Decide per circuit and move the rest onto the ignition feed.

### WARN — 5 motor/solenoid output(s) not flagged as inductive

7 WiperHS, 8 WipeLS, 15 WiperPark, 18 Cabin Fan, 28 EPS1. Motors, pumps, fans and solenoids kick back when switched off; without the flag the PDM does not clamp the transient, and the spike goes onto a rail shared with the ECU.

**Fix:** Tick 'inductive load' on each in RaceStudio.

### WARN — Warning icon "High_Beam" may watch the wrong channel

It is driven by Cabin Fan — state selector: Cabin Fan == OFF. Nothing in the source name relates to what the warning is called.

**Fix:** Confirm the binding, or rename the warning to match what it watches.

### WARN — 4 display field(s) show channels no hardware supplies

Tire Pressure 1, Tire Pressure 2, Tire Pressure 3, Tire Pressure 4 — this configuration declares no expansions, and those channels come from an AiM TPMS receiver. The fields render empty.

**Fix:** Fit an AiM TPMS receiver, or put a channel the car actually has in those positions. Empty fields on a driver page are worse than no field: they read as a failed sensor.

### WARN — 3 alarmed measurement(s) appear on no display page

ECU V BATT, Oil P 01, Water Temp 01. The warning fires and the driver has no number to report, and no way to see whether it is drifting or recovering.

**Fix:** Put each on the page that is up when it would fire — the race page for anything that ends a lap early, the in/out-lap page for the rest.

### WARN — "Water Temp 01" drives an output but appears on no display page

Rad Fan1, Rad Fan2 switch on Water Temp 01, which arrives over the ECU CAN stream. It is on none of the 3 display pages, so if the stream stops or the ECU protocol does not match, the output silently stops working and the dash shows nothing about it.

**Fix:** Put Water Temp 01 on a page before relying on the automation — it is also how you bench-check that the ECU is really transmitting it.

### WARN — Keypad button "Compressor power" does nothing

The button is named, so the driver will expect it to work, but no output, alarm or command references it.

**Fix:** Wire it to an output, or clear the label.

### INFO — CAN Output2 KeyPad_20230405_130416: 120 Ω termination is off in the config

1000 kbit/s. Correct only if the bus is terminated at both ends by other devices.

**Fix:** Confirm against the physical bus — a bus terminated at one end passes on the bench and fails hot.

### INFO — SmartyCam overlay: 9 of 31 functions mapped

22 overlay slots have no channel behind them.

**Fix:** Map the ones you review video for; leave the rest.

## Power outputs

| # | Load | Limit | Protection | Trigger |
|---:|---|---:|---|---|
| 1 | AIR SHIFT COMP | 35 A | ind | Ext Battery > 12.0 V AND IGNITION == ON |
| 2 | HBPO2 | 35 A | — | _disabled_ |
| 3 | LowPO5 | 10 A | — | _disabled_ |
| 4 | LowPO6 | 10 A | — | _disabled_ |
| 5 | Ign On2 | 15 A | — | IGNITION == ON |
| 6 | Ign On 1 | 15 A | — | IGNITION == ON |
| 7 | WiperHS | 10 A | — | Wiper == S2 |
| 8 | WipeLS | 10 A | — | Wiper == ON |
| 9 | Fuel Pump2 | 15 A | ind inrush | RPM 01 > 50 rpm OR Fuel Pump == ON |
| 10 | Fuel Pump1 | 15 A | ind inrush | RPM 01 > 50 rpm OR Fuel Pump == ON |
| 11 | LowPO4 | 10 A | — | _disabled_ |
| 12 | Defrost | 10 A | — | Defroster == ON |
| 13 | Rad Fan1 | 15 A | ind inrush | latched — ON when Water Temp 01 > 195 F OR Rad Fan == ON; OFF when Water Temp 01 < 185 F AND Rad Fan == OFF |
| 14 | Rad Fan2 | 15 A | ind inrush | latched — ON when Water Temp 01 > 195 F OR Rad Fan == ON; OFF when Water Temp 01 < 185 F AND Rad Fan == OFF |
| 15 | WiperPark | 10 A | — | Wiper == OFF |
| 16 | Can2 AccPo | 10 A | — | always ON (constant 1) |
| 17 | Bk Tail | 15 A | — | always ON (constant 1) |
| 18 | Cabin Fan | 15 A | — | Cabin Air == ON |
| 19 | transponde | 10 A | — | always ON (constant 1) |
| 20 | LowPO9 | 10 A | — | _disabled_ |
| 21 | MidPO9 | 15 A | — | _disabled_ |
| 22 | MidP10 | 15 A | — | _disabled_ |
| 23 | alternator | 10 A | — | _disabled_ |
| 24 | EPSTrigger | 10 A | — | Power Steering == ON |
| 25 | Caveman Sw | 15 A | — | always ON (constant 1) |
| 26 | MidP11 | 15 A | — | _disabled_ |
| 27 | EPS2 | 20 A | ind | Power Steering == ON |
| 28 | EPS1 | 20 A | — | Power Steering == ON |
| 29 | Headlights | 20 A | ind | never ON (constant 0) |
| 30 | Starter | 20 A | ind | Start == ON |
| 31 | PCM12Vpwr2 | 35 A | — | IGNITION == OFF |
| 32 | PCM 12VPWR | 35 A | — | IGNITION == ON |

## Alarms as configured

| | Kind | Label | Priority | Condition |
|---|---|---|---:|---|
| on | text message | Water Temp | 4 | Water Temp 01 > 212 F |
| on | text message | LOW  OIL PRESSURE | 3 | Oil P 01 < 15 psi |
| on | text message | ECU Voltage Low | 2 | ECU IGN TIME < 12000 deg |
| on | text message | ALT OVER CHARGING | 1 | ECU V BATT > 15.0 V |
| on | warning icon | Battery_Voltage | 1 | state selector: Ext Battery > 12.0 V |
| on | warning icon | High_Beam | 1 | state selector: Cabin Fan == OFF |
| on | warning icon | Oil_Pressure | 1 | state selector: Oil P 01 > 0.689474 |
| on | warning icon | Water_Temperature | 1 | state selector: Water Temp 01 < 104 |
| on | warning icon | Wiper | 1 | state selector: WiperHS == OFF |
| on | command | rear_camera | 3 | RPM 01 > 500 rpm AND RPM 01 < 1500 |
| on | command | Next_DisplayPage | 2 | NextDisplayPage == ON |

## Recommended alarms

| Status | Alarm | Source | Suggested trigger | Why |
|---|---|---|---|---|
| needs channel | PDM output tripped | output status channels enabled in the config | any output status == overcurrent, latched | The PDM already knows which circuit it shut down. Surfacing it turns 'the car died' into 'output 13 tripped at 14 A'. |
| needs channel | Air-shift supply pressure low | a pressure sensor on the shift air supply | Air P < 5 bar, latched | The car has a paddle shift and an AIR SHIFT COMP output. Losing bottle or accumulator pressure means the next upshift does not happen, and the driver should know before the corner rather than during it. |
| needs channel | High oil temperature | oil temperature sensor | Oil T > 130 °C, 5 s delay | Oil temperature climbs long after water on a track car and is the better indicator of whether the cooling package is actually sized. |
| buildable | Low fuel pressure | ECU FUEL P | Fuel P < 2.5 bar AND RPM > 2000, 1 s delay, latched | Catches a failing pump or a blocked filter before it leans the engine out under load. |
| buildable | Lean under load | AFR | Lambda > 1.05 AND ECU THROTTLE > 70 %, 2 s delay, latched | A lean excursion at full throttle is the failure mode that follows every other fuel-system fault. Worth having even if the wideband is only there for tuning. |
| buildable | ECU communications lost | RPM 01 | RPM == 0 AND IGNITION == ON AND Ext Battery > 12 V, 3 s delay | If the ECU stream stops, every RPM-driven and temperature-driven output in this config silently reverts to its keypad fallback. That failure is invisible today. |
| buildable | Low fuel level | Fuel Level | Fuel Level < 10 %, 10 s delay | The PDM has an analog input already named Fuel_Level. Nothing is on it. |
| covered | Low oil pressure (RPM-gated) | Oil P 01 | Oil P < 1.0 bar AND RPM > 2000, 1 s delay, latched | The one alarm that saves an engine. Gate it on RPM so idle and cranking do not cry wolf; latch it so a momentary drop in a long corner is still there in the pits. |
| covered | High coolant temperature | Water Temp 01 | Water Temp > 105 °C, 3 s delay | Set it above the fan-on point so the fans get a chance to work before the driver is told anything. |
| covered | Charging fault / low battery | Battery Voltage | Ext Battery < 12.6 V AND RPM > 2000, 5 s delay, latched | With a PDM the whole car is downstream of this rail. A dead alternator shows here twenty minutes before anything else stops working. |

## Recommended screens

### Driver — race

*the page that is up while the car is on track* — Everything the driver can act on in a braking zone and nothing else. Gear and RPM read without focus; the rest is peripheral vision, so it is there to be noticed, not read.

Fields: GEAR, RPM, Water Temp, Oil P, Ext Battery, Fuel Level, Lap Time, Predictive

Not displayed anywhere today: **Water Temp, Oil P, Ext Battery**

### Driver — out lap / in lap

*pit lane, out lap, cool-down* — Temperatures and pressures that need to come up before the car is pushed, and the ones checked on the way back in. Different information from the race page, not a smaller version of it.

Fields: Water Temp, Oil T, Oil P, AFR / Lambda, Fuel Level, Speed

Not displayed anywhere today: **Water Temp, Oil T, Oil P**

### Engineer — systems

*in the garage, engine running* — The electrical picture the PDM alone can give you: rail voltage, what each output is drawing, what has tripped. This is the page that turns an intermittent into a diagnosis.

Fields: Ext Battery, Status, Current, LoggerTemp

Not displayed anywhere today: **Ext Battery, Status, Current, LoggerTemp**

### Engineer — driveline

*shakedown and setup* — Shift quality and air supply for the paddle system, alongside the throttle trace. Only worth building once the air-shift pressure sensor exists.

Fields: GEAR, ECU THROTTLE, Air P / Shift P, RPM

Not displayed anywhere today: **Air P / Shift P**

## Display pages as configured

**Page 2** (1280x480) — RPM 01 [rpm], ECU GEAR [gear], Tire Pressure 3 [psi], Tire Pressure 4 [psi], AFR [A/F], ECU THROTTLE [%], Tire Pressure 2 [psi], Tire Pressure 1 [psi], ECU FUEL P [bar], ECU FUEL TIME [deg], ECU IGN TIME [deg], Calculated Gear [#], Fuel Level [gal], ECU FUEL [l], Sensor Failure 6 [#], ECU CY1 KNK [%], ECU IAT [C], ECU CY2 KNK [%], ECU CY4 KNK [%], Latitude [deg], Sats Number [ ]

**Page 1** (1280x480) — RPM 01 [rpm], GPS Speed [mph], Best Time [ ], Predictive Time [ ], +- Ref Time [sec], Lap Time [ ], LAP [ ], ECU FUEL P [bar], ECU GEAR [gear], ECU FUEL TIME [deg], ECU THROTTLE [%]

**Page 3** (1280x480) — GPS Speed [mph], LAP [ ], Best Time [ ], Predictive Time [ ], Lap Time [ ], ECU FUEL P [bar], GalMile [l/hkm], ECU THROTTLE [%]
