#!/usr/bin/env python3
"""Read a MoTeC M1 package — .m1pkg and the zlib-wrapped .m1pkg-archive.

    python3 parsers/motec_m1pkg.py <file.m1pkg-archive|file.m1pkg>
    python3 parsers/motec_m1pkg.py <file> --json
    python3 parsers/motec_m1pkg.py <file> --tree 3
    python3 parsers/motec_m1pkg.py <file> --resources   # the IO parameter list

What this gets you, and what it does not.

A .m1pkg is FIRMWARE — the parameter dictionary and the memory map, not the
values. It does NOT contain the Input/Output resource assignments that
cars/m3/ecu/resources.json is waiting for, and the reason is
sharper than "the names are not in it": the names ARE in it. Four XZ streams are
embedded in the tree, and the largest decompresses to 15.7 MB of <TuneConfig>
XML declaring 333 IO resource parameters, 9,228 addresses and 13,328 typed
values — with not one literal value among them. Every parameter states where its
value lives; what is stored there is the calibration, and that is in the ECU.

This reader walks the outer tree for the package identity, and decompresses the
XZ payloads: `payloads()` returns all four, `tune_config()` picks out the 15.7 MB
TuneConfig stream, and `io_resources()` parses the 333 parameter names out of it
— which is how formats/m1_io_resources.json was generated (`--resources`). The
other three streams are decompressed but not identified. See
formats/m1pkg_map.json.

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
import argparse, json, lzma, pathlib, re, struct, sys, zlib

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
    """Identity of a package: what it is, which firmware, who built it."""
    raw = unwrap(pathlib.Path(path).read_bytes())
    props = properties(raw)
    printable = {k: v for k, v in props.items() if isinstance(v, str) and v}
    summary = {k.split(".", 1)[1]: v for k, v in printable.items()
               if k.startswith("Summary.")}
    return {
        "file": pathlib.Path(path).name,
        "uncompressed": len(raw),
        "description": printable.get("description", ""),
        "embedded": printable.get("name", ""),
        "summary": summary,
        "properties": len(props),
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
    a = ap.parse_args(argv)

    if a.tree is not None:
        tree(a.path, a.tree)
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
