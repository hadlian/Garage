"""The tuning read, against logs this module builds.

The findings here are easy; the refusals are the point. A power curve invented
from three samples, or an ignition-retard finding built by comparing an engine
on the overrun against itself on throttle, is worse than no answer — it is a
wrong answer wearing a number.
"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import log_inventory as inv, tuning  # noqa: E402
from analysis.test_log_checks import _mk, wob  # noqa: E402


def ramp(lo, hi, n):
    return [int(lo + (hi - lo) * i / max(1, n - 1)) for i in range(n)]


class TestLoadAxis(unittest.TestCase):
    def test_manifold_pressure_is_preferred_over_throttle(self):
        _, rows, _ = _mk([("Engine RPM", "rpm", 20, wob(3000, 200), 1, 1, 0),
                          ("Manifold Pres", "mbar", 20, wob(900, 200), 1, 1, 0),
                          ("Throttle Pos A", "angle%", 20, wob(400, 200), 10, 1, 0)])
        have = tuning.resolve(rows)
        name, vals, kind, caveat = tuning.load_axis(have, {n: (v, u, f) for n, u, f, v
                                                           in _chans(rows)})
        self.assertEqual(kind, "manifold pressure")
        self.assertEqual(caveat, "")

    def test_throttle_is_used_but_carries_a_caveat(self):
        _, rows, _ = _mk([("Engine RPM", "rpm", 20, wob(3000, 200), 1, 1, 0),
                          ("Throttle Pos A", "angle%", 20, wob(400, 200), 10, 1, 0)])
        have = tuning.resolve(rows)
        _, _, kind, caveat = tuning.load_axis(have, {n: (v, u, f) for n, u, f, v
                                                     in _chans(rows)})
        self.assertEqual(kind, "throttle position")
        self.assertIn("poor load axis", caveat)


class TestPower(unittest.TestCase):
    def test_a_pull_yields_a_curve_with_a_peak(self):
        n = 400
        p, rows, _ = _mk([
            ("Engine RPM", "rpm", 20, ramp(2000, 7000, n), 1, 1, 0),
            ("Throttle Pos A", "angle%", 20, wob(1000, n), 10, 1, 0)])
        curve, npulls = tuning.torque_curve(p, rows)
        self.assertGreaterEqual(npulls, 1)
        self.assertTrue(curve)
        self.assertAlmostEqual(max(v["torque"] for v in curve.values()), 100.0, places=6)
        self.assertAlmostEqual(max(v["power"] for v in curve.values()), 100.0, places=6)

    def test_no_pull_means_no_curve_rather_than_a_guess(self):
        n = 300
        p, rows, _ = _mk([("Engine RPM", "rpm", 20, wob(1000, n), 1, 1, 0),
                          ("Throttle Pos A", "angle%", 20, wob(100, n), 10, 1, 0)])
        curve, npulls = tuning.torque_curve(p, rows)
        self.assertEqual(npulls, 0)
        self.assertEqual(curve, {})

    def test_a_few_samples_at_throttle_are_not_a_pull(self):
        n = 300
        thr = wob(100, n)
        for i in range(150, 155):
            thr[i] = 1000
        p, rows, _ = _mk([("Engine RPM", "rpm", 20, ramp(1000, 4000, n), 1, 1, 0),
                          ("Throttle Pos A", "angle%", 20, thr, 10, 1, 0)])
        _, npulls = tuning.torque_curve(p, rows)
        self.assertEqual(npulls, 0)


class TestMixture(unittest.TestCase):
    def test_a_lean_cell_is_found_and_signed(self):
        n = 300
        p, rows, _ = _mk([
            ("Engine RPM", "rpm", 20, wob(4000, n), 1, 1, 0),
            ("Manifold Pres", "mbar", 20, wob(950, n), 1, 1, 0),
            ("Lambda 1", "LA", 20, wob(1050, n), 1, 1, 3)])
        grid, _ = tuning.cells(p, rows)
        mix = tuning.mixture(grid)
        self.assertTrue(mix)
        self.assertGreater(mix[0]["delta"], 0, "1.05 against a full-load target is lean")

    def test_a_rich_cell_is_found_and_signed(self):
        n = 300
        p, rows, _ = _mk([
            ("Engine RPM", "rpm", 20, wob(4000, n), 1, 1, 0),
            ("Manifold Pres", "mbar", 20, wob(950, n), 1, 1, 0),
            ("Lambda 1", "LA", 20, wob(780, n), 1, 1, 3)])
        mix = tuning.mixture(tuning.cells(p, rows)[0])
        self.assertTrue(mix)
        self.assertLess(mix[0]["delta"], 0)

    def test_the_target_richens_with_load(self):
        self.assertGreater(tuning.lambda_target(0.1), tuning.lambda_target(0.9))


class TestLosses(unittest.TestCase):
    def test_overrun_is_not_mistaken_for_retard(self):
        """The regression: a cell holding both on-power and closed-throttle
        samples used to yield "42 degrees down" by comparing the two."""
        n = 400
        ign = [300 if i % 2 else -110 for i in range(n)]     # 30 deg vs -11 deg
        p, rows, _ = _mk([
            ("Engine RPM", "rpm", 20, wob(2500, n), 1, 1, 0),
            ("Manifold Pres", "mbar", 20, wob(500, n), 1, 1, 0),
            ("Throttle Pos A", "angle%", 20, wob(100, n), 10, 1, 0),
            ("Ign Advance", "dBTDC", 20, ign, 10, 1, 0)])
        grid, _ = tuning.cells(p, rows)
        kinds = [l["kind"] for l in tuning.losses(grid, p, rows)]
        self.assertNotIn("ignition retard", kinds)

    def test_retard_across_two_pulls_at_the_same_rpm_is_found(self):
        """One pull cannot show retard — each rpm appears once in it.

        Two pulls over the same range can: the second running less advance at
        the same engine speed is advance being taken away, which is exactly the
        comparison this check is for.
        """
        m = 200
        up = ramp(2000, 6000, m)
        down = list(reversed(up))
        rpm = up + down + up                       # pull, coast back, pull again
        thr = wob(1000, m) + [0] * m + wob(1000, m)
        ign = [300] * m + [300] * m + [200] * m    # 30 deg, then 20 on the second
        p, rows, _ = _mk([
            ("Engine RPM", "rpm", 20, rpm, 1, 1, 0),
            ("Manifold Pres", "mbar", 20, wob(950, len(rpm)), 1, 1, 0),
            ("Throttle Pos A", "angle%", 20, thr, 10, 1, 0),
            ("Ign Advance", "dBTDC", 20, ign, 10, 1, 0)])
        grid, _ = tuning.cells(p, rows)
        self.assertIn("ignition retard",
                      [l["kind"] for l in tuning.losses(grid, p, rows)])

    def test_injector_duty_ceiling(self):
        n = 300
        p, rows, _ = _mk([
            ("Engine RPM", "rpm", 20, wob(5000, n), 1, 1, 0),
            ("Manifold Pres", "mbar", 20, wob(950, n), 1, 1, 0),
            ("Injector Duty Cycle", "%", 20, wob(940, n), 10, 1, 0)])
        grid, _ = tuning.cells(p, rows)
        self.assertIn("injector duty",
                      [l["kind"] for l in tuning.losses(grid, p, rows)])


def _chans(rows):
    return [(r["name"], r["unit"], r["freq"], []) for r in rows]



class TestNameMatching(unittest.TestCase):
    """A channel present under a logger's own punctuation must still resolve.

    The regression this is for: run a real AiM channel list past `resolve` and
    every single role came back missing — `Oil_Pressure`, `Water_Temperature`,
    `AFR`. Nothing errored and no check complained; the report simply said the
    log had none of it. A matcher that only accepts one spelling turns a
    well-instrumented car into an empty one.
    """

    def test_underscores_and_case_do_not_hide_a_channel(self):
        _, rows, _ = _mk([("Engine RPM", "rpm", 20, wob(3000, 200), 1, 1, 0),
                          ("Oil_Pressure", "psi", 20, wob(600, 200), 10, 1, 0),
                          ("Water_Temperature", "C", 1, wob(900, 200), 10, 1, 0)])
        have = tuning.resolve(rows)
        self.assertEqual(have.get("oil_p"), "Oil_Pressure")
        self.assertEqual(have.get("coolant"), "Water_Temperature")

    def test_afr_stands_in_for_lambda_and_is_converted(self):
        n = 300
        p, rows, _ = _mk([
            ("Engine RPM", "rpm", 20, wob(4000, n), 1, 1, 0),
            ("Manifold Pres", "mbar", 20, wob(950, n), 1, 1, 0),
            ("AFR", "", 20, wob(13200, n), 1, 1, 3)])       # 13.2:1, i.e. rich
        have = tuning.resolve(rows)
        self.assertEqual(have.get("lambda1"), "AFR")
        grid, meta = tuning.cells(p, rows)
        self.assertIn("lambda_caveat", meta)
        mix = tuning.mixture(grid)
        self.assertTrue(mix)
        self.assertAlmostEqual(mix[0]["lambda"], 13.2 / tuning.STOICH, places=2)
        self.assertLess(mix[0]["delta"], 0, "13.2:1 at full load is rich, not lean")

    def test_a_channel_named_afr_that_reads_lambda_is_not_divided_again(self):
        """0.89 under the name AFR is lambda mislabelled. Dividing by 14.7
        would report 0.06 — an engine that would not be running."""
        n = 300
        p, rows, _ = _mk([
            ("Engine RPM", "rpm", 20, wob(4000, n), 1, 1, 0),
            ("Manifold Pres", "mbar", 20, wob(950, n), 1, 1, 0),
            ("AFR", "", 20, wob(890, n), 1, 1, 3)])
        have = tuning.resolve(rows)
        self.assertNotIn("afr_as_lambda", have)


if __name__ == "__main__":
    unittest.main()


class TestLoggingSpec(unittest.TestCase):
    """The channel list in LOGGING.md has to stay true to the code.

    A spec that drifts from what the tools actually look for is worse than no
    spec: someone configures a logger from it, the channel arrives under a name
    nothing matches, and the check silently never runs.
    """

    def test_every_role_the_engine_read_uses_is_in_the_spec(self):
        doc = (ROOT / "analysis" / "LOGGING.md").read_text(encoding="utf-8").lower()
        # the human words the spec uses for each role it must cover
        expected = {
            "rpm": "engine speed", "map": "manifold pressure", "maf": "mass air flow",
            "tps": "throttle position", "lambda1": "lambda", "ign": "ignition timing",
            "inj_duty": "duty cycle", "inj_pw": "pulse width", "fuel_p": "fuel pressure",
            "oil_p": "oil pressure", "iat": "intake air temperature",
            "coolant": "coolant temperature", "oil_t": "oil temperature",
            "baro": "barometric pressure", "torque": "engine torque",
            "knock": "knock", "gear": "gear", "speed": "gps speed",
            "lambda2": "per bank", "pedal": "pedal",
        }
        for role in tuning.ROLES:
            with self.subTest(role=role):
                self.assertIn(role, expected, f"{role} has no entry in LOGGING.md")
                self.assertIn(expected[role], doc,
                              f"LOGGING.md never mentions {expected[role]}")

    def test_the_spec_states_a_rate_for_the_checks_that_need_one(self):
        doc = (ROOT / "analysis" / "LOGGING.md").read_text(encoding="utf-8")
        for name, hz, _, _ in inv.CAPABILITIES:
            if hz >= 10:
                with self.subTest(check=name):
                    self.assertIn(f"{hz} Hz", doc,
                                  f"no {hz} Hz rate stated anywhere in the spec")
