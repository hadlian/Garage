# What the torque-management template establishes

The car's ECU is represented here by one file: a VCM Editor template
(`source/c7-corvette-torque-management.htt`) exported from the car's tune, with
VCM Editor's names export beside it. The tune itself is an encrypted `.hpt`
the garage cannot read and does not hold. Everything below is read from the
template's bytes by `parsers/hp_tuners_htt.py`; what a value *means* is stated
only where the evidence says so.

## The file

| Check | Result |
|---|---|
| Records | 14 enumerations + 38 scalars + 257 tables = 309, equal to the 309 rows of the names export |
| Unique IDs | 309 of 309 |
| Table framing | Every table's length prefix ends exactly on its `00 00` terminator; the file ends with a 6-byte zero trailer |
| Text | Strict UTF-8, table texts 44–5469 bytes |
| Grids | Equal-width rows in every table; no empty or non-numeric data cells |
| Not mapped | The header words `850, 0, 0, 0`; each scalar's trailing byte |

## Names bound to IDs

The template stores IDs and never names; the names export stores names and
never IDs, so its rows are not joined to records by position. 15 IDs are
directly confirmed, by VCM Editor and one-record templates on 3 Nov 2026.
Descriptions are quoted from the names export. Sixteen further names are
downgraded candidates, not confirmed, and kept separate in [`03-stock-comparison.md`](03-stock-comparison.md).

| ID | Name | Record |
|---|---|---|
| 2861 | `TCS Enable ECT` — "Above this coolant temp torque reduction for TCS will be allowed." | Scalar 255; VCM Editor shows 491 °C. |
| 2869 | `Delivered Torque Max` — "Maximum engine torque range for delivered torque signal to TCS system. ie. at this torque Duty Cycle Max will be commanded." | Scalar 8191; VCM Editor shows 6,041 N m. |
| 289 | `BTM disabled by TCS` — "If enabled, Brake Torque Management may be disabled by Traction Control events." | Enumeration `Enable` |
| 12872 | `Brake Torque Limit` — "Maximum torque limit when brakes are applied to prevent engine overpowering vehicle brakes." | Table labelled `Wheel Torque Limit`, N m × 0–80 kPa, 131068 in all 17 cells; VCM Editor shows 96,671 lb-ft, the same value converted. |
| 12869 | `Brake Torque Limit Mult` — "Multiplier for Brake Torque Limit." | Table, 0–100 % × 0–25 km/h, 1 in every cell; VCM Editor shows 1.000 and a km/h axis. |
| 295 | `Powerhop Master` — "Master enable/disable for wheel hop (axle tramp) control." | Enumeration `Disabled` |
| 2850 | `Fast Torque Exit Enable` — "Fast Torque Exit will be active if a transmission positive torque request suddenly ended and the difference between driver demanded torque and engine torque is greater than this." | Scalar 8191 |
| 32924 | `Overboost Torque Limit` — "This is the overboost torque limit." | Table labelled `Torque`, N m × 1–6250 rpm, 8191 in all 16 cells |
| 32920 | `Peak Engine Torque` — "This is the peak indicated engine torque." | Table, N m × 1–6250 rpm × %, 480.75–1043.75 |
| 33050 | `Driver Demand - A` — "Normal Mode Driver Demand based on pedal position and RPM or VSS. This table may use axle torque or engine torque depending on the application. WARNING!!! Modify this table at OWN RISK." | Table. VCM Editor labels the axes Accelerator Pedal Position (%) and RPM or VSS. Output unit not shown. Stored −115.2 to 655.7; the normal view matches after rounding. |
| 33051 | `Driver Demand - B` — "Winter/4WD/Track Mode Driver Demand based on pedal position and RPM or VSS.  This table may use axle torque or engine torque depending on the application. WARNING!!! Modify this table at OWN RISK." | Table, same axes, stored −115.2 to 655.7 |
| 32460 | `Engine Torque Coeff Airmass A` — "Engine torque calculation coefficient for cylinder airmass term. If Exhaust Cam Angle Map is not defined exhaust angle 0 deg." | Table, 60 cells, 550–6600 rpm, 0.0825–2.1646 |
| 26590 | `Use Axle Torque` — "Application uses axle torque when set to 1, engine torque when set to 0. Driver demand and other relevant parameters would have to be adjusted accordingly when switching." | Enumeration `Engine Torque`; VCM Editor displays the same |
| 32433 | `Engine Torque Coeff AirmassSq C` | Table, 0–30 ° (5 rows) × 550–6600 rpm, values −0.001896 to 0.001101. Byte-identical to 32432, 32434, 32435, 32436, 32437 and 32438, which stay unbound. |
| 25017 | `Maximum MAP` | Scalar: an eight-byte value decoded as 99.59999918937683; VCM Editor displays 99.60. Its original numeric representation is not established. No unit in the record. |

VCM Editor's units are mixed: °C for 2861, N m for 2869, lb-ft for 12872, km/h
for 12869's axis, and °F on other screens. Units may be set per category or
carried by each parameter's definition.

Two facts are kept apart.

- **What VCM Editor displays** (literal): `491 °C` for 2861, `6,041 N m` for
  2869, `96,671 lb-ft` for 12872.
- **Normalized interpretation:** the template appears to store SI values;
  converted to imperial, they equal the displayed numbers exactly.

| ID | Stored (SI) | Converted | Display |
|---|---|---|---|
| 2861 | 255 °C | 491 °F | `491 °C`: suffix inconsistent |
| 2869 | 8191 N m | 6,041 lb-ft | `6,041 N m`: suffix inconsistent |
| 12872 | 131068 N m (the table's own text says `N m`) | 96,671 lb-ft | `96,671 lb-ft`: consistent |
| 12869 | 1 | 1 | `1.000`: consistent |

Three exact conversions make it more likely that VCM Editor converted the
numbers to imperial and left two scalar unit suffixes unchanged than that three
unrelated storage transforms happen to match. That is an interpretation; no
unit-settings screenshot confirms it.

The scalars' trailing byte differs (241 for 2861,
120 for 2869) and stays unmapped.

Every other record is identified by its ID and the text inside its own table.

## What the five traction bindings say, and what they don't

Read with their descriptions, the calibration says:

- **2861:** torque reduction for traction control is allowed only above a
  coolant temperature stored as 255 °C (491 °F; VCM Editor displays
  `491 °C`). Either way it is unreachable as a normal coolant threshold.
- **2869:** the delivered-torque signal sent to traction control is scaled to a
  range stored as 8191 N m (6,041 lb-ft; VCM Editor displays
  `6,041 N m`), far beyond any realistic delivered engine torque.
- **289:** traction control events may disable brake torque management.
- **12872 and 12869:** the brake torque limit is 96,671 lb-ft as displayed
  (stored 131068, labelled `N m` in the template) in every cell, with a multiplier of 1 everywhere. Brake torque management does
  not restrict engine torque through these two tables.

That is the ECM's calibration, not the whole traction system. The EBCM can
still brake individual wheels, and torque may be reduced by paths these five
parameters don't cover. Which values are factory is in
[`03-stock-comparison.md`](03-stock-comparison.md); how the car behaves is not
established until it is logged. See [`02-whats-needed.md`](02-whats-needed.md).

## Labelled tables

A label is text written inside the table. It is not the parameter's name.

| ID | Label | Axes | Values |
|---|---|---|---|
| 19049 | `Torque Limit`, N m | 0–340 km/h | 0 at 0 km/h, rising to 2970 at 340 km/h |
| 26460 | `Torque Limit`, N m | −100…100, no unit | 10324 → 0 at axis 0 → −1476 |
| 12836 (candidate: `Trans Default Torque Limit`) | `Torque Limit`, N m | 0–8192 rpm | 8191 in all 9 cells |
| 12872 (`Brake Torque Limit`) | `Wheel Torque Limit`, N m | 0–80 kPa | 131068 in all 17 cells |
| 32924 (`Overboost Torque Limit`) | `Torque`, N m | 1–6250 rpm | 8191 in all cells |
| 23618 | `Torque`, N m | 1000–5000, axis unit `rpm / 1000` | 4096 in all cells |
| 12820 | corner `N m`; rows Reverse, 1st–8th Gear | 500–3000, no unit | 8191.875 in all cells |
| 12838 | `Mapped Gear` | gear rows | 1st–6th → 0–5; EVT 1/2 → 5; Neutral → 7; Reverse → 1; Park → 7; `??` → 6. No 7th Gear row. |
| 23619 | `On=1 Off=0` | same gear rows | 0 in every row |
| 33474 | `Airmass Limit`, g | 115–130 °C | 1.2 → 0.5 |
| 33476 | `Airmass Limit`, g | 90–110 °C | 1.2 → 0.5 |
| 33478 | `Airmass Limit`, g | 140–160 °C | 1.2 → 0.5 |
| 33460 | `Boost Limit`, kPa | −30…60 °C | 175–240 |
| 33469 | `Pressure Delta Factor` | 400–6000 rpm | 1.1 flat |
| 33408 | `Gain` | 1–2, no unit | 4 → 0.1 |
| 33400, 33403, 33404 | `Gain` | kPa | 0.6–1, 0.1–1, 0–1 |
| 33406, 33413, 33414 | `Gain` | g/s | 0.2–1, 0.6 flat, 0.5 flat |
| 32451 | `Exhaust Cam Mapping`, `°`, columns A/B/C/D | — | 0, 10, 20, 30 |

The row set of 12838 and 23619 (EVT 1/2, `??`) is shared across GM operating
systems; how this car's 7th gear is indexed is not visible in the template.

## Unlabelled tables

| ID | Axes | Values |
|---|---|---|
| 32920 (`Peak Engine Torque`) | N m × 1–6250 rpm × 0/10/85/100 % | 480.75–1043.75; rows identical except at 3000 rpm (0 % row 843.5, others 847.5) |
| 32923 | same axes | 8191.75 everywhere |
| 27389 | N m × −40…180 °C × rpm | 4096 everywhere |
| 12880 | N m × −30…130 °C × 0–6400 rpm | 0 everywhere |
| 33050 (`Driver Demand - A`) = 33051 (`Driver Demand - B`) = 33052 (candidate: `Driver Demand - C`) | 0–260, no unit × 0–100 % | −115.2 to 655.7 |
| 33053 (candidate: `Driver Demand - Reduced Power`) | same axes | −148.1 to 113.4; its 100 % row is 0.173 × the other three's |
| 19532 | 575–6000 × 0–100, no units | −35 to 1070 |
| 9509 = 9510, 9511 = 9512 | N m −50…710 × rows 0–7 | negative values; row 7 and the last column −8192 / −8191 |
| 9513 = 9514 | N m −50…400 × rows 0–7 | 8191.75 everywhere |
| 9515 = 9516 | same | 23–280; row 7 8191.75 |
| 33482 = 33471 | g × −20…0 ° × 1000–6000 rpm | 0.205–0.879 |
| 33495 | same | 33482 with its columns reversed |
| 32930–32934 | N m × 600–3200 kPa × 900–6000 rpm | 0.25–19.1 |
| 32447 | 0.8–1.6 × 0–6400, no units | 0.82–1.04 |
| 12869 (`Brake Torque Limit Mult`) | 0–100 % × 0–25 km/h | 1 everywhere |

## The 208 grids

IDs 32431–32797 except 32447 and 32451 share the axes 0, 7.5, 15, 22.5, 30 ° ×
550–6600 rpm. One of them is 32433, bound above. They hold 39 distinct grids:

| Pattern | Members |
|---|---|
| 13 groups of 8 | 32439–32446; and 12 pairs of 4-ID blocks, 32550–32553 with 32750–32753 through 32594–32597 with 32794–32797 |
| 13 groups of 7 | 32432–32438; and 12 groups of the form 32453–32455 with 32500–32503, through 32497–32499 with 32544–32547 |
| 13 single tables | 32431, 32452, 32456, 32460, 32464, 32468, 32472, 32476, 32480, 32484, 32488, 32492, 32496 |

The names export describes the A–D coefficient sets as interpolation sets
chosen by exhaust cam angle. Identical sets are normal where a coefficient does
not vary with cam angle. 32460 is confirmed as `Engine Torque Coeff Airmass A`;
the changed A sets are in [`03-stock-comparison.md`](03-stock-comparison.md).

## Values at numeric ceilings

These are numbers at power-of-two ceilings, recorded as numbers only. Whether
any of them means a limit that is never reached is not established. Which ones
differ from stock is in [`03-stock-comparison.md`](03-stock-comparison.md).

| Value | Where |
|---|---|
| 8191 | 12836, 32924; scalars 2850, 2851, 2869 (`Delivered Torque Max`) |
| 8191.75 | 32923; 9513/9514; row 7 of 9515/9516 |
| 8191.875 | 12820 |
| 4096 | 27389, 23618; scalars 23570, 23594, 23595 |
| 131068 | 12872 (`Brake Torque Limit`) |
| 131072 | Scalars 2807, 2808, 2811–2815 |
| −8192 / −8191 | 9509–9512 |

## Enumerations and scalars

No labels; identified by ID unless bound above.

| Kind | IDs and values |
|---|---|
| Enumerations | 289 Enable (`BTM disabled by TCS`) · 295 Disabled (`Powerhop Master`) · 247 Enable · 27388 Disabled · 20218/20219 Disable · 26590 Engine Torque (`Use Axle Torque`) · 9508 Enabled · 215 None · 216 Turbo WG · 189 DC Motor · 190/191 Vacuum · 219 Disable |
| Scalars | 2807, 2808, 2811–2815 = 131072 · 2850, 2851, 2869 = 8191 (2850 `Fast Torque Exit Enable`, 2869 `Delivered Torque Max`) · 23570, 23594, 23595 = 4096 · 3306, 3307, 3312 = 0.6 · 2861 = 255 (`TCS Enable ECT`) · 23609 = 3 · 26461 = 100 · 9653 = 1170 · 9654 = 780 · 3316 = 1000 · 3317 = 70 · 3308/3309/3310 = 5/98/0 · 25015/25016 = 150/15 · 25017 = 99.59999918937683 (`Maximum MAP`) |

Boost and supercharger entries (33460, enum 216) are part of a shared GM
operating system; whether this naturally aspirated car uses them is not
established.
