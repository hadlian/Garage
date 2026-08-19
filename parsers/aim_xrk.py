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

NOT CONFIRMED — do not build on these

- **Analogue channels come out as raw counts, not engineering units, and the
  scale is not in this file.** It was looked for: the one float pair in the
  channel block that could be an offset and a scale (+96, +100) reads 0.0 and
  1.0 on all 204 channels, which is identity and therefore explains nothing,
  and no other field tracks the divisors the anchors imply — about 2000 for
  `External Voltage` to reach a believable 14.7 V, about 1000 for `LoggerTemp`
  to reach 20.3 °C. The likeliest reading is that the divisor follows the
  channel's measure type and RaceStudio resolves it from its own tables. See
  `formats/aim_xrk_map.json`, which records what was tested and what would
  settle it.
- **`)(M` batch records are now exercised.** The first sample file contained
  none. The MXG log has 18,157 of them and they read exactly as written: the six
  inertial channels arrive only this way, ten int16 to a record.
- **GPS scaling** is carried over from the reference unchanged and unverified.
- **The float pair at +104/+108 IS confirmed** — a low/high limit, lo < hi on all
  204 channels, and legible where finite (`LoggerTemp` −99.9 … 999.9).

THE SECOND CHANNEL BLOCK, and why the channel table is not the whole log

`)(G` records were skipped entirely until 19 Aug 2026, and skipping them does
not look like a bug. The channel table declares RPM, Lambda1, Throttle1 and 37
more as ordinary 4-byte 100 Hz channels; none of them ever appears in a `)(S`
or a `)(M`; so every one came back with zero samples and the log read as a
track session with no engine data in it. That was reported as a finding about
the car — that the dash's ECU stream was not connected — when RaceStudio 3
opens the same file and draws all of them. A confident empty answer again.

The name was wrong too, and worth correcting rather than quietly fixing: this
was called an ECU stream here until 19 Aug 2026, on the strength of the channel
NAMES. There is no ECU on the car it came from. Every one of the .zconfig's 61
channels is feature type 1, the dash's own, and NONE is type 14, which is what a
channel fed by the CAN1 ECU stream carries; the configuration declares no
expansions either. That evidence had been read and misread as "the ECU stream
definition must be behind the encrypted .xc1". RPM, Gear, VehSpd, EngTmp and the
rest are AiM's standard channel names, which an MXG exposes whether or not
anything feeds them — which is exactly why 26 of the 40 hold one constant for
the whole session. Nothing is feeding those. The ones that carry data are the
dash's own inputs.

The record is fixed at 25 bytes: `)(G` + timestamp u32 + group u16 + four
float32. Ten groups, 100-109, times four slots is exactly the 40 stream
channels the table declares, and nothing is left over. Roughly 10.5 Hz each.
Unlike everything in `)(S`, these are **already in engineering units** — no
divisor, no zero offset. That is also the strongest reason to believe the
decode: 0.839 read straight out of the bytes is what RaceStudio displays.

What is NOT known is which stream position is which channel. It is not
positional into the channel table — see STREAM_CHANNELS, which records the
three measurements that refute the obvious rule. Four positions are named from
a RaceStudio screenshot of this session and left at `probable`; the other 36
are returned as real data under `stream <group>/<slot>` with no name, because
an unnamed series someone can still name later is worth more than a guessed one
that gets built on.

So: channel names, units, rates, sample counts, laps, session metadata, digital
channels and the second block's *values* are usable now. What is not: analogue
`)(S` values, which are still raw counts, and the identity of 36 of the 40
stream series.
"""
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

#: What the )(G stream's (group, slot) positions carry. NOT read from the file:
#: the block carries values and no names, and the mapping is not positional
#: into the channel table - that was tried and it fails. RPM sits at (100, 0)
#: and the table's next entry, Gear, is not at (100, 1); Throttle1 is table
#: position 9 and arrives at stream position 7, Lambda1 is table position 18 and
#: arrives at 17. No constant offset, and no densely-packed-subset rule, fits all
#: three. Reading positions as table indices is the same mistake the M800 aux
#: encoding cost this repo once, so nothing here is filled in by counting.
#:
#: Each entry is instead anchored on a RaceStudio 3 screenshot of this session,
#: at a cursor located by arithmetic that knew nothing about the values: lap 4
#: ends at ts 558184 and RaceStudio put the cursor 59.759 s into a 119.518 s
#: lap, so ts 498425. Every name below matches at that instant AND has a
#: full-session range that is physically right for it, which are two independent
#: things - a coincidence at one instant cannot also produce the right range
#: over 1,585 s. One position was rejected on exactly that test: (100, 1) reads
#: 94.4 where the screenshot shows GPS Speed 94 mph, and is not GPS Speed,
#: because its full range is 87.9-100.6 and a lap of Watkins Glen is not driven
#: between 88 and 101 mph.
#:
#: probable, not confirmed: one session, one screenshot, one car. A second .xrk
#: from another device is what would settle whether these positions are a
#: property of the format or of this dash's own configuration.
STREAM_CHANNELS = {
    (100, 0): ("RPM", "rpm", "confirmed",
               "Two independent cursors. 6139 where RaceStudio shows 6122, and "
               "3974 where it shows 3973. Range 1427-8527 over the session, an "
               "idle-to-limiter range nothing else in the block occupies. And "
               "the dash HAS an RPM input, stated by the owner - which is what "
               "makes a live RPM here expected rather than surprising on a car "
               "with no ECU. Which engine it is does not enter into it."),
    (101, 3): ("Throttle1", "%", "confirmed",
               "Two independent cursors: 100.0 where RaceStudio shows 100.00, "
               "and 19.60 where it shows 19.49 - a value no round-number "
               "coincidence produces. Range 0-100 exactly, +0.48 with RPM. The "
               "dash has an analogue TPS, stated by the owner, so there is a "
               "physical source for it and not only a value match."),
    (104, 1): ("Lambda1", "lambda", "confirmed",
               "Two independent cursors: 0.839 where RaceStudio shows 0.84, "
               "and 0.881 where it shows 0.88. Range 0.676-1.277, a wideband's "
               "working range, and nothing else in the block occupies it. What "
               "PHYSICALLY feeds it is not established: no ECU, no lambda "
               "channel in the configuration, no declared expansion. The values "
               "are confirmed; their source is not."),
    (101, 2): ("ChargeT", "C", "probable",
               "constant -50.0, and RaceStudio's channel list shows ChargeT at "
               "-58.0 F, which is -50.0 C exactly. The only position in the "
               "stream holding that value. -50 is also the usual "
               "sensor-not-connected default, which is consistent with a "
               "channel that never moves in 10.6 minutes."),
}

#: WITHDRAWN, and kept visible rather than deleted, because the reason it was
#: wrong is the reason to distrust the next easy one.
#:
#: (106, 1) was named "Oil Pressure" on 19 Aug 2026: it read 47.0 at the cursor
#: where RaceStudio showed Oil Pressure 46.9, its range looked like psi, and it
#: correlated +0.61 with RPM, which is what oil pressure does. All true, and the
#: name was still wrong. The MXG logs its OWN oil pressure sensor, so the two
#: can be compared directly - and they correlate only +0.29 with each other
#: while each correlates about +0.6 with RPM. Two senders on one oil gallery
#: would sit near +1.0. What they share is that both rise with engine speed,
#: which is true of half the channels on an engine.
#:
#: The value match was a coincidence at one instant, which is precisely the test
#: (100, 1) had already been REJECTED for - it reads 94.4 where the screenshot
#: shows GPS Speed 94. Applying that test to one candidate and not to the other
#: is how this got through. What (106, 1) actually looks like: 2.7 whenever RPM
#: is below 1600, rising to 77.4, which is a load or duty channel at rest at
#: idle. InjDuty fits and is NOT recorded as the name, because "fits" is what
#: the withdrawn entry had too.
WITHDRAWN = {
    (106, 1): "named Oil Pressure on one cursor match; refuted by the MXG's own "
              "oil pressure sensor correlating +0.29 with it, and again by a "
              "second cursor where the screenshot's Oil Pressure is 43.5 and NO "
              "stream position reads it. Leading candidate InjDuty, unanchored.",
}

#: What the block demonstrably does NOT carry. Negative results, kept
#: because they cost the same to establish and stop the next reader looking.
#:
#: At the second cursor RaceStudio shows Oil Pressure 43.5 psi and GPS Speed 46
#: mph, and not one of the 40 stream positions is near either. Both channels are
#: in the .xrk's table (OilPr, VehSpd) and both are flat zero throughout, so
#: they are declared and never transmitted. The oil pressure the screenshot
#: draws is the MXG's OWN analogue input, which settles a question left open
#: when (106,1) was withdrawn: there was never an ECU oil pressure to confuse it
#: with.
NOT_IN_STREAM = ("OilPr", "VehSpd")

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
META_TAGS = {
    b"<hVEH": "vehicle", b"<hNDV": "driver", b"<hTRK": "track",
    b"<hVTY": "session", b"<hCMP": "competition", b"<hCMT": "comment",
    b"<hDAT": "date", b"<hTIM": "time",
}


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
    """Hz from the sample PERIOD in microseconds at +76.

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
                "index": _u32(data, b),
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
    data = path.read_bytes()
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
        "file": path.name, "size": len(data),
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

    RAW COUNTS for analogue channels — see the module docstring. Digital
    channels come out as 0/1 and are trustworthy; anything with a unit is not,
    until the scale field in <hCHS is found.
    """
    data = (path_or_data if isinstance(path_or_data, (bytes, bytearray))
            else pathlib.Path(path_or_data).read_bytes())
    width = {c["index"]: c["width"] for c in log["channels"]}
    dtype = {c["index"]: c["dtype"] for c in log["channels"]}
    out = {c["index"]: [] for c in log["channels"]}

    pos = data.find(b"<CNF")
    pos = pos + 10 if pos >= 0 else log["header_end"]
    end = len(data)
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
            if w == 2:
                fmt = "<e" if dtype.get(cid) == DTYPE_FLOAT16 else "<h"
                out.setdefault(cid, []).append(struct.unpack_from(fmt, data, pos + 9)[0])
                pos += 11
            else:
                out.setdefault(cid, []).append(struct.unpack_from("<f", data, pos + 9)[0])
                pos += 13
        elif tag == b")(G":
            # A fixed 25-byte stream record, consumed here so the walk is
            # structurally honest rather than stepping through a float payload
            # a byte at a time. Verified to change no )(S or )(M sample count
            # on the one file that has these records; stream() is what reads
            # their contents.
            pos += 25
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
                out.setdefault(cid, []).extend(
                    struct.unpack_from(f"<{cnt}{code}", data, pos + 11))
                pos += 11 + cnt * 2
            else:
                pos += 1
        else:
            pos += 1
    return out


def measured_rates(path_or_data, log):
    """{channel index: Hz} counted from the samples actually in the file.

    The channel block's declared period is what the device was TOLD to log, and
    it is not always what the file contains: on the MXG log External Voltage,
    LoggerTemp and Luminosity are declared at 1 Hz and delivered at about 8,
    while Fuel_Pressure is declared at 10 and delivered at 5.

    A capability gate asks whether the data can resolve an event — "oil
    pressure wants 20 Hz+ to catch a transient dip" is a question about the
    samples, not about the configuration. Answering it from the declared field
    reports a check as too slow to run when eight times the rate is sitting in
    the file, which is the same kind of wrong answer as claiming a check ran.
    """
    data = (path_or_data if isinstance(path_or_data, (bytes, bytearray))
            else pathlib.Path(path_or_data).read_bytes())
    width = {c["index"]: c["width"] for c in log["channels"]}
    first, last, n = {}, {}, {}
    pos = data.find(b"<CNF")
    pos = pos + 10 if pos >= 0 else log["header_end"]
    end = len(data)
    while pos < end - 2:
        tag = data[pos:pos + 3]
        if tag in (b")(S", b")(M"):
            if pos + 11 > end:
                break
            cid, ts = _u16(data, pos + 7), _u32(data, pos + 3)
            cnt = _u16(data, pos + 9) if tag == b")(M" else 1
            if tag == b")(M" and not 0 < cnt <= 200:
                pos += 1
                continue
            first.setdefault(cid, ts)
            last[cid] = ts
            n[cid] = n.get(cid, 0) + cnt
            pos += (11 + cnt * 2 if tag == b")(M"
                    else 11 if width.get(cid, 4) == 2 else 13)
        elif tag == b")(G":
            pos += 25
        else:
            pos += 1
    out = {}
    for cid, count in n.items():
        span = (last[cid] - first[cid]) / 1000.0
        out[cid] = round(count / span, 2) if span > 0 else 0.0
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

    Returns one dict per (group, slot) that carries data, named where
    STREAM_CHANNELS has an anchor for it and left honestly unnamed where it
    does not. An unnamed series is real data with no established identity; it
    is returned rather than dropped so the next person with a second .xrk or a
    second screenshot can name it without re-doing the decode.
    """
    data = (path_or_data if isinstance(path_or_data, (bytes, bytearray))
            else pathlib.Path(path_or_data).read_bytes())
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
    for (gid, slot), (times, values) in sorted(got.items()):
        name, unit, status, why = STREAM_CHANNELS.get(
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
    """One channel's samples, by its channel dict. Raw counts — see samples()."""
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
    data = pathlib.Path(sys.argv[1]).read_bytes()
    got = samples(data, log)
    for c in log["channels"]:
        n = len(got.get(c["index"], []))
        if n:
            print(f"  {c['index']:>4} {c['short']:>10} {c['name'][:26]:<26} "
                  f"{c['unit']:<8} n={n:<7} {c['freq']:.0f} Hz  w={c['width']}")
