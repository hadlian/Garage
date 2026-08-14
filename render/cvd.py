"""Colour-difference and colour-vision-deficiency checking for the house palettes.

Colour on these pages is a scanning aid, never the only carrier of a fact — every
pin prints its designation and function as text. But a legend whose entries are
indistinguishable is still a defect: it tells the reader there is a distinction
and then hides it. This module is how that claim gets measured instead of
asserted.

Method, stated so the numbers mean something:

- Difference is **CIEDE2000** (CIE 2001) over CIELAB with a D65 white point.
  CIE76 is also exposed, because the figure that used to be quoted in the M3
  schematic footer matches CIE76 and the two are not comparable.
- Dichromacy is simulated by the **Viénot, Brettel & Mollon (1999)** LMS
  projection, applied to *linear* sRGB — which is the space that derivation is
  for, though the widely-copied "daltonize" implementations apply it to the
  gamma-encoded values and get slightly different answers.
- **Protanopia and deuteranopia only.** Viénot 1999 derives its single-plane
  projection for those two and says so; tritanopia needs Brettel 1997's
  two-half-plane construction. This module carried a `tritan` branch using the
  coefficients that circulate alongside the other two, and it was wrong — see
  below. Between them protanopia and deuteranopia are ~8% of men; tritanopia is
  about 1 in 10 000 and not sex-linked.
- Anomalous trichromacy (protanomaly and friends) is *not* modelled. Dichromacy
  is the worst case, so passing it is the stronger claim.

The retired tritan branch is worth recording, because it produced confident
numbers that were read and published. It set `S' = -0.395913·L + 0.801109·M`,
the constant that circulates alongside the other two — but substituted into
*this* LMS→RGB matrix the R and G rows come out algebraically identical (both
reduce to `0.03473·L - 0.03700·M`), so every "tritanopic" colour came back with
R = G.

R = G is not wrong in itself: it is exactly what protan and deutan simulations
produce, because those viewers keep the blue–yellow axis and that axis is where
R = G lives. It is wrong *for tritanopia*, whose surviving axis is red–green.
The branch was simulating the wrong dichromacy, and it duly reported unrelated
warm colours — an orange injector class against a pink sensor-supply class — as
indistinguishable at ΔE 0.8 when to a tritanope they are not. Findings were
written up and published off the back of that before it was caught.

`test_palette.py` now states the property instead: each dichromacy must collapse
its own confusion axis and preserve the other. A future tritan implementation
has to satisfy that rather than merely exist.

What counts as a collision is a rendering question, not a colour-science one:
two entries in the *same* legend block that a reader is meant to tell apart.
Colours deliberately reused across two different legends — the Z4 reuses its
signal classes on its dash section on purpose — are not compared against each
other.
"""

import itertools
import math

VISIONS = ("normal", "protan", "deutan")

#: for prose — "deutan" is a stem, not a word
VISION_NAMES = {"normal": "normal vision", "protan": "protanopia",
                "deutan": "deuteranopia", "tritan": "tritanopia"}

# Viénot/Brettel/Mollon 1999, linear sRGB <-> LMS (Smith & Pokorny fundamentals)
_RGB_LMS = ((17.8824, 43.5161, 4.11935),
            (3.45565, 27.1554, 3.86714),
            (0.0299566, 0.184309, 1.46709))
_LMS_RGB = ((0.080944479, -0.130504409, 0.116721066),
            (-0.0102485335, 0.0540193266, -0.113614708),
            (-0.000365296938, -0.00412161469, 0.693511405))

# linear sRGB -> XYZ, D65
_RGB_XYZ = ((0.4124564, 0.3575761, 0.1804375),
            (0.2126729, 0.7151522, 0.0721750),
            (0.0193339, 0.1191920, 0.9503041))
_WHITE = (0.95047, 1.0, 1.08883)


def _mul(m, v):
    return tuple(sum(row[i] * v[i] for i in range(3)) for row in m)


def parse_hex(s):
    s = s.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        raise ValueError(f"not a hex colour: {s!r}")
    return tuple(int(s[i:i + 2], 16) / 255 for i in (0, 2, 4))


def to_hex(rgb):
    return "#" + "".join(f"{round(max(0.0, min(1.0, c)) * 255):02x}" for c in rgb)


def _to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _to_srgb(c):
    c = max(0.0, min(1.0, c))
    return c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def simulate(hexstr, vision):
    """Return `hexstr` as seen with the given dichromacy ('normal' passes through)."""
    if vision == "normal":
        return hexstr
    lin = tuple(_to_linear(c) for c in parse_hex(hexstr))
    l, m, s = _mul(_RGB_LMS, lin)
    if vision == "protan":
        l = 2.02344 * m - 2.52581 * s
    elif vision == "deutan":
        m = 0.494207 * l + 1.24827 * s
    elif vision == "tritan":
        raise ValueError(
            "tritanopia is not modelled — the single-plane projection this "
            "module uses is derived for protanopia and deuteranopia only, and "
            "the tritan coefficients that circulate with it collapse red "
            "against green here. See the module docstring.")
    else:
        raise ValueError(f"unknown vision: {vision!r}")
    return to_hex(tuple(_to_srgb(c) for c in _mul(_LMS_RGB, (l, m, s))))


def lab(hexstr):
    lin = tuple(_to_linear(c) for c in parse_hex(hexstr))
    xyz = _mul(_RGB_XYZ, lin)

    def f(t):
        return t ** (1 / 3) if t > 216 / 24389 else (841 / 108) * t + 4 / 29

    fx, fy, fz = (f(xyz[i] / _WHITE[i]) for i in range(3))
    return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))


def cie76(a, b):
    return math.dist(lab(a), lab(b))


def ciede2000(a, b):
    """CIEDE2000 difference between two hex colours (kL = kC = kH = 1)."""
    return ciede2000_lab(lab(a), lab(b))


def ciede2000_lab(lab1, lab2):
    """CIEDE2000 between two CIELAB triples.

    Separate from `ciede2000` so a search over palettes can convert and simulate
    each colour once and then compare thousands of pairs — the hex form re-parses
    both colours on every call, which dominates any optimisation loop.
    """
    l1, a1, b1 = lab1
    l2, a2, b2 = lab2
    c1, c2 = math.hypot(a1, b1), math.hypot(a2, b2)
    cbar = (c1 + c2) / 2
    g = 0.5 * (1 - math.sqrt(cbar ** 7 / (cbar ** 7 + 25 ** 7))) if cbar else 0.5
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360 if (a1p or b1) else 0.0
    h2p = math.degrees(math.atan2(b2, a2p)) % 360 if (a2p or b2) else 0.0

    dlp = l2 - l1
    dcp = c2p - c1p
    if c1p * c2p == 0:
        dhp = 0.0
    elif abs(h2p - h1p) <= 180:
        dhp = h2p - h1p
    else:
        dhp = h2p - h1p - 360 if h2p > h1p else h2p - h1p + 360
    dHp = 2 * math.sqrt(c1p * c2p) * math.sin(math.radians(dhp) / 2)

    lbar = (l1 + l2) / 2
    cbarp = (c1p + c2p) / 2
    if c1p * c2p == 0:
        hbarp = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hbarp = (h1p + h2p) / 2
    elif h1p + h2p < 360:
        hbarp = (h1p + h2p + 360) / 2
    else:
        hbarp = (h1p + h2p - 360) / 2

    t = (1 - 0.17 * math.cos(math.radians(hbarp - 30))
         + 0.24 * math.cos(math.radians(2 * hbarp))
         + 0.32 * math.cos(math.radians(3 * hbarp + 6))
         - 0.20 * math.cos(math.radians(4 * hbarp - 63)))
    sl = 1 + (0.015 * (lbar - 50) ** 2) / math.sqrt(20 + (lbar - 50) ** 2)
    sc = 1 + 0.045 * cbarp
    sh = 1 + 0.015 * cbarp * t
    rt = (-2 * math.sqrt(cbarp ** 7 / (cbarp ** 7 + 25 ** 7))
          * math.sin(math.radians(60 * math.exp(-(((hbarp - 275) / 25) ** 2)))))
    return math.sqrt((dlp / sl) ** 2 + (dcp / sc) ** 2 + (dHp / sh) ** 2
                     + rt * (dcp / sc) * (dHp / sh))


def worst_pair(colours, vision, metric=ciede2000):
    """Closest two of `colours` ({key: hex}) under `vision`. -> (delta, k1, k2)."""
    sim = {k: simulate(v, vision) for k, v in colours.items()}
    pairs = ((metric(sim[a], sim[b]), a, b)
             for a, b in itertools.combinations(sorted(sim), 2))
    return min(pairs, default=(float("inf"), None, None))


def audit(legend, metric=ciede2000):
    """Worst pair per vision, per theme, for one legend {key: {light, dark}}.

    -> {(theme, vision): (delta, k1, k2)}
    """
    out = {}
    for theme in ("light", "dark"):
        colours = {k: v[theme] for k, v in legend.items()}
        for vision in VISIONS:
            out[(theme, vision)] = worst_pair(colours, vision, metric)
    return out


def floor(legend, metric=ciede2000):
    """The single worst delta across every theme and vision.

    -> (delta, vision, key1, key2). The keys matter as much as the number: they
    name the one distinction on the page a reader should not trust to colour.
    """
    a = audit(legend, metric)
    (theme, vision), (d, k1, k2) = min(a.items(), key=lambda kv: kv[1][0])
    return d, vision, k1, k2


def report(name, legend, metric=ciede2000):
    lines = [f"{name}  ({len(legend)} entries)"]
    for (theme, vision), (d, k1, k2) in sorted(audit(legend, metric).items()):
        lines.append(f"  {theme:<5} {vision:<7} worst {d:6.2f}   {k1} / {k2}")
    return "\n".join(lines)


if __name__ == "__main__":
    import json
    import pathlib
    import sys

    root = pathlib.Path(__file__).resolve().parent.parent
    for path, key in (("cars/m3/data/m150.json", "M3 M150"),
                      ("cars/m3/data/pdm32.json", "M3 PDM32")):
        legend = json.loads((root / path).read_text(encoding="utf-8"))["legend"]
        print(report(key, legend))
        print()
    sys.path.insert(0, str(root / "cars" / "z4" / "schematic"))
    try:
        import build as z4
        print(report("Z4 signal", z4.LEGEND))
        print()
        print(report("Z4 dash", z4.DASH_LEGEND))
    except Exception as exc:                      # pragma: no cover - diagnostic
        print(f"Z4 legends unavailable: {exc}")
