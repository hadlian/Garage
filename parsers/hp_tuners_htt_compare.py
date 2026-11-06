#!/usr/bin/env python3
"""Compare two HP Tuners ``.htt`` templates by parameter ID.

Reports facts only: record counts, missing and extra IDs, and every changed
record, with table differences split into axes and cells. Records are matched
by ID, never by position. Matching IDs mean the same parameter only when both
files share an OS and parameter definitions, which this module cannot check.
"""
from __future__ import annotations

import collections
import json
import sys

from . import hp_tuners_htt

KINDS = ("enumerations", "scalars", "tables")


def index(parsed):
    """Return ``{id: (kind, record)}`` and the IDs in file order."""
    records, ids = {}, []
    for kind in KINDS:
        for record in parsed[kind]:
            ids.append(record["parameter_id"])
            records[record["parameter_id"]] = (kind, record)
    return records, ids


def check(parsed):
    """Summarise one template's record counts and duplicate IDs."""
    _, ids = index(parsed)
    return {"counts": {kind: len(parsed[kind]) for kind in KINDS},
            "total": len(ids), "unique": len(set(ids)),
            "duplicates": [i for i, n in collections.Counter(ids).items() if n > 1]}


def table_diff(a, b):
    """Split a changed table's differences into axes and cells."""
    rows_a, rows_b = a["rows"], b["rows"]
    shape_a, shape_b = [len(r) for r in rows_a], [len(r) for r in rows_b]
    if shape_a != shape_b:
        return {"shape_differs": True, "shape_a": shape_a, "shape_b": shape_b}
    axes, cells = [], []
    for i, (row_a, row_b) in enumerate(zip(rows_a, rows_b)):
        for j, (x, y) in enumerate(zip(row_a, row_b)):
            if x != y:
                target = axes if i == 0 or j == 0 or len(row_a) == 1 else cells
                target.append({"row": i, "col": j, "row_axis": rows_a[i][0],
                               "col_axis": rows_a[0][j] if j < len(rows_a[0]) else "",
                               "a": x, "b": y})
    return {"shape_differs": False, "axes": axes, "cells": cells}


def record_diff(records_a, records_b, parameter_id):
    """Return the difference for one shared ID, or None if identical."""
    (kind_a, a), (kind_b, b) = records_a[parameter_id], records_b[parameter_id]
    if kind_a != kind_b:
        return {"id": parameter_id, "kind_a": kind_a, "kind_b": kind_b}
    if kind_a == "tables":
        if a["text"] == b["text"]:
            return None
        return {"id": parameter_id, "kind": kind_a, **table_diff(a, b)}
    other = a.get("encoding_code") != b.get("encoding_code")
    if a["value"] == b["value"] and not other:
        return None
    out = {"id": parameter_id, "kind": kind_a, "a": a["value"], "b": b["value"]}
    if other:
        out["trailing_byte"] = [a.get("encoding_code"), b.get("encoding_code")]
    return out


def compare(a, b, focus=()):
    """Compare two parsed templates; ``focus`` IDs are reported first."""
    records_a, _ = index(a)
    records_b, _ = index(b)
    common = sorted(set(records_a) & set(records_b))
    changed = [d for d in (record_diff(records_a, records_b, i) for i in common) if d]
    by_id = {d["id"]: d for d in changed}
    return {"a": check(a), "b": check(b), "common": len(common),
            "only_a": sorted(set(records_a) - set(records_b)),
            "only_b": sorted(set(records_b) - set(records_a)),
            "focus": {i: "missing" if i not in records_a or i not in records_b
                      else by_id.get(i, "identical") for i in focus},
            "changed_count": len(changed), "changed": changed}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2:
        print("usage: python -m parsers.hp_tuners_htt_compare A.htt B.htt [ID ...]")
        return 2
    result = compare(hp_tuners_htt.parse(argv[0]), hp_tuners_htt.parse(argv[1]),
                     [int(i) for i in argv[2:]])
    json.dump(result, sys.stdout, indent=1, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
