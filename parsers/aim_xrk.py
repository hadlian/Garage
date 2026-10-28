#!/usr/bin/env python3
"""AiM RaceStudio 3 logged data (.xrk) — pure Python, no vendor DLL.

Adapted from the reverse-engineered reader in hadlian/DSSS-Driver-Coach, which
did the structural work: the header grammar, the channel table, the sample
record tags, GPS and laps. What is added here is a corrected sample-width rule
and an explicit statement of what is and is not trustworthy.

The container is the same `<hXXXX size flags>` record grammar `aim_zconf.py`
already reads inside a `.zconf2` — the same vendor, the same idea — so the
header side needed no guessing:

    <hCNF ...>      the configuration block; channel table lives inside it
    <hCHS ...>      one 112-byte channel definition, repeated
    <hVEH/<hNDV/    vehicle, driver, track, session type, date, time
    <hTRK/<hVTY
    <hGPS ...>      GPS fix, 56 bytes of payload
    <hLAP ...>      lap boundary and duration
    )(S             one sample: tag3 + timestamp4 + channel2 + value
    )(M             a batch of int16 samples for one channel
    )(G             four float32 of a channel block: tag3 + ts4 + group2 + 4f

CONFIRMED, and how

- **A `)(S` value is as wide as its channel's `bytes_per_sample`, and the record
  is 11 or 13 bytes to match.** The reference read a u32 for every channel and
  advanced 13 always. On the sample file that made every 2-byte channel decode
  to ≈673,775,616 — which is 0x28290000, the `)(` of the *following* record
  bleeding into the value. Reading the declared width instead takes the record
  count on that file from 219,232 to 410,579, and — the part that settles it —
  turns roughly thirty digital channels (`DSC Off`, `Headlights`, every `BUTT
  …`) into clean 0/1. Nothing else about the file changed.

- **A dtype-20 channel is a half-precision float in SI base units, and needs no
  divisor at all.** This is where the "raw counts" reading this file carried
  until 19 Aug 2026 went, and it is worth stating as a correction rather than
  quietly replacing, because the wrong answer was the plausible one. `External Voltage` stores the bytes 75 72; as
  int16 that is 29,301, which looks exactly like a count wanting a divisor, and
  /2000 gives 14.65 V — believable enough that it went into `SCALE` as a
  confirmed anchor off 20 files. As binary16 the same bytes are 13,216, the dash
  reads 13.2 V, and there is no divisor. Six anchors on one screenshot, decoded
  with no free parameters, and corroborated from a different file by a different
  code path: the `.zconfig`'s own alarm thresholds are "Battery < 12000" against
  a channel displayed in V. See `DTYPE_FLOAT16` and `STORED_UNIT`.

- **`)(M` batch records are now exercised.** The first sample file contained
  none. The MXG log has 18,157 of them and they read exactly as written: the six
  inertial channels arrive only this way, ten int16 to a record.
- **GPS is decoded and checked against the world** — see `gps()`. The 56-byte
  payload carries ECEF position in centimetres and ECEF velocity in cm/s, and
  the check that settles it is not a value match: converted to geodetic it
  lands on Watkins Glen, and the lap the car drove measures 3.360, 3.361 and
  3.362 miles on three successive laps against a circuit whose published
  length is 3.4.
- **The float pair at +104/+108 is a low/high limit.** lo < hi on all 204
  channels, and legible where finite (`LoggerTemp` −99.9 … 999.9).

NOT CONFIRMED — do not build on these

Three entries left this list on 19 Aug 2026 rather than being edited where
they stood — the batch records, GPS, and the +104/+108 limits are above now.
A result that gets upgraded in place and keeps its old heading is the same
stale claim as any other, and harder to spot for looking deliberate.

- **The divisor for a channel that is NOT dtype 20 is still not in this file.**
  Narrower than it was, because dtype 20 covers every analogue input on the MXG
  and needs no divisor — but `SCALE` still carries `VBat` and `IBat` as integer
  channels with fitted divisors, and where those came from is unresolved. It was
  looked for: the one float pair in the channel block that could be an offset and
  a scale (+96, +100) reads 0.0 and 1.0 on all 204 channels, which is identity
  and therefore explains nothing. The likeliest reading is that the divisor
  follows the channel's measure type and RaceStudio resolves it from its own
  tables. See `formats/aim_xrk_map.json`, which records what was tested and what
  would settle it.

THE SECOND CHANNEL BLOCK, and why the channel table is not the whole log

`)(G` records were skipped entirely until 19 Aug 2026, and skipping them does
not look like a bug. The channel table declares RPM, Lambda1, Throttle1 and 37
more as ordinary 4-byte 100 Hz channels; none of them ever appears in a `)(S`
or a `)(M`; so every one came back with zero samples and the log read as a
track session with no engine data in it. That was reported as a finding about
the car — that the dash's ECU stream was not connected — when RaceStudio 3
opens the same file and draws all of them. A confident empty answer again.

The name was wrong too, and worth correcting rather than quietly fixing: this
this block IS an ECU stream, an EMTRON on CAN, and this file said for several
hours that it was not. The retraction is kept here because the reasoning is the
lesson. The dash's channels.ch.xml has 61 channels, all feature type 1 and none
type 14, and that was read as "no ECU channels exist". It is the wrong table:
received-CAN channels are not in the dash's own catalog on this device, they are
in can1v2_stream.c1.xc1, which is encrypted. So "I cannot read it" became "it is
not there". The size of that blob was the tell and was missed — 233,236 bytes
against 1,188 for every stream that is genuinely empty. What IS true is that 26
of the 40 channels hold one constant all session: the ECU is enabled to send
them and nothing feeds them.

The record is fixed at 25 bytes: `)(G` + timestamp u32 + group u16 + four
float32. Ten groups, 100-109, times four slots is exactly the 40 stream
channels the table declares, and nothing is left over. Roughly 10.5 Hz each.
These are **already in engineering units** — no divisor, no zero offset — which
is also the strongest reason to believe the decode: 0.839 read straight out of
the bytes is what RaceStudio displays. The units are the ECU's own, which is not
the same thing as the SI base units a dtype-20 `)(S` channel stores: RPM in rpm
and lambda in lambda, but `Baro` in units of 0.1 bar.

Which stream position is which channel is NOT positional into the channel table
— see STREAM_CHANNELS, which records the three measurements that refute the
obvious rule. All 40 are named by the file's own <hGRP records, which map each
group to four channel-table indices — see group_table(); the ECU page screenshot
agrees with them and was never needed. 4 confirmed, 10 probable, 26 candidates.
A candidate is
named by position alone and 24 of the 25 hold one constant all session, so
nothing in the data can corroborate them; they are labelled that way rather than
asserted, and returned as real data either way.

So: channel names, rates, sample counts, laps, session metadata, digital
channels, the analogue `)(S` values of dtype-20 channels, both other blocks'
values, and GPS position, speed and altitude are usable now. What is not: the
divisor for any analogue channel that is not dtype 20, the display unit of
anything (it is a fact about the CONFIGURATION, not the log), and the 25 stream
positions named by the ECU page alone.
"""
import collections
import datetime
import math
import pathlib
import struct

CHS_BLOCK = 112

#: What a 2-byte sample MEANS, from the channel block's dtype at +20. This is
#: the field that says a value is not an integer, and not reading it is why
#: every analogue channel in this format was called a raw count for so long.
#:
#: dtype 20 is IEEE 754 binary16 - a half-precision float, not a scaled integer.
#: External Voltage stores the bytes 75 72; as int16 that is 29301 and looks
#: like a count wanting a divisor, and /2000 gives 14.65 V, which is believable
#: enough that it went into SCALE as a confirmed anchor off 20 files. As
#: binary16 the same bytes are 13216, the dash reads 13.2 V, and there is no
#: divisor at all. A wrong reading that produces a plausible number is the
#: expensive kind.
#:
#: Six anchors on one RaceStudio 3 screenshot, all at one cursor, decoded with
#: no free parameters: Oil_Temp 89.94 C = 193.89 F against a displayed 193.9,
#: Fuel_Pressure 5.2266 bar = 75.81 psi against 75.84, External Voltage 13216
#: mV against 13.2 V, Water_Temp 79.0 C = 174.2 F against 173.8, LoggerTemp
#: 37.69 C = 99.8 F against 99, Oil_Pressure 3.17 bar = 46.0 psi against 46.9
#: (the two that miss by a little are the two that move fastest between
#: samples). Nothing was fitted; the conversions are the standard ones.
#:
#: The storage units are SI base - mV, bar, C - and the display unit lives in
#: the CONFIGURATION, not the log. That is the same conclusion the .zconfig's
#: alarm thresholds reached independently (parsers/aim_zconf.py), from a
#: different file by a different code path, which is what promoted it there
#: from probable to confirmed.
#:
#: dtype 1 is a digital 0/1 and must stay an integer: as binary16 a stored 1
#: would decode to 5.96e-08. The two live side by side in this file - StrtRec
#: is dtype 1, External Voltage is dtype 20 - so decoding by width alone cannot
#: be right for both, which is the argument for reading the field at all.
DTYPE_FLOAT16 = 20
GPS_PAYLOAD = 56

#: Divisor and unit per channel, keyed by the short name AiM uses. NOT read from
#: the file — the file declares no scaling (see formats/aim_xrk_map.json). These
#: are recovered from physical anchors across every .xrk available, which is the
#: only honest way to get them and is why each entry states its evidence.
#:
#: Add an entry only when a channel's true value is known independently and the
#: divisor holds across files from different cars. One file is an anchor; the
#: repo has been wrong from a single anchor before.
SCALE = {
    "VBat": (2000.0, "V",
             "20 files, many different cars: /2000 gives 12.78-14.71 V, and the "
             "spread is bimodal — the B Spec cars sit at 12.78 (not charging) "
             "and the rest at 14.7 (alternator on). /1000 would give 25-29 V."),
    "IBat": (2000.0, "V",
             "19 files: /2000 gives 13.77-13.84 V and barely moves between "
             "cars, which is what a logger's own internal supply should do."),
}

#: What each (group, slot) in the )(G block carries.
#:
#: The block IS an ECU stream: an EMTRON on CAN at 1 Mbit/s, 40 of a possible
#: 120 channels enabled, every one at 10 Hz. Ten groups of four is those 40, and
#: which channel sits in which slot is declared by the file - see group_table().
#:
#: THE ORDER IS IN THE FILE, and this comment said the opposite until 20 Aug
#: 2026. It read: "THE ORDER IS IN NO FILE. It came from a screenshot of
#: RaceStudio's ECU configuration page." Ten <hGRP records carry it - a group
#: id, a count, and four u16 indices into the channel table, which already held
#: the names. See group_table(). The screenshot agreed with them and was never
#: needed.
#:
#: It is a partition, which is what makes it evidence rather than a hint: ten
#: groups, four indices each, forty in total and forty DISTINCT, running 25 to 64
#: with no gaps or repeats - exactly the forty channels the table declares and
#: that never appear in a )(S or )(M. Both logs held here carry byte-identical
#: tables.
#:
#: So the CC-id arithmetic below is retired as the SOURCE and kept only as a
#: description: group = 100 + (CC-1)//4 happened to agree with <hGRP everywhere,
#: which is exactly why it looked like it had been derived from something.
#:
#: What is still true is the wall behind all of this: the EMTRON stream
#: DEFINITION - which CAN id and byte each channel is read from - lives in
#: can1v2_stream.c1.xc1 and is encrypted, and parsers/README.md records that. It
#: was never the thing standing between this repo and the channel order. Missing
#: <hGRP is the fourth time on this car that something present and readable was
#: written down as absent, after the ECU stream, the ECU itself and the GPS
#: block, and it is the one with the least excuse: the records sit in the header
#: next to the channel table that names them.
#:
#: Nine of the ten groups agree with <hGRP and with the data at once. GROUP 101
#: DOES NOT, and the disagreement is now between two things in the SAME FILE
#: rather than between a file and a photograph, which is a better problem to
#: have. <hGRP declares Gear, ChargeT, Throttle1, VBatt. The data puts a
#: throttle at slot 3 on two cursor matches - 19.60 against a displayed 19.49 -
#: and ChargeT's -50 at slot 2. Both anchors sit ONE SLOT LATER than declared.
#:
#: The ECU page corroborates <hGRP here, which is worth stating because it
#: removes one explanation: its CC06/CC07/CC08 are ChargeT, Throttle1, VBatt,
#: the same order <hGRP gives. Two independent declarations agree with each
#: other and both disagree with the measurement, so nobody misread <hGRP. See
#: STREAM_DECLARED and declared_vs_log().
#:
#: Two readings fit, and they disagree about the two slots nothing can check:
#:
#:   a rotation by one   declared slot k lands at slot k+1, wrapping. One
#:                       mechanism explains both anchors, and it is what an
#:                       off-by-one into a four-slot frame does. It puts Gear at
#:                       slot 1 (a clean zero, which is what a gear of neutral
#:                       would be) and VBatt at slot 0 (the denormal).
#:   an arbitrary swap   the pairing this table currently carries: Gear at slot
#:                       0, VBatt at slot 1. Its argument is semantic - VBatt is
#:                       not sent, and slot 1 holds the same 0x00000000 that 14
#:                       other unsent channels hold.
#:
#: The names below keep the second reading because changing them would trade one
#: unprovable assignment for another, but (101,0) drops to candidate: what the
#: rotation reading calls VBatt cannot also be called probably Gear. An earlier
#: version of this comment refuted "an off-by-one shift" by noting that (101,0)
#: does not carry ManAirPr's word - that refuted a NON-circular shift pulling a
#: channel in from group 100, and it does not touch the rotation, which stays
#: inside the frame.
#:
#: It is not a per-session artefact: both logs carry it, bit-identical, and the
#: <hGRP tables are identical too. What would settle it is a session where the
#: gear sensor or the ECU's battery feed is live, so that one of the two constant
#: slots starts moving.
#:
#: WHY it is permuted is still open, but one reading of it is now refuted. The
#: tidy explanation would be an off-by-one frame start rather than a shuffle -
#: if slot k held CC(4+k) instead of CC(5+k), that alone would put ChargeT at
#: slot 2 and Throttle1 at slot 3, and both anchors would follow from one
#: mechanism. It would also put CC4, ManAirPr, at (101,0). It does not: the four
#: bytes at (101,0) are 0x004E0000 every sample, where ManAirPr at (100,3) is
#: 0x00000000 every sample, and one channel sent twice in one stream does not
#: send two different constants. The frame is permuted, not shifted.
#:
#: Slots 0 and 1 are also worth separating, because "constant zero" hid a
#: difference, and separating them is what turned the Gear/VBatt assignment from
#: an elimination into a positive result. Read as 32-bit WORDS rather than as
#: numbers, every constant in this stream falls into one of three classes:
#:
#:   0x00000000            14 slots. Nothing is feeding the channel.
#:   a legible round float -50 (ChargeT), -100 (three trims), 900, 90 (three G
#:                         axes), -1 (FuelDif). ECU defaults that MEAN something:
#:                         -50 is sensor-not-connected, -100 is trim-not-active.
#:   not a float at all    exactly three slots, and only these three in 264,984
#:                         values: 0x35480000 on (100,2) and (102,0), and
#:                         0x004E0000 on (101,0). Each is bit-identical across
#:                         every sample and appears nowhere else in the stream.
#:
#: (101,1) carries the first kind, which is exactly what VBatt not being sent
#: should look like. (101,0) carries the third. A channel the ECU never
#: populates and a channel it computes but cannot resolve are different things,
#: and they are writing different words - so Gear at slot 0 and VBatt at slot 1
#: is now supported by the data rather than being the pairing left over once the
#: two anchors fixed slots 2 and 3.
#:
#: What 0x004E0000 MEANS is still open. It is the 16-bit value 78 sitting in the
#: high half of the word with a zero low half, which is the shape of a 16-bit
#: CAN signal copied into a 32-bit float slot without conversion - the same shape
#: as 13,640 on the two temperature channels. It is not an arithmetic underflow
#: residue: those wobble, and this is bit-identical across 6,616 samples of a
#: ten-minute session. RaceStudio displays it as 0.00, which tells us only that
#: the vendor's own tool reads these bits as a float32 too. Settling it needs the
#: EMTRON stream definition, which is encrypted, or a log from a car whose gear
#: sensor is connected.
#:
#: Status: confirmed means two independent cursor matches on this file, OR an
#: independent measurement inside the same file that could have disagreed and
#: did not - (106,3) is the second kind, settled against the GPS receiver's
#: altitude rather than against RaceStudio's display;
#: probable means the ECU page places it and the observed range agrees with the
#: measurement; candidate means the ECU page places it and the data cannot
#: corroborate the name. 26 of the 40 are candidates, and for 24 of them the
#: reason is that the channel holds ONE CONSTANT all session - the ECU is not
#: sending them, and a constant cannot confirm its own label. The exception is
#: DTPS at (107,0), which varies over 614-1160 and is a bare number the ECU page
#: gives no unit for, so there is nothing to check its shape against.
STREAM_CHANNELS = {
    (100, 0): ("RPM", "rpm", "confirmed",
                 "Two independent cursors: 6139 where RaceStudio shows 6122, and 3974 where it shows 3973."),
    (100, 1): ("EngTmp", "C", "probable",
                 "87.9-100.6 C, a coolant range, and +0.78 correlated with the dash's own water temp sensor, which reads about 10 C lower from its own location."),
    (100, 2): ("EngInT", "C", "candidate",
                 "Constant 0x35480000 (7.45e-07), which is not a temperature but is the SAME word (102,0) OilTmp carries and no other slot does. Two channels the ECU page calls temperatures sharing one non-round default is weak corroboration that both positions are what it says; it is not a measurement, so both stay candidates. Like (101,0) it is not legible as a float32 at all - 13,640 in the high half with a zero low half - so it reads as a sentinel the ECU sends for a temperature it has no sensor for, not as a value."),
    (100, 3): ("ManAirPr", "bar", "candidate",
                 "Constant zero - not sensed. Position from the file's own <hGRP table."),
    (101, 0): ("Gear", "gear", "candidate",
                 "CANDIDATE, not probable, and it was downgraded on 20 Aug 2026 when the file's own <hGRP table was found: under a rotation-by-one reading of this frame - the one that explains both of the group's anchors with a single mechanism - this slot is VBatt and Gear is at slot 1. Nothing in the data decides between the two, so neither name here is better than a candidate. The rest stands. Constant 0x004E0000 on all 6,616 samples of one log and every sample of the other - the ONLY denormal in 264,984 stream values, so the only position in the file whose bits are not legible as a float32. Not a true zero: it displays as 0.00, so RaceStudio showing Gear 0 is consistent with the name without confirming it. Two things follow. It refutes the off-by-one reading of this frame (see the note above), and it separates this slot from (101,1), which carries the ordinary not-sent word - a channel the ECU computes but cannot resolve is writing something different from one nothing feeds, which is why Gear sits here and VBatt there rather than the other way round. What the value means is open; 78 in the high half is the shape of a 16-bit CAN signal in a 32-bit slot."),
    (101, 1): ("VBatt", "V", "candidate",
                 "Constant 0x00000000, the exact word 14 other unsent channels carry and the ordinary shape of a channel nothing feeds: the ECU sends no battery voltage. It reached this slot by elimination once the two anchors fixed slots 2 and 3, and it now has positive support as well - the other candidate for the slot, Gear, writes a word no unsent channel writes. See the group 101 note above."),
    (101, 2): ("ChargeT", "C", "probable",
                 "Constant -50.0, and RaceStudio shows ChargeT -58.0 F, which is -50.0 C exactly. The only position at that value, and -50 is the usual sensor-not-connected default."),
    (101, 3): ("Throttle1", "%", "confirmed",
                 "Two independent cursors: 100.0 where RaceStudio shows 100.00, and 19.60 where it shows 19.49 - not a value a coincidence produces. Range 0-100 exactly."),
    (102, 0): ("OilTmp", "C", "candidate",
                 "Constant 0x35480000 - the ECU does not sense oil temperature, and the dash does, on its own analogue input. Shares that non-legible word with (100,2) EngInT and with nothing else in the stream; see there for what the shape of it means."),
    (102, 1): ("FuelTemp", "C", "probable",
                 "23.1-40.8 C, rising through the session, which is what a fuel temperature does."),
    (102, 2): ("OilPr", "bar", "candidate",
                 "Constant zero, and corroborated as NOT sent: RaceStudio shows Oil Pressure 43.5 psi at a cursor where no position in the block reads it. That trace is the dash's own sensor."),
    (102, 3): ("FuelPr", "bar", "candidate",
                 "Constant zero - not sent. The dash measures fuel pressure itself."),
    (103, 0): ("ExhPre", "bar", "candidate",
                 "Constant zero. Position from the file's own <hGRP table."),
    (103, 1): ("FuelDif", "bar", "candidate",
                 "Constant -1. Position from the file's own <hGRP table."),
    (103, 2): ("CrankP1", "bar", "candidate",
                 "Constant zero. Position from the file's own <hGRP table."),
    (103, 3): ("CoolantP", "bar", "candidate",
                 "Constant zero. Position from the file's own <hGRP table."),
    (104, 0): ("VehSpd", "km/h", "candidate",
                 "Constant zero, and corroborated as NOT sent: RaceStudio shows GPS Speed 46 mph where no position reads it. The speed on the page is the dash's own GPS."),
    (104, 1): ("Lambda1", "lambda", "confirmed",
                 "Two independent cursors: 0.839 where RaceStudio shows 0.84, and 0.881 where it shows 0.88. Range 0.676-1.277, a wideband's working range."),
    (104, 2): ("Lambda2", "lambda", "candidate",
                 "Constant zero - one sensor on this engine."),
    (104, 3): ("LambTarg", "lambda", "probable",
                 "0.85-0.92, a narrow band inside Lambda1's own range, which is what a lambda TARGET looks like against the measurement chasing it."),
    (105, 0): ("LambSh1", "%", "candidate",
                 "Constant -100, a closed-loop trim at its not-active default."),
    (105, 1): ("LambSh2", "%", "candidate",
                 "Constant -100, and consistent with a single sensor."),
    (105, 2): ("LambLo1", "%", "candidate",
                 "Constant -100, as above."),
    (105, 3): ("LambLo2", "%", "candidate",
                 "Constant 900. Position from the file's own <hGRP table."),
    (106, 0): ("Temp", "C", "probable",
                 "40.6-49.5 C, a temperature tracking the session warming."),
    (106, 1): ("InjDuty", "%", "probable",
                 "2.5-77.4%, sitting at 2.7 whenever RPM is under 1600 and rising with load, which is an injector duty cycle. This position was once named Oil Pressure on a single cursor match and withdrawn; the ECU page names it and the shape agrees."),
    (106, 2): ("IgnAng", "deg", "probable",
                 "9-24 degrees, an ignition advance, and not a range anything else here occupies."),
    (106, 3): ("Baro", "0.1 bar", "confirmed",
                 "9.510-9.619, and the scale is a factor of ten: x0.1 gives 0.951-0.962 bar (95.1-96.2 kPa), the only reading that lands in an ambient range - as bar it would be 138 psi, as psi it would be 3,600 m of altitude, as kPa a vacuum. The data names it as well as the page does. Resampled onto lap fraction it repeats at r=+0.97 across laps 2, 3 and 4 - MORE repeatable than RPM (+0.71) on the same test, where a session-drifting channel (FuelTemp) gives +0.26. A signal that depends only on where the car is, and not on what the driver did, is altitude. The per-lap swing of ~0.1 (about 1 kPa) is also far too small for a manifold pressure, which is the other thing it could have been. CONFIRMED 19 Aug 2026 against the file's own GPS, which is what the lap-repeat result could only point at: altitude from the <hGPS records spans 46.8 m, and this channel falls as altitude rises at 12.19 Pa/m under the x0.1-bar reading where the standard atmosphere near 440 m gives 11.9. Two unrelated sensors in one file, 2.4% apart, nothing fitted. It settles the SCALE as well as the name, because any other factor scales the measured lapse rate by that same factor and none of them lands on the atmosphere. The ECU page DISAGREES and loses: it declares CC28 Baro as bar at 0.01, which applied to these values gives 0.0951-0.0962 bar, a near-vacuum. This is the one channel of the nine that can be checked where the page's declared unit does not reproduce the logged value, and it is the reason STREAM_DECLARED is kept as a separate table rather than merged in here - see the note above it."),
    (107, 0): ("DTPS", "#", "candidate",
                 "614-1160, a bare number. Named by position only - the ECU page gives it no unit either."),
    (107, 1): ("DRPM", "#", "probable",
                 "-9588 to 14300 about a median of 110, symmetric about zero, which is what a RATE OF CHANGE of engine speed looks like and what nothing else here does."),
    (107, 2): ("FuelCut", "%", "probable",
                 "0-100 and at zero almost throughout, which is a cut percentage that only acts occasionally."),
    (107, 3): ("IgnCut", "%", "candidate",
                 "Constant zero. Position from the file's own <hGRP table."),
    (108, 0): ("Ethanol", "%", "candidate",
                 "Constant zero - no flex-fuel sensor."),
    (108, 1): ("GLat", "g", "candidate",
                 "Constant 90 - the ECU sends no acceleration. The dash measures its own, and those read plus or minus 1.5 g."),
    (108, 2): ("GLon", "g", "candidate",
                 "Constant 90, as above."),
    (108, 3): ("GVert", "g", "candidate",
                 "Constant 90, as above."),
    (109, 0): ("CamErr", "#", "candidate",
                 "Constant zero. Position from the file's own <hGRP table."),
    (109, 1): ("MaxRPM", "#", "probable",
                 "2730-8680, sitting at 8680 nearly throughout and dipping only at the start, which is a maximum-RPM readout and not a live measurement."),
    (109, 2): ("TBA1", "#", "candidate",
                 "Constant zero. Position from the file's own <hGRP table."),
    (109, 3): ("TBA2", "#", "candidate",
                 "Constant zero. Position from the file's own <hGRP table."),
}

#: Names this file once carried and no longer does. Kept visible rather than
#: deleted, because the reason each was wrong is the reason to distrust the next
#: easy one.
#:
#: (106,1) was named "Oil Pressure" on 19 Aug 2026: it read 47.0 at a cursor
#: where RaceStudio showed Oil Pressure 46.9, its range looked like psi, and it
#: correlated +0.61 with RPM. All true, and the name was still wrong. The dash
#: logs its OWN oil pressure sensor, and the two correlate only +0.29 with each
#: other while each correlates about +0.6 with RPM. What they share is rising
#: with engine speed, which half the channels on an engine do. The ECU page has
#: since named the position InjDuty, and a duty cycle at rest at idle is what
#: the trace actually does - so the position is named again by a different
#: route, and the withdrawn NAME stays withdrawn.
WITHDRAWN = {
    (106, 1): ("Oil Pressure",
               "one cursor match, refuted by the dash's own oil pressure sensor "
               "correlating +0.29 with it, and again by a second cursor where "
               "that sensor reads 43.5 psi and no position in the block does. "
               "The position is now named InjDuty from the ECU page."),
}

#: The ECU page's OWN table, transcribed from a screenshot of RaceStudio's ECU
#: Stream tab, 23 Aug 2026. Provenance is documented/entered: it is a
#: photograph of a vendor tool, not a file this repo can parse, and it is kept
#: separate from STREAM_CHANNELS above for that reason. STREAM_CHANNELS records
#: what the LOG says a slot carries; this records what the CONFIGURATION says
#: the ECU sends. Where they disagree, the log wins - it is the measurement -
#: and the disagreement is the finding.
#:
#: CC id -> (name, function label, unit, wire resolution). The resolution is the
#: page's own figure and describes the CAN WIRE, not the logged value: Lambda1
#: is declared at 0.01 and the log's distinct values step by 0.001, with the
#: VALUE correct at both. So this column may not be applied to a logged number
#: to convert it, and one channel proves why - see BARO below.
#:
#: THREE THINGS IT SETTLES, and one it does not.
#:
#: 1. The bus, fuller than before: EMTRON CAN protocol 02.00.01 at 1 Mbit/s,
#:    40 of a possible 120 channels enabled, all at 10 Hz, the 120 ohm
#:    terminator ENABLED and "Silent on CAN Bus" off. The dash is terminating
#:    the bus and is not silent on it, which no file here states.
#:
#: 2. The group-101 permutation is now declared by TWO independent sources and
#:    contradicted by the data in both. The CC rule - group 100 + (CC-1)//4,
#:    slot (CC-1)%4 - reproduces the log's <hGRP order for 37 of 40 channels.
#:    The three it misses are exactly group 101's slots 1-3: the page numbers
#:    them CC06 ChargeT, CC07 Throttle1, CC08 VBatt, which is what <hGRP
#:    declares too, while the data puts VBatt, ChargeT, Throttle1 there.
#:    Before this the permutation was one file's table against the data; now it
#:    is a file AND a photograph against the data, agreeing with each other.
#:    That does not explain the permutation - it rules out having misread <hGRP.
#:
#: 3. Units and function labels for all 40, which no readable file here carries.
#:    (100,1) EngTmp is labelled "Water Temperature" and (102,0) OilTmp "Oil
#:    Temperature" - more specific than the names alone.
#:
#: WHAT IT DOES NOT SETTLE: Gear against VBatt at (101,0)/(101,1). CC05 is Gear
#: and the CC rule puts it at slot 0, which LOOKS like it decides the question,
#: and it does not: the rule is known to be broken in this very group, and the
#: rotation reading is the one that explains both anchors with a single
#: mechanism. A rule that fails on three of this group's four slots cannot be
#: the authority on the fourth. This file said the screenshot settled it for
#: part of one session on 23 Aug 2026, which was the CC rule being trusted
#: exactly where it is known to break. Both slots stay candidates.
#:
#: BARO IS THE ONE PLACE THE PAGE IS WRONG AGAINST A MEASUREMENT, and it is
#: worth the space because it is the channel that had to be settled by physics.
#: The page declares (106,3) Baro as "bar" at 0.01. The log holds 9.510-9.619.
#: Applying the declared unit gives 0.0951-0.0962 bar, which is a near-vacuum;
#: the repo's x0.1, confirmed against the log's own GPS altitude at 12.19 Pa/m
#: against the standard atmosphere's 11.9, gives 0.951-0.962 bar. The log's
#: granularity is 0.001 where the page declares 0.01, so the two cannot be
#: reconciled without the encrypted stream definition, and they do not need to
#: be: an independent sensor in the same file already answered it. Every other
#: live channel - RPM, EngTmp, FuelTemp, Temp, IgnAng, InjDuty, Lambda1,
#: Throttle1 - carries its value in the declared unit, so the page is right 8
#: times out of the 9 that can be checked and this is the exception, not the
#: rule. It is also the reason no status below moved because of this table.
#:
#: NOTHING HERE UPGRADES A STATUS. "probable" and "candidate" are both defined
#: above as "the ECU page places it" plus what the data can or cannot add, so a
#: better photograph of the same page is the evidence those words already
#: assume. It adds units, ids and bus facts; it does not turn a constant into a
#: measurement.
STREAM_DECLARED = {
    "CC01": ("RPM", "Engine RPM", "rpm", None),
    "CC02": ("EngTmp", "Water Temperature", "C", 0.1),
    "CC03": ("EngInT", "Temperature", "C", 0.1),
    "CC04": ("ManAirPr", "Pressure", "bar", 0.01),
    "CC05": ("Gear", "Gear", "gear", None),
    "CC06": ("ChargeT", "Temperature", "C", 0.1),
    "CC07": ("Throttle1", "Percent Throttle Load", "%", 0.01),
    "CC08": ("VBatt", "Battery Voltage", "V", 0.1),
    "CC09": ("OilTmp", "Oil Temperature", "C", 0.1),
    "CC10": ("FuelTemp", "Temperature", "C", 0.1),
    "CC11": ("OilPr", "Oil Pressure", "bar", 0.01),
    "CC12": ("FuelPr", "Fuel Press", "bar", 0.01),
    "CC13": ("ExhPre", "Pressure", "bar", 0.01),
    "CC14": ("FuelDif", "Fuel Press", "bar", 0.01),
    "CC15": ("CrankP1", "Pressure", "bar", 0.01),
    "CC16": ("CoolantP", "Pressure", "bar", 0.01),
    "CC17": ("VehSpd", "Vehicle Speed", "km/h", 0.1),
    "CC18": ("Lambda1", "Lambda", "lambda", 0.01),
    "CC19": ("Lambda2", "Lambda", "lambda", 0.01),
    "CC20": ("LambTarg", "Lambda", "lambda", 0.01),
    "CC21": ("LambSh1", "Percent", "%", 0.01),
    "CC22": ("LambSh2", "Percent", "%", 0.01),
    "CC23": ("LambLo1", "Percent", "%", 0.01),
    "CC24": ("LambLo2", "Percent", "%", 0.01),
    "CC25": ("Temp", "Temperature", "C", 0.1),
    "CC26": ("InjDuty", "Percent", "%", 0.01),
    "CC27": ("IgnAng", "Angle", "deg", 0.1),
    "CC28": ("Baro", "Pressure", "bar", 0.01),
    "CC29": ("DTPS", "Number", "#", None),
    "CC30": ("DRPM", "Number", "#", None),
    "CC31": ("FuelCut", "Percent", "%", 0.01),
    "CC32": ("IgnCut", "Percent", "%", 0.01),
    "CC33": ("Ethanol", "Percent", "%", 0.01),
    "CC34": ("GLat", "Lateral Acceleration", "g", 0.01),
    "CC35": ("GLon", "Inline Acceleration", "g", 0.01),
    "CC36": ("GVert", "Vertical Acceleration", "g", 0.01),
    "CC37": ("CamErr", "Number", "#", None),
    "CC38": ("MaxRPM", "Number", "#", None),
    "CC39": ("TBA1", "Number", "#", None),
    "CC40": ("TBA2", "Number", "#", None),
}

#: The bus settings from the same screenshot. In no readable file: the stream
#: definition that would carry them is encrypted, and the dash's own channel
#: catalog does not describe received-CAN channels at all.
STREAM_BUS = {
    "ecu": "EMTRON",
    "protocol": "CAN ver. 02.00.01",
    "bitrate": 1000000,
    "enabled": 40,
    "max_channels": 120,
    "rate_hz": 10,
    "terminator_120r": True,
    "silent": False,
    "source": "RaceStudio ECU Stream tab, screenshot, 23 Aug 2026",
}


def declared_slot(cc):
    """(group, slot) the CC id would occupy if the page's order were the wire
    order. Describes the numbering; it is NOT the authority on position — the
    log's own <hGRP table is, and the two disagree on group 101."""
    n = int(str(cc).upper().lstrip("C") or 0)
    if not 1 <= n <= 40:
        raise ValueError(f"CC id out of range: {cc!r}")
    return (100 + (n - 1) // 4, (n - 1) % 4)


def declared_vs_log():
    """Where the ECU page's channel order agrees with the log's, and where it
    does not. Returns (agree, differ) — differ holding one row per position the
    two name differently, which on both logs here is group 101's slots 1-3.

    A check rather than a paragraph, so that a future table edit on either side
    has to face the disagreement instead of quietly resolving it.
    """
    agree, differ = [], []
    for cc, (name, _fn, _unit, _res) in sorted(STREAM_DECLARED.items()):
        pos = declared_slot(cc)
        logged = STREAM_CHANNELS.get(pos)
        if logged is None:
            continue
        (agree if logged[0] == name else differ).append(
            {"cc": cc, "group": pos[0], "slot": pos[1],
             "page": name, "log": logged[0]})
    return agree, differ
#: Units for channels the CONFIGURATION does not declare, anchored the same way
#: everything else here is. The dash's own housekeeping channels are not in its
#: logged-channel list, so config_units cannot reach them - and External Voltage
#: without a unit is 13,184 compared against a 0-32 V sanity band, which reads
#: as a battery channel that decodes to nonsense when it is simply millivolts.
DEVICE_UNITS = {
    "External Voltage": "mV",   # 13216 stored where RaceStudio shows 13.2 V,
                                # and 13304 where it shows 13.3 V. Two cursors.
}


#: The unit an .xrk STORES, given the unit the configuration displays it in.
#:
#: The log carries no unit anywhere — +76 was read as one for a long time and is
#: numeric (see _rate_hz). So a caller that wants to label these numbers has to
#: bring the measure from the CONFIGURATION, and the configuration's UIV is a
#: display choice, not the storage unit: LoggerTemp is displayed in C and stored
#: in C, while Oil Pressure is displayed in psi and stored in bar. What UIV
#: reliably says is which MEASURE a channel is, and the measure fixes storage.
#:
#: Anchored on the RaceStudio screenshot of this session, decoded with no free
#: parameters: Oil_Temp stored 89.94 shown 193.9 F (89.94 C = 193.89 F),
#: Fuel_Pressure stored 5.2266 shown 75.84 psi (5.2266 bar = 75.81 psi),
#: External Voltage stored 13216 shown 13.2 V. Corroborated from a second file
#: by a different path: the .zconfig's own alarm thresholds are "Battery <
#: 12000" against a channel displayed in V, and "Oil Temp > 121.111" against one
#: displayed in F — millivolts and degrees C, the same two conclusions.
#:
#: The identities are evidence too, not assumptions: InlineAcc is displayed in g
#: and reads -1.09..0.47, RollRate is deg/s and reads -5.98..3.99, Luminosity is
#: % and reads 3..64, RPM is rpm. Each is already right without conversion.
#:
#: A display unit that is NOT here gets no storage unit rather than a guess —
#: mph, ft, l and s have no anchor in this file, and a wrong unit label is worse
#: than none because log_checks normalises by it.
STORED_UNIT = {
    "C": "C", "F": "C",
    "psi": "bar", "bar": "bar", "kPa": "bar", "mbar": "bar",
    "V": "mV", "mV": "mV",
    "g": "g", "deg/s": "deg/s", "%": "%", "rpm": "rpm",
}


#: The zero-offset at +96 applies to these; see OFFSET_FIELD in the format map.
#: session metadata tags -> the key they land on
#:
#: <hDAT and <hTIM were here from the reference reader and appear in NEITHER
#: file this garage holds - zero occurrences of each. The date and time are in
#: <hTMD and <hTMT, and because nothing looked for those, `date` and `time` came
#: back empty and this repo wrote down that the .xrk "states no date anywhere".
#: It states it plainly: 08/18/2026 and 09:41:58. Local, with no zone, which is
#: why session_utc() off the GPS records is still the better answer and is now
#: corroborated by this one to the second. The old tags stay: they cost nothing,
#: and another AiM device may well use them.
#:
#: <hRCR carries a PERSON'S NAME and lands on `recorded_by`, which is
#: deliberately not one of the three keys `label` is built from. That is the
#: whole precaution: label reaches the catalog, the catalog reaches the log
#: report, and the report is published. This car has already had a name reach
#: the public pages once, through a filename. Reading the field is right - a
#: parser reports what the bytes say, and the manifest claiming "the log's
#: metadata names no driver" was false for as long as nothing read it - but
#: routing it into the label would be how the same mistake happens twice.
#: garage.add_log refuses a log whose label or filename contains it.
META_TAGS = {
    b"<hVEH": "vehicle", b"<hNDV": "driver", b"<hTRK": "track",
    b"<hVTY": "session", b"<hCMP": "competition", b"<hCMT": "comment",
    b"<hDAT": "date", b"<hTIM": "time",
    b"<hTMD": "date", b"<hTMT": "time", b"<hRCR": "recorded_by",
}


#: The page size of the repeated tail in the 914's MXP log - see _load.
REPEAT_PAGE = 65536


def _load(path_or_data):
    """The file's bytes with a repeated tail removed.

    The 914's MXP log of 26 Oct 2026 is 134 MB, and 106 MB of it is one 64 KiB
    block - the last three seconds of the session - written out 1,614 more
    times, byte-identical, then a partial copy, then the closing metadata.
    Every count over the whole file was inflated by it: the 1,619 "laps", the
    stream timestamps that put 49,000 samples in the last minute, and logged
    rates that looked 4.7x the declared ones. What a 64 KiB run of copies is -
    a download artefact or the logger's own write path - is not established;
    that it is not session data is, because every copy carries the same
    timestamps.

    So: if the bytes near the end repeat with a period of 64 KiB, find where
    that periodic run starts and ends - a page at a time, then a byte at a
    time, because the run need not start on a page boundary - keep one period
    of it, and keep whatever follows it. A file without the run - every other
    .xrk held - costs one 64 KiB compare and is untouched.

    One imprecision, stated rather than hidden: if the bytes just before the
    block happen to equal the block's own last bytes, the run is found to start
    that many bytes early and that many bytes of the kept block are lost. On
    the 914 log the boundary is clean.
    """
    data = (path_or_data if isinstance(path_or_data, (bytes, bytearray))
            else pathlib.Path(path_or_data).read_bytes())
    P, n = REPEAT_PAGE, len(data)
    x = n - 2 * P
    if x < P or data[x:x + P] != data[x - P:x]:
        return data
    s = x - P                           # somewhere inside the periodic run
    while s - P >= 0 and data[s - P:s] == data[s:s + P]:
        s -= P
    while s > 0 and data[s - 1] == data[s - 1 + P]:
        s -= 1                          # the run's first byte
    m = s + P
    while m + P <= n and data[m:m + P] == data[m - P:m]:
        m += P
    while m < n and data[m] == data[m - P]:
        m += 1                          # first byte after the run
    return data[:s + P] + data[m:]


def _u32(d, o):
    return struct.unpack_from("<I", d, o)[0]


def _u16(d, o):
    return struct.unpack_from("<H", d, o)[0]


def _str(d, o, n):
    raw = d[o:o + n]
    p = raw.find(b"\x00")
    return (raw[:p] if p >= 0 else raw).decode("ascii", "replace").strip()


def _unit(s):
    return "".join(c for c in s.replace("@AIM", "").replace("@B", "")
                   if c.isprintable()).strip()


def _rate_hz(period_us):
    """Hz from the sample PERIOD in microseconds at +64.

    The reference reader took the rate from +64 and applied a "Hz, or mHz once
    it gets large" rule. That is wrong on every channel of the MXG log, and
    wrong in the dangerous direction: it reported Oil_Pressure at 100 Hz where
    the device logs it at 10, and the oil-pressure check states it wants 20 Hz+
    precisely because a 200 ms dip over a kerb is the event worth catching. A
    rate that is too high does not make a check fail, it makes a check lie.

    The offset did not move — this is the same +64 the reference read. What
    changed is what the number means. It is a period in microseconds, and it is
    confirmed twice over. It matches
    the device's own configuration on every channel the config declares a rate
    for - 100000 for the four 10 Hz analogue inputs, 20000 for the six 50 Hz
    inertial channels, 1000000 for the 1 Hz housekeeping ones - and it matches
    the rate actually delivered in the file, 10.0 and 50.0 Hz counted over the
    session. The old field agreed with neither.

    +76, meanwhile, was read as a 12-byte unit string and is not one: on every
    channel it is four zero bytes followed by two small numeric codes, which is
    why the "unit" it produced was empty every time. The format stores no unit.
    """
    if not period_us:
        return 0.0
    hz = 1_000_000 / period_us
    # One channel in the sample does not obey this: GPS, the 56-byte composite,
    # stores 40 here and would read as 25 kHz. Whatever that field means for a
    # composite record it is not a period in microseconds, and no channel on
    # this device is logged above 50 Hz. Returning 0.0 - the same "not stated"
    # every unrated channel already gets - is better than printing a rate that
    # cannot be true: a wrong rate is what makes a capability check lie about
    # what it can see, which is the whole reason this function was corrected.
    return round(hz, 3) if hz <= 1000 else 0.0


def _channels(data, end):
    out, pos = [], 0
    while pos < end:
        i = data.find(b"<hCHS", pos)
        if i < 0 or i >= end:
            break
        b = i + 12
        try:
            out.append({
                # The index is the LOW u16 of +0. Read as u32 it was right on
                # every file until the 914's MXP log, whose EPM08 channels
                # carry other bytes in the high half (PO_FP read 0x6E01009E,
                # index 158) - and its )(c records reference those channels
                # by the low u16 alone.
                "index": _u32(data, b) & 0xFFFF,
                "short": _str(data, b + 24, 8),
                "name": _str(data, b + 32, 32),
                # No unit is stored in the channel block: +76 is numeric, not
                # text (see _rate_hz). The display unit is a fact about the
                # CONFIGURATION (the .zconfig's UIV), not about the log, which
                # stores SI base units. Reporting "" is the honest answer and
                # is what stops a caller applying a volts threshold to
                # millivolts.
                "unit": "",
                "declared_samples": _u32(data, b + 16),
                "freq": _rate_hz(_u32(data, b + 64)),
                "width": _u32(data, b + 72),
                "dtype": _u32(data, b + 20),
                "group": _u32(data, b + 8),
                # +96 is a zero-offset calibration; +100 is 1.0 in every channel
                # of every file seen, so its meaning stays unproven. +104/+108
                # are a low/high limit.
                # +68 is where this channel's value sits in a frame holding one
                # sample of every channel: it starts at 0 and each channel's
                # offset is the previous one plus the previous channel's WIDTH,
                # exactly, on all 72 channels of both logs here (426 bytes in
                # total). Which also makes it an independent check on the width
                # field at +72 - the accumulation only lands if the widths are
                # right, and reading widths wrongly was this parser's first big
                # correction.
                "value_offset": _u32(data, b + 68),
                # +80 and +84 say HOW a channel is acquired, not what it
                # measures. Three readings hold as biconditionals across both
                # logs: +84 == 4 for exactly the 40 received-CAN stream
                # channels, +80 == 6 for exactly the six that arrive in )(M
                # batches, +84 == 255 for the GPS composite and nothing else.
                # So the log DECLARES which channels come off the ECU stream -
                # which the .zconf2 archive does not, and which this repo went
                # to a screenshot for. stream() still discovers them by
                # inference; that the two agree exactly is the evidence.
                "acq": (_u32(data, b + 80), _u32(data, b + 84)),
                "zero_offset": struct.unpack_from("<f", data, b + 96)[0],
                "unproven_gain": struct.unpack_from("<f", data, b + 100)[0],
                "limits": struct.unpack_from("<2f", data, b + 104),
                "offset": i,
            })
        except struct.error:
            break
        pos = i + CHS_BLOCK + 12
    return out


def _meta(data):
    """Every session-metadata block in the file, in file order.

    A `.xrk` can carry more than one. The sample file has two — one near the
    head naming Jim Keown in car 111 "Sabine M2 TBR S" at a Race, and one near
    the tail naming Frank McCleneghen in car 49 at a BMWCCA test — and its own
    filename matches the second. Taking the first hit for each tag, which is
    the obvious thing to do and what both earlier readers did, attributes the
    log to the wrong driver and the wrong car.

    So nothing is picked here. Blocks come back whole and in order, and the
    caller decides — with the filename as the tie-breaker it clearly is.
    """
    found = []
    for tag, key in META_TAGS.items():
        pos = 0
        while True:
            i = data.find(tag, pos)
            if i < 0:
                break
            pos = i + 5
            gt = data.find(b">", i)
            if gt < 0 or gt > i + 30:
                continue
            j = gt + 1
            while j < len(data) and data[j] not in (0x00, 0x3C):
                j += 1
            val = data[gt + 1:j].decode("ascii", "replace").strip()
            if val:
                found.append((i, key, val))
    found.sort()
    # Group by position: tags of one block sit within a few hundred bytes.
    blocks, cur, last = [], {}, None
    for off, key, val in found:
        if last is not None and off - last > 4096:
            blocks.append(cur)
            cur = {}
        cur.setdefault(key, val)
        cur.setdefault("_offset", off)
        last = off
    if cur:
        blocks.append(cur)
    return blocks


def parse_log(path):
    """Header facts, the channel table, laps and metadata. Samples are values().

    Shaped like `motec_ld.parse_log` so a caller can treat the two the same.
    """
    path = pathlib.Path(path)
    data = _load(path)
    if data[:5] != b"<hCNF":
        raise ValueError(f"not an .xrk: {path.name} does not start with <hCNF")

    cnf_end = data.find(b"<CNF", 0x0800)
    if cnf_end < 0:
        cnf_end = data.find(b"<CNF")
    if cnf_end < 0:
        cnf_end = min(0x1000, len(data))

    blocks = _meta(data)
    # The filename is the tie-breaker when a file carries more than one block.
    stem = path.stem.lower()
    scored = sorted(blocks, key=lambda b: -sum(
        1 for k, v in b.items() if k != "_offset" and str(v).lower() in stem))
    meta = scored[0] if scored else {}
    laps = []
    pos = 0
    while True:
        i = data.find(b"<hLAP", pos)
        if i < 0:
            break
        try:
            ms = _u32(data, i + 16)
        except struct.error:
            break
        laps.append({"lap": len(laps), "duration_ms": ms})
        pos = i + 5

    return {
        # The file's size on disk, not what _load kept: the catalog and a
        # reader comparing two copies both mean the file.
        "file": path.name, "size": path.stat().st_size,
        "date": meta.get("date", ""), "time": meta.get("time", ""),
        "label": " · ".join(v for v in (meta.get("driver"), meta.get("track"),
                                        meta.get("session")) if v),
        "meta": meta,
        "meta_blocks": blocks,
        "laps": laps,
        "header_end": cnf_end,
        "channels": _channels(data, cnf_end),
    }


def samples(path_or_data, log):
    """Every channel's samples, keyed by channel index.

    Decoded by the channel's own dtype, which is the field that says what a
    value MEANS: dtype 20 is binary16 and comes out as a physical quantity in SI
    base units, dtype 1 is a digital 0/1 and stays an integer, and anything else
    is read as an integer count that may still want a divisor `SCALE` does not
    have. This docstring said RAW COUNTS FOR ANALOGUE CHANNELS until 19 Aug 2026
    and that was the pre-dtype reading of the same bytes.

    What this does NOT give you is a unit. The log stores none; the display unit
    is a fact about the configuration - see STORED_UNIT and
    analysis/log_inventory.config_units.
    """
    out = {c["index"]: [] for c in log["channels"]}
    for cid, _ts, vals in _walk_samples(path_or_data, log):
        out.setdefault(cid, []).extend(vals)
    return out


def sample_times(path_or_data, log):
    """{channel index: [timestamp ms]}, one per value `samples()` returns.

    Same walk, so the two cannot drift apart - which matters, because the whole
    point of having times is to pair two channels by WHEN rather than by how
    many samples each happens to have. analysis/log_checks paired by index
    stride until 20 Aug 2026, and on a log where Lambda1 carries 5,465 samples
    and Throttle1 carries 5,476 that drifts about a second apart by the end and
    manufactures pairs across a throttle transition.

    A )(M batch carries ONE timestamp for its whole run of samples, so the
    samples inside it are spaced by the channel's declared period. That is the
    device's own number rather than a fitted one, and it is exact for the six
    inertial channels that arrive only this way: ten samples per record, 20 ms
    apart, on a channel the configuration declares at 50 Hz.
    """
    step = {c["index"]: (1000.0 / c["freq"] if c["freq"] else 0.0)
            for c in log["channels"]}
    out = {c["index"]: [] for c in log["channels"]}
    for cid, ts, vals in _walk_samples(path_or_data, log):
        if len(vals) == 1:
            out.setdefault(cid, []).append(ts)
        else:
            d = step.get(cid, 0.0)
            out.setdefault(cid, []).extend(ts + k * d for k in range(len(vals)))
    return out


def _walk_samples(path_or_data, log, labels=None):
    """(channel index, record timestamp ms, [values]) per record, in file order.

    One walker for samples() and sample_times(). Kept private because what a
    caller wants is one or the other, and kept single because two walkers over a
    format with three record shapes is two chances to disagree about which
    records exist. `labels`, if given, collects each state channel's
    {state: text} as the walk meets them - see states().
    """
    data = _load(path_or_data)
    open_state = {}         # an 8-byte )(c value's first half, by channel
    width = {c["index"]: c["width"] for c in log["channels"]}
    dtype = {c["index"]: c["dtype"] for c in log["channels"]}

    pos = data.find(b"<CNF")
    pos = pos + 10 if pos >= 0 else log["header_end"]
    end = len(data)
    c_ts = None             # the open )(c set's timestamp, for its continuations
    # Bounds are checked per record, not once for the widest: a trailing
    # 11-byte record is real and a `< end - 13` loop silently drops it.
    while pos < end - 2:
        tag = data[pos:pos + 3]
        if tag == b")(S":
            if pos + 9 > end:
                break
            cid = _u16(data, pos + 7)
            w = width.get(cid, 4)
            if pos + 9 + w > end:
                break
            ts = _u32(data, pos + 3)
            if w == 2:
                fmt = "<e" if dtype.get(cid) == DTYPE_FLOAT16 else "<h"
                yield cid, ts, [struct.unpack_from(fmt, data, pos + 9)[0]]
                pos += 11
            else:
                yield cid, ts, [struct.unpack_from("<f", data, pos + 9)[0]]
                pos += 13
        elif tag == b")(G":
            # A fixed 25-byte stream record, consumed here so the walk is
            # structurally honest rather than stepping through a float payload
            # a byte at a time. Verified to change no )(S or )(M sample count
            # on the one file that has these records; stream() is what reads
            # their contents.
            pos += 25
        elif tag == b")(c":
            # The compact record - see COMPACT_RECORD in formats/aim_xrk_map.json.
            # tag + flag u8 + id u16 + 0x84 + length u8 + payload. Flag 0 opens
            # a set with a u32 timestamp; flag 1 continues it. id bits 3-11 are
            # the channel index. A 2-byte value reads by dtype, a 4-byte one as
            # float32, and an 8-byte one (dtype 15) is a STATE - u16 state
            # number then its label, ASCII, zero-padded ("ON", "OFF", "ok",
            # "S1") - split 4 + 4 across a set and its continuation; the number
            # is the sample. A 1-byte value is framed and skipped: what it
            # holds is not established.
            if pos + 8 > end:
                break
            flag, ref, ln = data[pos + 3], _u16(data, pos + 4), data[pos + 7]
            if data[pos + 6] != 0x84 or pos + 8 + ln > end:
                pos += 1
                continue
            body = data[pos + 8:pos + 8 + ln]
            if flag == 0 and ln >= 4:
                c_ts, body = _u32(body, 0), body[4:]
            cid = (ref & 0xFFF) >> 3
            w = width.get(cid)
            if w == 2 and c_ts is not None and len(body) % 2 == 0:
                fmt = "e" if dtype.get(cid) == DTYPE_FLOAT16 else "h"
                # A batch (bit 12) holds consecutive samples whose spacing is
                # not known, so each keeps the set's timestamp rather than an
                # invented one.
                for v in struct.unpack_from(f"<{len(body) // 2}{fmt}", body):
                    yield cid, c_ts, [v]
            elif w == 4 and flag == 0 and len(body) == 4:
                yield cid, c_ts, [struct.unpack_from("<f", body)[0]]
            elif w == 8 and flag == 0 and len(body) == 4:
                open_state[cid] = (c_ts, body)
            elif w == 8 and flag == 1 and cid in open_state and len(body) == 4:
                ts, first = open_state.pop(cid)
                raw = first + body
                state = _u16(raw, 0)
                if labels is not None:
                    text = raw[2:].split(b"\x00")[0].decode("ascii", "replace")
                    labels.setdefault(cid, {})[state] = text
                yield cid, ts, [state]
            pos += 8 + ln
        elif tag == b")(M":
            if pos + 11 > end:
                break
            cid, cnt = _u16(data, pos + 7), _u16(data, pos + 9)
            if 0 < cnt <= 200 and pos + 11 + cnt * 2 <= end:
                # A batch is the same 2-byte values as )(S, so it reads by the
                # same dtype: the six inertial channels that arrive only this
                # way are dtype 20, and as int16 they were tens of thousands of
                # counts where the car pulls about a G.
                code = "e" if dtype.get(cid) == DTYPE_FLOAT16 else "h"
                yield cid, _u32(data, pos + 3), list(
                    struct.unpack_from(f"<{cnt}{code}", data, pos + 11))
                pos += 11 + cnt * 2
            else:
                pos += 1
        else:
            pos += 1


def states(path_or_data, log):
    """{channel index: {state number: label}} for every state channel (dtype 15).

    samples() gives such a channel's state NUMBER per sample; this says what
    each number is called, as the logger wrote it: the EPM08's outputs carry
    0 "OFF" / 1 "ON", their statuses 0 "ok", its trigger input 1 "S1" - the
    very word the configuration's trigger formulas compare against.
    """
    labels = {}
    for _ in _walk_samples(path_or_data, log, labels):
        pass
    return labels


def measured_rates(path_or_data, log):
    """{channel index: Hz} counted from the samples actually in the file.

    The channel block's declared period is what the device was TOLD to log, and
    it is not always what the file contains: on the MXG log External Voltage,
    LoggerTemp and Luminosity are declared at 1 Hz and delivered at about 8,
    while Fuel_Pressure is declared at 10 and delivered at 5.12.

    That shortfall reads as a fuel-channel fault and is not one. In this log the
    short channel is the LOWEST-NUMBERED one of each adjacent same-rate group,
    and only that one: Fuel_Pressure 3,245 where Water_Temp, Oil_Pressure and
    Oil_Temp beside it have 6,340 each; InlineAcc 2,307 batch records where the
    five inertial channels it shares them with have 3,170 each; LoggerTemp 4,319
    where External Voltage and Luminosity have 5,283. Master Clk, channel 0 and
    the lowest in the file, is short the same way at 2,705. Nothing about the
    fuel sensor explains a pattern that also takes the first accelerometer.

    What it is NOT, each ruled out on this file rather than argued:

    - not this reader missing them. An exhaustive scan of every byte offset for
      every record tag finds 41,450 )(S records, attributes all of them to the
      16 channel ids the table declares, and turns up no phantom id and no
      fourth tag. The strided walk and the exhaustive scan agree exactly.
    - not a lower logging rate. All 3,245 land on the channel's own 10 Hz grid
      and none between, so the slots are being skipped, not re-timed.
    - not on-change suppression. Whether a slot is written is independent of
      whether the value moved - about 31% of consecutive recorded pairs are
      identical, at every gap length.
    - not an event that cost samples. Occupancy is 0.50-0.54 of the grid in
      every 60 s window of the session.

    WHY the device drops them is open, and one file cannot settle it: rates
    differ between .xrk files, so a second file is evidence here only if it came
    off the same logger.

    A capability gate asks whether the data can resolve an event — "oil
    pressure wants 20 Hz+ to catch a transient dip" is a question about the
    samples, not about the configuration. Answering it from the declared field
    reports a check as too slow to run when eight times the rate is sitting in
    the file, which is the same kind of wrong answer as claiming a check ran.
    """
    # The shared walk, so a record type taught to _walk_samples is counted
    # here too. This kept its own copy of the walk until 27 Oct 2026, and the
    # copy did not know )(c.
    first, last, n = {}, {}, {}
    for cid, ts, vals in _walk_samples(path_or_data, log):
        first.setdefault(cid, ts)
        last[cid] = ts
        n[cid] = n.get(cid, 0) + len(vals)
    out = {}
    for cid, count in n.items():
        span = (last[cid] - first[cid]) / 1000.0
        out[cid] = round(count / span, 2) if span > 0 else 0.0
    return out


def group_table(path_or_data):
    """{stream group: (channel index, x4)} from the file's own <hGRP records.

    THE STREAM MAPPING IS IN THE FILE. This repo spent a day deciding which )(G
    slot carried which channel from a screenshot of RaceStudio's ECU page, and
    wrote down that "THE ORDER IS IN NO FILE". Ten 12-byte records say it: a u16
    group id, a u16 count, and four u16 indices into the channel table, which
    already carried the names. Nothing had to be inferred and no screenshot was
    needed.

    It is a partition, which is what makes it more than suggestive: ten groups
    numbered 100-109, four indices each, forty in total, forty DISTINCT, running
    25 to 64 with no gaps and no repeats - and those are exactly the forty
    channels the table declares and that never appear in a )(S or )(M record.
    Both logs held here carry byte-identical tables.

    What this does NOT resolve is group 101, and the disagreement is now sharper
    for being between two things in the same file rather than between a file and
    a photograph. See STREAM_CHANNELS.
    """
    data = _load(path_or_data)
    out, pos = {}, 0
    while True:
        i = data.find(b"<hGRP\x00", pos)
        if i < 0:
            break
        pos = i + 1
        size = _u32(data, i + 6)
        if data[i + 11:i + 12] != b">" or size < 4 or i + 12 + size > len(data):
            continue
        body = data[i + 12:i + 12 + size]
        group, count = struct.unpack_from("<HH", body, 0)
        if count * 2 + 4 > size:
            continue
        out[group] = struct.unpack_from(f"<{count}H", body, 4)
    return out


def stream(path_or_data, log=None):
    """The )(G records — a second channel block the channel table does not describe.

    This is where the engine is. The channel table lists RPM, Lambda1,
    Throttle1 and 37 more as ordinary 4-byte 100 Hz channels, and not one of
    them ever appears in a )(S or a )(M record, so a reader that knows only
    those two tags reports them as logged-but-empty — which is what this one
    did until 19 Aug 2026, on a file whose RPM trace RaceStudio draws without
    complaint.

    A )(G record is 25 bytes and fixed: tag 3 + timestamp u32 + group u16 +
    FOUR float32. Already in engineering units, unlike everything in )(S — no
    divisor, no zero offset, 0.839 means lambda 0.839. Ten groups (100-109)
    times four slots is exactly the 40 stream channels the table declares,
    which is why the count is worth stating: nothing here is left over.

    Returns one dict per (group, slot) that carries data. Names come from the
    file itself, two ways:

    - The FILE'S OWN group table (<hGRP, see group_table) names every slot by
      its channel-table index. That is the default, for any car, and it is
      `probable`: on the one stream checked against measured values - the E46
      Canada's EMTRON - the table was right on 37 of 40 slots and permuted
      three within group 101.
    - STREAM_CHANNELS is that check: the E46's stream, position by position,
      with what each name rests on. It applies only to a file whose group
      table carries exactly the annotated channels in every group (order may
      differ - that is the group 101 finding), and there the measured names
      win. It was applied to every file until 27 Oct 2026, which named the
      914's MaxxECU stream with the E46's channels.

    A file with no group table gets unnamed slots rather than another car's
    names. An unnamed series is real data with no established identity; it is
    returned rather than dropped so it can be named later without re-doing the
    decode.
    """
    data = _load(path_or_data)
    got = {}
    i = data.find(b")(G")
    while i >= 0:
        if i + 25 <= len(data):
            ts = _u32(data, i + 3)
            gid = _u16(data, i + 7)
            for slot, v in enumerate(struct.unpack_from("<4f", data, i + 9)):
                got.setdefault((gid, slot), ([], []))
                got[(gid, slot)][0].append(ts)
                got[(gid, slot)][1].append(v)
        i = data.find(b")(G", i + 1)

    out = []
    names = _stream_names(data, log)
    for (gid, slot), (times, values) in sorted(got.items()):
        name, unit, status, why = names.get(
            (gid, slot), ("", "", "candidate", ""))
        span = (times[-1] - times[0]) / 1000.0 if len(times) > 1 else 0.0
        out.append({
            "group": gid, "slot": slot,
            "name": name or f"stream {gid}/{slot}",
            "named": bool(name),
            "unit": unit,
            "status": status,
            "evidence": why,
            "freq": round(len(times) / span, 1) if span else 0.0,
            "times": times,
            "values": values,
        })
    return out


def _is_annotated_stream(table, chans):
    """True when every group in the file's table holds exactly the channels
    STREAM_CHANNELS names for that group - the E46 Canada's stream."""
    ann = collections.defaultdict(set)
    for (g, _), ent in STREAM_CHANNELS.items():
        ann[g].add(ent[0])
    if not table or set(table) != set(ann):
        return False
    for g, idxs in table.items():
        ids = [chans.get(i) for i in idxs]
        if None in ids or len(ids) != len(ann[g]):
            return False
        hits = {n for c in ids for n in c if n in ann[g]}
        if hits != ann[g] or not all(set(c) & ann[g] for c in ids):
            return False
    return True


def _stream_names(data, log=None):
    """{(group, slot): (name, unit, status, evidence)} for this file's stream."""
    if log is None:
        end = data.find(b"<CNF", 0x0800)
        end = end if end >= 0 else data.find(b"<CNF")
        channels = _channels(data, end if end >= 0 else min(0x1000, len(data)))
    else:
        channels = log["channels"]
    chans = {c["index"]: (c["name"], c["short"]) for c in channels}
    table = group_table(data)
    if _is_annotated_stream(table, chans):
        return dict(STREAM_CHANNELS)
    out = {}
    for g, idxs in table.items():
        for slot, i in enumerate(idxs):
            if i in chans:
                name = chans[i][0] or chans[i][1]
                out[(g, slot)] = (name, "", "probable",
                                  f"Named by this file's own <hGRP group table (channel {i}). "
                                  "On the one stream checked against measured values, the "
                                  "E46 Canada's, the table was right on 37 of 40 slots.")
    return out


#: The `<hGPS` payload: 56 bytes, all little-endian, offsets from the payload
#: start. 15,850 of them in the MXG log, every one 56 bytes with the `>`
#: terminator in place, so the framing is not in question - only the meaning was.
#:
#: These records were skipped for the same reason the ECU stream was: they are
#: not `)(S` samples and the sample walker never lands on them. They are in the
#: container grammar, which is why the channel table declares a channel `GPS` of
#: width 56 that appears to have no samples at all. It has 15,850.
#:
#: POSITION IS ECEF IN CENTIMETRES, and it was found by magnitude rather than by
#: guessing units. Three fields move by about a kilometre each over the session -
#: the size of a circuit - and sit at 1.07e8, -4.60e8 and 4.27e8, which as
#: centimetres are 1,068 km, -4,600 km and 4,274 km. Those are the ECEF
#: coordinates of a point in the northern hemisphere, western longitude, at
#: about 42 degrees north. Converting the whole trace to geodetic with the
#: standard WGS84 inverse and no free parameters puts it at 42.328-42.344 N,
#: 76.920-76.929 W, in a box 1.77 by 0.73 km. That is Watkins Glen
#: International, which is where the log says it was recorded.
#:
#: Four more things had to agree and did:
#:   - lap distance along the trace is 3.360, 3.361 and 3.362 miles on laps 2, 3
#:     and 4 - three independent laps agreeing to about 3 m in 5.4 km - against a
#:     circuit published at 3.4 miles. Slightly under is what a racing line does
#:     to a centreline measurement.
#:   - speed from the velocity triple peaks at 147.2 mph and bottoms at 0.1.
#:   - altitude spans 46.8 m, and the ECU's own Baro channel falls as it rises at
#:     12.19 Pa/m against the standard atmosphere's 11.9 near this altitude. Two
#:     unrelated sensors in one file, agreeing to 2.4% with nothing fitted. That
#:     is what promoted (106,3) to confirmed.
#:   - time of week at +4 reads day 2 at 13:41:57 UTC. 18 Aug 2026 was a Tuesday
#:     and RaceStudio's session title says 9:41 AM; EDT is UTC-4. The file
#:     dates itself twice over, in fact: <hTMD and <hTMT carry 08/18/2026 and
#:     09:41:58 local, which nothing read until 20 Aug because the reader looked
#:     for <hDAT and <hTIM. The GPS instant is still the better one - it carries
#:     a zone, where the local fields do not - and the two agree to the second.
#:
#: +12 was "one constant across every record; unknown" until the week number was
#: read out of it - the low u16, 2432, which with the time of week at +4 gives
#: 2026-08-18 13:41:57 UTC. A whole field can hide inside a constant when the
#: session is shorter than the thing it counts: a GPS week rolls over on Sunday,
#: so any log under seven days long carries it as a constant and looks like a
#: magic number. The other constants in this file deserve the same suspicion.
#:
#: What is NOT named is left unnamed: the high u16 of +12, +44 moving in a small
#: band, +48 as two u16 with a near-constant high half, and +8 and +52 always
#: zero.
GPS_FIELDS = {
    0:  ("t_ms", "logger clock, ms - same range and origin as the )(S timestamps"),
    4:  ("tow_ms", "GPS time of week, ms - decodes to the session's own date and time"),
    8:  ("zero_1", "always 0 in 15,850 records"),
    12: ("week_word", "low u16 is the GPS WEEK NUMBER, which is what completes the "
                       "timestamp: week 2432 plus the time of week at +4 is "
                       "2026-08-18 13:41:57 UTC, and RaceStudio's session title for "
                       "this log reads 9:41 AM with the circuit on UTC-4. The high "
                       "u16 (3075 here) is unknown and constant through the session."),
    16: ("ecef_x_cm", "ECEF X, centimetres"),
    20: ("ecef_y_cm", "ECEF Y, centimetres"),
    24: ("ecef_z_cm", "ECEF Z, centimetres"),
    28: ("satellites", "19-28, and it changes on only 0.5% of records - the way a "
                       "satellite count moves and nothing else in the record does. "
                       "Probable, not confirmed: no independent reading of it exists."),
    32: ("ecef_vx_cms", "ECEF velocity X, cm/s"),
    36: ("ecef_vy_cms", "ECEF velocity Y, cm/s"),
    40: ("ecef_vz_cms", "ECEF velocity Z, cm/s"),
    44: ("unknown_44", "7-43, changes on 25% of records; an accuracy or DOP figure "
                       "would look like this, and so would other things"),
    48: ("unknown_48", "two u16, the high half almost always 4096 or 3328"),
    52: ("zero_2", "always 0 in 15,850 records"),
}

#: GPS time counts from this instant. No leap-second correction is applied and
#: none is claimed: at 18 seconds it cannot move a session date, and inventing a
#: table of leap seconds to be 18 s more right about a lap day would be a worse
#: kind of wrong than being 18 s out.
GPS_EPOCH = datetime.datetime(1980, 1, 6, tzinfo=datetime.timezone.utc)

_WGS84_A = 6378137.0
_WGS84_F = 1.0 / 298.257223563


def _geodetic(x, y, z):
    """(latitude, longitude, height) in degrees and metres, from ECEF metres.

    The standard closed-form WGS84 inverse (Bowring). No parameters of this
    repo's own: if the constants were wrong the trace would not land on a
    circuit, let alone measure one to 3 m a lap.
    """
    b = _WGS84_A * (1 - _WGS84_F)
    e2 = _WGS84_F * (2 - _WGS84_F)
    ep2 = (_WGS84_A ** 2 - b ** 2) / (b ** 2)
    p = math.hypot(x, y)
    if p == 0.0:
        return (90.0 if z >= 0 else -90.0), 0.0, abs(z) - b
    th = math.atan2(z * _WGS84_A, p * b)
    lat = math.atan2(z + ep2 * b * math.sin(th) ** 3,
                     p - e2 * _WGS84_A * math.cos(th) ** 3)
    n = _WGS84_A / math.sqrt(1 - e2 * math.sin(lat) ** 2)
    return math.degrees(lat), math.degrees(math.atan2(y, x)), p / math.cos(lat) - n


def gps(path_or_data):
    """Every GPS fix in the file, in file order. See GPS_FIELDS for the evidence.

    Each fix is a dict: `t_ms` on the logger's own clock, `tow_ms`, `lat`, `lon`
    and `alt_m` in degrees and metres, `speed_ms` from the velocity triple,
    `satellites`, and `raw` carrying every field including the four that are not
    named. Nothing is dropped because it is not understood.
    """
    data = _load(path_or_data)
    out, pos = [], 0
    while True:
        i = data.find(b"<hGPS\x00", pos)
        if i < 0:
            break
        pos = i + 1
        if i + 12 + GPS_PAYLOAD > len(data):
            continue
        # The record header is the container's own: <h + 3 chars + NUL, a u32
        # size, one flag byte, '>'. A payload that is not 56 bytes is not a fix
        # this function claims to understand, so it is skipped rather than
        # read at the wrong width.
        if _u32(data, i + 6) != GPS_PAYLOAD or data[i + 11:i + 12] != b">":
            continue
        r = data[i + 12:i + 12 + GPS_PAYLOAD]
        raw = {}
        for off, (name, _why) in GPS_FIELDS.items():
            raw[name] = struct.unpack_from("<i", r, off)[0]
        lat, lon, alt = _geodetic(raw["ecef_x_cm"] / 100.0,
                                  raw["ecef_y_cm"] / 100.0,
                                  raw["ecef_z_cm"] / 100.0)
        week = raw["week_word"] & 0xFFFF
        tow = raw["tow_ms"] & 0xFFFFFFFF
        out.append({
            "t_ms": raw["t_ms"] & 0xFFFFFFFF,
            "tow_ms": tow,
            "week": week,
            "utc": GPS_EPOCH + datetime.timedelta(weeks=week, milliseconds=tow),
            "lat": lat, "lon": lon, "alt_m": alt,
            "speed_ms": math.sqrt(raw["ecef_vx_cms"] ** 2 + raw["ecef_vy_cms"] ** 2
                                  + raw["ecef_vz_cms"] ** 2) / 100.0,
            "satellites": raw["satellites"],
            "raw": raw,
        })
    return out


def session_utc(path_or_data):
    """When the log was recorded, in UTC, from the log itself — or None.

    Preferred over the file's own <hTMD and <hTMT for one reason: those carry a
    LOCAL date and time with no zone attached, and this is an absolute instant.
    They agree to the second on both logs held here - 09:41:58 local against
    13:41:57 UTC, with the circuit on UTC-4 - so this is a cross-check on them
    rather than a replacement for them.

    Written when <hTMD and <hTMT were thought to be absent, because the reader
    looked for <hDAT and <hTIM and this device writes neither. That was a
    reader's limit recorded as a fact about the file, and it is the reason this
    docstring now says what it is preferred OVER rather than what is missing.

    UTC and not local. A circuit's offset is a fact about where the circuit is,
    which this file does not carry, and guessing one from the longitude would be
    inventing evidence to make a nicer-looking string.
    """
    fixes = gps(path_or_data)
    return fixes[0]["utc"] if fixes else None


def scaled(ch, raw):
    """(values, unit) in engineering units where the divisor is known.

    Applies the channel's own zero-offset — confirmed, it is what RaceStudio's
    stationary calibration writes — and then a divisor from SCALE if there is
    one for this channel. Returns the raw counts and an empty unit when there is
    not, so a caller can always tell the two apart rather than being handed
    plausible-looking numbers of unknown provenance.
    """
    off = ch.get("zero_offset") or 0.0
    # A binary16 channel is already a physical quantity; a divisor on top of it
    # would be the old mistake applied twice. SCALE's entries were fitted to
    # these very bytes read as integers, so they must not reach a float16.
    ent = None if ch.get("dtype") == DTYPE_FLOAT16 else SCALE.get(ch.get("short"))
    if not ent:
        return ([v - off for v in raw] if off else list(raw)), ch.get("unit", "")
    div, unit, _ = ent
    return [(v - off) / div for v in raw], unit


def values(path_or_data, log, ch):
    """One channel's samples, by its channel dict. Decoded by dtype — see samples()."""
    return samples(path_or_data, log).get(ch["index"], [])


if __name__ == "__main__":
    import sys
    log = parse_log(sys.argv[1])
    print(f"{log['file']}  {log['size']:,} bytes")
    if len(log["meta_blocks"]) > 1:
        print(f"  !! {len(log['meta_blocks'])} metadata blocks in this file; "
              f"the filename picks one:")
        for b in log["meta_blocks"]:
            print(f"     @0x{b.get('_offset', 0):06x} "
                  + ", ".join(f"{k}={v}" for k, v in b.items() if k != "_offset"))
    for k, v in log["meta"].items():
        if k != "_offset":
            print(f"  {k}: {v}")
    print(f"  {len(log['channels'])} channels, {len(log['laps'])} laps")
    data = _load(sys.argv[1])
    got = samples(data, log)
    for c in log["channels"]:
        n = len(got.get(c["index"], []))
        if n:
            print(f"  {c['index']:>4} {c['short']:>10} {c['name'][:26]:<26} "
                  f"{c['unit']:<8} n={n:<7} {c['freq']:.0f} Hz  w={c['width']}")
