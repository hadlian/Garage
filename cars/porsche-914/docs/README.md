# docs/

Analysis and findings.

| File | What it covers |
|---|---|
| [`01-dash-log-2026-10-26.md`](01-dash-log-2026-10-26.md) | What the 26 Oct 2026 dash log settles: the committed dash configuration is the one in the car, and the ECU and dash agree on the CAN link. What it shows: the file is mostly 1,614 copies of its last three seconds; the ECU runs firmware 1.153, and its ignition matches neither committed tune; Lambda A read 1.8–2.4 (lean) while the dash's own sensor read about 0.74 (rich). Plus what the `.xrk` reader learned from this file. |
| [`02-whats-needed.md`](02-whats-needed.md) | Fifteen items, biggest first, and what each one settles: a current tune export, a lambda sensor check, confirming the dash model and its channel-to-pin mapping (the AiM sheets are in), the ECU label, three MTune screenshots, whether the dash's rev counter works, battery voltage at idle, the dash's placeholder CAN values, the lambda sensor type, MTune screens with the right tune loaded, the rich fuel map, three suspect dash sensors, and the ECU's coolant warning level. |
| [`03-tune-and-alarms.md`](03-tune-and-alarms.md) | Did the tune look right in the 26 Oct session, and did any alarm go off? Ignition matches the 1.153 tune, the timing trims are mostly the acceleration correction, not knock (knock control is off), closed loop is limited to ±5%, nothing hit a limit, the mixture ran rich, injector duty peaked at 88%. Every alarm evaluated against its source: battery and Trans_Cold would have fired through the opening idle, nothing else. The dash sends the ECU placeholder values for fuel pressure (8 kPa) and bank B lambda (0). The ECU's own warnings: RPM on for 28 s, lambda deviation almost throughout. The EPM08's outputs: all six "ok" all session, the trans pump and fan switching as their triggers say. Three sensors that do not look right. Every dash alarm depends on the dash's own RPM input, which is not logged. Plus the ECU's own error record from April 2025, which is clean. |

Everything here renders to `html/`, one styled page per doc, built by
`render/docs.py`, with `html/index.html` as the entry point. The `.md` files
remain the source of truth.
