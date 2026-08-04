# C1212 mapping checklist — alarms, IO binding, display, CAN

Four saves in C1212 Dash Manager 6.4 map the parts the binary will not give up by reading.

The dash file is 1.4 MB against the M800's 72 KB, so expect larger diffs — but the same rule applies: one deliberate change per field, distinct values, and write down what it read before.

## Protocol

1. Always start from the same baseline copy of C1212 Alsense.c1212v64. Never chain edits.
2. Give every field in a save a DIFFERENT value, so runs can be matched to fields by value.
3. Write down what each field read BEFORE changing it — that is what decodes the field, not just locates it.
4. Save As a new filename. Do not send to the dash.
5. Run the diff after each save before moving on.
6. First save only: change ONE thing and nothing else. If the diff comes back enormous, the format rewrites or compresses on save and the method needs rethinking before you spend four saves on it.

After each save:

```bash
python tools/diff_e35.py "source/C1212 Alsense.c1212v64" "source/<new>.c1212v64" --map schematic/data/c1212_map.json --record "save 1 - channel on pin"
```

---

## Save 1 — Channel-to-pin binding — the important one

**Screens:** Inputs / pin setup

This is the gap the pin inventory cannot fill. Change which channel is assigned to ONE input pin, ideally one that already has a calibration so the record is fully populated. Change nothing else in this save.

| Field | Reads now | Set to |
|---|---|---|
| Input pin (note which one) |  |  |

Save as `Alsense PinTest.c1212v64`.

→ Two things come out at once: where the binding lives, and whether the format is diffable at all.

→ A handful of small runs means the method works. Tens of thousands of changed bytes means the file is rewritten wholesale on save and only structural reading will work.

---

## Save 2 — Alarms

**Screens:** Alarms

Three alarms exist: OVER RPM, ENGINE HOT, BATTERY LOW. Change a threshold on each — distinct, memorable values.

| Alarm | Threshold now | Set to |
|---|---|---|
| OVER RPM |  | 7777 |
| ENGINE HOT |  | 111 |
| BATTERY LOW |  | 9.9 |

Save as `Alsense AlarmTest.c1212v64`.

→ Distinctive values make the stored encoding fall out directly — 7777 is unmistakable in a hex dump whether stored raw, scaled by 10, or as a float.

→ If a threshold is stored scaled, two different alarms with known values give the scale factor immediately.

---

## Save 3 — Channel rename — proves the pin/channel link and the CHANL_D layout at once

**Screens:** Channel list, then look at the pin list

The pin list shows AV 8 as 'Rear Right Shock Pot'. That name is also a CHANL_D record. Whether the pin holds a copy of the name or a reference to the record is the whole question, and renaming answers it by observation before any diffing: rename the channel, then look at the pin row. If AV 8 now reads ZZTESTCHAN the pin references the record by index and the binding is an index we can find. If AV 8 still reads the old name they are independent copies.

| Field | Reads now | Set to |
|---|---|---|
| Channel long name 'Rear Right Shock Pot' | Rear Right Shock Pot | ZZTESTCHAN |
| Its short name | RRSP | ZZT |
| THEN: what does the AV 8 pin row say? | Rear Right Shock Pot | ← tell me this |

Save as `Alsense NameTest.c1212v64`.

→ The rename should land at +0x12 and +0x30 of one CHANL_D record, confirming that layout end to end.

→ Whatever the pin row says settles how pin-to-channel binding works, without needing to decode anything.

---

## Save 4 — CAN

**Screens:** CAN / communications

Change one receive template's CAN ID to something unmistakable, and one transmit rate.

| Field | Reads now | Set to |
|---|---|---|
| A receive template CAN ID |  | 0x7AB |
| A transmit rate |  | any other rate |

Save as `Alsense CanTest.c1212v64`.

→ The templates sit at 0x2050 stride from 0x006F90, so the run should land inside a known block and tell us the CAN ID's offset within it.

→ That would let every one of the 28 templates be decoded at once.

---

**Note.** Also worth fixing while you are in there, unrelated to mapping: 'RF Tire Pressure' and 'LF Tire Pressure' share the short name LFTP, so the two are indistinguishable on the dash and in the log tree. 'RR Tire Pressure' has no short name at all.
**Note.** The C1212 has no maths channels. If you need a computed value on the dash, it has to be computed upstream — an M800 user channel or aux table — and sent over CAN.

<!-- generated from c1212_map.json — edit that, not this -->
