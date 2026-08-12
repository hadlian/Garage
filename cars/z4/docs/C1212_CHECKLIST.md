# C1212 — what a controlled edit still buys

The four saves this checklist used to list are done, and none of them needs repeating: channel-to-pin binding, the alarm thresholds, the CHANL_D record layout and the CAN message layouts were all settled by reading the file. See the record layouts in the offset-map section of schematic/z4_pinout_schematic.html.

What is left in MAPPING is narrower: three saves, numbered 1-3 below, in value order, and only save 1 is worth a trip on its own. The format is known to diff cleanly — GUID churn on save is understood and suppressed by the tool — so the method is no longer in question.

But the best reasons to open this tool are not mapping at all: two faults on the car, found by cross-reading the dash against the PDM. They lead the next-trip block immediately below, which is numbered separately from the saves — its item 3 IS save 1.

## Do these first — one is a free READING that gates a fix, and two are FIXES rather than mapping

This list is not like the M800's. Only one of the three below is a mapping save; the other two are faults on the car that this repo found by cross-reading the dash against the PDM, and they have been sitting in the footnotes where nobody reads them. READ THIS BEFORE STARTING: items 1 and 2 change how the car behaves and must be SENT to the dash, then exported and added under cars/z4/source/ with the flash date in the commit message. Item 3 is the opposite — a mapping save that must NEVER be sent to the dash. Do not do them in one session without being clear which file is which.

| # | Open | Do | Write down | What it settles |
|---|---|---|---|---|
| 0 — READ FIRST, gates item 1 | At the car, ignition on, gearbox in REVERSE. ECU Manager online to the M800 is the easiest place; Gear is also on the dash. | Read TWO channels in reverse, and read them again in neutral and 1st for comparison: Gear, and Gear Sensor Voltage (the raw AV3 volts behind it). Nothing is changed and nothing is saved. | Six numbers: Gear and Gear Sensor Voltage, in reverse, in neutral and in 1st. | Whether item 1 is a dash job at all. The dash does not compute Gear - it RECEIVES it from the M800 on 0x5F0 byte 102, which gets it from an analogue gear position sensor on AV3 (diag range -1.000/6.000 V). A position sensor has a distinct voltage per gate so reverse should be visible; a ratio-derived gear never could. THREE OUTCOMES. (a) Gear reads something distinct, not 0 and not 1: item 1 is a dash job - a calculated channel, Reverse = Gear equals that value, bound to byte 6 at width 1. (b) Gear reads 0 but the VOLTAGE is distinct: the sensor sees reverse and the M800's gear table is not mapping it. That is an M800 calibration fix rather than a dash one, and the gear tables are already decoded. (c) Gear reads 1: indistinguishable from first gear, which is the exact failure item 1 warns about. Gear cannot be used at all and the fallback is a reverse switch into a spare dash digital input, bound to byte 6 the same way. |
| 1 — FIX, gets flashed | C1212 Dash Manager, the CAN transmit template for 0x118 ('Transmitt to PDM') | Bind a reverse flag to BYTE 6 at WIDTH 1 BYTE. Bytes 0, 2 and 4 are u16 RPM, Engine Temp and Diff Oil Temp; 6 and 7 are free. WIDTH MATTERS: the PDM reads offset 6 with DataSize 1 and mask 255, so a 16-bit binding at 6 puts the value's high byte there and a value of 1 lands in byte 7 - the lights would still never fire. The dash already binds Gear at width 1 in the compound, so width-1 bindings are supported. DO NOT BIND THE GEAR CHANNEL ITSELF: the PDM computes CDL3.Reverse Gear as byte 6 divided by 1, i.e. the raw byte, and pin 29 fires on Equal To 1 - so binding Gear would switch the reversing lights on in FIRST gear. BLOCKED ON ONE FACT: this dash has no reverse channel. All 113 user channels were searched and the only gear-related ones are Gear (a built-in, id 124) and Gearbox Temperature. Something has to produce a 1 in reverse - a calculated channel off Gear if Gear reports reverse distinctly, or a switch input - and what this car actually uses is not known. Establish that before opening the template. | What byte 6 held before, if anything | The back-up lights, which currently cannot come on at all. PDM pin 29 'back-up lights' fires on 'ign sw is ON AND CDL3.Reverse Gear = 1', and the PDM reads that channel from message 0 (0x118) offset 6 — a byte the dash never writes. The other three bindings on this message line up exactly, so the message itself is arriving; byte 6 is the only hole. Alternatively stop the PDM reading it, but then the lights need another source. |
| 2 — FIX, gets flashed | C1212 Dash Manager, the channel list | Give 'RF Tire Pressure' its own short name (it currently shares LFTP with 'LF Tire Pressure'), and give 'RR Tire Pressure' a short name at all — it has none. | Which four channels the 0x433 'Tire Pressure' template actually binds, and to which bytes | Two tyre-pressure channels that are indistinguishable on the dash and in the log tree. The write-down column is a genuine unknown, not a suspicion: this template is the one message in the file whose bindings cannot be read out. Its three real records carry a byte position of 0 and no channel at all, so what it receives is not recoverable here — see record_layouts.CAN_TEMPLATE_CHANNEL. A previous version of this row claimed the template took RF, LR and RR but not LF; that was read out of rows that are not bindings, and it is withdrawn. |
| 3 — mapping save, NEVER flashed | a fresh copy of cars/z4/source/C1212 Alsense.c1212v64 | Save 2 below: switch Communications Setup > CAN 1 > Options > Mode to J1939, change nothing else, Save As Alsense ModeTest.c1212v64 and RELOAD THE REAL CONFIG afterwards. Saves 1 and 3 are already done - PageTest and IdTest - so this is the only mapping save left. | What each field read before you changed it | The bus mode field at 0x111FC8, which is where the standard-versus-extended frame format actually comes from on this dash. It is a candidate on position alone: it reads 0, CAN is dropdown position 0, and 0 is also what dead space reads. One edit turns it into a decode. |

→ Item 0 is a free reading and it GATES item 1 — do it first, or item 1 may turn out not to be a dash job at all. Items 1 and 2 are the reason to go. Item 3 is worth doing only because you are already in the tool.

→ Saves 2 and 3 below (CAN bus mode, harvesting a built-in channel id) are not worth a trip. Do them if a later edit takes you back in. Save 2 now starts with a free READING of the CAN 2 tab that may settle it without an edit.

→ WITHDRAWN 2026-08-11: an earlier version of this block asked you to check a standard-versus-extended mismatch on 0x118. There is no evidence of one. The dash side of that comparison was not a decoded flag at all — the reader derived it from whether the upper bits at +0x1FB4 were set, and those bits are exactly what checklist save 2 exists to decode. The PDM side does have a real CANIdType field, but nothing has anchored which of 0 and 1 means extended. Two undecoded fields disagreeing is not a finding. Save 2 settles the dash half properly.

## Protocol

1. Always start from the same baseline copy of C1212 Alsense.c1212v64. Never chain edits.
2. Give every field in a save a DIFFERENT value, so runs can be matched to fields by value.
3. Write down what each field read BEFORE changing it — that is what decodes the field, not just locates it.
4. Save As a new filename. Do not send to the dash.
5. Run the diff after each save before moving on.

After each save:

```bash
python cars/z4/tools/diff_e35.py "cars/z4/source/C1212 Alsense.c1212v64" "cars/z4/source/<new>.c1212v64" --map formats/c1212_map.json --record "save 1 - display page"
```

---

## Save 1 — Display page assignment — the only real gap left

**Screens:** Display / screen setup

**Done.** DONE 2026-08-12 as Alsense PageTest.c1212v64. Moving Gear onto PRACTICE's Number 4 wrote GEAR at 0x1154C6+0x42 and took that slot's entry count at +0x9E from 1 to 2, with nothing else in the region moving. That gave the whole DISPLAY_FIELD_SLOT layout - 0xCC stride, label at +0x00, second entry at +0x42, count u16 at +0x9E - and established there are TWO display pages, not the four the gap-threshold guess produced. Status confirmed.

The 46 field labels are located but their grouping into screens is inferred from a gap threshold, and nothing in the file marks a page boundary. Move ONE field from one page to another and the run that changes is the page reference.

| Field | Reads now | Set to |
|---|---|---|
| A display field (note which, and which page it is on) |  | move it to another page |

Save as `Alsense PageTest.c1212v64`.

→ A short run inside the label region means the page is a field in the label record, and all 46 resolve at once.

→ A run somewhere else means pages are a separate structure that references the labels, and that structure is what to map next.

---

## Save 2 — CAN bus mode — the last frame-format question

**Screens:** CAN / communications

**Partly done.** REWRITTEN 2026-08-12, because BOTH halves of the original item were asking for the wrong thing, and the second half was wrong in the same way as the first. The RATE half landed (Alsense FlagTest.c1212v64): rate is not per-template at all but a bus-level option, one u16 at 0x111FCA, 1M = 1 and 500K = 2, now confirmed. The FRAME FORMAT half still asked for a template's standard/extended setting, and there is no such setting. A screenshot of the CAN 1 tab with the Mode dropdown open shows the format is decided at the BUS: Mode offers CAN or J1939, and J1939 is 29-bit extended by definition. So the remaining edit is a bus mode change and the field to watch is the candidate at 0x111FC8, not +0x1FB4. The whole item descended from one guess — that the template flag words carried direction, rate and frame format — and all three have now been found elsewhere, so nothing is left to ask of those words.

READING DONE 2026-08-12. It did NOT settle the field, but it killed the alternative. CAN 2 reads Mode CAN, Rate 1M - the same as CAN 1 - so no second enum position is named and an edit is still needed. What it settled is the LAYOUT: if 0x111FCC were CAN 2's mode, its value of 1 would have to mean J1939, and the screen says CAN. So 0x111FCC stays CAN 2 rate, the probable claim on it survives, and 0x111FCE (reads 0) becomes the best candidate for CAN 2's mode. Note the field ORDER that implies - mode, rate, rate, mode - is odd and unexplained, which is itself a reason to leave 0x111FC8 at candidate rather than promoting it on position alone. DO NOT LEAVE J1939 ON THE CAR — save it under the test name below and reload the real config before the dash is used, because J1939 on CAN 1 takes every device on that bus off the air.

| Field | Reads now | Set to |
|---|---|---|
| CAN 2 > Options > Mode (read only — just note what it says) |  | nothing — this is a free reading |
| CAN 1 > Options > Mode, only if CAN 2 also reads CAN |  | J1939 |

Save as `Alsense FlagTest.c1212v64`.

→ A move at 0x111FC8 confirms the bus mode field, and with it where the standard-versus-extended frame format is actually stored — the last open frame-format question on this dash.

---

## Save 3 — Harvest a built-in channel id

**Screens:** CAN / communications — a transmit template

**Done.** DONE 2026-08-12 as Alsense IdTest.c1212v64, and it paid far beyond the two ids it was asked for. The two channels landed at 0x0F736 and 0x0F754 - slots 0 and 1 of the FIFTH 16-record sub-array of the compound at 0xEECC - which established the sub-array geometry, and with it the channel ordering that has since named thirteen built-in ids. IT ALSO SURVIVED A SCARE: for an hour on 12 Aug this save appeared to have changed nothing, because the reader deduped templates by name and this config has two both called VCS TransmitCompound full, so the comparison ran against the wrong block. The save was sound; the reader was not.

Now that word 9 of a +0x00EA record is known to be the source channel id, any built-in channel's id can be read off by putting it in a CAN message. This converts 'the id table is inside Dash Manager' into something answerable one channel at a time. Bind two built-ins whose ids are unknown to two free bytes of an existing transmit template.

| Field | Reads now | Set to |
|---|---|---|
| A free byte of a transmit template | unbound | a built-in, e.g. Dig In 1 Speed |
| Another free byte | unbound | a different built-in |

Save as `Alsense IdTest.c1212v64`.

→ Read word 9 of the two new records straight out of the rebuilt schematic — no diffing needed, the parser resolves them.

→ Repeat for as many built-ins as matter; each save is cheap.

---

**Note.** On the car, not in the tool: the PDM reads CDL3.Reverse Gear from 0x118 byte 6 and the dash's transmit template for 0x118 binds bytes 0, 2 and 4 only. Either bind reverse gear to byte 6 on the dash, or stop the PDM reading it. WHAT IT COSTS, re-checked 2026-08-11 by parsing both files: PDM output pin 29 'back-up lights' fires on 'ign sw is ON AND CDL3.Reverse Gear = 1', so the reversing lights cannot come on at all. The failure is confined to that one byte — the PDM's other three bindings on message 0 (offsets 0, 2, 4 to CDL3.RPM, Engine temp, Diff temp) match the dash's template exactly, which is also the evidence that the message itself is arriving. Promoted to the next_trip list, because a fault that stops a light working does not belong in a footnote.
**Note.** Also worth fixing while you are in there, unrelated to mapping: 'RF Tire Pressure' and 'LF Tire Pressure' share the short name LFTP, so the two are indistinguishable on the dash and in the log tree. 'RR Tire Pressure' has no short name at all. Re-checked 2026-08-11 straight from the parsed channel list — LF Tire Pressure (LFTP), RF Tire Pressure (LFTP), LR Tire Pressure (LRTP), RR Tire Pressure with none. The short-name collision is solid. What is NOT known is what the 0x433 template binds: its three binding records carry no channel, so the message's contents cannot be read out of the file at all, and the earlier claim that it takes RF, LR and RR but not LF was read from rows that are not bindings — withdrawn the same day it was written. See record_layouts.CAN_TEMPLATE_CHANNEL.
**Note.** The C1212 has no maths channels. If you need a computed value on the dash, it has to be computed upstream — an M800 user channel or aux table — and sent over CAN.

<!-- generated from c1212_map.json — edit that, not this -->
