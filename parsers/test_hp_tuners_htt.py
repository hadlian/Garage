#!/usr/bin/env python3
"""Self-contained tests for the HP Tuners ``.htt`` template reader."""
import csv
import hashlib
import pathlib
import struct
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
import parsers
from parsers import hp_tuners_htt as htt


ok = 0


def check(label, got, want):
    global ok
    if got != want:
        raise AssertionError(f"{label}\n  got  {got!r}\n  want {want!r}")
    ok += 1


def varint(n):
    out = bytearray()
    while n >= 0x80:
        out.append(n & 0x7F | 0x80)
        n >>= 7
    return bytes(out + bytes([n]))


# A 1-byte length must not eat the text's first character ("N m"), a 2-byte
# one must span 128+ bytes, and the degree sign is UTF-8 C2 B0, as in the
# Corvette template's 0-30 degree x rpm grids and Exhaust Cam Mapping table.
LONG_TABLE = "\t550\t750\trpm\r\n" + "".join(
    f"{a}\t0.25\t0.5\r\n" for a in (0, 7.5, 15, 22.5, 30)) + "°" * 30
TABLES = [
    (1234, "N m\t500\t1000\trpm\r\n1st Gear\t100\t200\r\n"),
    (32451, "°\tA\tB\r\nCam\t0\t10\r\n"),
    (32797, LONG_TABLE),
]


def fixture(terminator=b"\0\0"):
    out = bytearray(htt.MAGIC)
    out += struct.pack("<IIII", 7, 0, 0, 0)
    enums = [(319, "Disabled"), (400, "Vacuum")]
    out += struct.pack("<H", len(enums))
    for pid, value in enums:
        raw = value.encode("cp1252")
        out += struct.pack("<IB", pid, len(raw)) + raw
    scalars = [(6005, 90.0, 91), (6006, 16.0, 91)]
    out += struct.pack("<H", len(scalars))
    for pid, value, code in scalars:
        out += struct.pack("<IdB", pid, value, code)
    out += struct.pack("<H", len(TABLES))
    for pid, text in TABLES:
        raw = text.encode("utf-8")
        out += struct.pack("<I", pid) + varint(len(raw)) + raw + terminator
    out += htt.TRAILER
    return bytes(out)


with tempfile.TemporaryDirectory() as td:
    root = pathlib.Path(td)
    tune = root / "synthetic.htt"
    tune.write_bytes(fixture())
    catalog = root / "names.csv"
    with catalog.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Name", "Description"])
        for i in range(7):
            w.writerow([f"Parameter {i}", f"Description {i}"])

    check("registry detects .htt", parsers.detect(tune), "hp_tuners_htt")
    check("registry sniff corroborates structure", parsers.sniff(tune), True)
    d = htt.parse(tune, catalog)
    check("format", d["format"], "HP Tuners VCM Editor template")
    check("sha256", d["sha256"], hashlib.sha256(fixture()).hexdigest())
    check("counts", d["counts"], {
        "enumerations": 2, "scalars": 2, "tables": 3, "total": 7})
    check("enum value", d["enumerations"][0], {
        "parameter_id": 319, "value": "Disabled"})
    check("scalar value", d["scalars"][1]["value"], 16.0)
    check("scalar encoding", d["scalars"][0]["encoding_code"], 91)
    check("1-byte length keeps first character", d["tables"][0]["rows"][0][0], "N m")
    check("table grid", d["tables"][0]["rows"][1], ["1st Gear", "100", "200"])
    check("table UTF-8 degree sign", d["tables"][1]["rows"][0][0], "°")
    check("2-byte length", d["tables"][2]["text_length"],
          len(LONG_TABLE.encode("utf-8")))
    check("2-byte length text intact", d["tables"][2]["text"], LONG_TABLE)
    check("all table texts intact", [t["text"] for t in d["tables"]],
          [text for _, text in TABLES])
    check("catalog deliberately unbound",
          d["parameter_catalog"]["binding_status"], "unbound")

    bad = root / "bad.htt"
    bad.write_bytes(fixture()[:-1])
    try:
        htt.parse(bad)
        raise AssertionError("bad trailer parsed")
    except ValueError as e:
        check("trailer validation", "trailer" in str(e), True)

    unterminated = root / "unterminated.htt"
    unterminated.write_bytes(fixture(terminator=b"\0\1"))
    try:
        htt.parse(unterminated)
        raise AssertionError("table without 0000 terminator parsed")
    except ValueError as e:
        check("terminator validation", "0000" in str(e), True)

    # A valid template can hold no records. check-master-dtc-list.htt is this
    # shape, which is inconclusive: the export may not have saved a value.
    def header():
        return htt.MAGIC + struct.pack("<IIII", 850, 0, 0, 0)

    def names(path, rows):
        with path.open("w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["Name", "Description"])
            w.writerows(rows)
        return path

    empty = root / "zero-records.htt"
    empty.write_bytes(header() + b"\0" * 12)
    check("zero-record size", empty.stat().st_size, 32)
    check("registry detects empty template", parsers.detect(empty), "hp_tuners_htt")
    check("sniff accepts empty template", parsers.sniff(empty), True)
    d = htt.parse(empty)
    check("no records", d["counts"]["total"], 0)
    check("standard post-table", d["post_table"],
          {"raw_hex": "000000000000", "status": "standard", "unmapped_entries": 0})
    try:
        htt.parse(empty, names(root / "one.csv", [["Master DTC List", ""]]))
        raise AssertionError("name without a record or entry parsed")
    except ValueError as e:
        check("name without a record rejected", "catalog" in str(e), True)

    # The wider C7 templates end with this form: N records against N + 1 names.
    wider = root / "wider.htt"
    wider.write_bytes(fixture()[:-len(htt.TRAILER)] + htt.POST_TABLE_ENTRY)
    rows = [[f"Parameter {i}", ""] for i in range(8)]
    d = htt.parse(wider, names(root / "wider.csv", rows))
    check("post-table raw bytes", d["post_table"]["raw_hex"], "000001003200000000000000")
    check("post-table raw trailer kept", d["trailer_hex"], "000001003200000000000000")
    check("post-table status", d["post_table"]["status"], "accepted, unmapped")
    check("post-table raw words", d["post_table"]["raw_le_words"],
          {"u16_0": 0, "u16_1": 1, "u32_2": 50, "u16_3": 0, "u16_4": 0})
    check("post-table bound to no name", d["post_table"]["associated_name"], None)
    check("post-table not a core record", d["counts"]["total"], 7)
    check("catalog keeps every name", d["parameter_catalog"]["count"], 8)
    check("catalog stays unbound", d["parameter_catalog"]["binding_status"], "unbound")
    check("no name singled out", "non_serialized" in d["parameter_catalog"], False)

    near = bytearray(htt.POST_TABLE_ENTRY)
    near[4] = 0x33
    for label, tail in (("altered", bytes(near)),
                        ("extended", htt.POST_TABLE_ENTRY + b"\0"),
                        ("short", htt.POST_TABLE_ENTRY[:-1])):
        bad = root / f"trailer-{label}.htt"
        bad.write_bytes(fixture()[:-len(htt.TRAILER)] + tail)
        try:
            htt.parse(bad)
            raise AssertionError(f"{label} trailer parsed")
        except ValueError as e:
            check(f"{label} trailer rejected", "trailer" in str(e), True)

    for label, count in (("too few names", 7), ("too many names", 9)):
        csv_rows = [[f"Parameter {i}", ""] for i in range(count)]
        try:
            htt.parse(wider, names(root / "mismatch.csv", csv_rows))
            raise AssertionError(f"{label} parsed")
        except ValueError as e:
            check(f"{label} rejected", "catalog" in str(e), True)

print(f"{ok} checks passed")
