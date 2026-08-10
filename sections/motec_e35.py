"""MoTeC M800 calibration -> sections.

Two reads feed this: parse_ecu for identity and the custom data sets, and
read_mapped for every simple field the offset map locates. The map's statuses
travel into the table — a candidate offset renders as candidate, because the
two times this repo presented a located-but-unproven read as fact, the anchors
caught it.

The fields the map groups as "io" get their own sections, drawn with whatever
semantics the evidence established — the aux function decode, the filter
array's channel indexing, the diag arrays' unset sentinels — instead of runs
of raw numbers. What is not established (the digital input function bytes)
still renders raw, and says so.
"""
import json
import pathlib

from parsers.motec_e35 import ANCHOR_MAX, parse_master_chl, read_mapped
from . import kv, table, note

FORMATS = pathlib.Path(__file__).parents[1] / "formats"

# The two io fields drawn as their own semantic tables, matched by how the map
# names them. A rename in the map degrades visibly — the field falls back to a
# raw row in the io table — rather than silently.
FILTER_FIELD = "Input filter array"
DIAG_FIELD = "Input Diag Lo"

DIAG_UNSET = (0x8000, 0x7FFF)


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


def _mv(v):
    """Diag limits are millivolts; 0x8000/0x7FFF are the unset sentinels and
    a value past 0x8000 is negative — the screen's -1000 special stores 64536.
    See the map's Input Diag entry."""
    if v in DIAG_UNSET:
        return "unset"
    return f"{v - 0x10000 if v > 0x8000 else v} mV"


def _value(name, rec, aux_names):
    if rec["values"] is None:
        return "(strided field — read by its own parser)"
    if rec["element"] == "asciiz":
        return rec["values"][0]
    if name == "Auxiliary output function":
        return "; ".join(f"aux {i + 1}: {_decode_aux(b, aux_names)}"
                         for i, b in enumerate(rec["values"]))
    if name.startswith("Digital and switch input function table"):
        return (" ".join(f"{b:02X}" for b in rec["values"])
                + " — byte-to-name encoding unmapped")
    if name.startswith("Lambda") and len(rec["values"]) == 2:
        return "LA1 0x{:02X} · LA2 0x{:02X}".format(*rec["values"])
    return " ".join(str(v) for v in rec["values"])


def _io_sections(io, aux_names):
    """The map's io group: the config fields with their decodes, then the
    filter and diag arrays drawn by the semantics their evidence established."""
    secs = [table(
        "Input / output configuration", ["Field", "Offset", "Value", "Status"],
        [[n, r["offset"], _value(n, r, aux_names), r["status"] or "?"]
         for n, r in io.items()
         if not n.startswith((FILTER_FIELD, DIAG_FIELD))],
        note="The M800's IO as far as the file gives it up — evidence per "
             "field in formats/e35_map.json. The aux bytes decode (function "
             "number; minus 90 for the 100-series); the digital/switch input "
             "function bytes do not yet — their encoding waits on one "
             "controlled edit per input, checklist save 1.")]

    flt = next((r for n, r in io.items() if n.startswith(FILTER_FIELD)), None)
    if flt and flt["values"]:
        chl, base = parse_master_chl(), flt["index_base"]
        secs.append(table(
            "Input filters", ["Channel id", "Channel", "Filter", "Status"],
            [[base + i, chl.get(base + i, "") if base + i <= ANCHOR_MAX else "",
              v, flt["status"]] for i, v in enumerate(flt["values"])],
            note="The Input Pins Setup Filter column, stored per channel at "
                 "index = channel id - 2 (confirmed, matched 9/9 on configured "
                 "channels). Names resolve against the master channel list, "
                 "trustworthy to id 26; the array's full length is open — this "
                 "span is what the screenshot matched."))

    diag = next((r for n, r in io.items() if n.startswith(DIAG_FIELD)), None)
    if diag and diag["values"] and len(diag["values"]) >= 128:
        lo, hi = diag["values"][:64], diag["values"][64:128]
        rows = [[i, _mv(l), _mv(h), diag["status"]]
                for i, (l, h) in enumerate(zip(lo, hi))
                if not (l in DIAG_UNSET and h in DIAG_UNSET)]
        secs.append(table(
            "Input diagnostic limits", ["Slot", "Diag Lo", "Diag Hi", "Status"],
            rows,
            note=f"The Diag Lo/Hi columns of Input Pins Setup, in millivolts — "
                 f"two parallel 64-slot arrays 0x80 apart. {64 - len(rows)} of "
                 f"64 slot pairs hold the unset sentinels (0x8000/0x7FFF) and "
                 f"are not listed. Probable: which slot is which channel is not "
                 f"pinned, so slots are numbered from the array start rather "
                 f"than named."))
    return secs


def sections(path, d, device):
    out = [kv("Calibration",
              [("Name", d["name"]), ("File size", f'{d["size"]:,} bytes'),
               ("Notes in file", "; ".join(d["notes"]))])]

    aux_names = _aux_names()
    fields = read_mapped(pathlib.Path(path).read_bytes())
    io = {n: r for n, r in fields.items() if r.get("group") == "io"}
    out.extend(_io_sections(io, aux_names))
    out.append(table(
        "Mapped fields", ["Field", "Offset", "Value", "Status"],
        [[name, rec["offset"], _value(name, rec, aux_names), rec["status"] or "?"]
         for name, rec in fields.items() if name not in io],
        note="Offsets and statuses are formats/e35_map.json — the controlled-"
             "edit evidence lives there, next to each field. A candidate is "
             "located, not proven. The io-grouped fields render above; "
             "~40% of the file remains unmapped."))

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
