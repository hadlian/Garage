# docs/

Analysis and findings.

| File | What it covers |
|---|---|
| [`01-dash-log-2026-10-26.md`](01-dash-log-2026-10-26.md) | What the 26 Oct 2026 dash log settles: the committed dash configuration is the one in the car, and the ECU and dash agree on the CAN link. What it shows: the ECU runs firmware 1.153, newer than either committed tune, and Lambda A read a flat 2.4 for most of the session. Plus the gaps in the `.xrk` reader that this file exposed. |
| [`02-whats-needed.md`](02-whats-needed.md) | Nine items, biggest first, and what each one settles: a current tune export, a lambda sensor check, confirming the dash model and its channel-to-pin mapping (the AiM sheets are in), the ECU label, three MTune screenshots, whether the dash's rev counter works, and battery voltage at idle. |
| [`03-tune-and-alarms.md`](03-tune-and-alarms.md) | Did the tune look right in the 26 Oct session, and did any alarm go off? Ignition matches the tune and nothing hit a limit; mixture cannot be judged; injector duty peaked at 88%. The battery alarm's condition held through the opening idle. Every dash alarm depends on the dash's own RPM input, which is not logged. Plus the ECU's own error record from April 2025, which is clean. |

Everything here renders to `html/`, one styled page per doc, built by
`render/docs.py`, with `html/index.html` as the entry point. The `.md` files
remain the source of truth.
