# Wider comparison with stock

The tune compared with the same selection from the stock file, by parameter ID.
This record covers the 101 parameter names selected in the wider template outside the torque template. It is an
evidence record, not a tune recommendation, and nothing here supports changing a
calibration value.

The first three sections are kept apart on purpose: what is confirmed, what is
inferred, and what is unresolved. The last two list the names the template covers
and how each was confirmed.

The two exports, their names export and the full cell-by-cell change list are held
outside this repository. They are identified by SHA-256:

| File | SHA-256 |
|---|---|
| Tune export | `c95b517767d39174a5aef0d8f95a1879a8e6c644836595d1eda6d2c3418aea33` |
| Stock export | `3359d2fd198ba79761dd686251ea709bde95b37e4a880dd10464ce4276eceedc` |
| Names export | `09d68025d57b3a16eff069efb3d3b06eca28378e5b8fc31d12994179df77a95f` |
| Change list | `087e4b4c2785cca387dca922d5bbd22760fe3b1f5ee6eab069410144fca03e08` |

## Confirmed findings

### Validity

| Check | Result |
|---|---|
| Core records | 100 in each file: 5 enumerations, 29 scalars, 66 tables |
| Core IDs | Identical sets, with no missing, extra or duplicate IDs |
| Record types | Identical for all 100 |
| Table shapes | Identical for all 66 |
| Names export | 101 names, all bound by VCM Editor: 100 to the core records and `Master DTC List` to ID 50 |
| Post-table bytes | `000001003200000000000000` in both, accepted and structurally unmapped; the parser ties no name to it |
| Record order | Differs between the two files, so records are matched by ID only |

### Result

All 100 records differ: 5 enumerations, 29 scalars and 66 tables, covering 8,117
table cells and 79 axis or label values. One of those is a row label, covered
under export artefacts below.

### Confirmed bindings

| ID | Name | Evidence | Stock | Tune |
|---|---|---|---|---|
| 12050 | `Fuel Cutoff RPM (In Gear)` | VCM Editor normal view of the stock file, 6 Nov 2026 | 6600 rpm in every displayed row; 6600 in all 13 parsed rows | 7200 in all 13 parsed rows |
| 20090 | `Trans Gear Ratios` | VCM Editor normal view of the stock file, 6 Nov 2026 | 2.9660, 2.0660, 1.4260, 1.0000, 0.7090, 0.5670, 0.4780 for gears 1 to 7 | 2.289, 1.611, 1.208, 1, 0.813, 0.672, 0.454 for gears 1 to 7 |

The other 99 names were confirmed on 7 Nov 2026 in VCM Editor's Template Editor,
which displayed each name with its ID. They appear in the Name columns below and
in the parameter list at the end. A confirmed name identifies a parameter. It does
not establish why the tune differs from stock, what the tuner intended, or whether
the parameter is active in this application.

**12050 is a confirmed +600 rpm change.** It is separate from
`RPM Limit Extreme Cutoff` (2068), which VCM Editor displays as 6700 rpm in the
stock file, with `RPM Limit Extreme Resume` (2069) at 6620 rpm. Those match the
stored stock values; the tune stores 7300 and 7220.

### Stock gear ratios

The stock file's displayed ratios match Chevrolet's published Grand Sport
seven-speed manual specifications
([Chevrolet Grand Sport technical data](https://media.chevrolet.com/content/dam/Media/documents/INTL/chevrolet/2019/vehicles/corvette-grand-sport/Tech-Data-Chevrolet-Corvette-Grand-Sport.pdf)), and they match the parser.
An earlier concern that these looked like base-gearbox ratios was a mistake.

This supports the file being appropriate for a Grand Sport. It does not prove the
file is untouched: it stays believed to be the original untouched read of this car.

### Export artefacts, not calibration

Two differences change between exports of the same stock tune, so they are not
calibration differences:

- scalar 20005's trailing byte, 0 or 150; its value difference below is real
- table 12171's row label, ` Boundary RPM DoD` with or without a leading space

### Enumerations

Every record in the three change tables has a VCM Editor-confirmed name. Each was
added only after VCM Editor showed the name with its `[ECM] ID`; none comes from
record order or a value match.

| ID | Name | Tune | Stock |
|---|---|---|---|
| 270 | `Manual Trans Spark Smoothing (RDSC) Master Enable` | Disabled | Enabled |
| 26462 | `Cat O2 Storage Feature` | Disabled | Enabled |
| 277 | `Number of Variable Camshafts` | None | One |
| 281 | `Variable Cam use Oil Pressure` | Disabled | Enabled |
| 246 | `DoD Enable` | Disable | Enable |

### Scalars

Stored values.

| ID | Name | Tune | Stock |
|---|---|---|---|
| 2405 | `Power Enrich Delay RPM` | 3000 | 5000 |
| 2068 | `RPM Limit Extreme Cutoff` | 7300 | 6700 |
| 2069 | `RPM Limit Extreme Resume` | 7220 | 6620 |
| 2062 | `Fuel Cutoff RPM Hysteresis` | 250 | 550 |
| 2290 | `Minimum RPM to Allow DFCO` | 1550 | 1300 |
| 2291 | `Maximum RPM to Disable DFCO` | 1450 | 1200 |
| 2318 | `Maximum RPM to Disable DFCO w/TCC Unlocked` | 1450 | 1200 |
| 2298 | `CFCO Enable RPM` | 1300 | 1050 |
| 3003 | `Dynamic Airflow High RPM Disable` | 500 | 4000 |
| 3033 | `Dynamic Airflow High RPM Re-Enable` | 300 | 3800 |
| 3211 | `Throttle Area Max` | 5054 | 4703.88 |
| 3230 | `Pressure Ratio Max - Fault A` | 1 | 0.9 |
| 3231 | `Pressure Ratio Max - Fault B` | 1 | 0.9 |
| 7298 | `Minimum Idle Speed Security` | 1050 | 800 |
| 2214 | `Maximum Idle Speed` | 1550 | 1300 |
| 2436 | `DoD Enable ECT` | 255 | 36 |
| 2438 | `DoD Disable RPM` | 0 | 3200 |
| 20005 | `Trans Reverse Gear Ratio` | 3.16 | 3.27 |
| 5300 | `C.A.G.S. Disable TPS` | 0 | 27.9999 |
| 5310 | `C.A.G.S. Min Coolant Temp` | 255 | 77 |
| 5321 | `C.A.G.S. Disable Speed` | 0 | 30.3984 |
| 5340 | `Reverse Lockout Enable VSS` | 8 | 4.85938 |
| 5341 | `Reverse Lockout Disable VSS` | 6.5 | 3.24219 |
| 9010 | `Speed Limiter` | 323 | 217 |
| 4002 | `MAF Freq Test ERT Min` | 1 | 0 |
| 4040 | `P0101, P0106, P0121 Perf Test - Min ECT` | 255 | −7 |
| 4041 | `P0101, P0106, P0121 Perf Test - Max ECT` | −40 | 129 |
| 4042 | `P0068 Test - Enable RPM` | 8000 | 800 |
| 2317 | `Minimum RPM to Allow DFCO w/TCC Unlocked` | 1550 | 1300 |

### Tables

Stored values, changed cells only, with offsets rounded to three decimals.
33740, 17062 and 17063 changed in their axes only.

| ID | Name | Cells changed | Tune | Stock | Axis or label values changed | Tune against stock |
|---|---|---|---|---|---|---|
| 12600 | `Main Spark vs. Airmass vs. RPM Open Throttle, High Octane` | 437 of 1089 | 20.5 to 41 | 15 to 41.5 | — | — |
| 12601 | `Main Spark vs. Airmass vs. RPM Open Throttle, Low Octane` | 1089 of 1089 | −10.5 to 44 | −24.5 to 39 | — | — |
| 12635 | `PE/COT Spark Advance Correction (Alcohol) vs. RPM vs. EQ Ratio` | 272 of 289 | −2 to 3 | −5 to 2 | — | — |
| 12621 | `IAT Spark Advance Correction - Add` | 19 of 289 | −1 to 0 | −2.5 to −0.5 | — | — |
| 12703 | `Minimum Final Spark Reduced Power Mode` | 33 of 33 | 5 | −15 | — | +20 in every changed cell |
| 12742 | `Knock Retard Amount` | 16 of 17 | 1 to 2.49988 | 2 to 3.5 | — | −1 in every changed cell |
| 12744 | `Knock Retard Recovery Rate` | 204 of 289 | 1 | 0.0546875 to 0.601562 | — | — |
| 12400 | `Power Enrich EQ Ratio` | 125 of 165 | 1.17969 | 1.09961 to 1.25781 | — | — |
| 12419 | `Power Enrich Enable Pedal` | 17 of 17 | 50 | 69.9997 | — | −20 in every changed cell |
| 12418 | `Power Enrichment Enable Torque %` | 13 of 17 | 50 to 85.2005 | 67.9993 to 86.9995 | — | — |
| 33913 | `Injector SOI Base` | 1081 of 1089 | 280 to 350 | 252 to 340 | — | — |
| 12967 | `Knock Sensor Threshold Mult Cyl8` | 68 of 68 | 6.2002 to 10 | 3.2002 to 7 | — | +3 in every changed cell |
| 12966 | `Knock Sensor Threshold Mult Cyl7` | 68 of 68 | 6.2002 to 10 | 3.2002 to 7 | — | +3 in every changed cell |
| 12965 | `Knock Sensor Threshold Mult Cyl6` | 68 of 68 | 6.2002 to 10 | 3.2002 to 7 | — | +3 in every changed cell |
| 12963 | `Knock Sensor Threshold Mult Cyl4` | 68 of 68 | 6.2002 to 10 | 3.2002 to 7 | — | +3 in every changed cell |
| 12962 | `Knock Sensor Threshold Mult Cyl3` | 68 of 68 | 6.2002 to 10 | 3.2002 to 7 | — | +3 in every changed cell |
| 12961 | `Knock Sensor Threshold Mult Cyl2` | 68 of 68 | 6.2002 to 10 | 3.2002 to 7 | — | +3 in every changed cell |
| 12960 | `Knock Sensor Threshold Mult Cyl1` | 68 of 68 | 6.2002 to 10 | 3.2002 to 7 | — | +3 in every changed cell |
| 12765 | `Burst Knock Retard vs. Cylair Delta` | 3 of 9 | 0 | 2 to 3 | — | — |
| 12403 | `Power Enrich EQ Ratio (Alcohol)` | 165 of 165 | 1.17969 | 1.15039 to 1.2002 | — | — |
| 12050 | `Fuel Cutoff RPM (In Gear)` | 13 of 13 | 7200 | 6600 | — | +600 in every changed cell |
| 12072 | `RPM Limit Oil Temperature` | 36 of 51 | 7200 | 6600 | — | +600 in every changed cell |
| 12063 | `Fuel Cutoff RPM vs. ERT vs. ECT` | 289 of 289 | 5200 to 7200 | 4600 to 6600 | — | +600 in every changed cell |
| 12067 | `RPM Limit Accel Thresh vs. Accel` | 75 of 85 | 0 | 50 to 898.375 | — | — |
| 12160 | `MAF Airflow vs. Output Frequency` | 100 of 101 | 0.6125 to 770.624 | 0.58269 to 1145.46 | — | — |
| 12171 | `Dynamic Airflow Zone - RPM Boundaries` | 3 of 8 | 1750 to 3250 | 1300 to 2500 | 1 | — |
| 32841 | `Dynamic Airflow Zone DoD - PRatio Boundaries` | 23 of 25 | 0.35 to 0.84 | 0.4 to 0.9 | — | — |
| 13400 | `VE Normal - Constant Coeff` | 120 of 120 | −9054.43 to 2851.75 | −1450 to 3369.32 | — | — |
| 13407 | `VE Normal - MAP Coeff` | 118 of 120 | −4671.04 to 12429 | −2996.5 to 7587.12 | — | — |
| 13410 | `VE Normal - MAP² Coeff` | 120 of 120 | −9718.13 to 3550.08 | −8365.3 to 2184.2 | — | — |
| 13409 | `VE Normal - MAP.RPM Coeff` | 120 of 120 | −1.24394 to 1.74948 | −0.99979 to 6.05747 | — | — |
| 13412 | `VE Normal - RPM Coeff` | 120 of 120 | −1.82327 to 2.98368 | −2.21667 to 1.60718 | — | — |
| 13414 | `VE Normal - RPM² Coeff` | 120 of 120 | −0.000298633 to 0.000535267 | −0.00017 to 0.00077 | — | — |
| 33014 | `Throttle Area % Max vs. RPM` | 17 of 17 | 100 | 22.9011 to 100.003 | — | — |
| 26416 | `Throttle Max Area vs Throttle Inlet Air Pressure` | 9 of 9 | 5054 | 4703.88 | — | +350.125 in every changed cell |
| 33462 | `Desired Throttle Pressure Drop` | 48 of 48 | 20 | 0 | — | +20 in every changed cell |
| 12081 | `Target Idle Speed vs. Coolant Temp` | 136 of 136 | 850 to 1050 | 600 to 800 | — | +250 in every changed cell |
| 12098 | `Rolling Idle Speed` | 119 of 119 | 850 to 910 | 600 to 660 | — | +250 in every changed cell |
| 33610 | `Launch Assist Idle RPM` | 21 of 63 | 950 to 1125 | 700 to 875 | — | +250 in every changed cell |
| 33601 | `Startup Idle Speed PN` | 289 of 289 | 850 to 1400 | 600 to 1150 | — | +250 in every changed cell |
| 33600 | `Startup Idle Speed Gear` | 289 of 289 | 825 to 1100 | 575 to 850 | — | +250 in every changed cell |
| 33617 | `Idle Immediate Prop` | 64 of 68 | −17.5 to 27 | −35 to 54 | — | — |
| 33720 | `Idle Speed Control Reserve` | 209 of 228 | 0.5 to 7.5 | 1 to 15 | 12 | ×0.5 in every changed cell |
| 33740 | `Idle External Load` | 0 of 102 | — | — | 17 | — |
| 6975 | `Max Desired Pressure` | 19 of 33 | 560 | 328 to 556 | — | — |
| 17062 | `Fuel Pump Leading Edge Angle` | 0 of 153 | — | — | 16 | — |
| 17063 | `Fuel Pump Trailing Edge Angle` | 0 of 153 | — | — | 16 | — |
| 18102 | `Fuel System Minimum Voltage` | 6 of 17 | 12.8569 to 14.6431 | 12.5 to 13.5 | — | — |
| 20265 | `Trans Gear Ratios For Speed Matching` | 6 of 7 | 0.453979 to 2.28894 | 0.478027 to 2.96594 | — | — |
| 20090 | `Trans Gear Ratios` | 9 of 10 | 0.45 to 2.289 | 3.88219e−28 to 6000 | — | — |
| 20261 | `Trans Gear Ratios Min` | 7 of 8 | 0.399902 to 2.6001 | 0.454102 to 2.91016 | — | — |
| 20262 | `Trans Gear Ratios Max` | 6 of 8 | 0.700195 to 2.7998 | 0.594727 to 3.12012 | — | — |
| 20855 | `Upper N/V Ratio Limit Per Gear For Clutch Slip Diagnostics` | 7 of 9 | 0.49032 to 2.92032 | 0.51624 to 3.20328 | — | — |
| 18170 | `Desired ECT` | 24 of 24 | 91 | 90.5 to 105.5 | — | — |
| 18060 | `Fan Desired % vs. ECT vs. Desired ECT` | 48 of 51 | 19.9997 to 91.9998 | 0 to 89.9002 | 17 | — |
| 14001 | `Misfire Cylinder Mode Event Time - Idle (Not Moving)` | 221 of 221 | 40 to 13638 | 20 to 6819 | — | ×2 in every changed cell |
| 14029 | `Misfire Cylinder Mode Event Time - Idle 2nd Order` | 221 of 221 | 42 to 12286 | 21 to 6143 | — | ×2 in every changed cell |
| 14042 | `Maximum Airflow vs. RPM` | 9 of 9 | 76.5625 to 511.992 | 38.2812 to 307.562 | — | — |
| 14043 | `Maximum Airflow vs. IGNV` | 3 of 9 | 139.406 to 511.992 | 69.7031 to 376.195 | — | — |
| 14044 | `Maximum Airflow Delta vs. TPS` | 9 of 9 | 48.7969 to 510 | 24.3984 to 255 | — | ×2 in every changed cell |
| 14045 | `Maximum MAP Delta vs. TPS` | 9 of 9 | 32.4844 to 255.992 | 16.2422 to 255 | — | — |
| 14014 | `Misfire Revolution Mode Event Time - Normal` | 136 of 323 | 38 to 1269 | 19 to 634.5 | — | ×2 in every changed cell |
| 14005 | `Misfire Cylinder Mode Event Time - Normal` | 442 of 442 | 7 to 29000 | 3.5 to 14500 | — | ×2 in every changed cell |
| 14008 | `Misfire Cylinder Mode Event Time - Normal 2nd Order` | 306 of 442 | 19 to 29000 | 9.5 to 14500 | — | ×2 in every changed cell |
| 33209 | `Crank Mode Airflow, Base` | 153 of 153 | 16 to 33.25 | 8 to 27.25 | — | — |
| 12964 | `Knock Sensor Threshold Mult Cyl5` | 68 of 68 | 6.2002 to 10 | 3.2002 to 7 | — | +3 in every changed cell |

## Inferences

None of these is confirmed.

- **Uniform changes:** the same offset or multiple across a whole table looks
  deliberate. The names say what each parameter is, but not why it was changed or
  whether it is active in this application.
- **20090 columns 8 to 10:** treated as unused or default slots, because the car has
  seven speeds. Stock holds 0.478, 6000 and 3.88e−28 there; the tune holds 0.454,
  0.45 and 0.45.

## Unresolved

- **Tune-side ratios.** `Trans Gear Ratios For Speed Matching` (20265) holds 2.289,
  1.611, 1.208, 1, 0.818, 0.675, 0.454 in the tune, which match none of the published
  sets found. `Trans Gear Ratios` (20090), `Trans Gear Ratios Min` (20261),
  `Trans Gear Ratios Max` (20262) and `Upper N/V Ratio Limit Per Gear For Clutch Slip
  Diagnostics` (20855) also differ from stock. In the tune, 20090's 5th and 6th
  (0.813, 0.672) differ from 20265's (0.818, 0.675); in stock the two tables agree.
  The names and stored differences are confirmed; why the values differ is unknown.
  The tune filename contains "RATIO FIX", but no link is established.
- **`Trans Reverse Gear Ratio` (20005).** 3.16 in the tune and 3.27 in stock. The
  name is confirmed; why the value differs is unknown.
- **Stock-file history.** The stock file is believed to be the original untouched
  read of this car. The files do not prove that.
- **Why values differ.** All 100 records are now named, but a name does not
  establish the tuner's intent or whether the parameter is active in this
  application.
- **The 16 downgraded candidates.** Record order varies between exports. See
  [`03-stock-comparison.md`](03-stock-comparison.md).

## Parameters included in the wider template

These are the 101 names in the wider template's names export. All are bound by
VCM Editor: 100 to the core records, and `Master DTC List` to ID 50, which is not
one of the core records. That binding does not decode the template's post-table
entry, which stays structurally unmapped.

The names export has no IDs, and record order changes between exports, so no name
was assigned by position. The list is alphabetical so that its order implies
nothing.

| Name | Status |
|---|---|
| `Burst Knock Retard vs. Cylair Delta` | Confirmed: ID 12765 |
| `C.A.G.S. Disable Speed` | Confirmed: ID 5321 |
| `C.A.G.S. Disable TPS` | Confirmed: ID 5300 |
| `C.A.G.S. Min Coolant Temp` | Confirmed: ID 5310 |
| `Cat O2 Storage Feature` | Confirmed: ID 26462 |
| `CFCO Enable RPM` | Confirmed: ID 2298 |
| `Crank Mode Airflow, Base` | Confirmed: ID 33209 |
| `Desired ECT` | Confirmed: ID 18170 |
| `Desired Throttle Pressure Drop` | Confirmed: ID 33462 |
| `DoD Disable RPM` | Confirmed: ID 2438 |
| `DoD Enable` | Confirmed: ID 246 |
| `DoD Enable ECT` | Confirmed: ID 2436 |
| `Dynamic Airflow High RPM Disable` | Confirmed: ID 3003 |
| `Dynamic Airflow High RPM Re-Enable` | Confirmed: ID 3033 |
| `Dynamic Airflow Zone - RPM Boundaries` | Confirmed: ID 12171 |
| `Dynamic Airflow Zone DoD - PRatio Boundaries` | Confirmed: ID 32841 |
| `Fan Desired % vs. ECT vs. Desired ECT` | Confirmed: ID 18060 |
| `Fuel Cutoff RPM (In Gear)` | Confirmed: ID 12050 |
| `Fuel Cutoff RPM Hysteresis` | Confirmed: ID 2062 |
| `Fuel Cutoff RPM vs. ERT vs. ECT` | Confirmed: ID 12063 |
| `Fuel Pump Leading Edge Angle` | Confirmed: ID 17062 |
| `Fuel Pump Trailing Edge Angle` | Confirmed: ID 17063 |
| `Fuel System Minimum Voltage` | Confirmed: ID 18102 |
| `IAT Spark Advance Correction - Add` | Confirmed: ID 12621 |
| `Idle External Load` | Confirmed: ID 33740 |
| `Idle Immediate Prop` | Confirmed: ID 33617 |
| `Idle Speed Control Reserve` | Confirmed: ID 33720 |
| `Injector SOI Base` | Confirmed: ID 33913 |
| `Knock Retard Amount` | Confirmed: ID 12742 |
| `Knock Retard Recovery Rate` | Confirmed: ID 12744 |
| `Knock Sensor Threshold Mult Cyl1` | Confirmed: ID 12960 |
| `Knock Sensor Threshold Mult Cyl2` | Confirmed: ID 12961 |
| `Knock Sensor Threshold Mult Cyl3` | Confirmed: ID 12962 |
| `Knock Sensor Threshold Mult Cyl4` | Confirmed: ID 12963 |
| `Knock Sensor Threshold Mult Cyl5` | Confirmed: ID 12964 |
| `Knock Sensor Threshold Mult Cyl6` | Confirmed: ID 12965 |
| `Knock Sensor Threshold Mult Cyl7` | Confirmed: ID 12966 |
| `Knock Sensor Threshold Mult Cyl8` | Confirmed: ID 12967 |
| `Launch Assist Idle RPM` | Confirmed: ID 33610 |
| `MAF Airflow vs. Output Frequency` | Confirmed: ID 12160 |
| `MAF Freq Test ERT Min` | Confirmed: ID 4002 |
| `Main Spark vs. Airmass vs. RPM Open Throttle, High Octane` | Confirmed: ID 12600 |
| `Main Spark vs. Airmass vs. RPM Open Throttle, Low Octane` | Confirmed: ID 12601 |
| `Manual Trans Spark Smoothing (RDSC) Master Enable` | Confirmed: ID 270 |
| `Master DTC List` | Confirmed: ID 50 |
| `Max Desired Pressure` | Confirmed: ID 6975 |
| `Maximum Airflow Delta vs. TPS` | Confirmed: ID 14044 |
| `Maximum Airflow vs. IGNV` | Confirmed: ID 14043 |
| `Maximum Airflow vs. RPM` | Confirmed: ID 14042 |
| `Maximum Idle Speed` | Confirmed: ID 2214 |
| `Maximum MAP Delta vs. TPS` | Confirmed: ID 14045 |
| `Maximum RPM to Disable DFCO` | Confirmed: ID 2291 |
| `Maximum RPM to Disable DFCO w/TCC Unlocked` | Confirmed: ID 2318 |
| `Minimum Final Spark Reduced Power Mode` | Confirmed: ID 12703 |
| `Minimum Idle Speed Security` | Confirmed: ID 7298 |
| `Minimum RPM to Allow DFCO` | Confirmed: ID 2290 |
| `Minimum RPM to Allow DFCO w/TCC Unlocked` | Confirmed: ID 2317 |
| `Misfire Cylinder Mode Event Time - Idle (Not Moving)` | Confirmed: ID 14001 |
| `Misfire Cylinder Mode Event Time - Idle 2nd Order` | Confirmed: ID 14029 |
| `Misfire Cylinder Mode Event Time - Normal` | Confirmed: ID 14005 |
| `Misfire Cylinder Mode Event Time - Normal 2nd Order` | Confirmed: ID 14008 |
| `Misfire Revolution Mode Event Time - Normal` | Confirmed: ID 14014 |
| `Number of Variable Camshafts` | Confirmed: ID 277 |
| `P0068 Test - Enable RPM` | Confirmed: ID 4042 |
| `P0101, P0106, P0121 Perf Test - Max ECT` | Confirmed: ID 4041 |
| `P0101, P0106, P0121 Perf Test - Min ECT` | Confirmed: ID 4040 |
| `PE/COT Spark Advance Correction (Alcohol) vs. RPM vs. EQ Ratio` | Confirmed: ID 12635 |
| `Power Enrich Delay RPM` | Confirmed: ID 2405 |
| `Power Enrich Enable Pedal` | Confirmed: ID 12419 |
| `Power Enrich EQ Ratio` | Confirmed: ID 12400 |
| `Power Enrich EQ Ratio (Alcohol)` | Confirmed: ID 12403 |
| `Power Enrichment Enable Torque %` | Confirmed: ID 12418 |
| `Pressure Ratio Max - Fault A` | Confirmed: ID 3230 |
| `Pressure Ratio Max - Fault B` | Confirmed: ID 3231 |
| `Reverse Lockout Disable VSS` | Confirmed: ID 5341 |
| `Reverse Lockout Enable VSS` | Confirmed: ID 5340 |
| `Rolling Idle Speed` | Confirmed: ID 12098 |
| `RPM Limit Accel Thresh vs. Accel` | Confirmed: ID 12067 |
| `RPM Limit Extreme Cutoff` | Confirmed: ID 2068 |
| `RPM Limit Extreme Resume` | Confirmed: ID 2069 |
| `RPM Limit Oil Temperature` | Confirmed: ID 12072 |
| `Speed Limiter` | Confirmed: ID 9010 |
| `Startup Idle Speed Gear` | Confirmed: ID 33600 |
| `Startup Idle Speed PN` | Confirmed: ID 33601 |
| `Target Idle Speed vs. Coolant Temp` | Confirmed: ID 12081 |
| `Throttle Area % Max vs. RPM` | Confirmed: ID 33014 |
| `Throttle Area Max` | Confirmed: ID 3211 |
| `Throttle Max Area vs Throttle Inlet Air Pressure` | Confirmed: ID 26416 |
| `Trans Gear Ratios` | Confirmed: ID 20090 |
| `Trans Gear Ratios For Speed Matching` | Confirmed: ID 20265 |
| `Trans Gear Ratios Max` | Confirmed: ID 20262 |
| `Trans Gear Ratios Min` | Confirmed: ID 20261 |
| `Trans Reverse Gear Ratio` | Confirmed: ID 20005 |
| `Upper N/V Ratio Limit Per Gear For Clutch Slip Diagnostics` | Confirmed: ID 20855 |
| `Variable Cam use Oil Pressure` | Confirmed: ID 281 |
| `VE Normal - Constant Coeff` | Confirmed: ID 13400 |
| `VE Normal - MAP Coeff` | Confirmed: ID 13407 |
| `VE Normal - MAP.RPM Coeff` | Confirmed: ID 13409 |
| `VE Normal - MAP² Coeff` | Confirmed: ID 13410 |
| `VE Normal - RPM Coeff` | Confirmed: ID 13412 |
| `VE Normal - RPM² Coeff` | Confirmed: ID 13414 |

## How the mapping was confirmed

A binding is confirmed when either of these is true:

1. VCM Editor displays the parameter name and `[ECM] ID` together.
2. A single-parameter `.htt` export parses to exactly one ID.

A single-parameter export holding no records confirms nothing. Every binding here
used method 1: 12050 and 20090 in VCM Editor's normal view on 6 Nov 2026, and the
other 99 in its Template Editor on 7 Nov 2026. Neither method changes a calibration
value.
