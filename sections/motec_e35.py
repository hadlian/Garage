"""MoTeC M800 calibration -> sections.

Two reads feed this: parse_ecu for identity and the custom data sets, and
read_mapped for every simple field the offset map locates. The map's statuses
travel into the table — a candidate offset renders as candidate, because the
two times this repo presented a located-but-unproven read as fact, the anchors
caught it.
"""
import json
import pathlib

from parsers.motec_e35 import read_mapped
from . import kv, table, note

FORMATS = pathlib.Path(__file__).parents[1] / "formats"


def _aux_names():
    enc = json.loads((FORMATS / "e35_map.json").read_text(encoding="utf-8"))
    return (enc.get("encodings") or {}).get("aux_function", {}).get("names", {})


def _decode_aux(b, names):
    """Corrected 2026-08-09 (see formats/e35_map.json encodings.aux_function):
    the stored byte is the FUNCTION NUMBER — directly for 0-9, minus 90 for
    the 100-series. Stored 0 is never-configured; stored 1 is ambiguous
    between a selected Off and Boost Control, the map's one open edge."""
    if b == 0:
        return "never configured"
    fn = b if b <= 9 else b + 90
    name = names.get(str(fn), f"function {fn}")
    if b == 1:
        name += " / Off — stored 1 is ambiguous, see the map's open_edge"
    return name


def _value(name, rec, aux_names):
    if rec["values"] is None:
        return "(strided field — read by its own parser)"
    if rec["element"] == "asciiz":
        return rec["values"][0]
    if name == "Auxiliary output function":
        return "; ".join(f"aux {i + 1}: {_decode_aux(b, aux_names)}"
                         for i, b in enumerate(rec["values"]))
    return " ".join(str(v) for v in rec["values"])


def sections(path, d, device):
    out = [kv("Calibration",
              [("Name", d["name"]), ("File size", f'{d["size"]:,} bytes'),
               ("Notes in file", "; ".join(d["notes"]))])]

    aux_names = _aux_names()
    fields = read_mapped(pathlib.Path(path).read_bytes())
    out.append(table(
        "Mapped fields", ["Field", "Offset", "Value", "Status"],
        [[name, rec["offset"], _value(name, rec, aux_names), rec["status"] or "?"]
         for name, rec in fields.items()],
        note="Offsets and statuses are formats/e35_map.json — the controlled-"
             "edit evidence lives there, next to each field. A candidate is "
             "located, not proven. ~40% of the file remains unmapped."))

    sets = [t for t in d["sets"] if t["ids"]]
    if sets:
        out.append(table(
            "Custom data sets", ["Set", "Channels selected"],
            [[t["n"], len(t["ids"])] for t in sets]))
    if d["peers"]:
        out.append(table(
            "Sibling tunes surveyed", ["File", "Channels selected"],
            [[p["file"], p["n"]] for p in d["peers"]],
            note="Which tunes are siblings is the car's fact, from its "
                 "car.json; the survey is what established the data-set "
                 "region as user-built rather than fixed."))
    return out
