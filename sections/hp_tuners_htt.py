"""HP Tuners VCM Editor template -> sections.

The template stores parameter IDs, never names, and VCM Editor's names export
stores names, never IDs. So the page shows records by ID with the labels the
tables carry inside them, and a name only where car.json records a binding
with its evidence. Nothing is joined by position.
"""
from . import kv, table, note


def _num(s):
    try:
        return float(s)
    except ValueError:
        return None


def _fmt(x):
    return f"{x:.6g}"


def _grid(t):
    """Split a table's TSV into its header, data rows and trailing unit row."""
    rows = [r for r in t["rows"] if r]
    head, body = rows[0], rows[1:]
    unit = body[-1][0] if body and len(body[-1]) == 1 else ""
    data = body[:-1] if unit else body
    return head, data, unit


def _axis(cells, unit):
    nums = [c for c in cells if _num(c) is not None]
    words = [c for c in cells if c and _num(c) is None]
    span = f"{nums[0]}…{nums[-1]}" if len(nums) > 1 else (nums[0] if nums else "")
    return " ".join(x for x in (span, unit, ", ".join(words)) if x)


def _table_row(t, same):
    head, data, yunit = _grid(t)
    xcells = head[1:]
    xunit = xcells[-1] if xcells and _num(xcells[-1]) is None and len(xcells[-1]) < 16 \
        and len(xcells) > len(data[0]) - 1 else ""
    if xunit:
        xcells = xcells[:-1]
    labels = [r[0] for r in data]
    named = [l for l in labels if l and _num(l) is None]
    values = [v for r in data for v in (_num(c) for c in r[1:]) if v is not None]
    if not values:
        span = ""
    elif min(values) == max(values):
        span = f"{_fmt(values[0])} everywhere"
    else:
        span = f"{_fmt(min(values))} … {_fmt(max(values))}"
    label = ", ".join(dict.fromkeys(named)) if len(set(named)) <= 3 else \
        f"{len(named)} row labels ({named[0]} … {named[-1]})"
    return [t["parameter_id"], head[0], label,
            f"{len(data)} × {len(data[0]) - 1}",
            _axis(xcells, xunit), "" if named else _axis(labels, yunit),
            span, same.get(t["parameter_id"], "")]


def sections(path, d, device):
    n = d["counts"]
    cat = d.get("parameter_catalog")
    out = [kv("Template", [
        ("Format", d["format"]), ("Enumerations", n["enumerations"]),
        ("Scalars", n["scalars"]), ("Tables", n["tables"]),
        ("Records", n["total"]), ("Unique IDs", len({
            r["parameter_id"] for k in ("enumerations", "scalars", "tables")
            for r in d[k]})),
        ("Names catalog", f'{cat["count"]} names, unbound' if cat else "none"),
        ("SHA-256", d["sha256"][:16] + "…")])]

    bindings = device.get("bindings") or []
    if bindings:
        out.append(table(
            "Names bound to IDs", ["ID", "Name", "VCM Editor shows", "Evidence"],
            [[b["id"], b["name"], b.get("shows", ""), b["evidence"]]
             for b in bindings],
            note="Only these IDs carry a name. Every other record below is "
                 "identified by its ID and the labels inside its own table."))
    if cat:
        unmapped = d["post_table"]["unmapped_entries"]
        extra = f" and {unmapped} unmapped post-table entry" if unmapped else ""
        out.append(note(
            f"VCM Editor's names export lists {cat['count']} parameters, matching "
            f"the {n['total']} records{extra}, but it carries no IDs, so its rows are not "
            f"joined to records by position. A name is bound to an ID only by a "
            f"template holding that one parameter, or by VCM Editor itself.", "w"))

    named = {b["id"]: b["name"] for b in bindings}
    out.append(table(
        "Enumerations", ["ID", "Selected", "Name"],
        [[e["parameter_id"], e["value"], named.get(e["parameter_id"], "")]
         for e in d["enumerations"]]))
    out.append(table(
        "Scalars", ["ID", "Value", "Name"],
        [[s["parameter_id"], _fmt(s["value"]), named.get(s["parameter_id"], "")]
         for s in d["scalars"]],
        note="Scalars carry no unit or label in the template."))

    # Byte-identical tables are common (interpolation sets, state variants);
    # each row names the first ID whose text it repeats.
    first, same = {}, {}
    for t in d["tables"]:
        key = t["text"]
        if key in first:
            same[t["parameter_id"]] = f"= {first[key]}"
        else:
            first[key] = t["parameter_id"]
    rows = [_table_row(t, same) for t in d["tables"]]
    for r in rows:
        if r[0] in named:
            r[2] = f"{named[r[0]]} (bound)" + (f"; {r[2]}" if r[2] else "")
    out.append(table(
        "Tables", ["ID", "Corner", "Labels", "Size", "Columns", "Rows", "Values",
                   "Same as"],
        rows,
        note=f"{len(first)} distinct tables among {n['tables']}. Labels, corner "
             f"and axis units are text inside each table, not parameter names."))
    return out
