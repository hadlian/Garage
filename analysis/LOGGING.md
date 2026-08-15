# What a log needs to carry

The channel list to hand to whoever configures the logger, in the order that
earns its keep. Every entry says what it unlocks in `analysis/`, because a
channel nobody analyses is just disk.

Two things matter as much as the list itself:

**Rate.** A check is only as good as its sample rate, and the failures a log
exists to catch are fast. Oil pressure at 1 Hz cannot see a 200 ms dip over a
kerb, and that dip is the whole reason to log it. The rates below are minimums,
not preferences — under them the check stops seeing the event and reports
nothing, which reads exactly like "fine".

**The log has to contain the condition.** An hour of idling says nothing about
lean-under-load. Wide-open-throttle pulls are what the power read is built from:
`analysis/tuning.py` needs sustained throttle with a real engine-speed gain, and
without one it refuses to draw a curve rather than inventing one.

Names are matched flexibly — `analysis/tuning.py` `ROLES` and
`analysis/log_inventory.py` `CAPABILITIES` carry the aliases, punctuation and
case are ignored (`Oil_Pressure`, `OilPressure` and `Oil Pressure` are one
channel), and a name nothing recognises is reported as unmatched rather than
silently skipped. If a logger insists on a name none of them know, add it there.

Air-fuel ratio is accepted where lambda is absent and divided by 14.7. That is
the petrol figure; **on E85 it is nearer 9.8 and every mixture number will read
far leaner than the engine is**. The report says so whenever it has done this.
Log lambda if the sensor can publish it and the question does not arise.

---

## Tier 1 — nothing works without these

| Channel | Rate | What it unlocks |
|---|---|---|
| Engine speed | 20 Hz | Anchors every other check. Both maps are binned on it. |
| **Manifold pressure** (or mass air flow) | 20 Hz | The load axis. Throttle position is accepted as a fallback and the report says so, because the same opening is a different load at different engine speeds. |
| Throttle position | 20 Hz | Finds the wide-open-throttle pulls the power read is built from. |

## Tier 2 — the mixture read, and the biggest gap in practice

| Channel | Rate | What it unlocks |
|---|---|---|
| **Lambda, per bank** | 20 Hz | How lean or rich, per RPM/load cell. Per cylinder is better; one sensor for a V or a split-plenum six averages away the thing you are looking for. |
| Lambda aim / target | 5 Hz | Judges mixture against the tune's own target instead of a generic one. |
| Closed-loop short-term trim, per bank | 5 Hz | A trim sitting at its clamp means the table underneath is wrong by more than the loop can absorb. |

## Tier 3 — what is being given up

| Channel | Rate | What it unlocks |
|---|---|---|
| Ignition timing, actual | 20 Hz | Retard against the best that engine speed saw across pulls. |
| Knock level or knock retard, per cylinder | 20 Hz | Why the timing went away, and on which cylinder. |
| Injector pulse width **and** duty cycle | 20 Hz | Whether the injectors are out of room. Above ~85% duty there is nothing left to give. |
| Fuel pressure | 20 Hz | A sag under load leans the mixture exactly when it can least afford it. 1 Hz will miss it. |

## Tier 4 — safety, and the context the rest is read against

| Channel | Rate | What it unlocks |
|---|---|---|
| **Oil pressure** | 20 Hz | The check that saves engines: pressure against engine speed. Slower rates miss transients. |
| Oil temperature | 1 Hz | Thermal window, and whether later runs are comparable to earlier ones. |
| Coolant temperature | 1 Hz | Same. |
| Intake air temperature | 5 Hz | Air density and heat-soak; a session that heats up will not repeat its own early runs. |
| Ambient air temperature | 1 Hz | Atmospheric correction. |
| Barometric pressure | 1 Hz | Same — and it is what makes two days comparable. |
| Battery voltage | 5 Hz | Sag under load, over-charging. |

## Tier 5 — per-cylinder truth

| Channel | Rate | What it unlocks |
|---|---|---|
| EGT, one probe per runner | 5 Hz | Cylinder balance. The spread between runners is a direct read on distribution, and one cylinder consistently high or low is a real finding no averaged channel can show. |

## Tier 6 — track context

| Channel | Rate | What it unlocks |
|---|---|---|
| GPS speed | 10 Hz | Ties engine behaviour to where on the circuit it happened. |
| GPS latitude / longitude | 10 Hz | The track map. |
| Gear | 5 Hz | Ratio sanity, and separates a traction problem from a power problem. |
| Wheel speed, all four | 20 Hz | A disagreeing corner, and wheelspin that would otherwise read as engine noise. |

## Worth logging if the ECU publishes it

| Channel | Why |
|---|---|
| **Engine torque** (the ECU's own model) | Better than any proxy derived from how fast the engine spun up: an answer at load that assumes nothing about mass or gearing. `tuning.py` prefers it when present and names the source in the report. |
| Redundant sensor pairs — throttle A/B, pedal main/tracking | Divergence is a failing sensor caught before it becomes a limp mode, and it needs no tune at all. |
| Fuel used / fuel level | Consumption per lap, and it makes a lean condition legible as a supply problem. |

---

## Measured against the M3's own logger

The PDM32 on this car is configured to log 70 channels, and only four of them
are engine channels: `AFR`, `Oil_Pressure`, `Water_Temperature` and
`Battery_Voltage`, all at 10 Hz. Everything else is electrical — outputs,
currents, switch states.

So an `.xrk` off the M3 as configured today resolves **no engine speed and no
load axis at all**, which means nothing on this page's tier 1 exists and every
map-based check is refused before it starts. AFR at 10 Hz is also half the rate
the mixture read asks for. Adding engine speed, manifold pressure and throttle
from the M150 over CAN is the smallest change that turns this logger from an
electrical recorder into something the tuning read can use.

## Measured against a real log

`Ron Checca.ld` — 57 minutes at Watkins Glen, 87 channels — is what a good
chassis log and a thin engine log look like together:

- **Has** engine speed at 100 Hz, manifold pressure at 100 Hz, throttle at
  50 Hz, the ECU's torque model, gear, all four wheel speeds, GPS, water and oil
  temperature, barometric and ambient. The power read works on it: 243 pulls,
  peak torque near 4,500 rpm, power holding 5,500–6,000.
- **Has none of tier 2 or 3** — no lambda, no ignition timing, no injector pulse
  width or duty, no EGT, and no fuel or oil pressure. So the mixture read is
  refused outright and 4 of 11 checks can run.

Adding tier 2 and tier 3 to that logger's configuration would turn "where the
power is" into "why it is not more, and where it is rich or lean" — which is the
whole point of logging for tuning rather than for lap time.
