# Fuel delivery, Watkins Glen, 18 August 2026

The 09:21 session lost fuel rail pressure seven times in its last 200 seconds,
and the engine went lean at wide-open throttle each time. The 09:41 session,
twenty minutes later, does neither — its rail never drops below 72 psi and it
has no finding at all.

**This is fuel delivery, not mixture.** The distinction matters because the
report's one critical finding is titled "lean under load", which reads like a
tuning problem and is not one.

## What both logs are asked, and what only one answers

| | 0261 · 09:21 | 0265 · 09:41 |
|---|---|---|
| fuel pressure, median | 75.9 psi | 75.8 psi |
| fuel pressure, minimum | **23.6 psi** | 72.2 psi |
| samples under 60 psi | 20 of 2,625 | **0** of 3,245 |
| distinct excursions | **7** | none |
| lean-at-load samples | 20 (1.9 s) | none |

Both sessions are the same car, the same morning, the same circuit, and the same
logger — the identity block in the two files is byte-identical and the odometer
runs from one to the next.

## At every lean sample

| | reading | normal for the session |
|---|---|---|
| dash fuel pressure | 23.6–47 psi | ~76 psi |
| injector duty | 45–57% | peaks at 77% |
| lambda target | 0.85, unchanged | 0.85 |
| fuel cut | 0 | 0 |
| supply voltage | 13.32–13.41 V | 12.59–13.50 V |

The ECU asks for 0.85 and does not get it. Read down that column: nothing was
commanded, the injectors have a third of their duty in reserve, and the
electrical supply never moves.

## What it is not

Each of these is ruled out by the data rather than by argument.

- **Not injector-limited.** Duty sits at 45–57% while the session's own peak is
  77%. An engine out of injector is at its ceiling, not two-thirds of the way up.
- **Not commanded.** `LambTarg` holds 0.85 through every excursion. The ECU did
  not decide to run lean.
- **Not a fuel cut.** `FuelCut` is zero at every one.
- **Not supply voltage.** 13.3–13.4 V at every excursion, against a session range
  of 12.59–13.50. The pump is not being starved electrically.
- **Not a sensor glitch.** This is the strongest point: two independent sensors
  on two different paths agree. The dash's own analogue fuel-pressure input
  collapses, and the ECU's wideband — a different sensor, arriving over CAN —
  reads lean at the same moments.
- **Not cornering surge, on this evidence.** When pressure is low the lateral
  load is *lower* than usual: median |g| 0.42 against 0.54 for the session. A
  pickup uncovering in a long corner would show the opposite.

## The shape of it

All seven excursions fall in the last 200 seconds of a 524-second session, and
five of the seven in the final 40. Depth grows as the session goes on, to 23.6
psi. Then twenty minutes pass and the next session is clean.

Progressive collapse late in a run under sustained high rpm and throttle, absent
from the following run, is what a draining tank or a pump or filter under
sustained demand looks like. Which of those it is, these two files cannot say.

## How far to trust this

The core rests on **confirmed** channels. Lambda1 and Throttle1 are each
confirmed on two independent cursor matches, and the dash's fuel pressure has its
units verified against RaceStudio at two cursors. That the rail collapses and the
mixture goes lean at wide-open throttle is as solid as anything in this repo.

The eliminations rest on **probable** channels, and that is a weaker footing:
`InjDuty`, `LambTarg` and `FuelCut` are placed by the log's own `<hGRP>` table
and corroborated by their shape, not by a cursor match. If any of the three is
misnamed, the corresponding bullet above falls — the finding does not, because
the finding is the pressure and the lambda.

**The minimum is a floor, not the depth.** `Fuel_Pressure` is delivered at about
5 Hz where its three neighbours arrive at 10 — see `parsers/aim_xrk.py`
`measured_rates` — so the sensor is only looked at every 200 ms and the true
minimum may be lower than 23.6 psi.

## What is missing, and what would settle it

- **There is no fuel level channel** anywhere in either log. Low tank level
  cannot be confirmed or excluded from these files.
- **The ECU's own `FuelPr` is constant zero and `FuelDif` constant −1** — both
  are enabled on the stream and nothing feeds them. `FuelDif` is the one that
  would answer this directly, being rail pressure against manifold. Feeding
  those two inputs would put a second, independent view of the rail on the CAN
  stream, next to the dash's.
- Off the car: the fuel level at the end of the 09:21 session, and the state of
  the pump and filter.

Worth checking those before touching the tune. Nothing in either log suggests
the mixture is wrong when the fuel arrives.
