# BMW E46 M3 (Canada)

Two files: an AiM MXG 1.2 dash configuration and one session log from Watkins
Glen. Everything below traces to one of them, or to a screenshot of RaceStudio
showing what the files do not — and where it is the latter, it says so.

`cars/m3` is also an E46 M3. **This is a different vehicle and nothing travels
between them.** That car has a harness drawing, a PDM32 and an M150.

## The car

| | |
|---|---|
| Dash | AiM MXG 1.2 — four analogue sensors, an RPM input, an analogue TPS |
| ECU | **EMTRON**, logged over CAN: protocol 02.00.01, 1 Mbit/s, 40 channels at 10 Hz |
| Log | Watkins Glen, "Generic testing", 6 laps, best 1:59.518, 10.6 min |
| Vehicle | `E46 M3` — the string the log itself records |

The ECU has not been read and no export is held, so `car.json` records it
**outside `devices`**: that block names which device is which *file*, and there
is no file. `garage.py compare` therefore has nothing to work against and
correctly refuses — a channel list is not a calibration.

## What the log carries

Two kinds of channel, decoded differently.

**The dash's own sensors** arrive as `)(S` samples in half-precision floats,
stored in SI base units — bar, °C, mV — with the display unit coming from the
configuration. Fuel pressure 74–77 psi, oil pressure 15–65 psi, oil temperature
177–196 °F, water temperature 170–187 °F, battery 12.9–13.3 V. Verified against
RaceStudio at two independent cursors, every one to the precision displayed.

**The ECU stream** arrives as `)(G` records — 40 values the channel table does
not describe, four float32 to a record, already in engineering units. All 40 are
named from the ECU page, by CAN-channel id: **3 confirmed** on two cursors each
(RPM, Throttle1, Lambda1), **12 probable** where the observed range agrees with
the measurement, and **25 candidates** — channels the ECU is enabled to send that
nothing feeds. 24 of those hold one constant all session and a constant cannot
corroborate its own name; the 25th, DTPS, varies but is a bare number with no
unit to check it against. All are labelled accordingly rather than asserted.

`Baro` moved from candidate to probable on 19 Aug 2026 without a cursor match,
which is worth saying plainly: it earned it from shape. Its trace repeats with
lap position more exactly than RPM does, which is what altitude does and driver
inputs do not, and its scale is a factor of ten off bar — ×0.1 gives 95-96 kPa.

**Fuel_Pressure arrives at half rate** — 3,245 samples where each of the other
three analogue inputs has 6,340 — so the fuel-pressure check reports itself too
slow to run, correctly. The samples that are there are good; the missing ones
are missing from the file. It is not the fuel sensor and not the reader: the
lowest-numbered channel of each adjacent same-rate group is short the same way,
including the first accelerometer. See `parsers/aim_xrk.py measured_rates` for
what that rules out and what stays open.

Of the 11 checks in the diagnostics layer, **5 run** against this log — engine
speed, oil pressure vs RPM, coolant/oil temperature, lean-under-load, electrical
health. The rest are missing channels, not missing analysis.

## The oil pressure limits are this engine's, and nothing else is

`tools/log_profile.json` holds four numbers, stated by the owner on 19 Aug 2026
and not read off the log: 7 psi (0.5 bar) absolute minimum at hot idle, no
rising floor, and a relief-valve plateau of 50 psi expected above 7,000 rpm. A
healthy warm idle sits nearer 10-15 psi, which is an expectation rather than a
limit, so it is written down and not enforced.

That retired the report's only CRIT, which was an artefact rather than a finding.
The generic rule of 10 psi per 1,000 rpm demanded 75 psi at 7,500 and 85 at
8,500 from an engine whose relief valve holds it to 64.6 — so every fast lap
read as a loss of oil pressure. The plateau is checked on the **median** above
7,000 rpm and never per sample, because cornering surge puts single samples far
below it on a healthy engine: this session's 1st percentile up there is 47.4 psi
against a median of 60.5.

Every other threshold is still generic, and the report says so per finding
rather than per page — the one surviving WARN, lean under load, names
`lean_lambda` and `load_throttle_pct` as values that did not come from this car.

## What is not known

- The engine, the harness, the rest of the wiring, and who drives it. The log's
  metadata names no driver and no owner; a person's name appeared only in the
  downloaded filename, which is a label and not evidence, and the file was
  renamed because that name reached the published pages. Who owns the car is
  known — it is in the repo README, kept out of this car's files because they
  publish — and it establishes nothing about the vehicle either way.
- Whether the RPM and throttle traces come from the dash's own inputs or from
  the ECU stream. Both exist on this car.
- One group of the ECU stream (`101`) is permuted against the ECU page's own
  ordering — the four channels are all present, in a different slot order. See
  `parsers/aim_xrk.py`.

## The configuration is not the device

**The tracked `MXG 1.2.zconfig` is not what produced this log**, and it is
demonstrated rather than suspected: it has the RPM channel disabled and declares
no throttle and no lambda channel at all, while the log carries 6,634 RPM, 6,616
Throttle1 and 6,637 Lambda1 samples. Its own dates agree — last sent to the
device in 2018, last modified the day of this session.

It is trusted for exactly one thing: the four analogue sensors' units, which
verified against RaceStudio at two cursors. Its channel counts describe the
file, not the car.
