#!/usr/bin/env python3
"""Tests for the M1 package reader.

    python3 parsers/test_m1pkg.py

Self-contained: it builds packages rather than reading one. When this suite
was written the only sample to hand ("FRANK M3 S54") had not been established
as this car and so was deliberately not committed; it since has been — it is
the M3's ECU device in cars/m3/car.json, origin parsed. The tests still build
their own packages on purpose: they exercise the container format, which is
car-agnostic, and a synthetic package can hold exactly the edge the check
needs where a real export holds whatever it happens to hold.

No framework. Failures raise.
"""
import lzma, pathlib, struct, sys, zlib

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
from parsers import motec_m1pkg as m1pkg

ok = 0


def check(label, got, want):
    global ok
    if got != want:
        raise AssertionError(f"{label}\n  got  {got!r}\n  want {want!r}")
    ok += 1


def rec(typ, sub, x, payload):
    """One tree record, padded to the 4-byte alignment the format uses."""
    body = struct.pack(">2sHBBHI", b"Mo", 0, typ, sub, x, len(payload)) + payload
    return body + b"\x00" * ((-len(body)) & 3)


def string(s, x=0):
    return rec(0, 1, x, s.encode())


def container(*children, x=10):
    return rec(1, 0, x, b"".join(children))


def archive(tree):
    """Wrap a tree the way a .m1pkg-archive does."""
    comp = zlib.compress(tree)
    tail = struct.pack(">I", len(tree)) + comp
    return (bytes.fromhex("ffff0000") + b"Mo" + struct.pack(">H", 30)
            + bytes([1]) + (20).to_bytes(3, "big")
            + struct.pack(">I", len(tail)) + tail)


# ------------------------------------------------------------------ containers
tree = container(
    container(string("description"), string("A Car")),
    container(string("Summary.Hardware"), string("M150")),
)
check("a bare tree needs no unwrapping", m1pkg.unwrap(tree), tree)
check("an archive unwraps to its tree", m1pkg.unwrap(archive(tree)), tree)

try:
    m1pkg.unwrap(b"not a package at all")
    raise AssertionError("garbage should not parse")
except ValueError:
    ok += 1

# a declared size that disagrees with reality must fail loudly, not silently
bad = bytearray(archive(tree))
struct.pack_into(">I", bad, 16, len(tree) + 99)
try:
    m1pkg.unwrap(bytes(bad))
    raise AssertionError("a wrong uncompressed size should raise")
except ValueError:
    ok += 1

# ----------------------------------------------------------------- properties
props = m1pkg.properties(tree)
check("named properties are found", props.get("description"), "A Car")
check("Summary fields are found", props.get("Summary.Hardware"), "M150")

# The bug this guards. An embedded package is type 0/1 like a string, and is
# told apart only by x: x=0 is text, x=7 is a blob whose content is a tree of
# its own. Reading it as a string loses every property inside it.
inner = container(container(string("Summary.Firmware"), string("GPRP Pro")))
outer = container(container(string("name"), string("embedded.m1pkg")),
                  string(inner.decode("latin1"), x=7))
props = m1pkg.properties(outer)
check("the embedded package is not mistaken for text",
      props.get("Summary.Firmware"), "GPRP Pro")
check("and its own wrapper property still reads",
      props.get("name"), "embedded.m1pkg")

check("x=0 is text", m1pkg.is_string({"type": 0, "sub": 1, "x": 0}), True)
check("x=7 is not", m1pkg.is_string({"type": 0, "sub": 1, "x": 7}), False)

# ---------------------------------------------------------------- walk safety
# A length running past the end must stop the walk, not read adjacent memory.
truncated = container(string("description"), string("A Car"))[:-6]
check("a truncated record stops the walk rather than guessing",
      list(m1pkg.records(truncated, 0, len(truncated)))[1:], [])

check("an empty buffer yields nothing", list(m1pkg.records(b"", 0, 0)), [])

# --------------------------------------------------------------- describe()
import tempfile, os
fd, path = tempfile.mkstemp(suffix=".m1pkg-archive")
os.close(fd)
try:
    full = container(
        container(string("description"), string("GPRP Pro (M150) T1")),
        container(string("name"), string("abc.m1pkg")),
        container(string("Summary.Hardware"), string("M150")),
        container(string("Summary.Firmware Version"), string("01.06.0552")),
    )
    pathlib.Path(path).write_bytes(archive(full))
    d = m1pkg.describe(path)
    check("describe reports the description", d["description"], "GPRP Pro (M150) T1")
    check("describe reports the embedded name", d["embedded"], "abc.m1pkg")
    check("describe strips the Summary prefix",
          d["summary"], {"Hardware": "M150", "Firmware Version": "01.06.0552"})
    check("describe reports the uncompressed size", d["uncompressed"], len(full))
finally:
    os.unlink(path)

# ------------------------------------------------- XZ payloads and resources
# The package's real content sits behind XZ, and a scan that only knows about
# zlib reads the file as nearly empty. That mistake was made once; these fail
# if the extraction ever silently returns nothing again.
TUNE = (b'<?xml version="1.0"?>' + chr(10).encode() + b'<TuneConfig FileVersion="104">'
        b'<Properties IOResourceNameItem="Airbox.Pressure.Sensor Resource"/>'
        b'<Properties IOResourceNameItem="Fuel.Pump.Output Resource.Value"/>'
        b'<Properties IOResourceNameItem="Airbox.Pressure.Sensor Resource"/>'
        b'</TuneConfig>')
pkg = container(string("description"), string("A Car")) + lzma.compress(TUNE)

check("XZ payloads are found", [len(b) for b in m1pkg.payloads(pkg)], [len(TUNE)])
check("the TuneConfig payload is picked out", m1pkg.tune_config(pkg)[:21],
      b'<?xml version="1.0"?>')
check("a package with no XZ yields none", m1pkg.payloads(container(string("a", 0))), [])
check("io_resources are de-duplicated and sorted, with .Value dropped",
      m1pkg.io_resources(pkg),
      ["Airbox.Pressure.Sensor Resource", "Fuel.Pump.Output Resource"])

# a corrupt stream must be skipped, not crash the walk
broken = container(string("x")) + m1pkg.XZ_MAGIC + b"not really xz"
check("a corrupt XZ stream is skipped", m1pkg.payloads(broken), [])

print(f"{ok} checks passed")
