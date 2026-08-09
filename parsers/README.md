# parsers/

One module per **file format**, never one per car. Nothing here knows which
vehicle it is reading, and nothing here renders — a parser returns plain dicts
and lists, and what to draw with them is somebody else's problem.

| Module | Format | Kind |
|---|---|---|
| `motec_pdm.py` | MoTeC PDM configuration (`.pdm`) | XML — structured |
| `motec_c1212.py` | MoTeC C1212 dash (`.c1212v64`) | undocumented binary |
| `motec_e35.py` | MoTeC M800 calibration (`.e35`) | undocumented binary |
| `motec_ld.py` | MoTeC logged data (`.ld`) | binary, self-describing channel list |
| `motec_m1pkg.py` | MoTeC M1 package (`.m1pkg`, `.m1pkg-archive`) | zlib + tagged tree + XZ payloads |
| `aim_zconf.py` | AiM RaceStudio 3 archive (`.zconf2`, `.zconfig`) | zip of XML + compiled `.cff` |
| `binary.py` | helpers the binary formats share | — |

What each has located, and the evidence for it, is in `formats/`. Confidence
markers belong to the map, not to the parser: a parser reports what the bytes
say, and how much to trust that is recorded next to the offset that produced it.

Every format the garage reads is now here. What is *not* here, deliberately, is
judgement: `aim_zconf.py` will tell you a trigger is a constant zero, and
`cars/m3/tools/aim_audit.py` is what decides that means an output can never turn
on and says so in red.

**Look inside the compressed parts before concluding anything.** 68% of an M1
package sits behind four XZ streams, and a scan of the outer tree alone reads as
nearly empty — which produced a confidently wrong negative result in this repo
once already. `motec_m1pkg.payloads()` exists because of it.

## Two things worth knowing before adding one

**A parser takes no car-specific paths.** `parse_ecu` needs a directory of
sibling tunes to survey, and it takes that as an argument rather than reaching
for one, because which tunes are siblings is a fact about a car. Anything a
parser cannot learn from the file in front of it belongs in the caller.

**Formats can genuinely depend on each other.** `motec_c1212` imports `ANCHORS`
from `motec_e35`, and that is not laziness: the C1212 and the M800 share a
channel id space — id 1 resolves to RPM and id 5 to Engine Temp on both,
confirmed against the dash's own channel records. The M800's anchor list
therefore names dash ids that the dash never stores as text.

## Why parse rather than read documentation

The MoTeC PDM's operator codes are documented nowhere and were recovered from the
vendor's own sample configurations. `master.chl`, the documentation-shaped route,
gave confident wrong answers — per-cylinder lambda channels on an engine with two
sensors. The M800 aux encoding is a case where the manual actively misleads:
ECU Manager numbers the functions 0–9 then 101–129 and the file stores the list
position.

And the cheapest decode in this repo needed no controlled edit at all. The
C1212's CAN message layouts fell out of solving the dash binary against the PDM's
XML, which states which channel it reads from which byte. Look for a known answer
in another device before booking a trip to the car.
