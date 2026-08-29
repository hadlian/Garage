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
import hashlib, lzma, pathlib, struct, sys, zlib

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

# ------------------------------------------------------ five-byte typed leaves
# The package states numbers as one tag byte and a u32 little-endian. Two
# anchors settled that on the M150 sample and they are what these guard: a
# version that reads back as 01.06.0552, and a serial that reads back as the
# one cars/m3/docs/03 records. Read big-endian, 552 becomes 671,088,640.
check("a five-byte leaf is tag + u32 little-endian",
      m1pkg.tagged_u32(b"\x02\x28\x02\x00\x00"), {"tag": 2, "value": 552})
check("the serial decodes the same way",
      m1pkg.tagged_u32(b"\x02\x1f\x64\x00\x00"), {"tag": 2, "value": 25631})
check("a tag of zero is reported, not assumed away",
      m1pkg.tagged_u32(b"\x00\x05\x00\x00\x00"), {"tag": 0, "value": 5})
check("anything but five bytes is not one", m1pkg.tagged_u32(b"\x02\x28\x02\x00"), None)
check("and neither is text", m1pkg.tagged_u32("01.06.0552"), None)

numeric = container(
    container(string("Summary.Firmware Version"), string("01.06.0552")),
    container(string("version.major"), rec(1, 1, 8, b"\x02\x01\x00\x00\x00")),
    container(string("version.minor"), rec(1, 1, 8, b"\x02\x06\x00\x00\x00")),
    container(string("version.build"), rec(1, 1, 8, b"\x02\x28\x02\x00\x00")),
    container(string("device.serialnum"), rec(1, 1, 8, b"\x02\x1f\x64\x00\x00")),
)
nums = m1pkg.numeric_properties(numeric)
check("the three version leaves rebuild the version string",
      "{major:02d}.{minor:02d}.{build:04d}".format(
          **{k.split(".")[1]: v["value"] for k, v in nums.items()
             if k.startswith("version.")}),
      "01.06.0552")
check("and the serial is read out of the same tree",
      nums["device.serialnum"]["value"], 25631)
check("text properties are not mistaken for numbers",
      "Summary.Firmware Version" in nums, False)

fd, path = tempfile.mkstemp(suffix=".m1pkg-archive")
os.close(fd)
try:
    pathlib.Path(path).write_bytes(archive(numeric))
    check("describe reports the serial the package claims",
          m1pkg.describe(path)["serial"], 25631)
finally:
    os.unlink(path)

check("a tree with no five-byte leaves yields no numbers, not a guess",
      m1pkg.numeric_properties(container(container(string("a"), string("b")))), {})

# ------------------------------------------------------------ payload naming
# The bug this guards: the 324,722-byte stream is a record tree carrying a
# 6,493-byte <Objs> document 318,036 bytes in, with more records after it.
# Slicing from '<?xml' to the end of the buffer called the whole tree an Objs
# stream and overstated the document fiftyfold.
OBJS = b'<?xml version="1.0"?>\n<Objs><Table Name="A"/></Objs>'
trailing = container(container(string("Summary.VehicleId"), string("T1")))
buried = b"\x00" * 5000 + OBJS + trailing

check("a document is sliced at its root close-tag, not at end of buffer",
      m1pkg.xml_from_payload(buried), OBJS)
check("a document that starts at the front is returned whole",
      m1pkg.xml_from_payload(OBJS), OBJS)
check("ASAP2 has no XML declaration and is found by its version line",
      m1pkg.xml_from_payload(b"Mo\x00\x00ASAP2_VERSION 1 51\r\n/begin PROJECT"),
      b"ASAP2_VERSION 1 51\r\n/begin PROJECT")
check("a payload with no document yields none", m1pkg.xml_from_payload(b"\x00\x01\x02"), b"")

check("a buried Objs document makes the payload a summary tree, not an Objs stream",
      m1pkg.classify_payload(buried)["kind"], "summary_tree")
check("and its document length is the document, not the payload",
      m1pkg.classify_payload(buried)["document"], len(OBJS))
check("an Objs document at the front is an Objs stream",
      m1pkg.classify_payload(OBJS)["kind"], "objs")
check("TuneConfig is named from its root element",
      m1pkg.classify_payload(b'<?xml version="1.0"?><TuneConfig FileVersion="104">'
                             b"</TuneConfig>")["kind"], "tune_config")
check("so is Workbooks",
      m1pkg.classify_payload(b'<?xml version="1.0"?><Workbooks></Workbooks>')["kind"],
      "workbooks")
check("ASAP2 is named from its version line",
      m1pkg.classify_payload(b"ASAP2_VERSION 1 51\r\n")["kind"], "asap2")
check("and a payload with nothing readable is not guessed at",
      m1pkg.classify_payload(b"\xfd\x37\x7a\x58")["kind"], "unknown")

# --------------------------------------------------- the TuneConfig dictionary
# The regression this exists for: the element counts in formats/m1pkg_map.json
# were taken by counting tags, so every element with a closing tag was counted
# twice. Value read 13,328 against a true 13,661 and IOResourceValueInput read
# 1,676 against a true 838 - exactly double. Here Value appears four times,
# two of them self-closing, and IOResourceValueInput twice.
TC = (b'<?xml version="1.0"?>'
      b'<TuneConfig FileVersion="104" Locale="English_Australia.1252">'
      b'<Project Name="GPRP Pro"/>'
      b'<BuiltIn.IOResourceValueInput>'
      b'<Properties IOResourceNameItem="Airbox.Pressure.Sensor Resource.Value">'
      b'<Value Type="Resource"><Address Base="0" Offset="0x9F00"/></Value>'
      b"</Properties></BuiltIn.IOResourceValueInput>"
      b'<BuiltIn.IOResourceValueInput>'
      b'<Properties IOResourceNameItem="Fuel.Pump.Output Resource">'
      b'<Value Type="Resource"/>'
      b"</Properties></BuiltIn.IOResourceValueInput>"
      b'<BuiltIn.Table Name="Translation">'
      b'<Properties ItemValue="Engine.Efficiency.Main">'
      b'<Body MaxSites="400"><Value Type="Table" Unit="%">'
      b'<Address Base="0" Offset="0xB0D0"/></Value></Body>'
      b'<X ItemInput="Engine.Speed"><Value Type="Axis" Unit="rpm"/></X>'
      b"</Properties></BuiltIn.Table>"
      b'<BuiltIn.CalibrationTable Name="Translation">'
      b'<Properties ItemValue="Fuel.Injector.Dead Time"><Body/></Properties>'
      b"</BuiltIn.CalibrationTable>"
      b"</TuneConfig>")
tc = m1pkg.parse_tune_config_xml(TC)
check("elements are counted once, not once per tag", tc["counts"]["Value"], 4)
check("and so are the ones that always close",
      tc["counts"]["BuiltIn.IOResourceValueInput"], 2)
check("self-closing Address elements are counted", tc["counts"]["Address"], 2)
check("tables and calibration tables are both collected", len(tc["tables"]), 2)
check("the identity comes off the root", tc["identity"]["file_version"], "104")
check("io resources agree with the regex reader, .Value dropped",
      tc["io_resources"],
      ["Airbox.Pressure.Sensor Resource", "Fuel.Pump.Output Resource"])

table = tc["tables"][0]
check("a table is named by its path, not its local name",
      table["path"], "Engine.Efficiency.Main")
check("its axes survive the iterparse clear",
      [a["role"] for a in table["axes"]], ["body", "x"])
check("an axis carries the address its values live at",
      table["axes"][0]["address"], {"base": 0, "offset": 0xB0D0})
check("and the x axis knows what feeds it",
      table["axes"][1]["input"], "Engine.Speed")
check("a payload still parses when handed in whole, wrapper and all",
      m1pkg.parse_tune_config_xml(b"Mo\x00\x00\x02\x01" + TC)["counts"]["Value"], 4)

# ------------------------------------------------------- the encrypted section
# Three siblings, not one high-entropy span. The label is a leaf; the container
# above it also holds ':Encrypt' in its concatenated children, so a walk that
# does not recurse first fingerprints the wrong record.
CIPHER = bytes((i * 37 + 11) % 256 for i in range(256))
enc = container(
    rec(0, 3, 4, b"GPRP Pro (M150).M1.Package.July 2022:Encrypt"),
    rec(0, 1, 5, b"\x30\x81\xde\x06\x06\x28\xcf\x06\x03\x00\x37"),
    rec(0, 1, 6, CIPHER),
)
fp = m1pkg.encrypt_fingerprint(enc)
check("the label is found, and it is the leaf not its parent",
      fp["label"], "GPRP Pro (M150).M1.Package.July 2022:Encrypt")
check("the ciphertext is the second sibling after it", fp["ciphertext_len"], len(CIPHER))
check("and it is hashed, not read",
      fp["ciphertext_sha256"], hashlib.sha256(CIPHER).hexdigest())
check("the envelope is recognised as DER", fp["envelope_is_der"], True)
check("nothing follows the ciphertext", fp["following"], 2)
check("a tree with no encrypted section reports none",
      m1pkg.encrypt_fingerprint(container(container(string("a"), string("b")))), None)

check("entropy of a single repeated byte is zero", m1pkg.entropy_bits(b"\x00" * 64), 0.0)
check("entropy of every byte once is eight",
      round(m1pkg.entropy_bits(bytes(range(256))), 6), 8.0)
check("entropy of nothing is zero, not a division by zero",
      m1pkg.entropy_bits(b""), 0.0)


print(f"{ok} checks passed")
