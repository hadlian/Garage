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
import pathlib
import struct
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import parsers  # noqa: E402
from parsers import aim_xrk  # noqa: E402

CHS = aim_xrk.CHS_BLOCK


def chs_block(index, short, name, unit, rate, width):
    """One <hCHS record, laid out where the reader looks for each field."""
    b = bytearray(12 + CHS)
    b[0:5] = b"<hCHS"
    struct.pack_into("<I", b, 6, CHS)
    b[11] = 0x3E                                   # '>'
    base = 12
    struct.pack_into("<I", b, base, index)
    struct.pack_into("<I", b, base + 16, 0)
    struct.pack_into("<I", b, base + 20, 3)
    struct.pack_into("<I", b, base + 64, rate)
    struct.pack_into("<I", b, base + 72, width)
    b[base + 24:base + 24 + len(short)] = short.encode()
    b[base + 32:base + 32 + len(name)] = name.encode()
    b[base + 76:base + 76 + len(unit)] = unit.encode()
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
    for cid, val in samples:
        body += b")(S" + struct.pack("<I", 0) + struct.pack("<H", cid)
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
        self.assertEqual(log["channels"][0]["unit"], "rpm")
        self.assertEqual(log["channels"][1]["freq"], 10.0)
        self.assertEqual(log["channels"][1]["width"], 2)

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
