#!/usr/bin/env python3
"""Self-contained tests for the ``.htt`` comparison."""
import copy
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
from parsers import hp_tuners_htt_compare as cmp


ok = 0


def check(label, got, want):
    global ok
    if got != want:
        raise AssertionError(f"{label}\n  got  {got!r}\n  want {want!r}")
    ok += 1


def table(parameter_id, rows):
    return {"parameter_id": parameter_id, "rows": rows,
            "text": "\r\n".join("\t".join(r) for r in rows)}


BASE = {
    "enumerations": [{"parameter_id": 1, "value": "Enable"}],
    "scalars": [{"parameter_id": 2, "value": 255.0, "encoding_code": 241}],
    "tables": [table(3, [["N m", "0", "5", "kPa"], ["Limit", "10", "20"]]),
               table(4, [["", "0", "1"], ["0", "1", "1"]])],
}

same = cmp.compare(BASE, copy.deepcopy(BASE), [1, 2])
check("identical: nothing changed", same["changed_count"], 0)
check("identical: all IDs common", same["common"], 4)
check("identical: focus", same["focus"], {1: "identical", 2: "identical"})
check("check: counts", same["a"]["counts"], {"enumerations": 1, "scalars": 1, "tables": 2})

other = copy.deepcopy(BASE)
other["enumerations"][0]["value"] = "Disable"
other["scalars"][0]["value"] = -40.0
other["tables"][0] = table(3, [["N m", "0", "6", "kPa"], ["Limit", "10", "25"]])
other["tables"].pop()
other["tables"].append(table(9, [["", "0"], ["0", "1"]]))
diff = cmp.compare(BASE, other, [1, 4])
check("changed count", diff["changed_count"], 3)
check("missing ID", diff["only_a"], [4])
check("extra ID", diff["only_b"], [9])
check("focus missing", diff["focus"][4], "missing")
check("focus enum", diff["focus"][1]["b"], "Disable")
t = next(d for d in diff["changed"] if d["id"] == 3)
check("axis split", [(x["a"], x["b"]) for x in t["axes"]], [("5", "6")])
check("cell split", [(x["a"], x["b"]) for x in t["cells"]], [("20", "25")])

trailing = copy.deepcopy(BASE)
trailing["scalars"][0]["encoding_code"] = 120
d = cmp.compare(BASE, trailing)["changed"][0]
check("trailing byte alone is a difference", d["trailing_byte"], [241, 120])

shape = copy.deepcopy(BASE)
shape["tables"][1] = table(4, [["", "0", "1", "2"], ["0", "1", "1", "1"]])
check("shape is flagged, not aligned",
      cmp.compare(BASE, shape)["changed"][0]["shape_differs"], True)

kind = copy.deepcopy(BASE)
kind["scalars"].append({"parameter_id": 4, "value": 1.0, "encoding_code": 0})
kind["tables"].pop()
d = cmp.compare(BASE, kind)["changed"][0]
check("kind change is reported", (d["kind_a"], d["kind_b"]), ("tables", "scalars"))

dup = copy.deepcopy(BASE)
dup["enumerations"].append({"parameter_id": 1, "value": "Enable"})
check("duplicates found", cmp.check(dup)["duplicates"], [1])

print(f"{ok} checks passed")
