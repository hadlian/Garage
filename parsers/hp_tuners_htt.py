#!/usr/bin/env python3
"""Reader for HP Tuners VCM Editor tune templates (``.htt``).

Unlike a saved ``.hpt`` tune, an ``.htt`` template is not an opaque encrypted
envelope.  VCM Editor writes three counted sections: enumerated selections,
scalar values, and tables exported as tab-separated text.  Each table's text
is UTF-8 behind a 7-bit variable-length byte count (the .NET string layout)
and is followed by two zero bytes.  Parameter IDs are
stored with every value.  VCM Editor's separate "Export Parameter Names and
Descriptions" CSV does *not* contain those IDs, so it is returned as an
unbound catalog instead of being joined positionally and presented as fact.
An exact post-table form is accepted but left unmapped: it is reported raw and
tied to no name.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import pathlib
import struct


MAGIC = b"HPT "
HEADER_SIZE = 20
TRAILER = b"\0" * 6
# Seen on both wider C7 templates, which hold 100 core records against 101
# catalog names. Accepted exactly and left unmapped; anything else is rejected.
POST_TABLE_ENTRY = bytes.fromhex("000001003200000000000000")
TRAILERS = (TRAILER, POST_TABLE_ENTRY)


class _Reader:
    def __init__(self, data):
        self.data = data
        self.offset = 0

    def need(self, size, what):
        if self.offset + size > len(self.data):
            raise ValueError(
                f"truncated HP Tuners template while reading {what} at "
                f"0x{self.offset:x}")

    def take(self, size, what):
        self.need(size, what)
        result = self.data[self.offset:self.offset + size]
        self.offset += size
        return result

    def u8(self, what):
        return self.take(1, what)[0]

    def u16(self, what):
        return struct.unpack("<H", self.take(2, what))[0]

    def u32(self, what):
        return struct.unpack("<I", self.take(4, what))[0]

    def f64(self, what):
        return struct.unpack("<d", self.take(8, what))[0]

    def varint(self, what):
        """7 bits per byte, low bits first; a set high bit means another byte."""
        value = shift = 0
        while True:
            byte = self.u8(what)
            value |= (byte & 0x7F) << shift
            if byte < 0x80:
                return value
            shift += 7
            if shift > 28:
                raise ValueError(f"over-long {what} at 0x{self.offset:x}")


def _catalog(path):
    """Read VCM Editor's names/descriptions CSV without inventing ID links."""
    if path is None:
        return None
    path = pathlib.Path(path)
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != ["Name", "Description"]:
            raise ValueError(
                "HP Tuners parameter catalog must have Name and Description columns")
        rows = [
            {"name": row["Name"], "description": row["Description"]}
            for row in reader
        ]
    return {
        "file": path.name,
        "count": len(rows),
        "binding_status": "unbound",
        "reason": (
            "VCM Editor's CSV omits parameter IDs. Its rows are preserved, "
            "but are not positionally joined to binary records."),
        "parameters": rows,
    }


def _post_table(trailer):
    """Report the bytes after the tables without assigning them a meaning."""
    if trailer == TRAILER:
        return {"raw_hex": trailer.hex(), "status": "standard", "unmapped_entries": 0}
    return {
        "raw_hex": trailer.hex(),
        "status": "accepted, unmapped",
        "unmapped_entries": 1,
        "raw_le_words": dict(zip(
            ("u16_0", "u16_1", "u32_2", "u16_3", "u16_4"),
            struct.unpack("<HHIHH", trailer))),
        "associated_name": None,
    }


def _table_rows(text):
    return list(csv.reader(io.StringIO(text), dialect="excel-tab"))


def parse(path, names_csv=None):
    """Decode an HP Tuners ``.htt`` template.

    ``names_csv`` may point at VCM Editor's separate parameter-name export.
    The catalog is useful to search, but VCM Editor does not put IDs in it and
    therefore the parser deliberately does not bind its rows to records.
    """
    path = pathlib.Path(path)
    data = path.read_bytes()
    if len(data) < HEADER_SIZE + 2:
        raise ValueError("truncated HP Tuners template header")
    if data[:4] != MAGIC:
        raise ValueError(
            f"not an HP Tuners template: expected {MAGIC!r}, found {data[:4]!r}")

    header_unknown = list(struct.unpack_from("<IIII", data, 4))
    r = _Reader(data)
    r.offset = HEADER_SIZE

    enum_count = r.u16("enumeration count")
    enumerations = []
    for index in range(enum_count):
        parameter_id = r.u32(f"enumeration {index} ID")
        size = r.u8(f"enumeration {index} text length")
        raw = r.take(size, f"enumeration {index} text")
        enumerations.append({
            "parameter_id": parameter_id,
            "value": raw.decode("cp1252"),
        })

    scalar_count = r.u16("scalar count")
    scalars = []
    for index in range(scalar_count):
        scalars.append({
            "parameter_id": r.u32(f"scalar {index} ID"),
            "value": r.f64(f"scalar {index} value"),
            "encoding_code": r.u8(f"scalar {index} encoding code"),
        })

    table_count = r.u16("table count")
    tables = []
    for index in range(table_count):
        start = r.offset
        parameter_id = r.u32(f"table {index} ID")
        length = r.varint(f"table {index} text length")
        text = r.take(length, f"table {index} text").decode("utf-8")
        if r.take(2, f"table {index} terminator") != b"\0\0":
            raise ValueError(
                f"table {index} (parameter {parameter_id}) text is not followed "
                f"by 0000 at 0x{r.offset - 2:x}")
        tables.append({
            "parameter_id": parameter_id,
            "text_length": length,
            "text": text,
            "rows": _table_rows(text),
            "file_offset": start,
        })

    trailer = data[r.offset:]
    if trailer not in TRAILERS:
        raise ValueError(
            f"unexpected HP Tuners template trailer at 0x{r.offset:x}: "
            f"{trailer.hex()}")

    total = enum_count + scalar_count + table_count
    post_table = _post_table(trailer)
    unmapped = post_table["unmapped_entries"]
    catalog = _catalog(names_csv)
    if catalog is not None and catalog["count"] != total + unmapped:
        raise ValueError(
            f"parameter catalog has {catalog['count']} rows, template has {total} "
            f"records and {unmapped} unmapped post-table entries")

    return {
        "format": "HP Tuners VCM Editor template",
        "file": path.name,
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "magic": MAGIC.decode("ascii"),
        "header_u32le_unknown": header_unknown,
        "counts": {
            "enumerations": enum_count,
            "scalars": scalar_count,
            "tables": table_count,
            "total": total,
        },
        "enumerations": enumerations,
        "scalars": scalars,
        "tables": tables,
        "trailer_hex": trailer.hex(),
        "post_table": post_table,
        "parameter_catalog": catalog,
    }


def main(argv=None):
    import argparse

    ap = argparse.ArgumentParser(description="Decode an HP Tuners .htt template")
    ap.add_argument("file", type=pathlib.Path)
    ap.add_argument("--names-csv", type=pathlib.Path)
    args = ap.parse_args(argv)
    print(json.dumps(parse(args.file, args.names_csv), indent=2))


if __name__ == "__main__":
    main()
