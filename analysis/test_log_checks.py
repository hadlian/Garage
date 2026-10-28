"""The checks, against logs this module builds.

What matters here is not the arithmetic — it is the refusals. Every one of these
tests exists because a check that runs on a channel it should not produces a
confident finding about nothing, and a reader has no way to tell that from a
real one.

Two of them are regressions from a real log: a battery "sag" invented by one
junk sample, and an over-temperature invented by a channel that was a perfectly
good temperature but was not coolant.
"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import log_checks as lc  # noqa: E402
from analysis.test_log_inventory import written  # noqa: E402


def titles(findings):
    return " | ".join(f["title"] for f in findings)


class TestRefusals(unittest.TestCase):
    def test_a_temperature_that_is_not_coolant_is_refused(self):
        # 402 F is a fine temperature and nowhere near coolant. From a real log.
        p, rows, _ = _mk([("Engine Temp", "F", 1, wob(4020, 60), 10, 1, 0)])
        have, refused = lc.usable(rows)
        self.assertNotIn("coolant", have)
        self.assertIn("coolant", refused)
        f = lc.run(p, rows)
        self.assertIn("not usable as coolant", titles(f))
        self.assertNotIn("over limit", titles(f))

    def test_a_refused_lambda_falls_back_to_the_dash_s_own(self):
        # The 914: the ECU's "Lambda" pinned near 2.4, its dash's LambdaCAN 0.74.
        p, rows, _ = _mk([("Lambda", "", 10, [2400 - (i % 2) for i in range(60)], 1, 1, 3),
                          ("0Lambda", "", 10, wob(740, 60), 1, 1, 3)])
        have, refused = lc.usable(rows)
        self.assertEqual(have["lambda"]["name"], "0Lambda")
        self.assertEqual(refused["lambda"][0], "Lambda")
        f = [x for x in lc.run(p, rows) if "not usable as lambda" in x["title"]][0]
        self.assertIn('used "0Lambda" instead', f["detail"])

    def test_a_real_coolant_overtemp_is_still_found(self):
        p, rows, _ = _mk([("Engine Temp", "C", 1, wob(1180, 60), 10, 1, 0)])
        f = lc.run(p, rows)
        self.assertIn("Coolant temperature over limit", titles(f))

    def test_one_junk_sample_is_not_a_voltage_sag(self):
        raw = wob(1380, 200) + [-1]          # -1 is the format's invalid marker
        p, rows, _ = _mk([("Battery Volts", "V", 25, raw, 100, 1, 0)])
        f = lc.run(p, rows)
        self.assertNotIn("sags", titles(f))

    def test_a_real_sag_is_still_found(self):
        raw = wob(1000, 200)               # about 10.0 V throughout
        p, rows, _ = _mk([("Battery Volts", "V", 25, raw, 100, 1, 0)])
        f = lc.run(p, rows)
        self.assertIn("Battery voltage sags", titles(f))

    def test_an_implausible_channel_is_reported_not_silently_skipped(self):
        p, rows, _ = _mk([("Lambda 1", "LA", 10, wob(11100, 60), 1, 1, 3),
                          ("Throttle Pos A", "angle%", 10, wob(800, 60), 10, 1, 0)])
        f = lc.run(p, rows)
        self.assertIn("could not be checked", titles(f))

    def test_a_flatlined_channel_yields_no_finding_and_no_false_pass(self):
        p, rows, _ = _mk([("Eng Oil Pres", "psi", 10, [0] * 60, 1, 1, 0),
                          ("Engine RPM", "rpm", 10, wob(3000, 60), 1, 1, 0)])
        have, _ = lc.usable(rows)
        self.assertNotIn("oil_p", have)
        self.assertNotIn("Oil pressure", titles(lc.run(p, rows)))


class TestUnitNormalisation(unittest.TestCase):
    """A role's thresholds are written in one unit; channels arrive in others.

    The case that forced this: an AiM dash stores oil pressure in BAR, and the
    oil-pressure floor is 15 psi. Before the conversion reached the value path,
    a healthy engine holding 4.3 bar — 62 psi — was compared as "4.3" against
    "15" and every sample of the log came back as a CRITICAL loss of oil
    pressure. The check was right, the units were not, and a false CRIT on the
    check that exists to save engines is the worst output this module has.
    """

    def test_bar_reaches_psi(self):
        row = {"name": "Oil_Pressure", "unit": "bar", "p50": 4.3}
        self.assertAlmostEqual(lc.to_natural(row, 4.3), 62.37, places=1)
        self.assertAlmostEqual(lc.role_median(row), 62.37, places=1)

    def test_millivolts_reach_volts(self):
        row = {"name": "External Voltage", "unit": "mV", "p50": 13216.0}
        self.assertAlmostEqual(lc.to_natural(row, 13216.0), 13.216, places=3)

    def test_fahrenheit_still_reaches_celsius(self):
        row = {"name": "Oil Temp", "unit": "F", "p50": 193.9}
        self.assertAlmostEqual(lc.role_median(row), 89.94, places=1)

    def test_a_unit_already_natural_is_untouched(self):
        for unit, v in (("psi", 62.0), ("C", 90.0), ("V", 13.2), ("", 1.0),
                        ("rpm", 6000.0), ("%", 100.0)):
            self.assertEqual(lc.to_natural({"unit": unit}, v), v, unit)

    def test_role_sanity_judges_after_conversion(self):
        # ROLE_SANITY for oil_p is -5..250, written in psi. A bar value judged
        # before conversion would sit at 4.3 and pass for the wrong reason;
        # the point is that it passes as 62 psi.
        rows = [{"name": "Oil_Pressure", "unit": "bar", "p50": 4.3, "count": 10,
                 "freq": 10}]
        have, refused = lc.usable(rows)
        self.assertIn("oil_p", have)
        self.assertNotIn("oil_p", refused)


class TestFindings(unittest.TestCase):
    def test_oil_pressure_below_the_floor_at_speed(self):
        n = 120
        p, rows, _ = _mk([("Eng Oil Pres", "psi", 10, wob(5, n), 1, 1, 0),
                          ("Engine RPM", "rpm", 10, wob(4000, n), 1, 1, 0)])
        f = lc.run(p, rows)
        self.assertIn("Oil pressure below the floor", titles(f))
        self.assertEqual(f[0]["severity"], "CRIT")

    def test_healthy_oil_pressure_is_quiet(self):
        n = 120
        p, rows, _ = _mk([("Eng Oil Pres", "psi", 10, wob(80, n), 1, 1, 0),
                          ("Engine RPM", "rpm", 10, wob(4000, n), 1, 1, 0)])
        self.assertNotIn("Oil pressure", titles(lc.run(p, rows)))

    def test_lean_under_load(self):
        n = 120
        p, rows, _ = _mk([("Lambda 1", "LA", 10, wob(1150, n), 1, 1, 3),
                          ("Throttle Pos A", "angle%", 10, wob(900, n), 10, 1, 0)])
        self.assertIn("Lean under load", titles(lc.run(p, rows)))

    def test_a_trim_at_its_stop(self):
        p, rows, _ = _mk([("La 1 Short Trim", "%", 10,
                           wob(300, 90) + wob(100, 10), 10, 1, 0)])
        self.assertIn("at the stop", titles(lc.run(p, rows)))

    def test_redundant_throttle_divergence(self):
        n = 100
        p, rows, _ = _mk([("Throttle Pos A", "angle%", 10, wob(500, n), 10, 1, 0),
                          ("Throttle Pos B", "angle%", 10, wob(700, n), 10, 1, 0)])
        self.assertIn("disagree", titles(lc.run(p, rows)))

    def test_every_finding_says_its_threshold_is_generic(self):
        n = 120
        p, rows, _ = _mk([("Eng Oil Pres", "psi", 10, wob(5, n), 1, 1, 0),
                          ("Engine RPM", "rpm", 10, wob(4000, n), 1, 1, 0)])
        for f in lc.run(p, rows):
            self.assertIn("generic default", f["detail"])

    def test_a_profile_suppresses_the_generic_warning(self):
        n = 120
        p, rows, _ = _mk([("Eng Oil Pres", "psi", 10, wob(5, n), 1, 1, 0),
                          ("Engine RPM", "rpm", 10, wob(4000, n), 1, 1, 0)])
        full = {"oil_psi_floor": 15.0, "oil_psi_per_1000rpm": 10.0,
                "running_rpm": 1200}
        for f in lc.run(p, rows, profile=full):
            self.assertNotIn("generic default", f["detail"])

    def test_a_partial_profile_still_names_what_stayed_generic(self):
        # The oil check reads three thresholds. A profile stating one of them
        # does not make the other two this car's, and marking the whole report
        # as the car's is how a generic number acquires a car's name.
        n = 120
        p, rows, _ = _mk([("Eng Oil Pres", "psi", 10, wob(5, n), 1, 1, 0),
                          ("Engine RPM", "rpm", 10, wob(4000, n), 1, 1, 0)])
        f = lc.run(p, rows, profile={"oil_psi_floor": 15.0})[0]
        self.assertIn("generic default", f["detail"])
        self.assertIn("oil_psi_per_1000rpm", f["detail"])

    def test_the_plateau_check_reads_the_median_not_the_dips(self):
        # A healthy plateau with cornering surge in it: single samples far under
        # the relief setting, median well over it. Must stay quiet.
        oil = wob(60, 200)
        for i in range(0, 200, 20):
            oil[i] = 35
        p, rows, _ = _mk([("Eng Oil Pres", "psi", 10, oil, 1, 1, 0),
                          ("Engine RPM", "rpm", 10, wob(7500, 200), 1, 1, 0)])
        self.assertNotIn("plateau", titles(lc.run(p, rows, profile=PLATEAU)))

    def test_an_engine_that_never_reaches_its_plateau_is_found(self):
        p, rows, _ = _mk([("Eng Oil Pres", "psi", 10, wob(40, 200), 1, 1, 0),
                          ("Engine RPM", "rpm", 10, wob(7500, 200), 1, 1, 0)])
        self.assertIn("plateau", titles(lc.run(p, rows, profile=PLATEAU)))

    def test_a_flat_floor_does_not_rise_into_the_relief_valve(self):
        # An engine whose relief valve holds 60 psi is not faulty for reading 60
        # at 7,500 rpm. Quiet under this car's profile AND under the generic
        # defaults, which no longer extrapolate the rule of thumb that far.
        p, rows, _ = _mk([("Eng Oil Pres", "psi", 10, wob(60, 200), 1, 1, 0),
                          ("Engine RPM", "rpm", 10, wob(7500, 200), 1, 1, 0)])
        self.assertNotIn("below the floor", titles(lc.run(p, rows, profile=PLATEAU)))
        self.assertNotIn("below the floor", titles(lc.run(p, rows)))

    def test_the_generic_floor_stops_climbing_at_its_ceiling(self):
        # Uncapped, 10 psi/1000 demands 75 psi here and the healthy engine above
        # would have been a CRIT. Capped, the demand is 45.
        p, rows, _ = _mk([("Eng Oil Pres", "psi", 10, wob(50, 200), 1, 1, 0),
                          ("Engine RPM", "rpm", 10, wob(7500, 200), 1, 1, 0)])
        self.assertNotIn("below the floor", titles(lc.run(p, rows)))
        self.assertIn("below the floor",
                      titles(lc.run(p, rows, profile={"oil_psi_ceiling": None})))

    def test_a_real_loss_at_speed_survives_the_ceiling(self):
        # The ceiling must not make the check toothless: 20 psi at 7,500 rpm is
        # under the 45 psi cap and still a finding.
        p, rows, _ = _mk([("Eng Oil Pres", "psi", 10, wob(20, 200), 1, 1, 0),
                          ("Engine RPM", "rpm", 10, wob(7500, 200), 1, 1, 0)])
        f = lc.run(p, rows)
        self.assertIn("below the floor", titles(f))
        self.assertIn("oil_psi_ceiling", f[0]["detail"])

    def test_the_ceiling_is_named_generic_only_when_it_bound(self):
        # At 2,000 rpm the ramp asks 20 psi and the ceiling never applies, so
        # naming it as a generic value the finding used would be false.
        p, rows, _ = _mk([("Eng Oil Pres", "psi", 10, wob(5, 200), 1, 1, 0),
                          ("Engine RPM", "rpm", 10, wob(2000, 200), 1, 1, 0)])
        self.assertNotIn("oil_psi_ceiling", lc.run(p, rows)[0]["detail"])


class TestFuelPressure(unittest.TestCase):
    """A rail collapses for a second under load; it does not sag for a session.

    This check asked whether more than 2% of the WHOLE session sat under one
    floor, and on the log that exposed it the rail fell to 23.6 psi from a 76 psi
    median, seven times, and the engine went lean each time — while this said
    nothing at any floor, because the whole event was 0.8% of the samples.
    """

    PROF = {"fuel_psi_floor": 55, "fuel_psi_load_floor": 65.0}

    def _log(self, fuel, rpm=4000, throttle=80, n=200):
        vals = wob(76, n)
        for i, v in fuel.items():
            vals[i] = v
        return _mk([("Fuel Pres", "psi", 10, vals, 1, 1, 0),
                    ("Engine RPM", "rpm", 10, wob(rpm, n), 1, 1, 0),
                    ("Throttle Pos A", "angle%", 10, wob(throttle, n), 1, 1, 0)])

    def test_a_brief_deep_collapse_is_found(self):
        # Three samples of two hundred is 1.5% — under the 2% the old rule
        # needed, which is exactly the case it was blind to.
        p, rows, _ = self._log({100: 30, 101: 28, 102: 31})
        f = lc.run(p, rows, profile=self.PROF)
        self.assertIn("Fuel pressure below floor", titles(f))
        self.assertIn("28.0 psi", " ".join(x["detail"] for x in f))

    def test_a_healthy_rail_is_quiet(self):
        p, rows, _ = self._log({})
        self.assertNotIn("Fuel pressure", titles(lc.run(p, rows, profile=self.PROF)))

    def test_the_load_floor_applies_only_under_load(self):
        # 60 psi sits between the two floors: fine off-throttle, a finding at
        # load. A single floor would have to be wrong in one of the two places.
        off, rows_off, _ = self._log({100: 60, 101: 60}, throttle=5)
        self.assertNotIn("Fuel pressure",
                         titles(lc.run(off, rows_off, profile=self.PROF)))
        on, rows_on, _ = self._log({100: 60, 101: 60}, throttle=80)
        self.assertIn("Fuel pressure below floor",
                      titles(lc.run(on, rows_on, profile=self.PROF)))

    def test_pressure_with_the_engine_stopped_is_not_a_fault(self):
        # A pump primed before a session reads low and is not a collapse.
        p, rows, _ = self._log({100: 20, 101: 20}, rpm=0)
        self.assertNotIn("Fuel pressure", titles(lc.run(p, rows, profile=self.PROF)))

    def test_without_a_load_floor_one_floor_applies_throughout(self):
        p, rows, _ = self._log({100: 60, 101: 60}, throttle=80)
        only = {"fuel_psi_floor": 55}
        self.assertNotIn("Fuel pressure", titles(lc.run(p, rows, profile=only)))

    def test_a_long_collapse_is_critical_and_a_brief_one_is_not(self):
        brief = self._log({100: 30})
        self.assertEqual([x["severity"] for x in lc.run(brief[0], brief[1],
                                                        profile=self.PROF)
                          if "Fuel pressure" in x["title"]], ["WARN"])
        long = self._log({i: 30 for i in range(100, 115)})   # 15 at 10 Hz
        self.assertEqual([x["severity"] for x in lc.run(long[0], long[1],
                                                        profile=self.PROF)
                          if "Fuel pressure" in x["title"]], ["CRIT"])


class TestProfileLoading(unittest.TestCase):
    """Which car a profile may be loaded for. The guard, not the load.

    Two cars in this repo are both E46 M3s and share no fact, so a profile
    reaching the wrong one would state a threshold under a car's name that came
    off a different car.
    """

    def test_a_profile_loads_only_for_a_car_the_markers_identify(self):
        strong = [{"car": "e46-canada", "hits": ["a", "b", "c"], "of": 4},
                  {"car": "m3", "hits": [], "of": 8}]
        self.assertEqual(lc.car_for_profile(strong), "e46-canada")

    def test_sensor_rates_come_only_from_the_identified_car(self):
        self.assertEqual(lc.load_rates("porsche-914"), {"Oil_Pressure": 10.0, "Fuel_Pressure": 5.0})
        self.assertEqual(lc.load_rates(None), {})
        self.assertEqual(lc.load_rates("m3"), {})

    def test_one_marker_in_common_is_not_an_identification(self):
        weak = [{"car": "e46-canada", "hits": ["a"], "of": 5},
                {"car": "m3", "hits": [], "of": 8}]
        self.assertIsNone(lc.car_for_profile(weak))

    def test_two_cars_matching_equally_well_identify_neither(self):
        tie = [{"car": "e46-canada", "hits": ["a", "b", "c"], "of": 4},
               {"car": "m3", "hits": ["x", "y", "z"], "of": 4}]
        self.assertIsNone(lc.car_for_profile(tie))

    def test_no_match_loads_nothing(self):
        self.assertIsNone(lc.car_for_profile([]))
        self.assertIsNone(lc.load_profile(None)[0])
        self.assertIsNone(lc.load_profile("no-such-car")[0])

    def test_the_e46_canada_profile_on_disk_loads_and_states_its_oil_limits(self):
        prof, why = lc.load_profile("e46-canada")
        self.assertIsNotNone(prof, why)
        for k in ("oil_psi_floor", "oil_psi_per_1000rpm",
                  "oil_psi_plateau_rpm", "oil_psi_plateau_min"):
            self.assertIn(k, prof)
        self.assertIn("log_profile.json", why)


class TestPairing(unittest.TestCase):
    """Two channels are almost never sampled the same number of times.

    These paired by index stride until 20 Aug 2026 — the i-th of one against
    the proportionally i-th of the other — which drifts whenever the two do not
    run at one constant rate over the same span. On a real .xrk it drifted about
    a second by the end of the log and invented a lean-under-load finding.
    """

    def _two(self, a_times, b_times):
        """An .xrk with two channels sampled at the times given."""
        from parsers.test_aim_xrk import build_xrk, write
        chans = [(1, "A", "A", "", 1, 4), (2, "B", "B", "", 2, 4)]
        samples = ([(1, v, t) for v, t in zip([1.0, 2.0, 3.0], a_times)]
                   + [(2, v, t) for v, t in zip([10.0, 20.0, 30.0, 40.0], b_times)])
        return write(build_xrk(chans, samples=sorted(samples, key=lambda s: s[2])))

    def test_two_channels_pair_by_time_not_by_position(self):
        # By position: 1-10, 2-20, 3-30. By time: 2 belongs with 30, because
        # both were sampled at 1000 ms, and 20 was sampled at 500.
        p = self._two([0, 1000, 2000], [0, 500, 1000, 1500])
        pairs, how = lc._paired(p, {"name": "A", "freq": 1, "unit": ""},
                                {"name": "B", "freq": 2, "unit": ""})
        self.assertEqual(how, "timestamp")
        self.assertEqual(pairs[:2], [(1.0, 10.0), (2.0, 30.0)])

    def test_a_sample_with_no_counterpart_in_time_is_dropped(self):
        # A's last sample sits 4 s after anything of B's, and the slower channel
        # runs at 1 Hz, so nothing within a second of it exists to pair with.
        p = self._two([0, 1000, 6000], [0, 500, 1000, 1500])
        pairs, _ = lc._paired(p, {"name": "A", "freq": 1, "unit": ""},
                              {"name": "B", "freq": 2, "unit": ""})
        self.assertEqual(len(pairs), 2)

    def test_a_ld_pairs_by_time_too_because_its_times_are_exact(self):
        # A .ld is a flat array at a declared constant rate, so its times are
        # synthesised and exact — which is why index pairing was never wrong on
        # one, and why the fallback below is now unreachable for both formats
        # this repo reads.
        p, rows, _ = _mk([("Eng Oil Pres", "psi", 10, wob(80, 60), 1, 1, 0),
                          ("Engine RPM", "rpm", 10, wob(4000, 60), 1, 1, 0)])
        have, _ = lc.usable(rows)
        _pairs, how = lc._paired(p, have["oil_p"], have["rpm"])
        self.assertEqual(how, "timestamp")

    def test_a_channel_with_no_samples_pairs_with_nothing(self):
        p = self._two([0, 1000, 2000], [0, 500, 1000, 1500])
        pairs, how = lc._paired(p, {"name": "A", "freq": 1, "unit": ""},
                                {"name": "nope", "freq": 1, "unit": ""})
        self.assertEqual((pairs, how), ([], "none"))


PLATEAU = {"oil_psi_floor": 7.0, "oil_psi_per_1000rpm": 0.0,
           "oil_psi_plateau_rpm": 7000, "oil_psi_plateau_min": 50.0}


def wob(value, n, spread=3):
    """n samples around `value`, never constant.

    A genuinely constant channel is flatlined and the checks refuse it — rightly,
    and that is tested elsewhere. Fixtures that mean to exercise a check have to
    look like a real signal, so they wobble.
    """
    return [value + (i % spread) for i in range(n)]


def _mk(channels):
    """Build a .ld, return (path, rows, seconds). Reuses the inventory's builder."""
    import analysis.test_log_inventory as ti
    import tempfile
    from analysis import log_inventory as inv
    d = pathlib.Path(tempfile.mkdtemp()) / "t.ld"
    d.write_bytes(ti.build_log(channels))
    log, rows, secs = inv.summarise(d)
    return d, rows, secs


if __name__ == "__main__":
    unittest.main()
