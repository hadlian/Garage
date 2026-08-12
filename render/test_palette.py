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

FLOOR is deliberately below what the palettes currently achieve on their worst
pair — this is a regression guard, not the design target. Several pairs sit in
the low single digits under tritanopia; that is a known weakness recorded in the
M3's open questions, not something this test is asserting is fine.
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
FLOOR = 0.5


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

    def test_ciede2000_against_sharma_reference(self):
        # Sharma, Wu & Dalal (2005) worked examples, via Lab -> nearest sRGB is
        # lossy, so anchor on the two properties that must hold instead.
        self.assertAlmostEqual(cvd.ciede2000("#ffffff", "#ffffff"), 0.0, places=9)
        self.assertGreater(cvd.ciede2000("#000000", "#ffffff"), 95)

    def test_the_pwr_hpo_collision_stays_fixed(self):
        data = json.loads((ROOT / "cars/m3/data/pdm32.json").read_text(encoding="utf-8"))
        legend = data["legend"]
        for theme in ("light", "dark"):
            self.assertNotEqual(legend["pwr"][theme], legend["hpo"][theme],
                                f"pwr and hpo share a {theme} colour again")


if __name__ == "__main__":
    unittest.main()
