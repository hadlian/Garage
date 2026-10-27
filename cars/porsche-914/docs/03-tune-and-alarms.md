# Did the tune look right, and did any alarm go off?

Two logs: the dash's from 26 Oct 2026 (Monticello) and the ECU's own from
27 Apr 2025. Both are run data and stay local; this page records what was read
out of them. Where a check could not be made, it says so and why.

The dash log is the session alone: 42–1,358 s, an out-lap and three laps. The
file also carries 1,614 copies of its last three seconds, which the reader now
drops; see [`01-dash-log-2026-10-26.md`](01-dash-log-2026-10-26.md). Figures
first written on this page were counted with those copies, and every one below
has been recomputed without them.

## The tune

**Ignition did what the 1.153 tune says.** Above 2,000 rpm the logged ignition
angle matches the IgnAdv Table 1 of the tune embedded in the April 2025 ECU log
to 0.06° median, within 0.15° on 82% of samples. Against the two committed tunes
it is 0.31° and 46%, so the car is not running either of them.

**The timing trims are not knock.** The ECU pulled up to 5° on 10.5% of
samples. Knock control is switched off in the 1.153 tune (`KnockCtrl Enable`
and `KnockCtrl Retard Enable` are both 0), and the knock CAN frame never
reached the dash. Some other ignition correction is doing it; which one is not
read.

**Nothing reached a limit.** Peak 7,368 rpm against a rev limit of 7,500
(control range 200, from the 1.153 tune). Fuel cut and ignition cut are 0 for
the whole session. Coolant ran 73.6–97.2 °C and intake air 26.7–34.8 °C; the
ECU's error channel is 0 throughout.

**The mixture was rich, and the ECU thought it was lean** — *probable*. The
ECU's Lambda A read 1.8–2.4 above 2,000 rpm and never below 1.68, and closed
loop added +5% fuel on 30% of those samples, 39% at full throttle. The dash's
own LambdaCAN read about 0.74 over the same range: 0.73 at idle, 0.74 from 3,000
rpm up, at its 0.65 minimum on 15% of samples above 5,000 rpm. The ECU's target
in April 2025 was about 0.87. Details in
[`01-dash-log-2026-10-26.md`](01-dash-log-2026-10-26.md). The logged lambda
target is missing from this file because its CAN frame (0x527) never arrived.

**Injector duty is worth a look** — *probable*. It peaked at 88.1%, above 80%
on 91 samples and above 85% on 20, all between 6,600 and 7,370 rpm. That is
close to where an injector runs out of headroom. Some of it is the +5% the bad
lambda reading was adding, so it may fall once the sensor is fixed. This reads
the dash's `FuelDut` channel as a plain percentage, which has not been checked
against MTune.

## The dash's alarms

The configuration sets 16: thirteen LED alarms and three text messages. One
LED alarm (`Batt_Fan`) is listed twice. Thresholds as the reader decodes them:

| Alarm | Condition |
|---|---|
| Batt_Fan | RPM > 500 and Ext Battery < 12.5 V, held 2 s |
| Oil_Press_Low | (RPM > 500 and oil pressure < 10 psi) or (RPM > 3,000 and < 30 psi) |
| Low_Fuel_Press | RPM > 500 and fuel pressure < 45 psi |
| Oil_Filter_Hot / Warm / Cold | RPM > 500 and filter > 295 °F / > 275 °F; RPM **<** 500 and < 140 °F |
| Oil_Tank_Hot / Warm / Cold | RPM > 500 and tank > 255 °F / > 240 °F / < 140 °F |
| Trans_Hot / Warm / Cold | RPM > 500 and trans > 205 °F / > 200 °F / < 125 °F |
| EPM_Error | RPM > 500 and the EPM08's SV_Error is not in its first state (the formula's last operator is not decoded, so probable) |
| Text: Oil filter warm, Oil tank warm, Trans warm | the same conditions as the LED alarms of those names |

**The log does not record which fired**: the alarm status channels carry no
readable state. What it does carry is every alarm's source channel, so each
condition was evaluated against the values it watches, with the ECU's rpm
standing in for the dash's own (see below):

| Alarm | Would it have fired? | What its source read |
|---|---|---|
| Batt_Fan | **yes, 42–657 s** — the whole opening idle, about 10 minutes | dash battery 11.46–12.5 V (median 11.68) at about 1,350 rpm; the ECU's own battery channel agrees, 11.27 V minimum. About 13.3 V once driving. |
| Trans_Cold | **yes, 43–693 s**, until the gearbox passed 125 °F | transmission 48.4–66.1 °C |
| Oil_Press_Low | no | oil pressure 2.0 bar at idle, 5.1 bar above 5,000 rpm, never below 3.37 bar above 3,000 rpm |
| Low_Fuel_Press | no | fuel pressure 3.24–3.98 bar (47–58 psi) |
| Oil_Tank_Hot / Warm / Cold | no | oil tank 66.6–88.9 °C |
| Trans_Hot / Warm | no | transmission never above 66.1 °C |
| Oil_Filter_* | no — but see the sensor below | filter 20.8–29.2 °C all session |
| EPM_Error | not evaluated | the EPM08's status channels are framed but not decoded |

The battery result reads as the charging system not keeping up at idle with
the fans and pumps running - the EPM08's outputs drew 10.5–36.4 A over the
session - and the voltage recovers as soon as the revs rise.

**Every alarm depends on the dash's own RPM input** — *not established*. The
"RPM" in these conditions is channel id 15, the MXP's RPM input on pin 15 of
the 37-pin connector, not the ECU's rpm, which arrives over CAN. That channel
is not in the 26 Oct log. The rev counter on display pages 2 and 3 and the shift
lights use the same input. If the rev counter works, the input is live and the
alarms arm as the table above says. If it does not, every alarm gated on
"RPM > 500" can never fire, and Oil_Filter_Cold, gated on RPM < 500, lights
whenever the filter is under 140 °F. See [`02-whats-needed.md`](02-whats-needed.md).

## Sensors that do not look right

These are readings, not faults found on the car:

- **Oil filter temperature, 20.8–29.2 °C all session**, while the oil tank ran
  66.6–88.9 °C. A filter cooler than the tank by 40 °C on track reads as a
  sensor that is not measuring the filter. Every oil-filter alarm depends on it.
- **RR_Inside is flat at −13.2** for the whole session — a channel with nothing
  behind it, or a dead sensor.
- **Track_Temp reads −24.5 to −3.3 °C** (median −9.4) on a day the intake air
  was 27–35 °C.

## What switches the EPM08's outputs

The keypad does most of it. The coils, LCU and injector outputs are triggered
by `IGN == S1`: button 1 on the **K8 keypad** (serial 1900122), named "IGN".
The fuel pump is triggered by the EPM08's own FP_Trigger input. Wipers 1 and 2
are set never-on, which is why neither is in the 26 Oct log. The page showed
all three of the keypad's outputs as `FP Trigger == S1` until 27 Oct 2026: the
EPM08's input and the K8's button share a channel id and input number, and the
reader ignored the module serial that tells them apart. That is fixed in
`parsers/aim_zconf.py`.

## The ECU's own errors (27 Apr 2025 log)

- **Error code count 0** and **ignition cut never**, across all 21,566 rows.
- **Three trigger sync losses, all with the engine stopped.** The lost-sync
  count steps 0 → 3 between 693.6 s and 697.4 s, with rpm at 0 on every row
  that is out of sync. That is the engine stopping or restarting, not a fault
  while running.
- **23 fuel cuts, all on overrun.** 3,532–4,850 rpm with the throttle closed on
  98% of the cut rows; the two exceptions are the row the throttle reopens on.

The 26 Oct dash log carries the same ECU channels over CAN: error 0, fuel cut
0, ignition cut 0 throughout.
