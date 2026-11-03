#!/usr/bin/env python3
"""Conservative reader for an HP Tuners VCM Editor ``.hpt`` tune file.

The file is an opaque vendor container. The one sample currently available
has a four-byte ``HPT `` signature followed by a body whose entropy is
indistinguishable from encrypted or well-compressed data. This module reports
facts that can be established without VCM Editor; it does not invent names or
values for calibration data it cannot decode.
"""
from __future__ import annotations

import collections
import hashlib
import json
import math
import pathlib
import struct


MAGIC = b"HPT "
PREFIX_SIZE = 12


def shannon_entropy(data):
    """Return Shannon entropy in bits per byte (0.0 for an empty buffer)."""
    if not data:
        return 0.0
    counts = collections.Counter(data)
    total = len(data)
    return -sum((n / total) * math.log2(n / total)
                for n in counts.values())


def parse(path):
    """Describe the readable envelope of an HP Tuners ``.hpt`` file.

    Calibration values are deliberately not returned: no field beyond the
    magic has yet been mapped, and the body is opaque high-entropy data.
    """
    path = pathlib.Path(path)
    data = path.read_bytes()
    minimum = len(MAGIC) + PREFIX_SIZE
    if len(data) < minimum:
        raise ValueError(
            f"truncated HP Tuners file: {len(data)} bytes, need at least {minimum}")
    if data[:len(MAGIC)] != MAGIC:
        raise ValueError(
            f"not an HP Tuners .hpt file: expected {MAGIC!r}, "
            f"found {data[:len(MAGIC)]!r}")

    body = data[len(MAGIC):]
    prefix = body[:PREFIX_SIZE]
    ent = shannon_entropy(body)
    distinct = len(set(body))
    high_entropy = ent >= 7.5 and distinct >= 240

    return {
        "format": "HP Tuners VCM Editor tune",
        "file": path.name,
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "magic": MAGIC.decode("ascii"),
        "envelope": {
            "offset": len(MAGIC),
            "size": len(body),
            "prefix_hex": prefix.hex(),
            # Names would be guesses. Preserve the words only so controlled
            # comparisons can reveal which change and which stay fixed.
            "prefix_u32le_unknown": list(struct.unpack("<III", prefix)),
            "entropy_bits_per_byte": round(ent, 6),
            "distinct_byte_values": distinct,
            "zero_byte_fraction": round(body.count(0) / len(body), 8),
            "classification": (
                "opaque_high_entropy" if high_entropy else "opaque_unmapped"),
        },
        "calibration": {
            "status": "unreadable",
            "reason": (
                "No calibration field has been mapped. The bytes after the "
                "HPT signature are an opaque, high-entropy vendor envelope; "
                "use VCM Editor exports or controlled file comparisons before "
                "assigning any meaning to offsets."
            ),
        },
    }


def main(argv=None):
    import argparse

    ap = argparse.ArgumentParser(description="Describe an HP Tuners .hpt envelope")
    ap.add_argument("file", type=pathlib.Path)
    args = ap.parse_args(argv)
    print(json.dumps(parse(args.file), indent=2))


if __name__ == "__main__":
    main()
