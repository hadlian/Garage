"""MoTeC M1 package -> sections. A package is firmware, not calibration: it
says what the ECU can do, never what it has been told to do. The default page
must not blur that — the M3 has already had one confidently wrong negative
from reading the outer tree and concluding the package was nearly empty."""
from . import kv, note


def sections(path, d, device):
    return [
        kv("Package", [("File", d["file"]),
                       ("Uncompressed", f'{d["uncompressed"]:,} bytes'),
                       ("Description", d["description"]),
                       ("Embedded name", d["embedded"]),
                       ("Properties", d["properties"])]),
        kv("Identity", sorted(d["summary"].items())),
        note("An M1 package carries firmware only — the strategy and its "
             "table definitions. The calibration values are behind an "
             "encrypted section and have to be read off the ECU with M1 Tune. "
             "See formats/m1pkg_map.json."),
    ]
