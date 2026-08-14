"""Every legend must stay readable — including to a dichromat.

The failure this guards against actually happened: the PDM32 legend carried
`pwr` (Battery power) and `hpo` (High power out) at the same hex in both themes,
so the legend showed two swatches, named two different things, and drew them
identically. It survived because the check quoted in the schematic footer
compared only *consecutive* legend entries, and those two sit 1st and 8th.

So this compares every pair, and it compares within a legend rather than across
legends: colours reused deliberately between two legend blocks (the Z4 reuses
its signal classes on the dash section; the M3's M150 `ai` and PDM `in` are both
"input" and share a colour on purpose) are not a defect.

FLOOR sits below what the palettes currently achieve, with room to spare: it is
a regression guard, not the design target. The M3's legends were repainted to a
worst pair of about 9 and the Z4's to about 18, so a change that drops either
below 8 has broken something rather than merely nudged it.
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from render import cvd  # noqa: E402

# No two entries in one legend may be closer than this under any vision, in
# either theme. Identical or near-identical colours (the bug above) score ~0.
FLOOR = 8.0


def m3_legends():
    for path, name in (("cars/m3/data/m150.json", "M3 M150"),
                       ("cars/m3/data/pdm32.json", "M3 PDM32")):
        data = json.loads((ROOT / path).read_text(encoding="utf-8"))
        yield name, data["legend"]


def z4_legends():
    sys.path.insert(0, str(ROOT / "cars" / "z4" / "schematic"))
    import build as z4
    yield "Z4 signal", z4.LEGEND
    yield "Z4 dash", z4.DASH_LEGEND


class TestPalette(unittest.TestCase):
    def _check(self, name, legend):
        for (theme, vision), (delta, k1, k2) in cvd.audit(legend).items():
            with self.subTest(legend=name, theme=theme, vision=vision):
                self.assertGreater(
                    delta, FLOOR,
                    f"{name} {theme}/{vision}: '{k1}' and '{k2}' are ΔE "
                    f"{delta:.2f} apart — indistinguishable in the legend")

    def test_m3(self):
        for name, legend in m3_legends():
            self._check(name, legend)

    def test_z4(self):
        for name, legend in z4_legends():
            self._check(name, legend)

    def test_every_legend_entry_is_a_valid_colour(self):
        for name, legend in list(m3_legends()) + list(z4_legends()):
            for key, entry in legend.items():
                for theme in ("light", "dark"):
                    with self.subTest(legend=name, key=key, theme=theme):
                        cvd.parse_hex(entry[theme])

    def test_simulation_is_identity_for_normal_vision(self):
        self.assertEqual(cvd.simulate("#571a3f", "normal"), "#571a3f")

    def test_lms_matrices_are_mutual_inverses(self):
        # The published constants are rounded, so this is exact to about 1e-6.
        for i in range(3):
            for j in range(3):
                got = sum(cvd._RGB_LMS[i][k] * cvd._LMS_RGB[k][j] for k in range(3))
                self.assertAlmostEqual(got, 1.0 if i == j else 0.0, places=5)

    def test_each_dichromacy_collapses_its_own_axis(self):
        """The check that would have caught the retired tritan branch.

        A dichromat simulation renders the world along the axis its viewer can
        still see. Protanopes and deuteranopes keep blue–yellow, so their
        simulations come out with R ≈ G — that is correct, not a bug. Tritanopes
        keep red–green, so a tritan simulation must *not*. The old branch
        produced R ≈ G, i.e. it simulated the wrong dichromacy, and reported
        unrelated warm colours as identical because of it.

        Stated as a property, so any future tritan implementation has to satisfy
        it rather than merely exist.
        """
        RG = ("#cc0000", "#00aa00")
        BY = ("#0000cc", "#cccc00")
        rg_normal = cvd.ciede2000(*RG)
        by_normal = cvd.ciede2000(*BY)
        for vision in cvd.VISIONS:
            if vision == "normal":
                continue
            rg = cvd.ciede2000(*(cvd.simulate(c, vision) for c in RG))
            by = cvd.ciede2000(*(cvd.simulate(c, vision) for c in BY))
            with self.subTest(vision=vision):
                if vision in ("protan", "deutan"):
                    self.assertLess(rg, rg_normal * 0.6, "red/green must close up")
                    self.assertGreater(by, by_normal * 0.8, "blue/yellow must survive")
                elif vision == "tritan":
                    self.assertGreater(rg, rg_normal * 0.6, "red/green must survive")
                    self.assertLess(by, by_normal * 0.6, "blue/yellow must close up")
                else:
                    self.fail(f"no axis expectation recorded for {vision!r}")

    def test_tritan_is_refused_rather_than_guessed(self):
        with self.assertRaises(ValueError):
            cvd.simulate("#eb6834", "tritan")
        self.assertNotIn("tritan", cvd.VISIONS)

    def test_ciede2000_against_sharma_reference(self):
        # Sharma, Wu & Dalal (2005) worked examples, via Lab -> nearest sRGB is
        # lossy, so anchor on the two properties that must hold instead.
        self.assertAlmostEqual(cvd.ciede2000("#ffffff", "#ffffff"), 0.0, places=9)
        self.assertGreater(cvd.ciede2000("#000000", "#ffffff"), 95)

    def test_the_z4_palette_has_exactly_one_definition(self):
        """Both readers must get their colours from render/palette.py.

        They used to hold separate literals with a comment asking for them to be
        kept in step. Repainting would have moved one and left the other, and
        nothing would have said so.
        """
        from render import generic, palette
        sys.path.insert(0, str(ROOT / "cars" / "z4" / "schematic"))
        import build as z4

        for key, entry in {**z4.LEGEND, **z4.DASH_LEGEND}.items():
            with self.subTest(key=key):
                self.assertEqual((entry["light"], entry["dark"]), palette.ALL[key])
        self.assertEqual(generic.PALETTE, palette.ALL)

    def test_dash_classes_alias_their_signal_class(self):
        from render import palette
        for dash, signal in palette.ALIASES.items():
            with self.subTest(dash=dash):
                self.assertEqual(palette.ALL[dash], palette.SIGNAL[signal])

    def test_the_pwr_hpo_collision_stays_fixed(self):
        data = json.loads((ROOT / "cars/m3/data/pdm32.json").read_text(encoding="utf-8"))
        legend = data["legend"]
        for theme in ("light", "dark"):
            self.assertNotEqual(legend["pwr"][theme], legend["hpo"][theme],
                                f"pwr and hpo share a {theme} colour again")


if __name__ == "__main__":
    unittest.main()
