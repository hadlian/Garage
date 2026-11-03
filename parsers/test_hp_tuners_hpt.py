#!/usr/bin/env python3
"""Self-contained tests for the conservative HP Tuners .hpt reader.

    python3 parsers/test_hp_tuners_hpt.py

The real Corvette tune stays outside the repository. The synthetic body is a
deterministic hash stream: opaque enough to exercise classification without
pretending to be a decoded calibration or copying proprietary tune bytes.
"""
import hashlib
import pathlib
import struct
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
import parsers
from parsers import hp_tuners_hpt as hpt


ok = 0


def check(label, got, want):
    global ok
    if got != want:
        raise AssertionError(f"{label}\n  got  {got!r}\n  want {want!r}")
    ok += 1


def opaque_bytes(size):
    out = bytearray()
    i = 0
    while len(out) < size:
        out.extend(hashlib.sha256(struct.pack("<I", i)).digest())
        i += 1
    return bytes(out[:size])


with tempfile.TemporaryDirectory() as td:
    root = pathlib.Path(td)
    tune = root / "synthetic.hpt"
    prefix = struct.pack("<III", 0x01010E50, 25856, 32768)
    tune.write_bytes(hpt.MAGIC + prefix + opaque_bytes(8192))

    check("registry detects .hpt", parsers.detect(tune), "hp_tuners_hpt")
    check("registry sniff corroborates magic", parsers.sniff(tune), True)
    d = parsers.parse(tune)
    check("format is explicit", d["format"], "HP Tuners VCM Editor tune")
    check("size is exact", d["size"], tune.stat().st_size)
    check("sha256 is exact", d["sha256"], hashlib.sha256(tune.read_bytes()).hexdigest())
    check("unknown prefix is preserved, not named",
          d["envelope"]["prefix_u32le_unknown"],
          [0x01010E50, 25856, 32768])
    check("opaque body is recognized",
          d["envelope"]["classification"], "opaque_high_entropy")
    check("calibration claims no values", d["calibration"]["status"], "unreadable")

    wrong = root / "wrong.hpt"
    wrong.write_bytes(b"NOPE" + prefix + opaque_bytes(32))
    check("sniff rejects wrong magic", parsers.sniff(wrong), False)
    try:
        hpt.parse(wrong)
        raise AssertionError("wrong magic parsed")
    except ValueError as e:
        check("wrong magic fails clearly", "expected b'HPT '" in str(e), True)

    short = root / "short.hpt"
    short.write_bytes(b"HPT short")
    try:
        hpt.parse(short)
        raise AssertionError("truncated file parsed")
    except ValueError as e:
        check("truncation fails clearly", "truncated" in str(e), True)

check("entropy empty case", hpt.shannon_entropy(b""), 0.0)
check("entropy constant case", hpt.shannon_entropy(b"x" * 50), 0.0)

print(f"{ok} checks passed")
