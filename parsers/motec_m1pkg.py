#!/usr/bin/env python3
"""Read a MoTeC M1 package — .m1pkg and the zlib-wrapped .m1pkg-archive.

    python3 parsers/motec_m1pkg.py <file.m1pkg-archive|file.m1pkg>
    python3 parsers/motec_m1pkg.py <file> --json
    python3 parsers/motec_m1pkg.py <file> --tree 3
    python3 parsers/motec_m1pkg.py <file> --resources   # the IO parameter list
    python3 parsers/motec_m1pkg.py <file> --payloads    # what each XZ stream is
    python3 parsers/motec_m1pkg.py <file> --tables      # the firmware table dictionary
    python3 parsers/motec_m1pkg.py <file> --fingerprint # the encrypted calibration

What this gets you, and what it does not.

A .m1pkg is FIRMWARE — the parameter dictionary and the memory map, not the
values. It does NOT contain the Input/Output resource assignments that
cars/m3/ecu/resources.json is waiting for, and the reason is
sharper than "the names are not in it": the names ARE in it. Four XZ streams are
embedded in the tree, and the largest decompresses to 15.7 MB of <TuneConfig>
XML declaring 333 IO resource parameters, 9,228 addresses and 13,661 typed
values — with not one literal value among them. Every parameter states where its
value lives; what is stored there is the calibration, and that is in the ECU.

This reader walks the outer tree for the package identity, and decompresses the
XZ payloads. `payloads()` returns all four and `classify_payload()` names each
from its document rather than its size: a summary_tree, an ASAP2 dump, the M1
Tune workbook layout, and the 15.7 MB TuneConfig. `tune_config()` picks out the
last of those; `io_resources()` parses the 333 parameter names out of it, which
is how formats/m1_io_resources.json was generated (`--resources`), and
`parse_tune_config_xml()` walks the same document for the 783 table definitions
and the element counts the format map quotes.

The package also states its own ECU serial. `numeric_properties()` decodes the
5-byte leaves — device.serialnum reads 25631 on this sample — which is the
cheapest provenance test there is: an archive naming a different serial is not
this ECU. Necessary, not sufficient; `encrypt_fingerprint()` hashes the
encrypted calibration for the rest of that question. See formats/m1pkg_map.json.

So this parser is here for what it does give — which package a car is running,
by name, version and firmware identity — and because the container format is
knowledge worth keeping. It is keyed to the FORMAT, not to a car: any M1 package
from any car reads with it.

Format, validated against two independent samples (see formats/m1pkg_map.json):

  .m1pkg-archive   20-byte header, then a zlib stream
      +0x00  u32   ff ff 00 00      magic
      +0x04  2      "Mo"
      +0x06  u16   30               format version
      +0x08  u8    1
      +0x09  u24   20               header length — where the zlib begins
      +0x0C  u32   bytes from +0x10 to EOF
      +0x10  u32   uncompressed size
      +0x14  ...   zlib

  .m1pkg           the same tree, not compressed

  tree record      "Mo" + u16(0) + u8 type + u8 subtype + u16 + u32 length,
                   payload 4-byte aligned. type 1 is a container whose payload
                   is more records; type 0 subtype 1 is a string. A container
                   holding [string, value] is a named property, which is how the
                   Summary.* identity fields are stored.
"""
import argparse, hashlib, io, json, lzma, math, pathlib, re, struct, sys, zlib
import xml.etree.ElementTree as ET

MAGIC = bytes.fromhex("ffff0000")
HDR = 12                       # size of a tree record header


def unwrap(data):
    """Return the uncompressed tree for either container. Raises on neither."""
    if data[:4] == MAGIC and data[4:6] == b"Mo":
        start = int.from_bytes(data[9:12], "big")
        want = struct.unpack_from(">I", data, 16)[0]
        raw = zlib.decompress(data[start:])
        if len(raw) != want:
            raise ValueError(f"declared {want} bytes uncompressed, got {len(raw)}")
        return raw
    if data[:2] == b"Mo":
        return data
    raise ValueError("not an M1 package: no ffff0000+Mo header and no leading Mo")


def records(buf, off, end):
    """Walk sibling records. Stops rather than guessing when sync is lost."""
    while off + HDR <= end:
        if buf[off:off + 2] != b"Mo":
            return
        typ, sub = buf[off + 4], buf[off + 5]
        x = struct.unpack_from(">H", buf, off + 6)[0]
        ln = struct.unpack_from(">I", buf, off + 8)[0]
        body = off + HDR
        if body + ln > end:
            return
        yield {"off": off, "type": typ, "sub": sub, "x": x, "len": ln,
               "body": body}
        off = body + ln
        off += (-off) & 3                       # payload is 4-byte aligned


def is_container(buf, r):
    """Anything whose payload is itself a record stream.

    Not keyed on `type`: the embedded .m1pkg is stored as a leaf blob
    (type 0/1, x=7) whose content is a complete tree of its own, and that is
    where every Summary.* identity field lives. Keying on the payload rather
    than the tag is what reaches them.
    """
    return r["len"] > HDR and buf[r["body"]:r["body"] + 2] == b"Mo"


def is_string(r):
    """type 0/1 with x=0. x is the encoding tag, and it matters: the same
    type/subtype with x=7 is a binary blob, not text."""
    return r["type"] == 0 and r["sub"] == 1 and r["x"] == 0


def text(buf, r):
    return buf[r["body"]:r["body"] + r["len"]].decode("latin1").rstrip("\x00")


def properties(buf, off=0, end=None, depth=0, maxdepth=12, out=None):
    """Every [string, value] pair in the tree, as {name: value}.

    A value that is itself a string is returned as text; anything else is
    returned as its raw bytes, because guessing at a numeric encoding from one
    sample is how the aux-output table got read wrong on the other car.
    """
    if out is None:
        out = {}
    end = len(buf) if end is None else end
    kids = list(records(buf, off, end))
    if len(kids) == 2 and is_string(kids[0]):
        name = text(buf, kids[0])
        val = kids[1]
        out.setdefault(name, text(buf, val) if is_string(val)
                       else buf[val["body"]:val["body"] + val["len"]])
    for r in kids:
        if is_container(buf, r) and depth < maxdepth:
            properties(buf, r["body"], r["body"] + r["len"], depth + 1,
                       maxdepth, out)
    return out


def tagged_u32(payload):
    """A 5-byte leaf: one tag byte, then a u32 little-endian.

    Two anchors on the M150 sample settle this, and they are independent of one
    another: version.major / version.minor / version.build decode to 1 / 6 /
    552 against the package's own string identity 01.06.0552, and
    device.serialnum decodes to 25631 against the ECU serial already recorded
    in cars/m3/docs/03. Neither could come out right by accident, which is what
    the open question against these bytes was waiting for.

    The tag reads 0x02 on almost every five-byte leaf and 0x00 on two of them
    (device.boardtype, and a nested `version`). What it distinguishes is not
    claimed — one sample does not anchor it, and guessing at a numeric encoding
    from one sample is how the aux-output table got read wrong on the other car.
    """
    if not isinstance(payload, (bytes, bytearray)) or len(payload) != 5:
        return None
    return {"tag": payload[0], "value": int.from_bytes(payload[1:5], "little")}


def numeric_properties(buf):
    """The named 5-byte leaves of a tree, decoded. {name: {tag, value}}.

    properties() returns anything that is not text as raw bytes on purpose;
    this is the one encoding that has been anchored, so it is the one that gets
    decoded here rather than there.
    """
    out = {}
    for name, value in properties(buf).items():
        decoded = tagged_u32(value)
        if decoded:
            out[name] = decoded
    return out


XZ_MAGIC = bytes([0xFD]) + b"7zXZ" + bytes([0x00])


def payloads(data):
    """Every XZ stream embedded in the tree, largest last.

    Most of a package is in here — 68% of the M150 sample — and a scan of the
    outer tree alone reads as nearly empty. That mistake has been made in this
    repo once already; see formats/m1pkg_map.json.
    """
    out = []
    for mm in re.finditer(re.escape(XZ_MAGIC), data):
        try:
            out.append(lzma.LZMADecompressor().decompress(data[mm.start():]))
        except lzma.LZMAError:
            pass
    return sorted(out, key=len)


_XML_ROOT_END = (b"</TuneConfig>", b"</Workbooks>", b"</Objs>")
_DOCUMENT_HEAD = 4096      # a document starting further in than this is a passenger


def xml_from_payload(blob):
    """The XML (or ASAP2) document inside a payload, without trailing records.

    A payload is a Mo record wrapping its document, so the text usually starts
    a few bytes in. Not always: in the 324,722-byte stream the <Objs> document
    begins at offset 318,036 and 193 bytes of further records follow </Objs>.
    Returning blob[i:] read that whole tree as an Objs stream and overstated
    the document fiftyfold. Slice to the root close-tag instead.
    """
    i = blob.find(b"<?xml")
    if i >= 0:
        for root in _XML_ROOT_END:
            j = blob.find(root, i)
            if j >= 0:
                return blob[i:j + len(root)]
        return blob[i:]
    i = blob.find(b"ASAP2_VERSION")
    return blob[i:] if i >= 0 else b""


def classify_payload(blob):
    """Name one XZ payload from its document, not from its size."""
    xml_off = blob.find(b"<?xml")
    doc = xml_from_payload(blob)
    head = doc[:4000]
    if xml_off >= _DOCUMENT_HEAD and b"<Objs" in head:
        # The <Objs> document is the passenger here, 6,493 bytes of it. What
        # carries it is a record tree of Summary.* properties and the release
        # notes, and after the document come Summary.Published,
        # device.serialnum and Summary.VehicleId. Naming the payload for its
        # document would describe 2% of it.
        kind = "summary_tree"
    elif b"<TuneConfig" in head:
        kind = "tune_config"
    elif b"<Workbooks" in head:
        kind = "workbooks"
    elif b"<Objs" in head:
        kind = "objs"
    elif b"ASAP2_VERSION" in head[:80]:
        kind = "asap2"
    else:
        kind = "xml_unknown" if doc else "unknown"
    return {"kind": kind, "size": len(blob), "document": len(doc),
            "xml_off": xml_off if xml_off >= 0 else None,
            "head": doc[:80].decode("latin1", "replace")}


def named_payloads(data):
    """Every XZ stream, named. payloads() order, so largest last."""
    return [classify_payload(b) for b in payloads(data)]


def tune_config(data):
    """The TuneConfig payload: XML declaring every parameter the firmware has.

    A dictionary and a memory map, not a tune. Each parameter states its type
    and the address its value lives at; the values themselves are calibration
    and are not readable here.
    """
    for blob in reversed(payloads(data)):
        if b"<TuneConfig" in blob[:4096]:
            return blob
    return b""


def io_resources(data):
    """Every IO resource parameter this firmware exposes, sorted.

    These are the assignable functions — the side of the reconciliation that
    says WHAT wants a pin. The other side, which physical pin each one is bound
    to, is the calibration and has to come off the ECU.

    A trailing '.Value' is the leaf node of a Resource parameter and is dropped,
    so the names match what M1 Tune displays. On the M150 sample that maps 333
    raw references onto 333 distinct names with no collisions.
    """
    tc = tune_config(data)
    names = {m.group(1).decode() for m in re.finditer(rb'IOResourceNameItem="([^"]+)"', tc)}
    return sorted(re.sub(r"[.]Value$", "", n) for n in names)


def _address(elem):
    a = elem.find("Address") if elem is not None else None
    if a is None:
        return None
    off = a.get("Offset")
    return {"base": int(a.get("Base", "0"), 0),
            "offset": int(off, 0) if off else None}


def _axis(elem, role):
    """One axis of a table: its type, its unit, and where its values live."""
    if elem is None:
        return None
    val = elem.find("Value")
    return {"role": role,
            "type": val.get("Type") if val is not None else None,
            "unit": val.get("Unit") if val is not None else None,
            "max_sites": int(elem.get("MaxSites")) if elem.get("MaxSites") else None,
            "input": elem.get("ItemInput"),
            "output": elem.get("ItemOutput"),
            "address": _address(val) if val is not None else None}


def _table(elem, kind):
    props = elem.find("Properties")
    axes = []
    if props is not None:
        axes.append(_axis(props.find("Body"), "body"))
        for tag, role in (("X", "x"), ("Y", "y"), ("Z", "z")):
            axes.append(_axis(props.find(tag), role))
    return {"kind": kind,
            "name": elem.get("Name"),
            # The local Name is often just 'Translation'; the fully qualified
            # path is the parent Properties' ItemValue.
            "path": props.get("ItemValue") if props is not None else None,
            "axes": [a for a in axes if a]}


def parse_tune_config_xml(xml_bytes):
    """The firmware dictionary: identity, element counts, IO names, tables.

    This is the evidence behind the numbers formats/m1pkg_map.json quotes, and
    it lives here rather than only in the map because a count nobody can re-run
    is a count that goes on being printed after it stops being true. Two of
    them did exactly that: <Value> was recorded as 13,328 where the document
    holds 13,661, and BuiltIn.IOResourceValueInput as 1,676 where it holds 838
    — the opening and closing tag of each element counted as two.

    Not one Value element carries a literal. Each states a Type, a Unit, an
    EnumID and an Address, and the Address is where the ECU keeps the
    calibration, not the calibration.
    """
    # tune_config() hands back the whole payload, Mo wrapper and all, because
    # io_resources() only ever regexed over it. A parser wants the document.
    if not xml_bytes.startswith(b"<"):
        xml_bytes = xml_from_payload(xml_bytes)
    identity, counts, io_names, tables = {}, {}, set(), []
    for event, elem in ET.iterparse(io.BytesIO(xml_bytes), events=("start", "end")):
        if event == "start":
            counts[elem.tag] = counts.get(elem.tag, 0) + 1
            if elem.tag == "TuneConfig":
                identity["locale"] = elem.get("Locale")
                identity["file_version"] = elem.get("FileVersion")
            elif elem.tag == "Project":
                identity["project"] = elem.get("Name")
            elif elem.tag == "TargetModel":
                identity["hardware"] = elem.get("DisplayID")
                identity["board"] = elem.get("Board")
            continue
        if elem.tag == "Properties":
            n = elem.get("IOResourceNameItem")
            if n:
                io_names.add(re.sub(r"[.]Value$", "", n))
        elif elem.tag == "BuiltIn.Table":
            tables.append(_table(elem, "table"))
        elif elem.tag == "BuiltIn.CalibrationTable":
            tables.append(_table(elem, "calibration_table"))
        # Clear only item-level nodes. Clearing Body/X/Properties on their own
        # end events drops ItemValue and Address before the parent table is
        # assembled, and the walk then reports tables with no axes at all.
        if elem.tag.startswith("BuiltIn."):
            elem.clear()
    return {"identity": identity,
            "counts": {"Address": counts.get("Address", 0),
                       "Value": counts.get("Value", 0),
                       "Properties": counts.get("Properties", 0),
                       **{k: v for k, v in sorted(counts.items())
                          if k.startswith("BuiltIn.")}},
            "io_resources": sorted(io_names),
            "tables": tables}


def entropy_bits(data):
    """Shannon entropy in bits per byte. 8.0 is indistinguishable from random."""
    if not data:
        return 0.0
    freq = [0] * 256
    for b in data:
        freq[b] += 1
    n = len(data)
    return -sum((c / n) * math.log2(c / n) for c in freq if c)


def encrypt_fingerprint(buf):
    """The labelled Encrypt region: three sibling records, and a hash.

    Not an undifferentiated high-entropy span, which is how it was recorded
    before. On the M150 sample the siblings are

      type 0/3 x=4  len 44       ASCII '...July 2022:Encrypt'
      type 0/1 x=5  len 225      DER envelope, SEQUENCE + OID 1.0.10118.3.0.55
      type 0/1 x=6  len 216,796  the body, 7.9991 bits/byte

    Hashing the third record is a provenance test that reads nothing: an
    archive saved off the ECU whose ciphertext_sha256 matches carries the same
    encrypted calibration as the tracked library file, and one that differs
    does not. Pair it with device.serialnum, which is cheaper and answers a
    different question — who the package says it belongs to, rather than
    whether the calibration moved.

    The envelope's structure is recorded because it is format: it is DER, read
    off the bytes, and 10118-3 is the dedicated-hash-function standard. What
    the scheme actually is, is not claimed, and the body is not an object of
    attack here.
    """
    def walk(off, end):
        kids = list(records(buf, off, end))
        for i, r in enumerate(kids):
            # A parent container holds ':Encrypt' too, in its concatenated
            # children. Recurse first; only a leaf is the label itself.
            if is_container(buf, r):
                hit = walk(r["body"], r["body"] + r["len"])
                if hit:
                    return hit
                continue
            body = buf[r["body"]:r["body"] + r["len"]]
            if not body.rstrip(b"\x00").endswith(b":Encrypt"):
                continue
            env = kids[i + 1] if i + 1 < len(kids) else None
            cipher = kids[i + 2] if i + 2 < len(kids) else None
            env_body = buf[env["body"]:env["body"] + env["len"]] if env else b""
            ct = buf[cipher["body"]:cipher["body"] + cipher["len"]] if cipher else b""
            return {"label": body.decode("latin1", "replace"),
                    "label_off": r["off"],
                    "envelope_off": env["off"] if env else None,
                    "envelope_len": env["len"] if env else None,
                    "envelope_sha256": hashlib.sha256(env_body).hexdigest() if env_body else None,
                    "envelope_is_der": env_body[:1] == b"\x30",
                    "ciphertext_off": cipher["off"] if cipher else None,
                    "ciphertext_len": cipher["len"] if cipher else None,
                    "ciphertext_sha256": hashlib.sha256(ct).hexdigest() if ct else None,
                    "ciphertext_entropy_bits": round(entropy_bits(ct), 4) if ct else None,
                    "ciphertext_mod16": len(ct) % 16 if ct else None,
                    "following": len(kids) - i - 1}
        return None

    return walk(0, len(buf))


def check_bindings(bound, parameters):
    """Complaints about a car's bindings against a firmware's parameter list.

    Empty list means they agree. Returned rather than raised so the caller
    decides what to do with it — and shared so that every reader of a car's
    bindings applies the same check. Two builders read the M3's, and for a
    while only one of them validated; the other rendered a parameter the
    firmware does not have and said nothing.
    """
    have, want = set(bound), set(parameters)
    out = []
    if have - want:
        out.append(f"{len(have - want)} not in the firmware: "
                   + ", ".join(sorted(have - want)[:3]) + ("..." if len(have - want) > 3 else ""))
    if want - have:
        out.append(f"{len(want - have)} missing: "
                   + ", ".join(sorted(want - have)[:3]) + ("..." if len(want - have) > 3 else ""))
    return out


def describe(path):
    """Identity of a package: what it is, which firmware, who built it.

    Including the ECU serial it states about itself. That is a claim the
    package makes, not proof of where it came from — M1 Tune writes the
    package, so a library file names whichever ECU it was last joined to. It
    is still the cheapest half of a provenance check: a different serial
    settles the question on its own, the same serial does not.
    """
    raw = unwrap(pathlib.Path(path).read_bytes())
    props = properties(raw)
    printable = {k: v for k, v in props.items() if isinstance(v, str) and v}
    summary = {k.split(".", 1)[1]: v for k, v in printable.items()
               if k.startswith("Summary.")}
    numbers = numeric_properties(raw)
    return {
        "file": pathlib.Path(path).name,
        "uncompressed": len(raw),
        "description": printable.get("description", ""),
        "embedded": printable.get("name", ""),
        "summary": summary,
        "properties": len(props),
        "serial": (numbers.get("device.serialnum") or {}).get("value"),
        "numeric": {k: v["value"] for k, v in sorted(numbers.items())},
    }


def tree(path, maxdepth):
    raw = unwrap(pathlib.Path(path).read_bytes())

    def walk(off, end, d):
        for r in records(raw, off, end):
            kind = ("container" if is_container(raw, r)
                    else "string" if is_string(r) else "data")
            note = text(raw, r)[:52] if is_string(r) else ""
            print(f'{"  " * d}@0x{r["off"]:07X} t={r["type"]}/{r["sub"]} '
                  f'x={r["x"]:<5} len={r["len"]:<9} {kind:9} {note}')
            if is_container(raw, r) and d < maxdepth:
                walk(r["body"], r["body"] + r["len"], d + 1)
    walk(0, len(raw), 0)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Read a MoTeC M1 package.")
    ap.add_argument("path")
    ap.add_argument("--json", action="store_true", help="machine-readable identity")
    ap.add_argument("--tree", type=int, metavar="DEPTH",
                    help="dump the record tree to DEPTH")
    ap.add_argument("--resources", action="store_true",
                    help="list the IO resource parameters the firmware exposes")
    ap.add_argument("--payloads", action="store_true",
                    help="name each embedded XZ stream")
    ap.add_argument("--tables", action="store_true",
                    help="the firmware's table dictionary — definitions, not values")
    ap.add_argument("--fingerprint", action="store_true",
                    help="the encrypted calibration: offsets, sizes and its sha256")
    a = ap.parse_args(argv)

    if a.tree is not None:
        tree(a.path, a.tree)
        return 0

    if a.payloads or a.tables or a.fingerprint:
        raw = unwrap(pathlib.Path(a.path).read_bytes())

    if a.fingerprint:
        print(json.dumps(encrypt_fingerprint(raw), indent=2))
        return 0

    if a.payloads:
        found = named_payloads(raw)
        if a.json:
            print(json.dumps(found, indent=2))
        else:
            for c in found:
                at = "" if c["xml_off"] in (None, 0) else f'  doc @{c["xml_off"]:,}'
                print(f'  {c["kind"]:<14} {c["size"]:>11,}  document {c["document"]:>11,}{at}')
        return 0

    if a.tables:
        tc = parse_tune_config_xml(tune_config(raw))
        if a.json:
            print(json.dumps(tc, indent=2))
            return 0
        for k, v in tc["counts"].items():
            print(f'  {k:<32} {v:>7,}')
        print(f'{chr(10)}  {len(tc["tables"]):,} tables, '
              f'{len(tc["io_resources"]):,} IO resource parameters.')
        print("  Definitions and addresses. The values at those addresses are "
              "the calibration.")
        return 0

    if a.resources:
        names = io_resources(unwrap(pathlib.Path(a.path).read_bytes()))
        if a.json:
            print(json.dumps(names, indent=2))
        else:
            for n in names:
                print(n)
            print(f"{chr(10)}{len(names)} IO resource parameters. Which physical resource "
                  f"each is bound to{chr(10)}is calibration and is not in the package.")
        return 0

    d = describe(a.path)
    if a.json:
        print(json.dumps(d, indent=2))
        return 0

    print(f'{d["file"]}')
    print(f'  {d["uncompressed"]:,} bytes uncompressed, {d["properties"]} properties')
    if d["description"]:
        print(f'  description : {d["description"]}')
    if d["embedded"]:
        print(f'  embedded    : {d["embedded"]}')
    if d["serial"] is not None:
        print(f'  {"ECU serial":<26} {d["serial"]}')
    for k, v in sorted(d["summary"].items()):
        # Firmware Description is the release notes, several KB of HTML. Whole
        # in --json, one line here.
        flat = " ".join(v.split())
        if len(flat) > 90:
            flat = flat[:87] + f'... ({len(v):,} chars, --json for all)'
        print(f'  {k:<26} {flat}')
    print("\n  Firmware only — no Input/Output resource assignments live in an "
          "M1 package.\n  Read those off the ECU with M1 Tune.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
