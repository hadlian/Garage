# Comparison with stock

The car's template compared with the same selection exported from a stock read,
by parameter ID. This is an evidence record, not a tune recommendation.

## Validation

VCM Editor's Calibration Details show both files are the same car: a 2017
Corvette Grand Sport 6.2 L, E92A hardware, OS `12678648`, with identical segment
IDs. The Main OS CVN matches. The stock file is believed to be the original
untouched read of this car; that provenance is stated, not proven by the files.
The stock export itself is not held here.

All five calibration segment CVNs differ from stock, while this comparison covers
only the 309-record Torque Model and Torque Management selection. VCM Editor's
Compare function lists 126 changed names across the tune, so the 25 records below
are not a complete list of what changed. The other 101 are in
[`04-wider-comparison.md`](04-wider-comparison.md).

## Result

| Check | Result |
|---|---|
| Records | 309 unique IDs in each file, all matching |
| Missing or extra IDs | None |
| Shape, axis and scalar trailing-byte differences | None |
| Changed records | 25: 1 enumeration, 4 scalars, 20 tables, 822 table cells |

9 of the 25 changed records have directly confirmed names. The remaining 16
changed names are downgraded candidates, below.

## The five traction parameters

| ID | Parameter | Tune | Stock | Result |
|---|---|---|---|---|
| 2861 | `TCS Enable ECT` | 255 | −40 | **Differs** |
| 2869 | `Delivered Torque Max` | 8191 | 650 | **Differs** |
| 289 | `BTM disabled by TCS` | Enable | Enable | Same |
| 12872 | `Brake Torque Limit` | 131068 in every cell | same | Same |
| 12869 | `Brake Torque Limit Mult` | 1 in every cell | same | Same |

## Other changed records

Values are stored values.

| ID | Name | Tune | Stock | Cells changed |
|---|---|---|---|---|
| 295 | `Powerhop Master` | Disabled | Enabled | — |
| 2850 | `Fast Torque Exit Enable` | 8191 | 80 | — |
| 2851 | candidate | 8191 | 20 | — |
| 12836 | candidate | 8191 | 8191.75 | 9 of 9 |
| 32924 | `Overboost Torque Limit` | 8191 | 153–320 | 16 of 16 |
| 32920 | `Peak Engine Torque` | peak 1043.75 | peak 737.75 | 60 of 64; only the 1 rpm column matches |
| 33050 | `Driver Demand - A` | 100 % row 655.70 | 100 % row 363.00 | 225 of 289 |
| 33051 | `Driver Demand - B` | 100 % row 655.70 | peak 363.83 | 217 of 289 |
| 33052 | candidate | 100 % row 655.70 | peak 363.83 | 215 of 289 |
| 33053 | candidate | 100 % row 113.44 | 100 % row 90.75 | 34 of 289: the 86 % and 100 % rows only |
| 32460 | `Engine Torque Coeff Airmass A` | see the template | 4 of 60 cells differ | 4 of 60: row 0, 550–1200 rpm |
| 12 further coefficient tables | candidate | see below | see below | 3 or 4 of 60 each: row 0, low rpm |

33050, 33051 and 33052 are identical to each other in the tune and all different
in stock.

`Use Axle Torque` (26590) is `Engine Torque` in both files, so the Driver Demand
tables are engine-torque request tables. The tables carry no unit in the template,
and VCM Editor shows no output unit for 33050: its display unit is recorded as not
shown, not N m or lb-ft. VCM Editor's normal view of 33050 matches the stored
values after rounding. Numbers read with Compare active are differences, not table
values.

## Matching stock

Ceiling-like values 12820, 12872, 32923, 27389, 23618, 9509–9516 and scalars
2807, 2808, 2811–2815, 23570, 23594, 23595 match stock, so a ceiling value alone
is not evidence of tuning. So do 25017 (`Maximum MAP`), 26590 (`Use Axle Torque`),
32433, 19049 and 33460.

## ECM torque intervention and EBCM brake intervention

- **ECM torque intervention is in these files.** 2861 gates TCS torque reduction by
  coolant temperature and differs from stock. 2869 scales the delivered-torque
  signal to the TCS system and differs from stock. 289 lets TCS events disable brake
  torque management and matches stock. 295 `Powerhop Master`, the master switch for
  wheel hop control, differs from stock.
- **EBCM brake intervention is not in these files.** Neither template holds EBCM
  calibration, so this comparison says nothing about whether wheel braking differs
  from stock. `Brake Torque Limit` is an ECM parameter limiting engine torque under
  braking, not EBCM wheel braking.

## Interpretation

None of this is confirmed, and none of it supports changing a calibration value.

- **2861:** read with its description, stock allows ECM torque reduction for TCS
  from −40 upward, effectively always, while the tune's value keeps it from being
  allowed in normal operation. −40 is the same in °C and °F. Whether the EBCM's
  torque requests are then ignored needs logs.
- **2869:** stock's 650 is close to the LT1's rated torque. The tune's is about 12.6
  times larger, so if the signal scales as the description says, it would read far
  lower for the same torque.
- **295:** wheel hop control is off in the tune and on in stock, if the enumeration
  means what its description says. What that does on the car needs logs.
- **2850:** at 8191 the enable threshold is probably out of reach, so
  `Fast Torque Exit` would rarely or never activate.
- **32924:** whether an overboost limit does anything on this naturally aspirated
  engine is not established, so the size of this change may overstate its effect.
- **32920:** this is the peak indicated torque value, so it may feed the torque model
  rather than limit output.
- **33050 and 33051:** stored 655.70 against 363.00 in the 100 % row suggests a higher
  engine-torque request at full pedal than stock. Whether the engine delivers it
  depends on other limits and needs logs. Don't quote these in N m or lb-ft.
- **The grid tables:** low-rpm changes in one row could be torque-model changes for
  the cam.

## Downgraded candidates — not independently confirmed

**These 16 names are downgraded candidates, not confirmed.** None was bound by VCM
Editor or a one-record template. Record order varies between exports of the same
parameters, so it follows the selection and is not a fixed rule. No candidate may
support a conclusion or recommendation without independent confirmation, and this
record makes none. A single-parameter export would confirm any of them if needed.

The earlier High and Medium ratings are withdrawn, and all 16 are now Low. The
observations they rested on, from the 309-record template only:

- VCM Editor's Compare function lists exactly 25 changed names within the
  309-parameter catalog, and the parser found exactly 25 changed records.
- Within each record type the template follows the catalog's order, and the last 215
  tables run in reverse catalog order. Confirmed 32433 and 32460 both land on their
  own names under that rule.
- Eight IDs were predicted from this order before their templates existed, and all
  eight were correct.
- All 13 changed coefficient tables land on A names, out of 52 sets of four. The
  seven non-MAP coefficient names fall on the tables with 4 changed cells, the six
  MAP-based names on those with 3.

Elimination assumes the 25 names and 25 records match one to one. Coefficient values
show only the changed cells.

| ID | Proposed name | Record-order evidence | Tune | Stock | Confidence | Anchored by |
|---|---|---|---|---|---|---|
| 2851 | `Fast Torque Exit Disable` | Elimination: the only changed scalar left and the only scalar-type name left. Order: sits between 2850 and 2861, as the name does in the catalog. | 8191 | 20 | Low | 2850 `Fast Torque Exit Enable`; 2861 `TCS Enable ECT` |
| 12836 | `Trans Default Torque Limit` | Elimination: the only changed non-coefficient table left once Driver Demand is set aside. Order: falls before 12872 in the file, as the name falls before Brake Torque Limit in the catalog. | 8191 in all 9 cells | 8191.75 in all 9 cells | Low | 32920 `Peak Engine Torque`; 32924 `Overboost Torque Limit`; 12872 `Brake Torque Limit` |
| 33052 | `Driver Demand - C` | Elimination leaves 33052 and 33053 for C and Reduced Power. Order: follows 33051, as C follows B in the catalog. | 100 % row 655.702 | 100 % row 363; 215 of 289 cells differ | Low | 33050 `Driver Demand - A`; 33051 `Driver Demand - B` |
| 33053 | `Driver Demand - Reduced Power` | Elimination as for 33052. Order: last of the four, as in the catalog. Its contents are also much the smallest of the four. | 100 % row 113.438 | 100 % row 90.75; 34 of 289 cells differ | Low | 33050 `Driver Demand - A`; 33051 `Driver Demand - B` |
| 32431 | `Engine Torque Coeff AirmassSq A` | Order: position 7 of the reversed table tail, which is catalog row 10. Sits two IDs below confirmed 32433. | 4 changed cells: 0 to 2.42591e−05 | same cells: −9.13143e−05 to 1.28746e−05 | Low | 32460 `Engine Torque Coeff Airmass A`; 32433 `Engine Torque Coeff AirmassSq C` |
| 32464 | `Engine Torque Coeff RPM A` | Order: position 11 of the reversed table tail, which is catalog row 14. | 4 changed cells: −179.125 to −153.75 | same cells: −138.688 to −114.812 | Low | 32460 `Engine Torque Coeff Airmass A`; 32433 `Engine Torque Coeff AirmassSq C` |
| 32452 | `Engine Torque Coeff Spark A` | Order: position 15 of the reversed table tail, which is catalog row 18. | 4 changed cells: 2.34375 to 2.9668 | same cells: 1.78906 to 2.01172 | Low | 32460 `Engine Torque Coeff Airmass A`; 32433 `Engine Torque Coeff AirmassSq C` |
| 32456 | `Engine Torque Coeff SparkSq A` | Order: position 19 of the reversed table tail, which is catalog row 22. | 4 changed cells: −0.050415 to −0.0236816 | same cells: −0.0322876 to −0.0022583 | Low | 32460 `Engine Torque Coeff Airmass A`; 32433 `Engine Torque Coeff AirmassSq C` |
| 32468 | `Engine Torque Coeff Spark.Airmass A` | Order: position 23 of the reversed table tail, which is catalog row 26. | 4 changed cells: 0.00191498 to 0.00896454 | same cells: 0.00766754 to 0.0122223 | Low | 32460 `Engine Torque Coeff Airmass A`; 32433 `Engine Torque Coeff AirmassSq C` |
| 32472 | `Engine Torque Coeff SparkSq.Airmass A` | Order: position 27 of the reversed table tail, which is catalog row 30. | 4 changed cells: −0.000207901 to −2.52724e−05 | same cells: −0.000302553 to −0.000117064 | Low | 32460 `Engine Torque Coeff Airmass A`; 32433 `Engine Torque Coeff AirmassSq C` |
| 32484 | `Engine Torque Coeff MAP MAP A` | Order: position 31 of the reversed table tail, which is catalog row 34. | 3 changed cells: 5.19531 to 5.49805 | same cells: 5.64551 to 5.8125 | Low | 32460 `Engine Torque Coeff Airmass A`; 32433 `Engine Torque Coeff AirmassSq C` |
| 32488 | `Engine Torque Coeff MAP RPM A` | Order: position 35 of the reversed table tail, which is catalog row 38. | 3 changed cells: −302.688 to −226.938 | same cells: −194.062 to −177 | Low | 32460 `Engine Torque Coeff Airmass A`; 32433 `Engine Torque Coeff AirmassSq C` |
| 32476 | `Engine Torque Coeff MAP Spark A` | Order: position 39 of the reversed table tail, which is catalog row 42. | 3 changed cells: 1.95898 to 3.48438 | same cells: 0.96875 to 2.23438 | Low | 32460 `Engine Torque Coeff Airmass A`; 32433 `Engine Torque Coeff AirmassSq C` |
| 32480 | `Engine Torque Coeff MAP SparkSq A` | Order: position 43 of the reversed table tail, which is catalog row 46. | 3 changed cells: −0.0305176 to 0.00390625 | same cells: −0.0195923 to 0.00683594 | Low | 32460 `Engine Torque Coeff Airmass A`; 32433 `Engine Torque Coeff AirmassSq C` |
| 32492 | `Engine Torque Coeff MAP Spark.MAP A` | Order: position 47 of the reversed table tail, which is catalog row 50. | 3 changed cells: −0.00363159 to 0.057251 | same cells: 0.0334167 to 0.0756836 | Low | 32460 `Engine Torque Coeff Airmass A`; 32433 `Engine Torque Coeff AirmassSq C` |
| 32496 | `Engine Torque Coeff MAP SparkSq.MAP A` | Order: position 51 of the reversed table tail, which is catalog row 54. | 3 changed cells: −0.00183916 to −0.000423908 | same cells: −0.00207758 to −0.00110674 | Low | 32460 `Engine Torque Coeff Airmass A`; 32433 `Engine Torque Coeff AirmassSq C` |
