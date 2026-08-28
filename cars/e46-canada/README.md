# BMW E46 M3 (Canada)

Three files: an AiM MXG 1.2 dash configuration and **two** session logs from one
morning at Watkins Glen, 09:21 and 09:41. Everything below traces to one of
them, or to a screenshot of RaceStudio showing what the files do not — and where
it is the latter, it says so.

This line said "one session log" until 25 Aug 2026, while the page below
compared the two sessions against each other and `logs/index.json` cataloged
both. A summary that contradicts the body two paragraphs later is the same
failure as a page that prints a file as if it were the car, in miniature.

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
named by the log's own `<hGRP` records, which map each stream group to four
channel-table entries: **4 confirmed** (RPM, Throttle1, Lambda1, Baro),
**10 probable** where the observed range agrees with the measurement, and
**26 candidates** — channels the ECU is enabled to send that
nothing feeds. 24 of those hold one constant all session and a constant cannot
corroborate its own name; the 25th, DTPS, varies but is a bare number with no
unit to check it against. All are labelled accordingly rather than asserted.

`Baro` went candidate → probable → confirmed in one day, and by two different
routes, which is worth keeping visible. It became probable on shape alone: its
trace repeats with lap position more exactly than RPM does (r = +0.97 against
+0.71), which is what altitude does and driver inputs do not. It became
confirmed when the log's own GPS was decoded and could be asked. Altitude spans
46.8 m across the circuit, and Baro falls as altitude rises at 12.19 Pa/m under
the ×0.1-bar reading, where the standard atmosphere near 440 m gives 11.9 — 2.4%
apart, two unrelated sensors, nothing fitted. That settles the scale as well as
the name: any other factor would scale the measured lapse rate by the same
factor, and none of them lands on the atmosphere.

The open question this closes was "check the implied elevation swing against
Watkins Glen". It was answered from inside the file instead, by a receiver that
was in the log the whole time.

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

## What the logs say about the car

One thing, and it is in [`docs/01-fuel-delivery-watkins-glen.md`](docs/01-fuel-delivery-watkins-glen.md):
the 09:21 session lost fuel rail pressure seven times in its last 200 seconds —
to 23.6 psi against a 76 psi median — and the engine went lean at wide-open
throttle each time. The 09:41 session does neither. Injector duty, lambda target,
fuel cut and supply voltage all rule themselves out, and two independent sensors
agree, so it is fuel delivery rather than mixture. What the two logs cannot
settle — low tank level against pump against filter — the page says so.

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

- The engine, the harness, the rest of the wiring, and who drives it. Both
  logs' metadata **does** name a person, in `<hRCR` — this page said it named
  nobody until 20 Aug 2026, which was true only of the tags the reader was
  looking at. What that name is *of* is still unestablished: the downloaded
  filenames carried it too, RaceStudio's window shows a different name again,
  and nothing says whether the person recorded the session, drove it or owns the
  car. It is read into `recorded_by` and kept out of the label, and `add-log`
  now refuses a log whose label or filename repeats it. Who owns the car is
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
