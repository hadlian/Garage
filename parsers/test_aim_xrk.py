"""The .xrk reader, against files this module builds.

Two findings are worth holding in place, because both are things a reasonable
reader gets wrong and neither announces itself:

- a `)(S` value is as wide as its channel declares, and the record length
  follows. Reading u32 for everything makes 2-byte channels decode to the
  next record's `)(` tag.
- a file can carry more than one session-metadata block, and the first is not
  necessarily the session. Picking the first attributes the log to the wrong
  driver and the wrong car.
"""
import datetime
import math
import pathlib
import random
import struct
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import parsers  # noqa: E402
from parsers import aim_xrk  # noqa: E402

CHS = aim_xrk.CHS_BLOCK


def chs_block(index, short, name, unit, rate, width,
              value_offset=0, acq=(0, 0)):
    """One <hCHS record, laid out where the reader looks for each field."""
    b = bytearray(12 + CHS)
    b[0:5] = b"<hCHS"
    struct.pack_into("<I", b, 6, CHS)
    b[11] = 0x3E                                   # '>'
    base = 12
    struct.pack_into("<I", b, base, index)
    struct.pack_into("<I", b, base + 16, 0)
    struct.pack_into("<I", b, base + 20, 3)
    struct.pack_into("<I", b, base + 72, width)
    b[base + 24:base + 24 + len(short)] = short.encode()
    b[base + 32:base + 32 + len(name)] = name.encode()
    # +64 is the sample PERIOD in microseconds — same offset the reference
    # read, different meaning; see aim_xrk._rate_hz. `unit` is accepted and
    # ignored so the callers below still read naturally: +76 is numeric on
    # every real channel and the format stores no unit anywhere.
    struct.pack_into("<I", b, base + 64, int(1_000_000 / rate) if rate else 0)
    struct.pack_into("<I", b, base + 68, value_offset)
    struct.pack_into("<II", b, base + 80, *acq)
    return bytes(b)


def tag(name, value):
    return b"<h" + name.encode() + b"\x00\x00\x00\x00\x00>" + value.encode() + b"\x00"


def build_xrk(channels, samples=(), meta_blocks=()):
    """channels: (index, short, name, unit, rate, width).
    samples:  (channel_index, value) in file order.
    meta_blocks: list of dicts of tag->value, written far enough apart to group.
    """
    head = bytearray(b"<hCNF")
    head += struct.pack("<B", 0) + struct.pack("<I", 0) + b"\x00\x00\x3e"
    for c in channels:
        head += chs_block(*c)
    for i, block in enumerate(meta_blocks):
        head += b"\x00" * (8192 if i else 64)
        for k, v in block.items():
            head += tag(k, v)
    head += b"\x00" * 32 + b"<CNF" + b"\x00" * 6

    width = {c[0]: c[5] for c in channels}
    body = bytearray()
    for s in samples:
        # (channel, value) or (channel, value, timestamp ms). The timestamp
        # matters to anything that pairs two channels by WHEN rather than by
        # position — see analysis/log_checks._paired.
        cid, val, when = (s if len(s) == 3 else (s[0], s[1], 0))
        body += b")(S" + struct.pack("<I", when) + struct.pack("<H", cid)
        if width[cid] == 2:
            body += struct.pack("<h", int(val))
        else:
            body += struct.pack("<f", float(val))
    return bytes(head + body)


def write(data, name="s.xrk"):
    p = pathlib.Path(tempfile.mkdtemp()) / name
    p.write_bytes(data)
    return p


class TestXrk(unittest.TestCase):
    def test_registry_detects_the_extension_and_the_bytes(self):
        p = write(build_xrk([(1, "RPM", "Engine Speed", "rpm", 20, 2)]))
        self.assertEqual(parsers.detect(p), "aim_xrk")
        self.assertTrue(parsers.REGISTRY["aim_xrk"]["sniff"](p.read_bytes()[:64],
                                                             p.stat().st_size))

    def test_refuses_a_file_that_is_not_one(self):
        p = write(b"not an xrk at all")
        with self.assertRaises(ValueError):
            aim_xrk.parse_log(p)

    def test_channel_table(self):
        p = write(build_xrk([(1, "RPM", "Engine Speed", "rpm", 20, 2),
                             (2, "VBat", "External Voltage", "V", 10, 2)]))
        log = aim_xrk.parse_log(p)
        self.assertEqual([c["index"] for c in log["channels"]], [1, 2])
        self.assertEqual(log["channels"][0]["name"], "Engine Speed")
        self.assertEqual(log["channels"][1]["freq"], 10.0)
        self.assertEqual(log["channels"][1]["width"], 2)
        # The channel block carries NO unit. +76 was read as a 12-byte unit
        # string until 19 Aug 2026 and is the sample period in microseconds;
        # the "units" it yielded were empty on every real channel, which is a
        # numeric field seen through a text reader. Reporting "" is what stops
        # a caller putting a volts threshold on a value stored in millivolts.
        self.assertEqual(log["channels"][0]["unit"], "")

    def test_two_byte_samples_do_not_swallow_the_next_record(self):
        """The finding: a 2-byte channel read as u32 picks up 0x2829 — ')('."""
        chans = [(1, "RPM", "Engine Speed", "rpm", 20, 2)]
        vals = [1000, 2000, 3000, 4000]
        p = write(build_xrk(chans, [(1, v) for v in vals]))
        log = aim_xrk.parse_log(p)
        got = aim_xrk.samples(p.read_bytes(), log)[1]
        self.assertEqual(got, vals)
        self.assertTrue(all(abs(v) < 65536 for v in got))

    def test_four_byte_samples_decode_as_float(self):
        chans = [(7, "PreT", "Predictive Time", "s", 10, 4)]
        p = write(build_xrk(chans, [(7, 1.5), (7, -2.25)]))
        log = aim_xrk.parse_log(p)
        got = aim_xrk.samples(p.read_bytes(), log)[7]
        self.assertEqual([round(x, 3) for x in got], [1.5, -2.25])

    def test_mixed_widths_stay_aligned(self):
        chans = [(1, "RPM", "Engine Speed", "rpm", 20, 2),
                 (7, "PreT", "Predictive Time", "s", 10, 4)]
        seq = [(1, 1111), (7, 2.5), (1, 2222), (7, -0.5), (1, 3333)]
        p = write(build_xrk(chans, seq))
        log = aim_xrk.parse_log(p)
        got = aim_xrk.samples(p.read_bytes(), log)
        self.assertEqual(got[1], [1111, 2222, 3333])
        self.assertEqual([round(x, 3) for x in got[7]], [2.5, -0.5])

    def test_every_metadata_block_is_returned_not_just_the_first(self):
        p = write(build_xrk(
            [(1, "RPM", "Engine Speed", "rpm", 20, 2)],
            meta_blocks=[{"RCR": "Jim Keown", "VEH": "111"},
                         {"RCR": "Frank McCleneghen", "VEH": "49"}]))
        log = aim_xrk.parse_log(p)
        self.assertEqual(len(log["meta_blocks"]), 2)

    def test_the_filename_breaks_the_tie_between_blocks(self):
        data = build_xrk([(1, "RPM", "Engine Speed", "rpm", 20, 2)],
                         meta_blocks=[{"VEH": "111", "VTY": "Race"},
                                      {"VEH": "49", "VTY": "Testing"}])
        p = write(data, name="Frank_49_RA GP_Testing.xrk")
        log = aim_xrk.parse_log(p)
        self.assertEqual(log["meta"].get("vehicle"), "49")

    def test_laps_are_counted(self):
        data = bytearray(build_xrk([(1, "RPM", "Engine Speed", "rpm", 20, 2)]))
        for ms in (91000, 88500):
            blk = bytearray(20)
            blk[0:5] = b"<hLAP"
            struct.pack_into("<I", blk, 16, ms)
            data += blk
        log = aim_xrk.parse_log(write(bytes(data)))
        self.assertEqual([l["duration_ms"] for l in log["laps"]], [91000, 88500])


def grp_record(group, ids, size=None, terminator=b">"):
    """One <hGRP record: group id, count, then that many channel indices."""
    body = struct.pack("<HH", group, len(ids)) + struct.pack(f"<{len(ids)}H", *ids)
    head = bytearray(b"<hGRP\x00")
    head += struct.pack("<I", len(body) if size is None else size)
    head += b"" + terminator
    return bytes(head + body)


class TestChannelLayoutFields(unittest.TestCase):
    """+68 and +80/+84, which were an open question and are not what it guessed.

    The question asked whether either was a measure-type id, because one would
    key the divisor table properly instead of by short name. Neither is, and
    nothing else in the block is either: on a real log, LoggerTemp in C,
    External Voltage in mV, Fuel_Pressure in bar and Luminosity in % all carry
    identical codes, so channels sharing a code do not share a measure.
    """

    def test_the_value_offset_is_read(self):
        # Where the channel's value sits in a frame of one sample of everything.
        p = write(build_xrk([(1, "A", "A", "", 10, 2)]))
        self.assertIn("value_offset", aim_xrk.parse_log(p)["channels"][0])

    def test_the_offset_accumulates_the_widths_before_it(self):
        # The property that identifies the field: each offset is the previous
        # one plus the previous channel's width. Read back, not recomputed.
        chans = [(1, "A", "A", "", 10, 2), (2, "B", "B", "", 10, 4),
                 (3, "C", "C", "", 10, 2)]
        data = build_xrk([c + (off,) for c, off in zip(chans, (0, 2, 6))])
        got = [c["value_offset"] for c in aim_xrk.parse_log(write(data))["channels"]]
        self.assertEqual(got, [0, 2, 6])

    def test_the_acquisition_class_is_read(self):
        # +84 == 4 marks a received-CAN stream channel on both logs held here,
        # in both directions. The reader reports the pair and judges nothing.
        data = build_xrk([(1, "A", "A", "", 10, 4, 0, (2, 4)),
                          (2, "B", "B", "", 50, 2, 4, (6, 6))])
        got = [c["acq"] for c in aim_xrk.parse_log(write(data))["channels"]]
        self.assertEqual(got, [(2, 4), (6, 6)])


class TestGroupTable(unittest.TestCase):
    """The <hGRP records: which channel each )(G slot carries.

    This repo decided that mapping from a screenshot and wrote down that the
    order was in no file. It was in ten 12-byte records in the header, beside
    the channel table that names them.
    """

    def test_the_group_table_maps_slots_to_channel_indices(self):
        data = grp_record(100, (25, 31, 33, 37)) + grp_record(101, (26, 29, 34, 35))
        self.assertEqual(aim_xrk.group_table(data),
                         {100: (25, 31, 33, 37), 101: (26, 29, 34, 35)})

    def test_the_count_is_read_and_not_assumed_to_be_four(self):
        # Every record in both logs here says four. Reading four regardless is
        # how a reader keeps working right up until it silently does not.
        self.assertEqual(aim_xrk.group_table(grp_record(105, (7, 8))), {105: (7, 8)})

    def test_a_record_without_its_terminator_is_skipped(self):
        bad = grp_record(100, (1, 2, 3, 4), terminator=b"\x00")
        good = grp_record(101, (5, 6, 7, 8))
        self.assertEqual(aim_xrk.group_table(bad + good), {101: (5, 6, 7, 8)})

    def test_a_size_that_cannot_hold_the_count_is_skipped(self):
        self.assertEqual(aim_xrk.group_table(grp_record(100, (1, 2, 3, 4), size=5)), {})

    def test_a_file_with_no_group_records_is_empty_not_an_error(self):
        self.assertEqual(aim_xrk.group_table(build_xrk([(1, "A", "A", "", 10, 2)])), {})


class TestSessionMetadata(unittest.TestCase):
    """The tags a session names itself with.

    Both findings here are the same shape as the rest of this format: the file
    said something all along and nothing was looking at the right offset.
    """

    def test_the_date_and_time_come_from_TMD_and_TMT(self):
        # <hDAT and <hTIM are in neither file this garage holds. The reader
        # looked for them anyway and reported "no date" for years.
        p = write(build_xrk([(1, "A", "A", "", 10, 2)],
                            meta_blocks=[{"VEH": "E46 M3", "TMD": "08/18/2026",
                                          "TMT": "09:41:58"}]))
        log = aim_xrk.parse_log(p)
        self.assertEqual(log["date"], "08/18/2026")
        self.assertEqual(log["time"], "09:41:58")

    def test_a_recorded_name_is_read_but_kept_out_of_the_label(self):
        # The label reaches the catalog and the catalog reaches a published
        # page. Reading the field is right; routing it into the label is how a
        # name gets published, which has happened on this car once already.
        p = write(build_xrk([(1, "A", "A", "", 10, 2)],
                            meta_blocks=[{"RCR": "A Person", "TRK": "Some Track",
                                          "VTY": "Testing"}]))
        log = aim_xrk.parse_log(p)
        self.assertEqual(log["meta"].get("recorded_by"), "A Person")
        self.assertNotIn("Person", log["label"])
        self.assertIn("Some Track", log["label"])


class TestTypedValues(unittest.TestCase):
    """dtype 20 is a half-precision float, not a scaled integer.

    The reason this is worth a suite of its own: read as an integer these
    channels produce numbers that look like counts wanting a divisor, and a
    divisor was duly fitted to them and recorded as confirmed off twenty files.
    External Voltage stores 0x7275 — 29301 as int16, /2000 gives 14.65 V, which
    is a believable battery voltage. As binary16 the same bytes are 13216 and
    the dash shows 13.2 V. Both readings are plausible; only one is right.
    """

    def _file(self, dtype, raw16):
        chans = [(1, "VBat", "External Voltage", "", 10, 2)]
        data = bytearray(build_xrk(chans))
        struct.pack_into("<I", data, chans_off(data) + 20, dtype)
        return bytes(data) + (b")(S" + struct.pack("<I", 0)
                              + struct.pack("<H", 1) + struct.pack("<H", raw16))

    def test_dtype_20_reads_as_binary16(self):
        d = self._file(aim_xrk.DTYPE_FLOAT16, 0x7275)
        log = aim_xrk.parse_log(write(d, "f.xrk"))
        got = aim_xrk.samples(d, log)[1]
        self.assertAlmostEqual(got[0], 13224.0, places=1)   # millivolts -> 13.2 V

    def test_other_dtypes_stay_integers(self):
        # A digital channel must not be floated: stored 1 would become 6e-08.
        d = self._file(1, 1)
        log = aim_xrk.parse_log(write(d, "i.xrk"))
        self.assertEqual(aim_xrk.samples(d, log)[1], [1])

    def test_a_scale_divisor_never_reaches_a_float_channel(self):
        # SCALE's entries were fitted to these bytes read as integers. Applying
        # one on top of a correct binary16 would be the same error twice.
        ch = {"short": "VBat", "dtype": aim_xrk.DTYPE_FLOAT16, "zero_offset": 0.0,
              "unit": ""}
        got, unit = aim_xrk.scaled(ch, [13216.0])
        self.assertEqual(got, [13216.0])
        ch_int = dict(ch, dtype=1)
        got_int, _ = aim_xrk.scaled(ch_int, [29301])
        self.assertNotEqual(got_int, [29301])       # the divisor does apply here

    def test_an_impossible_rate_is_reported_as_unknown(self):
        # The GPS channel stores 40 in this field and would read as 25 kHz.
        # No channel on the device is logged above 50 Hz, so whatever that
        # field means for a 56-byte composite it is not a period. 0.0 is the
        # same "not stated" an unrated channel already gets, and it is better
        # than a rate that cannot be true — a wrong rate makes a capability
        # check lie about what it can resolve.
        d = bytearray(build_xrk([(1, "GPS", "GPS", "", 10, 2)]))
        struct.pack_into("<I", d, chans_off(d) + 64, 40)     # 40 us = 25 kHz
        c = aim_xrk.parse_log(write(bytes(d), "g.xrk"))["channels"][0]
        self.assertEqual(c["freq"], 0.0)

    def test_a_high_but_possible_rate_still_reports(self):
        d = bytearray(build_xrk([(1, "A", "A", "", 10, 2)]))
        struct.pack_into("<I", d, chans_off(d) + 64, 2000)   # 2 ms = 500 Hz
        c = aim_xrk.parse_log(write(bytes(d), "h.xrk"))["channels"][0]
        self.assertEqual(c["freq"], 500.0)

    def test_rate_comes_from_the_period_at_64(self):
        # 100000 us = 10 Hz. +64 is the period; +76 is the numeric field that
        # was read as a unit string and is not one.
        p = write(build_xrk([(1, "A", "A", "", 10, 2)]))
        c = aim_xrk.parse_log(p)["channels"][0]
        self.assertEqual(c["freq"], 10.0)


def gps_record(t_ms=0, tow_ms=0, ecef_cm=(0, 0, 0), vel_cms=(0, 0, 0), sats=0,
               size=None, terminator=b">", week=2432, week_hi=3075):
    """One <hGPS record: the container header, then 56 bytes of payload."""
    payload = bytearray(56)
    struct.pack_into("<I", payload, 0, t_ms)
    struct.pack_into("<I", payload, 4, tow_ms)
    struct.pack_into("<I", payload, 12, ((week_hi & 0xFFFF) << 16) | (week & 0xFFFF))
    for k, off in enumerate((16, 20, 24)):
        struct.pack_into("<i", payload, off, int(round(ecef_cm[k])))
    struct.pack_into("<i", payload, 28, sats)
    for k, off in enumerate((32, 36, 40)):
        struct.pack_into("<i", payload, off, int(round(vel_cms[k])))
    head = bytearray(b"<hGPS\x00")
    head += struct.pack("<I", 56 if size is None else size)
    head += b"\x01" + terminator
    return bytes(head + payload)


def ecef_cm(lat, lon, alt_m):
    """Forward WGS84, so the test states a place and the reader has to find it."""
    a, f = 6378137.0, 1 / 298.257223563
    e2 = f * (2 - f)
    la, lo = math.radians(lat), math.radians(lon)
    n = a / math.sqrt(1 - e2 * math.sin(la) ** 2)
    return (100 * (n + alt_m) * math.cos(la) * math.cos(lo),
            100 * (n + alt_m) * math.cos(la) * math.sin(lo),
            100 * (n * (1 - e2) + alt_m) * math.sin(la))


class TestGps(unittest.TestCase):
    """The <hGPS payload.

    These records sat unread not because they are hard but because they are not
    `)(S` samples, so the sample walker never lands on one — and the channel
    table declares a `GPS` channel of width 56 that then looks like it has no
    samples at all. It had 15,850. The lesson is the same one the ECU stream
    taught: a reader that cannot see something is not evidence that it is absent.
    """

    PLACES = [(42.33978, -76.92819, 450.0),   # northern, western, on a hill
              (-33.02, 151.66, 15.0),         # southern and eastern
              (0.0, 0.0, 0.0)]                # the null island edge case

    def test_a_position_round_trips_through_ecef(self):
        data = b"".join(gps_record(t_ms=i, ecef_cm=ecef_cm(*pl))
                        for i, pl in enumerate(self.PLACES))
        fixes = aim_xrk.gps(data)
        self.assertEqual(len(fixes), len(self.PLACES))
        for fix, (lat, lon, alt) in zip(fixes, self.PLACES):
            self.assertAlmostEqual(fix["lat"], lat, places=6)
            self.assertAlmostEqual(fix["lon"], lon, places=6)
            self.assertAlmostEqual(fix["alt_m"], alt, places=2)

    def test_velocity_becomes_a_speed(self):
        # 3-4-5: 300, 400 and 1200 cm/s is 13 m/s exactly.
        fixes = aim_xrk.gps(gps_record(vel_cms=(300, 400, 1200),
                                       ecef_cm=ecef_cm(*self.PLACES[0])))
        self.assertAlmostEqual(fixes[0]["speed_ms"], 13.0, places=6)

    def test_the_fields_that_are_not_understood_are_returned_anyway(self):
        # Nothing is dropped for being unnamed — that is how the next person
        # gets a chance at +12 and +44 without re-finding the record.
        fixes = aim_xrk.gps(gps_record(sats=24, tow_ms=222117040,
                                       ecef_cm=ecef_cm(*self.PLACES[0])))
        self.assertEqual(fixes[0]["satellites"], 24)
        self.assertEqual(fixes[0]["tow_ms"], 222117040)
        self.assertIn("unknown_44", fixes[0]["raw"])
        self.assertIn("unknown_48", fixes[0]["raw"])

    def test_the_week_number_and_the_time_of_week_are_an_instant(self):
        # This is the pair that lets a log date itself. Week 2432 with this time
        # of week is 2026-08-18 13:41:57 UTC, and the session it came from is
        # titled 9:41 AM at a circuit on UTC-4.
        fixes = aim_xrk.gps(gps_record(week=2432, tow_ms=222117040,
                                       ecef_cm=ecef_cm(*self.PLACES[0])))
        self.assertEqual(fixes[0]["week"], 2432)
        self.assertEqual(fixes[0]["utc"].strftime("%Y-%m-%d %H:%M:%S"),
                         "2026-08-18 13:41:57")
        self.assertEqual(fixes[0]["utc"].tzinfo, datetime.timezone.utc)

    def test_the_week_is_the_low_half_and_the_high_half_does_not_reach_it(self):
        # +12 is one word: a week number and something else. Reading all 32 bits
        # as the week put the log in 2038.
        a = aim_xrk.gps(gps_record(week=2432, week_hi=3075, tow_ms=222117040,
                                   ecef_cm=ecef_cm(*self.PLACES[0])))
        b = aim_xrk.gps(gps_record(week=2432, week_hi=0, tow_ms=222117040,
                                   ecef_cm=ecef_cm(*self.PLACES[0])))
        self.assertEqual(a[0]["utc"], b[0]["utc"])

    def test_a_later_week_is_a_later_date(self):
        # A constant in one session is not a constant in the format: the week
        # rolls over every Sunday, so this field only looked fixed because the
        # session was ten minutes long.
        one = aim_xrk.gps(gps_record(week=2432, tow_ms=0,
                                     ecef_cm=ecef_cm(*self.PLACES[0])))[0]
        two = aim_xrk.gps(gps_record(week=2433, tow_ms=0,
                                     ecef_cm=ecef_cm(*self.PLACES[0])))[0]
        self.assertEqual((two["utc"] - one["utc"]).days, 7)

    def test_session_utc_is_the_first_fix_or_nothing(self):
        data = (gps_record(t_ms=0, week=2432, tow_ms=222117040,
                           ecef_cm=ecef_cm(*self.PLACES[0]))
                + gps_record(t_ms=40, week=2432, tow_ms=222117080,
                             ecef_cm=ecef_cm(*self.PLACES[0])))
        self.assertEqual(aim_xrk.session_utc(data).strftime("%H:%M:%S"), "13:41:57")
        self.assertIsNone(aim_xrk.session_utc(build_xrk([(1, "A", "A", "", 10, 2)])))

    def test_a_payload_of_another_size_is_skipped_not_read_at_56(self):
        good = gps_record(t_ms=7, ecef_cm=ecef_cm(*self.PLACES[0]))
        odd = gps_record(t_ms=9, ecef_cm=ecef_cm(*self.PLACES[0]), size=40)
        fixes = aim_xrk.gps(odd + good)
        self.assertEqual([f["t_ms"] for f in fixes], [7])

    def test_a_record_without_its_terminator_is_skipped(self):
        bad = gps_record(t_ms=9, ecef_cm=ecef_cm(*self.PLACES[0]), terminator=b"\x00")
        self.assertEqual(aim_xrk.gps(bad), [])

    def test_a_file_with_no_fixes_is_empty_not_an_error(self):
        self.assertEqual(aim_xrk.gps(build_xrk([(1, "A", "A", "", 10, 2)])), [])


def chans_off(data):
    """Where the first <hCHS record's 112-byte body starts."""
    return data.find(b"<hCHS") + 12


def g_record(ts, group, four):
    """One )(G stream record: tag + ts + group + four float32, 25 bytes."""
    return (b")(G" + struct.pack("<I", ts) + struct.pack("<H", group)
            + struct.pack("<4f", *four))


class TestStream(unittest.TestCase):
    """The )(G channel block.

    Skipped entirely until 19 Aug 2026, and the reason it went unnoticed is the
    thing worth testing: these channels ARE in the channel table, so ignoring
    the records reports them as declared-but-empty rather than as missing.
    A log with a full RPM trace read as a log with no engine in it.
    """

    def setUp(self):
        chans = [(25, "RPM", "RPM", "", 100, 4), (43, "LAM1", "Lambda1", "", 100, 4)]
        # Two channels declared in the table and never sampled by )(S — the
        # exact shape of the real file.
        body = b"".join(
            g_record(t, 100, (2000.0 + t, 0.0, 0.0, 0.0))
            + g_record(t, 104, (0.0, 0.90 - t / 1000.0, 0.0, 0.85))
            for t in range(10))
        self.path = write(build_xrk(chans) + body)

    def test_stream_is_found_where_the_channel_table_is_empty(self):
        log = aim_xrk.parse_log(self.path)
        got = aim_xrk.samples(self.path.read_bytes(), log)
        self.assertEqual(got.get(25, []), [], "no )(S sample for RPM, by construction")
        st = {(x["group"], x["slot"]): x for x in aim_xrk.stream(self.path)}
        self.assertEqual(len(st[(100, 0)]["values"]), 10)

    def test_four_floats_per_record_land_in_four_slots(self):
        st = {(x["group"], x["slot"]): x for x in aim_xrk.stream(self.path)}
        self.assertEqual(st[(100, 0)]["values"][0], 2000.0)
        self.assertAlmostEqual(st[(104, 1)]["values"][0], 0.90, places=5)
        self.assertAlmostEqual(st[(104, 3)]["values"][0], 0.85, places=5)

    def test_without_a_group_table_nothing_is_named(self):
        # The annotations are the E46 Canada's stream. A file that does not
        # say which channel is in which slot gets unnamed slots, not that car's
        # names - applying them to every file named the 914's MaxxECU stream
        # with the E46's channels.
        st = {(x["group"], x["slot"]): x for x in aim_xrk.stream(self.path)}
        self.assertFalse(st[(100, 0)]["named"])
        self.assertEqual(st[(100, 0)]["name"], "stream 100/0")

    def test_a_file_names_its_own_stream(self):
        chans = [(70, "RPM", "RPM", "", 10, 4), (71, "ECT", "EngCoolTemp", "", 10, 4)]
        data = (build_xrk(chans) + grp_record(100, (70, 71))
                + g_record(0, 100, (3000.0, 88.0, 0.0, 0.0)))
        st = {(x["group"], x["slot"]): x for x in aim_xrk.stream(data)}
        self.assertEqual((st[(100, 0)]["name"], st[(100, 1)]["name"]), ("RPM", "EngCoolTemp"))
        self.assertEqual(st[(100, 1)]["status"], "probable")
        self.assertIn("group table", st[(100, 1)]["evidence"])
        self.assertFalse(st[(100, 2)]["named"], "a slot the table does not list stays unnamed")

    def test_the_e46_stream_keeps_its_measured_names(self):
        # An E46-shaped file: every group holds the annotated channels, and
        # group 101 in the FILE's order (Gear, ChargeT, Throttle1, VBatt). The
        # annotations rest on measurements that put Throttle1 at slot 3, so
        # they win where the table disagrees.
        names = {}
        for (g, s), ent in aim_xrk.STREAM_CHANNELS.items():
            names.setdefault(g, {})[s] = ent[0]
        file_order = {101: ["Gear", "ChargeT", "Throttle1", "VBatt"]}
        chans, grps, idx = [], b"", 25
        for g in sorted(names):
            order = file_order.get(g, [names[g][s] for s in sorted(names[g])])
            ids = []
            for n in order:
                chans.append((idx, n[:8], n, "", 100, 4))
                ids.append(idx)
                idx += 1
            grps += grp_record(g, ids)
        data = (build_xrk(chans) + grps
                + g_record(0, 101, (0.0, 13.5, -50.0, 19.6))
                + g_record(0, 100, (6139.0, 90.0, 0.0, 0.0)))
        st = {(x["group"], x["slot"]): x for x in aim_xrk.stream(data)}
        self.assertEqual(st[(100, 0)]["name"], "RPM")
        self.assertEqual(st[(100, 0)]["status"], "confirmed")
        self.assertEqual(st[(101, 3)]["name"], "Throttle1", "the measured position, not the table's")
        self.assertEqual(st[(101, 3)]["unit"], "%")

    def test_a_position_with_no_entry_is_not_invented(self):
        # The reason stream() reports an unlisted position as data rather than
        # dropping it: a second car's ECU stream will not have this one's
        # layout, and an unnamed series someone can name later beats a guessed
        # one that gets built on.
        chans = [(25, "RPM", "RPM", "", 100, 4)]
        body = g_record(0, 133, (1.0, 2.0, 3.0, 4.0))
        st = {(x["group"], x["slot"]): x
              for x in aim_xrk.stream(build_xrk(chans) + body)}
        self.assertFalse(st[(133, 0)]["named"])
        self.assertEqual(st[(133, 0)]["name"], "stream 133/0")
        self.assertEqual(st[(133, 0)]["status"], "candidate")

    def test_every_name_carries_its_evidence(self):
        # The house rule: a claim travels with what supports it. A named
        # position with an empty evidence string is a guess wearing a name.
        for pos, (name, unit, status, why) in aim_xrk.STREAM_CHANNELS.items():
            self.assertTrue(name and why, pos)
            self.assertIn(status, ("confirmed", "probable", "candidate"), pos)

    #: The two routes to "confirmed" that this file recognises. Both are a
    #: second, independent thing that could have disagreed: another cursor, or
    #: another SENSOR. One cursor match is what got (106,1) named Oil Pressure
    #: and withdrawn again, so the evidence string has to name its route.
    CONFIRMED_ROUTES = ("Two independent cursors", "against the file's own GPS")

    def test_confirmed_names_cite_an_independent_check(self):
        for pos, (name, _, status, why) in aim_xrk.STREAM_CHANNELS.items():
            if status == "confirmed":
                self.assertTrue(any(r in why for r in self.CONFIRMED_ROUTES),
                                f"{pos} {name} is confirmed without naming one of "
                                f"{self.CONFIRMED_ROUTES}")

    def test_the_routes_to_confirmed_are_not_a_free_pass(self):
        # The list above is a whitelist of checks that were actually run, not a
        # vocabulary for describing confidence. A plausible-sounding evidence
        # string that names no route must still fail.
        self.assertFalse(any(r in "range agrees and the shape is right"
                             for r in self.CONFIRMED_ROUTES))

    def test_a_denormal_slot_is_not_flattened_to_zero(self):
        # The whole (101,0) result rests on 0x004E0000 being distinguishable
        # from 0x00000000. Both print as 0.00; only the bits tell them apart, so
        # a reader that normalised or rounded here would erase the finding
        # rather than report it.
        odd = struct.unpack("<f", struct.pack("<I", 0x004E0000))[0]
        data = build_xrk([(1, "A", "A", "", 10, 4)]) + g_record(0, 101, (odd, 0.0, 0.0, 0.0))
        by = {(s["group"], s["slot"]): s for s in aim_xrk.stream(data)}
        got = by[(101, 0)]["values"][0]
        self.assertNotEqual(got, 0.0)
        self.assertEqual(struct.unpack("<I", struct.pack("<f", got))[0], 0x004E0000)
        self.assertEqual(by[(101, 1)]["values"][0], 0.0)

    def test_a_withdrawn_name_is_not_silently_reused(self):
        # A refuted POSITION may legitimately be named again by better evidence
        # - (106,1) was withdrawn as Oil Pressure and the ECU page later named
        # it InjDuty. What must never come back is the refuted NAME at that
        # position, which would be the mistake repeating rather than a correction.
        for pos, (bad_name, _) in aim_xrk.WITHDRAWN.items():
            now = aim_xrk.STREAM_CHANNELS.get(pos)
            if now is not None:
                self.assertNotEqual(now[0], bad_name, pos)

    def test_a_candidate_is_a_channel_that_never_moves(self):
        # candidate means the ECU page places it and the data cannot corroborate,
        # which on this file is exactly the channels the ECU is not sending. If a
        # LIVE channel is ever left at candidate, the evidence for it exists and
        # was not used.
        for pos, (name, _, status, why) in aim_xrk.STREAM_CHANNELS.items():
            if status == "candidate":
                self.assertTrue(
                    "onstant" in why or "not sent" in why or "position" in why.lower(),
                    f"{pos} {name}: a candidate must say why nothing corroborates it")

    def test_a_stream_record_does_not_disturb_the_sample_walk(self):
        # )(G payloads are float bytes and can contain anything. Interleaving
        # them must not cost or invent a )(S sample.
        chans = [(1, "A", "A", "", 100, 2)]
        plain = build_xrk(chans, samples=[(1, 7), (1, 9)])
        mixed = (build_xrk(chans, samples=[(1, 7)])
                 + g_record(5, 100, (1.0, 2.0, 3.0, 4.0))
                 + b")(S" + struct.pack("<I", 0) + struct.pack("<H", 1)
                 + struct.pack("<h", 9))
        a = aim_xrk.samples(plain, aim_xrk.parse_log(write(plain, "a.xrk")))
        b = aim_xrk.samples(mixed, aim_xrk.parse_log(write(mixed, "b.xrk")))
        self.assertEqual(a[1], [7, 9])
        self.assertEqual(b[1], [7, 9])


def c_record(flag, cid, payload, batch=False, last=True):
    """One )(c compact record: tag + flag + id + 0x84 + length + payload."""
    ref = (cid << 3) | (0x1000 if batch else 0) | (4 if last else 0)
    return (b")(c" + bytes([flag]) + struct.pack("<H", ref) + b"\x84"
            + bytes([len(payload)]) + payload)


def with_dtype(data, index, dtype):
    """Set one channel block's dtype (+20) - build_xrk writes 3 for every one."""
    b = bytearray(data)
    i = b.find(b"<hCHS")
    while i >= 0:
        if struct.unpack_from("<I", b, i + 12)[0] == index:
            struct.pack_into("<I", b, i + 12 + 20, dtype)
        i = b.find(b"<hCHS", i + 1)
    return bytes(b)


class TestCompact(unittest.TestCase):
    """The )(c record - see COMPACT_RECORD in formats/aim_xrk_map.json."""

    def build(self):
        chans = [(1, "A", "A", "", 100, 2), (2, "Lmd", "Lambda", "", 100, 2),
                 (3, "Tot", "Total", "", 100, 4), (4, "St", "Status", "", 100, 8)]
        d = with_dtype(build_xrk(chans, samples=[(1, 7, 10)]), 2, aim_xrk.DTYPE_FLOAT16)
        e = lambda *v: struct.pack(f"<{len(v)}e", *v)
        d += c_record(0, 2, struct.pack("<I", 50) + e(0.65, 0.66), batch=True)
        d += c_record(0, 3, struct.pack("<I", 60) + struct.pack("<f", 22.5))
        # An 8-byte state split across a set: u16 state + its label.
        d += c_record(0, 4, struct.pack("<I", 70) + b"\x01\x00\x53\x31", last=False)
        d += c_record(1, 4, b"\x00" * 4)
        # A batch continued by a flag-1 record keeps the set's timestamp.
        d += c_record(0, 2, struct.pack("<I", 80) + e(0.70, 0.71), batch=True, last=False)
        d += c_record(1, 2, e(0.72, 0.73), batch=True)
        d += b")(S" + struct.pack("<I", 90) + struct.pack("<H", 1) + struct.pack("<h", 9)
        return d

    def test_values_are_typed_by_the_channel_block(self):
        d = self.build()
        log = aim_xrk.parse_log(write(d, "c.xrk"))
        got = aim_xrk.samples(d, log)
        self.assertEqual([round(v, 3) for v in got[2]],
                         [0.65, 0.66, 0.70, 0.71, 0.72, 0.73])
        self.assertEqual(got[3], [22.5])
        self.assertEqual(got[4], [1], "an 8-byte state's sample is its number")

    def test_a_state_carries_its_own_label(self):
        d = self.build()
        log = aim_xrk.parse_log(write(d, "c.xrk"))
        self.assertEqual(aim_xrk.states(d, log), {4: {1: "S1"}})
        self.assertEqual(aim_xrk.sample_times(d, log)[4], [70])

    def test_continuations_share_the_set_timestamp(self):
        d = self.build()
        log = aim_xrk.parse_log(write(d, "c.xrk"))
        self.assertEqual(aim_xrk.sample_times(d, log)[2], [50, 50, 80, 80, 80, 80])

    def test_the_sample_walk_resumes_after_compact_records(self):
        d = self.build()
        log = aim_xrk.parse_log(write(d, "c.xrk"))
        self.assertEqual(aim_xrk.samples(d, log)[1], [7, 9])

    def test_measured_rates_count_compact_samples(self):
        d = self.build()
        log = aim_xrk.parse_log(write(d, "c.xrk"))
        # six samples between 50 and 80 ms
        self.assertEqual(aim_xrk.measured_rates(d, log)[2], 200.0)


class TestRepeatedTail(unittest.TestCase):
    """_load drops a run of byte-identical 64 KiB copies at the end of a file."""

    def test_copies_are_dropped_and_what_follows_is_kept(self):
        P = aim_xrk.REPEAT_PAGE
        # Seeded random bytes: anything periodic in 64 KiB really is a run
        # of copies, and the loader would be right to drop it.
        rnd = random.Random(914)
        session = bytes(rnd.randrange(256) for _ in range(153_600))
        block = bytes(rnd.randrange(256) for _ in range(P))
        trailer = b"<hRCR\x00\x00\x00\x00\x00>end\x00"
        data = session + block + block * 4 + block[:1000] + trailer
        self.assertEqual(aim_xrk._load(data), session + block + trailer)

    def test_a_file_without_copies_is_untouched(self):
        rnd = random.Random(46)
        data = bytes(rnd.randrange(256) for _ in range(512_000))
        self.assertIs(aim_xrk._load(data), data)


# The 914's MXP log is the one file with )(c records, and the one with a
# repeated tail. Logs are never committed, so these run only where it has been
# put in the car's logs/ folder. The )(c checks are the three that confirmed
# the layout, none with a fitted parameter.
XRK_914 = sorted((ROOT / "cars/porsche-914/logs").glob("*.xrk"))


@unittest.skipUnless(XRK_914, "no porsche-914 .xrk in cars/porsche-914/logs")
class TestCompact914(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.log = aim_xrk.parse_log(XRK_914[0])
        cls.data = aim_xrk._load(XRK_914[0])
        cls.got = aim_xrk.samples(cls.data, cls.log)
        cls.times = aim_xrk.sample_times(cls.data, cls.log)
        cls.idx = {c["name"]: c["index"] for c in cls.log["channels"]}

    def series(self, name):
        i = self.idx[name]
        return self.times[i], self.got[i]

    def at(self, name, when):
        """The last sample at or before each time. The EPM08's total reports
        the PREVIOUS cycle's outputs: stamped 1-2 ms ahead of this cycle's,
        it equals the sum of the last ones before it."""
        t, v = self.series(name)
        out, j = [], 0
        for w in when:
            while j + 1 < len(t) and t[j + 1] <= w:
                j += 1
            out.append(v[j])
        return out

    def test_the_repeated_tail_is_gone(self):
        self.assertEqual(len(self.data), 28_511_612)
        self.assertEqual([l["duration_ms"] for l in self.log["laps"]],
                         [787905, 176414, 178270, 174993])
        for name in ("PO_FPCurrent", "Oil_Pressure"):
            t = self.times[self.idx[name]]
            self.assertTrue(all(a <= b for a, b in zip(t, t[1:])), name)

    def test_the_epm08_reports_its_outputs_and_their_health(self):
        lab = aim_xrk.states(self.data, self.log)
        for out in ("PO_FP", "PO_Coils", "PO_Trans_Fan"):
            self.assertEqual(lab[self.idx[out]], {0: "OFF", 1: "ON"} if out == "PO_Trans_Fan"
                             else {1: "ON"}, out)
        for st in ("PO_FPStatus", "PO_CoilsStatus", "PO_InjectorsStatus"):
            self.assertEqual(lab[self.idx[st]], {0: "ok"}, st)
        self.assertEqual(lab[self.idx["FP_Trigger"]], {1: "S1"})

    def test_an_output_off_draws_nothing(self):
        # The state and the current are independent channels: when the fan
        # reads OFF its current must be zero, and ON must draw some.
        t, fan = self.series("PO_Trans_Fan")
        cur = self.at("PO_Trans_FanCurrent", t)
        self.assertTrue(all(c < 0.05 for s, c in zip(fan, cur) if s == 0))
        self.assertGreater(max(c for s, c in zip(fan, cur) if s == 1), 1.0)

    def test_every_module_channel_has_samples(self):
        for name in ("0Lambda", "Fuel_Pressure", "Oil_Pressure", "Tran_Temp",
                     "PO_FPCurrent", "0E08_POTotCrntExp"):
            self.assertGreater(len(self.got[self.idx[name]]), 100, name)

    def test_the_epm08_total_is_the_sum_of_its_outputs(self):
        t, total = self.series("0E08_POTotCrntExp")
        parts = [self.at(n, t) for n in ("PO_FPCurrent", "PO_CoilsCurrent",
                                         "PO_Trans_PumpCurrent", "PO_Trans_FanCurrent",
                                         "PO_LCUCurrent", "PO_InjectorsCurrent")]
        diff = sorted(abs(tv - sum(p[k] for p in parts)) for k, tv in enumerate(total))
        self.assertLess(diff[len(diff) * 95 // 100], 0.01)

    def test_afr_is_lambda_times_stoichiometric(self):
        lam, afr = self.got[self.idx["0Lambda"]], self.got[self.idx["0AFR"]]
        n = min(len(lam), len(afr))
        bad = [k for k in range(n) if abs(afr[k] - lam[k] * 14.57) > 0.05]
        self.assertLess(len(bad), n // 100)

    def test_oil_pressure_follows_the_ecu_rpm_on_one_clock(self):
        # Named by the file's own group table - the E46's names do not apply.
        rpm = next(s for s in aim_xrk.stream(self.data, self.log) if s["name"] == "RPM")
        self.assertEqual(rpm["status"], "probable")
        t, oil = self.series("Oil_Pressure")
        r = []
        j = 0
        for w in t:
            while j + 1 < len(rpm["times"]) and rpm["times"][j + 1] <= w:
                j += 1
            r.append(rpm["values"][j])
        n = len(oil)
        mo, mr = sum(oil) / n, sum(r) / n
        cov = sum((a - mo) * (b - mr) for a, b in zip(oil, r))
        sd = (sum((a - mo) ** 2 for a in oil) * sum((b - mr) ** 2 for b in r)) ** 0.5
        self.assertGreater(cov / sd, 0.8)


class TestDeclaredEcuPage(unittest.TestCase):
    """The ECU page's own table, and the disagreements it must keep visible.

    STREAM_DECLARED is a transcription of a vendor screenshot; STREAM_CHANNELS
    is what the log says. These tests exist so neither side can be edited into
    quiet agreement with the other — the disagreement IS the finding.
    """

    def test_the_page_covers_all_forty_channels(self):
        self.assertEqual(len(aim_xrk.STREAM_DECLARED), 40)
        self.assertEqual(aim_xrk.STREAM_BUS["enabled"], 40)
        # 40 of a possible 120 — the headroom matters when a channel is added.
        self.assertLess(aim_xrk.STREAM_BUS["enabled"],
                        aim_xrk.STREAM_BUS["max_channels"])

    def test_the_cc_rule_maps_onto_ten_groups_of_four(self):
        got = {aim_xrk.declared_slot(cc) for cc in aim_xrk.STREAM_DECLARED}
        self.assertEqual(len(got), 40)
        self.assertEqual({g for g, _ in got}, set(range(100, 110)))
        self.assertEqual(aim_xrk.declared_slot("CC01"), (100, 0))
        self.assertEqual(aim_xrk.declared_slot("CC40"), (109, 3))

    def test_the_page_and_the_log_disagree_on_exactly_group_101(self):
        # The whole point of keeping both tables. If this ever comes back
        # empty, someone has "fixed" one side to match the other and the
        # permutation — which two independent sources declare and the data
        # contradicts — has been erased rather than explained.
        agree, differ = aim_xrk.declared_vs_log()
        self.assertEqual(len(agree), 37)
        self.assertEqual([(d["group"], d["slot"]) for d in differ],
                         [(101, 1), (101, 2), (101, 3)])
        self.assertEqual([d["page"] for d in differ],
                         ["ChargeT", "Throttle1", "VBatt"])
        self.assertEqual([d["log"] for d in differ],
                         ["VBatt", "ChargeT", "Throttle1"])

    def test_the_page_does_not_settle_gear_against_vbatt(self):
        # CC05 is Gear and the CC rule puts it at (101,0), which looks like it
        # decides the question. It does not: the rule is broken on three of
        # this group's four slots. Both stay candidates, and if either is ever
        # promoted it must be by evidence that is not this page.
        self.assertEqual(aim_xrk.declared_slot("CC05"), (101, 0))
        for pos in ((101, 0), (101, 1)):
            self.assertEqual(aim_xrk.STREAM_CHANNELS[pos][2], "candidate", pos)

    def test_the_declared_unit_is_not_applied_to_baro(self):
        # The page declares Baro in bar; the log's values are ten times that,
        # and the GPS settled it. STREAM_CHANNELS must keep the corrected unit
        # rather than the declared one — applying "bar" here would publish a
        # near-vacuum as this car's ambient pressure.
        self.assertEqual(aim_xrk.STREAM_DECLARED["CC28"][2], "bar")
        name, unit, status, why = aim_xrk.STREAM_CHANNELS[(106, 3)]
        self.assertEqual((name, unit, status), ("Baro", "0.1 bar", "confirmed"))
        self.assertIn("ECU page DISAGREES", why)

    def test_every_declared_row_is_shaped_like_the_page(self):
        for cc, (name, fn, unit, res) in aim_xrk.STREAM_DECLARED.items():
            with self.subTest(cc=cc):
                self.assertRegex(cc, r"^CC\d\d$")
                self.assertTrue(name and fn and unit)
                # A bare number channel declares no resolution; anything with
                # a real unit declares one. "#" with a resolution would be the
                # transcription inventing precision the page does not show.
                self.assertEqual(res is None, unit in ("#", "rpm", "gear"))


class TestScaling(unittest.TestCase):
    def test_zero_offset_is_subtracted(self):
        p = write(build_xrk([(1, "LatA", "LateralAcc", "", 20, 2)],
                            [(1, 100), (1, 200)]))
        log = aim_xrk.parse_log(p)
        ch = log["channels"][0]
        ch["zero_offset"] = 10.0                 # as a calibrated file would carry
        got, unit = aim_xrk.scaled(ch, [100, 200])
        self.assertEqual(got, [90.0, 190.0])
        self.assertEqual(unit, "")               # no divisor known -> still raw

    def test_a_known_divisor_gives_engineering_units(self):
        ch = {"short": "VBat", "unit": "", "zero_offset": 0.0}
        got, unit = aim_xrk.scaled(ch, [29403, 25553])
        self.assertEqual(unit, "V")
        self.assertAlmostEqual(got[0], 14.7015, places=3)
        self.assertAlmostEqual(got[1], 12.7765, places=3)

    def test_an_unknown_channel_stays_raw_and_says_so(self):
        ch = {"short": "Luma", "unit": "", "zero_offset": 0.0}
        got, unit = aim_xrk.scaled(ch, [18113])
        self.assertEqual(got, [18113])
        self.assertEqual(unit, "")

    def test_every_scale_entry_carries_its_evidence(self):
        for short, ent in aim_xrk.SCALE.items():
            with self.subTest(channel=short):
                div, unit, why = ent
                self.assertGreater(div, 0)
                self.assertTrue(unit)
                self.assertGreater(len(why), 40, "an entry must say how it is known")

    def test_the_channel_block_exposes_the_calibration_fields(self):
        p = write(build_xrk([(1, "RPM", "Engine Speed", "rpm", 20, 2)]))
        ch = aim_xrk.parse_log(p)["channels"][0]
        for k in ("zero_offset", "unproven_gain", "limits"):
            self.assertIn(k, ch)


if __name__ == "__main__":
    unittest.main()
