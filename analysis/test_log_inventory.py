"""The inventory pass, against logs this file builds.

No suite here reads a file from outside the repo — `motec_m1pkg`'s tests set
that precedent by building packages rather than opening one. So this writes
minimal but genuine `.ld` files: real header offsets, real linked channel
blocks, real sample data, decoded by the same parser the tool uses.

What is being held is not the arithmetic but the judgements. A channel that is
present and full of nonsense must not count as available, because the check
built on it would run, find nothing, and read as a clean bill of health.
"""
import pathlib
import struct
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import log_inventory as li  # noqa: E402
from parsers.motec_ld import CHAN_FMT, CHAN_LEN  # noqa: E402

HDR = 0x400          # comfortably past the label field at 0x15E


def build_log(channels, date=b"01/01/2026", time=b"12:00:00", label=b"test"):
    """channels: list of (name, unit, freq, [raw ints], scale, mul, dec).

    Raw ints go in as the file stores them; the parser applies the scaling, so
    a test can drive the decoder rather than pre-computing what it should say.
    """
    blob = bytearray(HDR)
    blob[0x5E:0x5E + len(date)] = date
    blob[0x7E:0x7E + len(time)] = time
    blob[0x15E:0x15E + len(label)] = label

    meta_ptr = HDR
    n = len(channels)
    data_ptr = meta_ptr + n * CHAN_LEN
    struct.pack_into("<II", blob, 8, meta_ptr, data_ptr)

    metas, samples = bytearray(), bytearray()
    off = data_ptr
    for i, (name, unit, freq, raw, scale, mul, dec) in enumerate(channels):
        prev = meta_ptr + (i - 1) * CHAN_LEN if i else 0
        nxt = meta_ptr + (i + 1) * CHAN_LEN if i + 1 < n else 0
        metas += struct.pack(CHAN_FMT, prev, nxt, off, len(raw), 100 + i, 3, 2,
                             freq, 0, mul, scale, dec,
                             name.encode(), b"", unit.encode())
        samples += struct.pack(f"<{len(raw)}h", *raw)
        off += len(raw) * 2
    return bytes(blob + metas + samples)


def written(channels):
    d = pathlib.Path(tempfile.mkdtemp()) / "t.ld"
    d.write_bytes(build_log(channels))
    return li.summarise(d)


class TestInventory(unittest.TestCase):
    def test_reads_header_and_channels(self):
        log, rows, secs = written([("Engine RPM", "rpm", 10, [1000] * 50, 1, 1, 0)])
        self.assertEqual(log["label"], "test")
        self.assertEqual(log["date"], "01/01/2026")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["count"], 50)
        self.assertAlmostEqual(secs, 5.0)

    def test_scaling_is_the_parser_s(self):
        _, rows, _ = written([("Engine RPM", "rpm", 10, [500] * 20, 10, 6, -1)])
        self.assertAlmostEqual(rows[0]["p50"], 500 / 10 * 6 * 10)

    def test_invalid_samples_are_counted_not_averaged(self):
        # 0xFFFF is the format's invalid marker; as a signed short that is -1.
        _, rows, _ = written([("Fuel Pres", "psi", 10, [50] * 90 + [-1] * 10, 1, 1, 0)])
        self.assertAlmostEqual(rows[0]["invalid_pct"], 10.0)
        self.assertEqual(rows[0]["p50"], 50)          # the -1s did not drag it

    def test_a_flatlined_channel_is_not_available(self):
        _, rows, _ = written([("Eng Oil Pres", "psi", 10, [80] * 40, 1, 1, 0),
                              ("Engine RPM", "rpm", 10, [1000] * 40, 1, 1, 0)])
        oil = next(r for r in rows if r["name"] == "Eng Oil Pres")
        self.assertTrue(oil["flat"])
        caps = {c["check"]: c for c in li.capabilities(rows)}
        self.assertEqual(caps["oil pressure vs RPM"]["state"], "broken")

    def test_a_channel_pinned_at_its_clamp_is_not_available(self):
        # p1 == p99 but min != max: a trim railed at -100 with a stray outlier.
        raw = [-1000] * 99 + [-1]
        _, rows, _ = written([("La 1 Short Trim", "%", 10, raw, 1, 1, 1)])
        self.assertTrue(rows[0]["constant"])
        self.assertFalse(rows[0]["flat"])             # min != max
        caps = {c["check"]: c for c in li.capabilities(rows)}
        self.assertEqual(caps["closed-loop trim health"]["state"], "broken")

    def test_a_physically_impossible_median_is_caught(self):
        # lambda cannot sit at 11; this is the Lambda 2 case from the real log
        _, rows, _ = written([("Lambda 2", "LA", 10, [11100] * 40, 1, 1, 3)])
        self.assertIsNotNone(rows[0]["implausible"])
        self.assertIn("not lambda", rows[0]["implausible"][0])

    def test_a_plausible_median_is_left_alone(self):
        _, rows, _ = written([("Lambda 1", "LA", 10, [980] * 40, 1, 1, 3)])
        self.assertIsNone(rows[0]["implausible"])
        self.assertFalse(rows[0]["suspect"])

    def test_symmetric_about_zero_is_flagged_as_a_decode_smell(self):
        raw = [x for i in range(50) for x in (-30000 + i, 30000 - i)]
        _, rows, _ = written([("Fuel Effective PW", "ms", 10, raw, 1, 1, 3)])
        self.assertTrue(rows[0]["suspect"] or rows[0]["implausible"])

    def test_a_genuinely_bipolar_channel_is_not_flagged(self):
        # lateral G swings either side of zero honestly, and must survive
        raw = [x for i in range(50) for x in (-150 + i, 150 - i)]
        _, rows, _ = written([("G Force Lat", "G", 10, raw, 100, 1, 0)])
        self.assertFalse(rows[0]["suspect"])

    def test_rate_too_low_is_distinguished_from_missing(self):
        _, rows, _ = written([("Eng Oil Pres", "psi", 1, list(range(60, 100)), 1, 1, 0),
                              ("Engine RPM", "rpm", 20, list(range(40)), 1, 1, 0)])
        caps = {c["check"]: c for c in li.capabilities(rows)}
        self.assertEqual(caps["oil pressure vs RPM"]["state"], "rate")
        self.assertEqual(caps["fuel pressure"]["state"], "no")

    def test_a_rate_the_car_is_set_up_for_is_not_too_slow(self):
        # The 914 logs oil pressure at 10 Hz because its dash is configured to;
        # 9.2 Hz measured is that choice, not lost data. Its profile says so.
        _, rows, _ = written([("Eng Oil Pres", "psi", 9, list(range(60, 100)), 1, 1, 0),
                              ("Engine RPM", "rpm", 20, list(range(40)), 1, 1, 0)])
        oil = rows[0]["freq"]
        caps = {c["check"]: c for c in li.capabilities(rows, {"Eng Oil Pres": oil / 0.95})}
        self.assertEqual(caps["oil pressure vs RPM"]["state"], "yes")
        self.assertIn("can be missed", caps["oil pressure vs RPM"]["notes"][0])
        # Far below what the car is set up for IS lost data, and stays too slow.
        caps = {c["check"]: c for c in li.capabilities(rows, {"Eng Oil Pres": oil * 3})}
        self.assertEqual(caps["oil pressure vs RPM"]["state"], "rate")

    def test_fingerprint_reports_evidence_for_both_cars(self):
        _, rows, _ = written([("PDM Output 1 Current", "A", 5, [10] * 20, 1, 1, 0),
                              ("PDM Temp", "C", 5, [40] * 20, 1, 1, 0)])
        # flat channels still count as present for identification
        prints = {p["car"]: p for p in li.fingerprint(rows)}
        self.assertTrue(prints["z4"]["hits"])
        self.assertFalse(prints["m3"]["hits"])

    def test_report_renders(self):
        log, rows, secs = written([("Engine RPM", "rpm", 10, [1000] * 30, 1, 1, 0)])
        text = li.render(log, rows, secs, li.capabilities(rows), li.fingerprint(rows))
        self.assertIn("Log inventory", text)
        self.assertIn("Engine RPM", text)
        self.assertIn("Which car is this?", text)


class TestMarkersAreGroundedInADevice(unittest.TestCase):
    """The markers have to name channels the car will actually emit.

    This is the regression for a real bug: the M3's five markers were taken
    from the PDM32 config's channel table — every channel the device knows
    about — when what an .xrk contains is the far shorter list of channels it
    is configured to LOG. None of the five was in that list, so a genuine M3
    log matched zero of five and the fingerprint reported neither car. Nothing
    errored; it just quietly identified nothing, which is the worst way for a
    check to fail.
    """

    def test_every_m3_marker_is_a_channel_the_pdm32_logs(self):
        # Every tracked config, not just the current one: a log from before
        # the 22 Oct 2026 update carries the old names, and must still match.
        cfgs = sorted((ROOT / "cars" / "m3" / "source").glob("M3 PDM32*.zconf2"))
        if not cfgs:
            self.skipTest("source config not present")
        sys.path.insert(0, str(ROOT))
        from parsers import aim_zconf
        logged = {c["name"] for cfg in cfgs for c in aim_zconf.parse(cfg)["logged"]}
        markers = li.fingerprints()["m3"][0]
        self.assertTrue(markers)
        for m in markers:
            with self.subTest(marker=m):
                self.assertIn(m, logged,
                              f"{m!r} is in no tracked PDM32 config's logged-channel list, "
                              f"so no log off this car can carry it")

    def test_the_two_cars_do_not_share_a_marker(self):
        fp = li.fingerprints()
        m3, z4 = set(fp["m3"][0]), set(fp["z4"][0])
        self.assertFalse(m3 & z4, "a shared marker identifies nothing")

    def test_markers_come_from_the_manifests_not_from_this_layer(self):
        """analysis/ is shared; what a Ravin M3 is belongs to cars/m3/."""
        src = (ROOT / "analysis" / "log_inventory.py").read_text(encoding="utf-8")
        for name in ("PCM12Vpwr2", "Caveman_Sw", "PDM Total Current"):
            self.assertNotIn(name, src,
                             "car-specific channel names belong in car.json")



if __name__ == "__main__":
    unittest.main()
