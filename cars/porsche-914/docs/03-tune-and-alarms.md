# Did the tune look right, and did any alarm go off?

Two logs: the dash's from 26 Oct 2026 (Monticello) and the ECU's own from
27 Apr 2025. Both are run data and stay local; this page records what was read
out of them. Where a check could not be made, it says so and why.

**A caution on durations.** The dash log's sample times do not hold up: they
give 600 samples to each of the first 21 minutes and 49,000 to the last one,
for a stream that runs at a steady ~47 Hz. Durations below are therefore given
as a share of the session's samples, with the seconds that share would be if
sampling was even.

## The tune

**Ignition did what the tune says.** At every logged rpm and throttle, the
ignition angle matches the tune's IgnAdv Table 1: median error 0.08°, within
0.15° on 84–89% of samples, against any of the three tunes held (their tables
are too close for the log to pick between them). The ECU trimmed timing by up
to 5° on about 15% of samples. Why is not read: the knock channels come back
empty from this file.

**Nothing reached a limit.** Peak 7,368 rpm against a rev limit of 7,500
(control range 200, from the 1.153 tune in the April 2025 log). Fuel cut and
ignition cut are 0 for the whole session. Coolant ran 73.6–97.2 °C and intake
air 26.7–34.8 °C; the ECU's error channel is 0 throughout.

**Mixture cannot be judged.** Lambda A sat at a flat 2.4 (see
[`01-dash-log-2026-10-26.md`](01-dash-log-2026-10-26.md)), and closed loop
added +5% fuel on 39% of full-throttle samples chasing it. The logged lambda
target comes back empty from this file, so it could not be set against the
tune's lambda table either.

**Injector duty is worth a look** — *probable*. It peaked at 88.1%, above 80%
on 91 samples and above 85% on 20, all between 6,600 and 7,370 rpm. That is
close to where an injector runs out of headroom. Some of it is the +5% the dead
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

**The log does not say which fired.** Fourteen of the fifteen alarm channels
come back with no samples. The fifteenth, EPM_Error, reads a constant 13,248 —
the same word the K8's unlit button LEDs carry, so a placeholder, not a state.
What can be done is to evaluate a condition from its source channels, and only
one alarm's sources are readable:

**Batt_Fan would have been on for the first stretch of the session** —
*probable*. The dash's own battery input read 11.46–12.5 V over the first 10%
of samples (about 2 minutes if evenly spaced) with the engine near 1,350 rpm,
and the ECU's battery channel agrees: 11.27 V minimum, 11.81 V median. Once
driving it ran at about 13.6 V. Below 12.5 V at that idle speed reads as the
charging system not keeping up at idle; it recovers as soon as the revs rise.
The oil pressure, fuel pressure and oil and transmission temperature alarms
cannot be evaluated: their sensors are on expansion modules whose data the
reader does not decode yet.

**Every alarm depends on the dash's own RPM input** — *not established*. The
"RPM" in these conditions is channel id 15, the MXP's RPM input on pin 15 of
the 37-pin connector, not the ECU's rpm, which arrives over CAN. That channel
is not in the 26 Oct log. The rev counter on display pages 2 and 3 and the shift
lights use the same input. If the rev counter works, the input is live and the
alarms arm as intended. If it does not, every alarm gated on "RPM > 500" can
never fire, and Oil_Filter_Cold, gated on RPM < 500, lights whenever the
filter is under 140 °F. See [`02-whats-needed.md`](02-whats-needed.md).

**What switches the EPM08's outputs.** The keypad does most of it. The
coils, LCU and injector outputs are triggered by `IGN == S1`: button 1 on the
**K8 keypad** (serial 1900122), named "IGN". The fuel pump is triggered by the
EPM08's own FP_Trigger input. Wipers 1 and 2 are set never-on, which is why
neither is in the 26 Oct log. The page showed all three of the keypad's
outputs as `FP Trigger == S1` until 27 Oct 2026: the EPM08's input and the
K8's button share a channel id and input number, and the reader ignored the
module serial that tells them apart. That is fixed in `parsers/aim_zconf.py`.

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
