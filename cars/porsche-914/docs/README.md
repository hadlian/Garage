# docs/

Analysis and findings.

| File | What it covers |
|---|---|
| [`01-dash-log-2026-10-26.md`](01-dash-log-2026-10-26.md) | What the 26 Oct 2026 dash log settles: the committed dash configuration is the one in the car, and the ECU and dash agree on the CAN link. What it shows: the file is mostly 1,614 copies of its last three seconds; the ECU runs firmware 1.153, and its ignition matches neither committed tune; Lambda A read 1.8–2.4 (lean) while the dash's own sensor read about 0.74 (rich). Plus what the `.xrk` reader learned from this file. |
| [`02-whats-needed.md`](02-whats-needed.md) | Fifteen items, biggest first, and what each one settles: a current tune export, a lambda sensor check, confirming the dash model and its channel-to-pin mapping (the AiM sheets are in), the ECU label, three MTune screenshots, whether the dash's rev counter works, battery voltage at idle, the dash's placeholder CAN values, the lambda sensor type, MTune screens with the right tune loaded, the rich fuel map, three suspect dash sensors, and the ECU's coolant warning level. |
| [`03-tune-and-alarms.md`](03-tune-and-alarms.md) | Did the tune look right in the 26 Oct session, and did any alarm go off? Ignition matches the 1.153 tune, the timing trims are mostly the acceleration correction, not knock (knock control is off), closed loop is limited to ±5%, nothing hit a limit, the mixture ran rich, injector duty peaked at 88%. Every alarm evaluated against its source: battery and Trans_Cold would have fired through the opening idle, nothing else. The dash sends the ECU placeholder values for fuel pressure (8 kPa) and bank B lambda (0). The ECU's own warnings: RPM on for 28 s, lambda deviation almost throughout. The EPM08's outputs: all six "ok" all session, the trans pump and fan switching as their triggers say. Three sensors that do not look right. Every dash alarm depends on the dash's own RPM input, which is not logged. Plus the ECU's own error record from April 2025, which is clean. |
| `log-report-monticello-0154.html` | **Generated** by `analysis/log_report.py` from the 26 Oct 2026 dash log, against this car's limits in `tools/log_profile.json` - the levels its own dash alarms are set to. What the session contains, what it says, and which checks could not run. |
| `log-report-2025-04-27.html` | The same for the 27 Apr 2025 MaxxECU log, against the generic limits: an ECU log carries none of the sensors the dash alarms watch, and shares no car-specific channel name to be identified by. |


The two log reports are HTML rather than markdown because nothing writes them by
hand - they are built from the log, so they are regenerated from the machine
that holds the logs whenever a parser, a check or the profile moves under
them; logs never leave it.

Everything here renders to `html/`, one styled page per doc, built by
`render/docs.py`, with `html/index.html` as the entry point. The `.md` files
remain the source of truth.
