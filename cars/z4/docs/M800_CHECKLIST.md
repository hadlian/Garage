# M800 mapping checklist — IO and communications

Ten items. Six are done — 1 is partly done, and 3, 5, 6, 7 and 9 are answered; each says so where it stands. What is left worth a trip is the block immediately below.

Nothing here touches the fuel or ignition tables except item 6, which touches exactly one cell of one on purpose, and item 8, which reshapes an axis and must never be sent to the ECU.

## Next trip — two saves, made separately from the same baseline

Both start from source/Z4 config 12_19_25test.e35 and neither is chained off the other. That is not pedantry: Z4 SensorTest.e35 was saved on top of Z4 DigTest.e35 and had to be isolated by diffing against that file instead of the baseline, which is how two saves' worth of changes ended up attributed to one of them. Open the baseline, make save 1, close without keeping it, open the baseline again, make save 10. Neither goes to the ECU.

| Save | Screen | Do | Write down | What it settles |
|---|---|---|---|---|
| 1 | Digital Input Functions — the submenu beside Auxiliary Output Functions, NOT Input Pins Setup | Set the six Sw In slots to six DIFFERENT functions, spread ACROSS the list, at least one from the far end (Start/Stop Switch, Pulse Measure (Scaled), Monitor). Leave Dig In 1-4 alone. Save As Z4 DigFunc.e35 | What each of the six read BEFORE, and exactly what you set each to | Whether the stored byte is the position in ECU Manager's list or the function's own NUMBER. Only 0 and 1 are anchored and both sit where every numbering agrees, so only a function from the far end separates the rules. |
| 10 | Adjust > Fuel > Compensations > Air Temp — the AXIS editor, not the cells | Change ONE breakpoint: the first site, -50 to -45. Nothing else. Save As Z4 AxisAttrib.e35 | How many sites that axis has — the count is on the same screen and is a separate open question | Which of 0x0AFD8 / 0x0B022 is Fuel AT Comp's temperature axis. Whichever moves is its; the other is Fuel ET Comp's by elimination, and the last two of the four comp-axis attributions close. |
| — | both | Do NOT send either to the ECU. | — | Save 1 reassigns switch inputs. Save 10 is worse: save 8 established that changing an axis breakpoint makes ECU Manager rewrite the whole table body to renormalise it, so an axis edit is a table-corrupting operation on any file you would flash. |

→ For save 1, spread matters more than count. Six functions bunched at the top of the list would confirm a position rule and a number rule equally well and settle nothing — which is exactly how the aux table stayed wrong. One from the end is worth three from the start.

→ For save 10, one breakpoint is enough and two would be worse: the point is to see which single copy moves, and moving more of the axis only widens the diff without sharpening it.

→ Leave Dig In 1-4 alone in save 1. They read Speed Measure and they are the car's four wheel-speed inputs — the input pin array independently puts those channels on Dig1-Dig4. Changing them costs the car its speed signal.

→ The 11 Aug trip's three all landed, and corrected four things between them: Ign MAP Comp was being reported at half size; the channel ids are 0-based into ECU Manager's own list, taking 17 named channels to 78; the data sets are two sets of 64 rather than eight of sixteen; and Boost Control shares a byte with a selected Off, so those two can never be told apart in a file. Items 3, 5 and 9 carry the detail.

## Protocol

1. Always start from the same baseline — source/Z4 config 12_19_25test.e35. Never chain edits off a previous test file: Z4 SensorTest.e35 was chained off Z4 DigTest.e35 and had to be isolated by diffing against that instead of the baseline. Save new tunes into source/m800-tunes/.
2. Give every field in a save a DIFFERENT value. The diff shows one run per field; you match run to field by the value you typed. Same value twice and the two runs become indistinguishable.
3. Write down what each field read BEFORE you change it. The before/after pair is what pins an ENCODING rather than merely locating a byte — save 7's 2.5 stored as 0x05 is what gave Ign AT Comp its s8 x0.5 scale, which the after value alone could not. But one pair is not always enough, and the aux table is the standing warning: aux 5's 101-to-0 pair (0x0B to 0x01) fits the function-number rule AND the retired list-position rule equally well, because 101 - 90 and 101's index in the function list are the same number. When a single anchor can be read two ways, record both readings and get a second anchor — see encodings.aux_function.
4. Save As a new filename. Do not overwrite, do not send to the ECU.
5. One save per section, then run the diff before moving on.

After each save:

```bash
python cars/z4/tools/diff_e35.py "cars/z4/source/Z4 config 12_19_25test.e35" "cars/z4/source/m800-tunes/<newfile>.e35" --survey cars/z4/source/m800-tunes --map formats/e35_map.json --record "save 1 - digital inputs"
```

---

## Save 1 — Digital and switch input FUNCTIONS — settle the enum, not the location

**Screens:** the Digital Input Functions submenu — NOT Input Pins Setup

**Partly done.** The table was located on 2026-08-11 without a save at all: ten bytes at 0x06FA4, Dig In 1-4 then Sw In 1-6. What is still open is what the VALUES mean. Two are anchored — 0 is Off, and 1 is Speed Measure, corroborated by the input pin array putting the four wheel-speed channels on Dig1-Dig4. The other thirty names are read off ECU Manager's list by position, which is the inference that was wrong for the aux outputs.

READ THE SCREEN NAME. This save was attempted on 2026-08-09 and landed on the wrong one: the edits went into Input Pins Setup, which reassigns which PIN a channel reads, and the resulting diff was written up as a digital-function table it had never touched. The functions live in their own submenu, beside Auxiliary Output Functions. What is wanted now is six DIFFERENT functions on the six Sw In slots, spread ACROSS the list rather than bunched at the top — the aux table proved a byte can agree with its list position for every low value and diverge higher up, so one function from the end of the list is worth more than three from the start. Leave Dig In 1-4 alone: they are the wheel speeds, and changing them costs the car its speed inputs.

| Field | Reads now | Set to |
|---|---|---|
| Dig In 1-4 | Speed Measure (all four) | LEAVE ALONE — these are the wheel speeds |
| Sw In 1 | Off | Start/Stop Switch |
| Sw In 2 | Off | Pulse Measure (Scaled) |
| Sw In 3 | Off | Monitor |
| Sw In 4 | Off | Gear Shift Down |
| Sw In 5 | Speed Limit? | Beacon |
| Sw In 6 | Off | Brake |

Save as `Z4 DigTest.e35`.

---

## Save 2 — Analog inputs and sensors

**Screens:** Sensor Setup · Input Setup · Wide Band Lambda Setup

This is the save that produces the actual pinout — which analog pin carries which sensor. Change as many analog inputs as the screen exposes, each to a different sensor.

| Field | Reads now | Set to |
|---|---|---|
| AV1 – AV8 function |  |  |
| AT1, AT2 function |  |  |
| Throttle Position Hi/Lo |  |  |
| Wide Band Lambda — Sensor Type (LA1) |  |  |
| Wide Band Lambda — Calibration Number (LA1) |  |  |

Save as `Z4 SensorTest.e35`.

→ If LA1 Sensor Type moves 0x0603E, that field is confirmed as Sensor Type rather than merely 'a lambda setting'.

→ If LA1 Calibration Number moves 0x06046, the 0x64 0x64 pair is confirmed too.

---

## Save 3 — Auxiliary outputs — confirm the function-number rule, and settle Off vs Boost Control

**Screens:** Aux Output Setup

**Partly done.** Largely superseded 2026-08-09: the Auxiliary Output Functions submenu named all eight outputs against the stored bytes, which pinned the run to aux 1 and settled the encoding — see encodings.aux_function. What this save is still worth is the last row: no output on this car uses Boost Control (function 1), and a selected Off also stores 0x01, so those two states are indistinguishable in the file until one edit separates them.

Expected bytes are computed under the CORRECTED rule — stored byte = function number for 0-9, function minus 90 for the 100-series. They are predictions, not readings; if any lands elsewhere the corrected rule is wrong and encodings.aux_function needs re-opening. (Earlier revisions of this table assumed the retired 'list position + 1' rule and predicted 0x17, 0x15, 0x1B for rows 1, 2 and 6; those were wrong. Rows 3 and 4 are unchanged because 107 and 104 give the same byte under both rules — which is the coincidence that let the wrong rule survive.)

| Aux | Reads now | Set to | Expected byte |
|---|---|---|---|
| 1 | Drive by Wire (5) | Spray Bars (114) | 0x18 |
| 2 | DBW Idle (6) | Slip Warning (112) | 0x16 |
| 3 | Lambda Heater (9) | Gear Change Light (107) | 0x11 |
| 4 | Lambda Heater (9) | A/C Clutch (104) | 0x0E |
| 5 | Fuel Pump (101) | Boost Control (1) | 0x01 — the one that matters |
| 6 | Aux Table (3) | Power Hold (118) | 0x1C |

Save as `Z4 AuxTest.e35`.

→ Rows 1-4 and 6 are a confirmation pass: if all five land as predicted, the function-number rule is proven across the 100-series rather than resting on the submenu screenshot alone.

→ Row 5 is the only unobserved thing left in this table. If Boost Control stores 0x01, then 0x01 is genuinely ambiguous between it and a selected Off, and encodings.aux_function must say so permanently — no file can tell them apart. If it stores anything else, 0x01 means Off uniquely and the open_edge closes.

→ The 'reads now' column here is filled in from the submenu screenshot rather than left blank, so a mismatch when you open the screen is itself a finding — it would mean the aux configuration has changed since 2026-08-09.

---

## Save 4 — Communications

**Screens:** Communications > CAN Setup · RS232 Telemetry Setup · Setup Custom Data Sets · MDD Setup

The custom data set is very likely the 77-entry list already mapped at 0x0003A — adding one channel there confirms it and tells us which screen owns it.

| Field | Reads now | Set to |
|---|---|---|
| CAN address / base ID |  | something distinctive, e.g. 0x7A0 |
| CAN baud rate |  | any other rate |
| CAN mode / data set |  |  |
| RS232 telemetry enable or rate |  |  |

Save as `Z4 CommsTest.e35`.

---

## Item 5 — Read two things off the logging setup — no save needed

**Screens:** Communications > Setup Custom Data Sets, or the logging setup list

**Partly done.** DONE 2026-08-11, and both questions answered at once by a screenshot of the Custom Data Sets dialog. The first selected channel is RPM against a stored id of 0, so the ids are ZERO-BASED — and they index ECU Manager's own channel list rather than the master.chl list this map had been naming from. 78 of the car's 79 selected channels now resolve, against 17 before. The dialog also showed the region is TWO sets of 64 rather than eight of sixteen. See channel_id_base.

This settles 392 channel names for the price of looking at a screen. ECU Manager's own channel list has been extracted from WinEMP.exe and the .e35's selection ids demonstrably index into it — 51 of 51 consecutive id pairs land on consecutive names. What is not known is whether id N is the Nth name or the N+1th, and the car's own data argues both ways. Either answer below fixes it.

| Question | Answer |
|---|---|
| What is the FIRST channel in the selected list? | if RPM, ids are 0-based; if something else, note what |
| Is 'Aux Out1 Duty Cycle' among the selected channels? | yes means 1-based, no means 0-based |

→ Those two answers disagree only if something else is going on, in which case write down both and stop — that is a finding in itself.

→ With the offset fixed, the 60 channels the schematic currently prints as bare ids all resolve, and the leading 0 in the selection list stops being a mystery.

---

## Save 6 — Identify one table — the only way in

**Screens:** any table you can name that is NOT already in calibration_tables.tables

**Partly done.** Largely superseded 2026-08-09: seven tables were anchored by screenshots, and formats/e35_schema.json (mined from WinEMP.exe) now types every remaining table — a screenshot of any named screen lands in a prepared slot. This item remains only as the method note for naming those slots.

The tuning tables ARE in the file, unencrypted and table-shaped: 173 ascending u16 runs, an axis at 0x01004 reading 0, 500, 550, 600 on this car against 0, 673, 704, 753 on the factory file, and a block at 0x01FBA of ten rows of twenty at a 0x28 stride. Change ONE cell, in a table you can name, to a distinctive value — and write down what it read before, because the before/after pair is what decodes it rather than merely locating it.

| Field | Reads now | Set to |
|---|---|---|
| Table name (write it down exactly) |  |  |
| Which cell — its RPM site and its load site |  |  |
| The value in that cell |  | something unmistakable |

Save as `Z4 TableTest.e35`.

→ One changed u16 in a 73,728-byte file is unmissable in the diff, and it gives the table, its stride and both its axes at once — the same way one aux edit gave the whole aux table.

→ Repeat per table. Each is cheap once the first has shown you the shape.

---

## Save 7 — Locate the zero tables — the ignition comps

**Screens:** Adjust > Ignition > Compensations > Air Temp · Eng Temp · MAP · Comp 1 · Comp 2

All five read zero everywhere (verified by screenshot 2026-08-09), which makes them invisible to value-search — the one table class only an edit can locate. Set ONE cell in EACH to the DISTINCT value below, all five in one save. The diff pins all five tables at once. (It does NOT settle the axis attribution, which this note used to promise: putting a value in a table body never moves that table's axis, and save 7 in fact moved none of the four copies. Two of the four were attributed on 2026-08-11 by site count instead — see calibration_tables.open_questions.)

| Table | Cell | Set to |
|---|---|---|
| Ign AT Comp | Load 0, AT -50 | 2.5 |
| Ign ET Comp | Load 0, ET -50 | 3.5 |
| Ign MAP Comp | first cell | 1.5 |
| Comp 1 | first cell | 0.5 |
| Comp 2 | first cell | 1.0 |

Save as `Z4 IgnComps.e35`.

→ Five tables located in one diff, and the exe schema's typed-but-unnamed records in the zero field get their names.

→ Set the cells back to 0.0 afterwards (or simply do not save again) — the working file is untouched either way.

---

## Save 8 — Locate the axis site-count fields

**Screens:** Fuel Main's RPM axis editor

Every axis reads correctly by the ascending-run heuristic, but the ECU must store site COUNTS somewhere and no read has found them. Removing one site moves the count field in the diff — and probably reveals the whole count array for every axis at once. TEST FILE ONLY: an axis change re-shapes the table's interpolation; never send this save to the ECU.

| Field | Reads now | Set to |
|---|---|---|
| Number of RPM sites (or delete the 9000 site) | 19 sites, 0-9000 | 18 sites |

Save as `Z4 AxisCount.e35`.

---

## Item 9 — Read one cell to settle the Ign MAP Comp scale — no save needed

**Screens:** Adjust > Ignition > Compensations > MAP, with Z4 IgnComps.e35 open

**Partly done.** DONE 2026-08-11. The cell displays 1, and the field refuses decimals, so Ign MAP Comp is integer degrees at scale x1 — this map had been reading it s8 x0.5 and reporting every value in that table at half its real size. The three confirmation rows read back exactly as typed (2.5, 3.5, 5), so the save-7 attribution stands. Ign AT and Ign ET keep x0.5: the family is genuinely mixed, and which fields accept a decimal is what separates them.

OPEN THE RIGHT FILE. The value that decides this exists only in source/m800-tunes/Z4 IgnComps.e35, where save 7 put it — 0x01 at 0x0469D. The car's own tune reads 0x00 there and would settle nothing. Save 7 typed 1.5 into the first cell and the file stored 1, which is consistent with two different readings and they disagree by a factor of two: either the field is integer-degrees like Gear Comp and Ign Comp 1/2 (so 1.5 snapped to 1, scale x1), or the scale is s8 x0.5 like Fuel AT Comp and Ign AT/ET Comp (so the stored 1 means 0.5). The parser currently assumes x0.5. While you are on this screen the other three save-7 cells are worth a glance too — they are already confirmed and should read back exactly as typed.

| Question | Answer |
|---|---|
| What does Ign MAP Comp's first cell DISPLAY in IgnComps.e35? | if 0.5, the scale is s8 x0.5 and the parser is already right; if 1, the scale is x1 |
| Ign AT Comp (Load 0, AT -50) — confirmation only | expected 2.5 |
| Ign ET Comp (Load 0, ET -50) — confirmation only | expected 3.5 |
| Ign Gear Comp, first cell — confirmation only | expected 5 |

→ If it reads 1, calibration_tables.tables['Ign MAP Comp'].scale changes 0.5 -> 1 and every value that table has ever reported was half its real size. That is the only live way this map is currently WRONG rather than merely incomplete, which is why it leads the next-trip list.

→ If any of the three confirmation rows disagrees with its expected value, stop and write down all four — that would mean the save-7 attribution is wrong, not just the scale.

---

## Save 10 — Move one comp-table breakpoint — attribute the last two temp axes

**Screens:** Adjust > Fuel > Compensations > Air Temp, the AXIS editor (not the cells)

Four temperature axis copies serve the four temperature comps. Two are now attributed by site count — Ign AT Comp reads the 18-site copy at 0x0B92C and Ign ET Comp the 20-site copy at 0x0B976, each matching the column where its table goes stale. The fuel pair cannot be separated that way, because both its copies hold 26 sites on this car. An edit settles it in one save: change ONE breakpoint on Fuel AT Comp's temperature axis and see which of 0x0AFD8 / 0x0B022 moves. That names both, since the other is Fuel ET Comp by elimination.

| Field | Reads now | Set to |
|---|---|---|
| Fuel AT Comp — first axis site | -50 | -45 |
| everything else |  | leave alone |

Save as `Z4 AxisAttrib.e35`.

→ Whichever copy moves is Fuel AT Comp's, and 0x0AFD8 versus 0x0B022 stops being a coin toss. Both fuel entries go from candidate to confirmed, and with the ignition pair already probable the four-copy question closes.

→ TEST FILE ONLY. Save 8 established that changing an axis breakpoint makes ECU Manager rewrite the table body to match the new interpolation — a table-corrupting operation on any file you would send to the ECU. Never flash this save.

→ While the axis editor is open, the site COUNT is on the same screen. Write down how many sites Fuel AT Comp's axis has: that is the other half of a question this map has had open since save 8.

---

**Note.** Alarms are barely an M800 feature and maths channels are not a feature of either box. The M800 has User Channel 1-8, engine-protection limits, Aux Tables and the Driver Warning Alarm aux function; the C1212 has real alarms but no user-programmable arithmetic. A computed value that needs to reach the dash must be built in the ECU and sent over CAN.
**Note.** Item 5 is free and item 6 costs one save. Between them they are worth more than the other four combined: one resolves every unnamed channel on the schematic, the other opens the part of the file nothing has read.

<!-- generated from e35_map.json — edit that, not this -->
