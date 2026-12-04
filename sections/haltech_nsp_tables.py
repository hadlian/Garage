"""Haltech NSP table exports (.nsptables + text) -> sections.

Each table drawn whole, in NSP's own orientation (first row on screen first),
with the axes the manifest records and where they were read. Values are as
copied out of NSP; nothing is interpolated or judged.
"""
from . import kv, table, note


def _num(v):
    return f"{v:g}"


def _cell(v, decimals):
    d = max(decimals) if decimals else 2
    return f"{v:.{d}f}"


def sections(path, d, device):
    ecu = d.get("ecu") or {}
    out = [kv("Table exports", [
        ("Format", d["format"]),
        ("ECU, as NSP shows it", ecu.get("shows", "")),
        ("Copied from map", d.get("map") or ""),
        ("Tables", len(d["tables"])),
    ])]
    for t in d["tables"]:
        rows, cols = t["rows"], t["cols"]
        corner = f'{rows["name"]} ({rows["unit"]}) \\ {cols["name"]} ({cols["unit"]})'
        dp = ", ".join(str(x) for x in t["decimals"])
        said = [f'{t["shape"][0]} x {t["shape"][1]}, {dp} decimal places as copied.']
        if t["limits"]:
            lo, hi = t["limits"]
            n_out = len(t["outside_limits"])
            said.append(f"NSP limits {lo} to {hi}"
                        + (f", {n_out} cells outside them." if n_out else
                           ", every cell inside them."))
        said.append(f'Axes: {t["axes_provenance"]}')
        out.append(table(
            f'{t["path"] or t["name"]} - {t["unit"]}',
            [corner] + [_num(c) for c in cols["values"]],
            [[_num(r)] + [_cell(v, t["decimals"]) for v in t["cells"][i]]
             for i, r in enumerate(rows["values"])],
            note=" ".join(said)))
    out.append(note("NSP's clipboard copy carries cells only. The axes are written into "
                    "the manifest by hand, with where they were read; the cells' order "
                    "was proven by a controlled edit (formats/haltech_nsp_map.json)."))
    return out
