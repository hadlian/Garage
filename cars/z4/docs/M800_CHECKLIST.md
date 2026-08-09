# M800 mapping checklist — IO and communications

Six items in ECU Manager. The first needs no save at all and is the cheapest thing on this list — do it while the tune is open for anything else.

Nothing here touches the fuel or ignition tables except item 6, which touches exactly one cell of one on purpose.

## Protocol

1. Always start from the same baseline — source/Z4 config 12_19_25test.e35. Never chain edits off a previous test file. Z4 LambdaChange.e35 already holds two edits, which is why its diff shows four runs instead of one. Save new tunes into source/m800-tunes/.
2. Give every field in a save a DIFFERENT value. The diff shows one run per field; you match run to field by the value you typed. Same value twice and the two runs become indistinguishable.
3. Write down what each field read BEFORE you change it. The before/after pair is what pins the encoding — that is how 101 to 0 proved the aux byte is a list position rather than a function number.
4. Save As a new filename. Do not overwrite, do not send to the ECU.
5. One save per section, then run the diff before moving on.

After each save:

```bash
python cars/z4/tools/diff_e35.py "cars/z4/source/Z4 config 12_19_25test.e35" "cars/z4/source/m800-tunes/<newfile>.e35" --survey cars/z4/source/m800-tunes --map formats/e35_map.json --record "save 1 - digital inputs"
```

---

## Save 1 — Digital and switch inputs

**Screens:** Input Setup > digital inputs

Ten fields sharing one function list (Gear Shift Up, Gear Shift Down, Monitor, Pulse Measure (Scaled), Start/Stop Switch, ...). Pick ten different functions; if the list is shorter, use each once and leave the rest.

| Field | Reads now | Set to |
|---|---|---|
| Dig In 1 |  |  |
| Dig In 2 |  |  |
| Dig In 3 |  |  |
| Dig In 4 |  |  |
| Sw In 1 |  |  |
| Sw In 2 |  |  |
| Sw In 3 |  |  |
| Sw In 4 |  |  |
| Sw In 5 |  |  |
| Sw In 6 |  |  |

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

## Save 3 — Auxiliary outputs 1, 2, 3, 4, 6 — do this one first

**Screens:** Aux Output Setup

The table at 0x06F8E is located and aux 5 is confirmed. This save settles whether the run really starts at aux 1, and decodes the rest. The expected bytes assume the position+1 rule holds.

| Aux | Reads now | Set to | Expected byte |
|---|---|---|---|
| 1 |  | Spray Bars (114) | 0x17 |
| 2 |  | Slip Warning (112) | 0x15 |
| 3 |  | Gear Change Light (107) | 0x11 |
| 4 |  | A/C Clutch (104) | 0x0E |
| 6 |  | Power Hold (118) | 0x1B |

Save as `Z4 AuxTest.e35`.

→ If they land as predicted, the encoding is proven across the whole table and every aux decodes.

→ If they land shifted by one position, the run starts somewhere other than aux 1 and the map gets corrected.

→ The 'reads now' column matters most here — it directly answers whether aux 2 is really Drive by Wire, which ECU Manager says is Aux1-only.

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

This settles 392 channel names for the price of looking at a screen. ECU Manager's own channel list has been extracted from WinEMP.exe and the .e35's selection ids demonstrably index into it — 51 of 51 consecutive id pairs land on consecutive names. What is not known is whether id N is the Nth name or the N+1th, and the car's own data argues both ways. Either answer below fixes it.

| Question | Answer |
|---|---|
| What is the FIRST channel in the selected list? | if RPM, ids are 0-based; if something else, note what |
| Is 'Aux Out1 Duty Cycle' among the selected channels? | yes means 1-based, no means 0-based |

→ Those two answers disagree only if something else is going on, in which case write down both and stop — that is a finding in itself.

→ With the offset fixed, the 60 channels the schematic currently prints as bare ids all resolve, and the leading 0 in the selection list stops being a mystery.

---

## Save 6 — Identify one table — the only way in

**Screens:** any table you can name that is NOT main fuel or main ignition: lambda aim, a compensation table, the aux table

**Partly done.** Fuel Main and Ign Main were identified on 2026-08-07 from ECU Manager screenshots — see calibration_tables.tables. This item stays open for every OTHER table, and one cell-edit save would also settle the two RPM axes, which are probable on geometry rather than confirmed.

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

**Note.** Alarms are barely an M800 feature and maths channels are not a feature of either box. The M800 has User Channel 1-8, engine-protection limits, Aux Tables and the Driver Warning Alarm aux function; the C1212 has real alarms but no user-programmable arithmetic. A computed value that needs to reach the dash must be built in the ECU and sent over CAN.
**Note.** Item 5 is free and item 6 costs one save. Between them they are worth more than the other four combined: one resolves every unnamed channel on the schematic, the other opens the part of the file nothing has read.

<!-- generated from e35_map.json — edit that, not this -->
