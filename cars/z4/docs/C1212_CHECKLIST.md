# C1212 — what a controlled edit still buys

The four saves this checklist used to list are done, and none of them needs repeating: channel-to-pin binding, the alarm thresholds, the CHANL_D record layout and the CAN message layouts were all settled by reading the file. See the record layouts in the offset-map section of schematic/z4_pinout_schematic.html.

What is left in MAPPING is narrower: three saves, numbered 1-3 below, in value order, and only save 1 is worth a trip on its own. The format is known to diff cleanly — GUID churn on save is understood and suppressed by the tool — so the method is no longer in question.

But the best reasons to open this tool are not mapping at all: two faults on the car, found by cross-reading the dash against the PDM. They lead the next-trip block immediately below, which is numbered separately from the saves — its item 3 IS save 1.

## Do these three first — and note that two of them are FIXES, not mapping

This list is not like the M800's. Only one of the three below is a mapping save; the other two are faults on the car that this repo found by cross-reading the dash against the PDM, and they have been sitting in the footnotes where nobody reads them. READ THIS BEFORE STARTING: items 1 and 2 change how the car behaves and must be SENT to the dash, then exported and added under cars/z4/source/ with the flash date in the commit message. Item 3 is the opposite — a mapping save that must NEVER be sent to the dash. Do not do them in one session without being clear which file is which.

| # | Open | Do | Write down | What it settles |
|---|---|---|---|---|
| 1 — FIX, gets flashed | C1212 Dash Manager, the CAN transmit template for 0x118 ('Transmitt to PDM') | Bind Reverse Gear to BYTE 6. The template currently sends bytes 0, 2 and 4 only (RPM, Engine Temp, Diff Oil Temp). | What byte 6 held before, if anything | The back-up lights, which currently cannot come on at all. PDM pin 29 'back-up lights' fires on 'ign sw is ON AND CDL3.Reverse Gear = 1', and the PDM reads that channel from message 0 (0x118) offset 6 — a byte the dash never writes. The other three bindings on this message line up exactly, so the message itself is arriving; byte 6 is the only hole. Alternatively stop the PDM reading it, but then the lights need another source. |
| 2 — FIX, gets flashed | C1212 Dash Manager, the channel list | Give 'RF Tire Pressure' its own short name (it currently shares LFTP with 'LF Tire Pressure'), and give 'RR Tire Pressure' a short name at all — it has none. | Whether 'LF Tire Pressure' appears anywhere in the 0x433 'Tire Pressure' receive template | Two tyre-pressure channels that are indistinguishable on the dash and in the log tree. The write-down column is the interesting part: the 0x433 template receives RF, LR and RR but no LF, which fits the theory that RF was copied from LF and never fully renamed. Unverified — worth an eyeball while the screen is open, not yet a claim. |
| 3 — mapping save, NEVER flashed | a fresh copy of cars/z4/source/C1212 Alsense.c1212v64 | Save 1 below: the display page assignment edit. Save As Alsense PageTest.c1212v64. | What each field read before you changed it | Display page assignment — the only real gap left in the dash map, and the only one of the three saves worth a trip on its own. |

→ Items 1 and 2 are the reason to go. Item 3 is worth doing only because you are already in the tool.

→ Saves 2 and 3 below (template flag bits, harvesting a built-in channel id) are not worth a trip. Do them if a later edit takes you back in.

→ While you are in the CAN setup: the PDM declares its receive slots for 0x118-0x11B as EXTENDED ids while the dash transmits 0x118 as standard. The three working bindings on that message argue the message arrives anyway, so this is probably a difference in what the two tools mean by the field rather than a fault — but it costs nothing to look at, and if it IS real it would explain more than reverse gear.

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

The 46 field labels are located but their grouping into screens is inferred from a gap threshold, and nothing in the file marks a page boundary. Move ONE field from one page to another and the run that changes is the page reference.

| Field | Reads now | Set to |
|---|---|---|
| A display field (note which, and which page it is on) |  | move it to another page |

Save as `Alsense PageTest.c1212v64`.

→ A short run inside the label region means the page is a field in the label record, and all 46 resolve at once.

→ A run somewhere else means pages are a separate structure that references the labels, and that structure is what to map next.

---

## Save 2 — CAN template flag bits

**Screens:** CAN / communications

+0x1FB4 upper bits and +0x1FB8 are undecoded. Direction no longer needs them — it falls out of which channel word is populated — so this is for rate and frame format only. Change a transmit rate on one template and the frame format on another.

| Field | Reads now | Set to |
|---|---|---|
| One template's transmit rate |  | any other rate |
| One template's standard/extended setting |  | the other one |

Save as `Alsense FlagTest.c1212v64`.

→ Both runs should land at +0x1FB4 or +0x1FB8 of the templates you touched, which assigns the bits directly.

---

## Save 3 — Harvest a built-in channel id

**Screens:** CAN / communications — a transmit template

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
**Note.** Also worth fixing while you are in there, unrelated to mapping: 'RF Tire Pressure' and 'LF Tire Pressure' share the short name LFTP, so the two are indistinguishable on the dash and in the log tree. 'RR Tire Pressure' has no short name at all. Re-checked 2026-08-11 straight from the parsed channel list — LF Tire Pressure (LFTP), RF Tire Pressure (LFTP), LR Tire Pressure (LRTP), RR Tire Pressure with none. OBSERVED WHILE CHECKING, not established: the 0x433 'Tire Pressure' receive template carries RF, LR and RR but no LF at all, which would fit RF having been copied from LF and only half-renamed. One look at that template settles it; until then it is an observation, not a finding.
**Note.** The C1212 has no maths channels. If you need a computed value on the dash, it has to be computed upstream — an M800 user channel or aux table — and sent over CAN.

<!-- generated from c1212_map.json — edit that, not this -->
