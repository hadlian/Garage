#!/usr/bin/env python3
"""AiM encrypted stream definition (.xc1) — the received-CAN configuration.

This is the file parsers/README.md recorded as unreadable, and the record was
wrong. What it got right was the shape: ECB, a fixed vendor key, no per-file
salt. What it got wrong was the block size and, from that, the conclusion. The
body is padded to a multiple of 8 — which is true of every 16-byte block too —
and the 304 identical leading bytes CAN1 and CAN1V2 share are 19 whole AES
blocks as neatly as they are 38 eight-byte ones. Neither observation ever
implied a 64-bit cipher. A negative result written down as permanent is worse
than one written down as open.

The key was never a cryptanalysis problem. It is an ASCII string:

    [4-byte LE plaintext length][AES-128-ECB ciphertext, no padding]
    key = b"CrIP/xml/xC1" zero-padded to 16 bytes

Decrypting gives a plain XML document rooted at `canali_ecu`, in the same
`<e c="..."><p n="...">` dialect as the rest of a RaceStudio archive, and it
carries what the archive would not give up: which ECU protocol a stream is set
to, and per channel the CAN frame id, start bit, bit length, unit and linear
conversion.

WHAT IT SETTLES on the two cars here, and what it does not.

It confirms three things this repo had already reached by harder routes, which
is a reason to trust it rather than a reason to distrust them:

  * ChargeT's constant -50.0 is `raw * 0.1 - 50`, so a raw zero IS -50 C. The
    "sensor not connected default" reading was right.
  * Baro's x0.1. The wire unit is kPa at gain 0.1, and the dash stores a value
    ten times smaller than the kPa figure, so stored x0.1 is bar — which is
    what the log's own GPS altitude gave to 2.4%. Three independent routes now
    agree. See aim_xrk.STREAM_CHANNELS (106,3).
  * The empty streams really are empty. A 1,172-byte .xc1 decrypts to a valid
    document with zero channels, so the size-based inference in
    sections/aim_zconf.py can stop being an inference.

It does NOT settle the group-101 permutation or Gear against VBatt. The wire
bit order is a THIRD ordering, distinct from both the CC numbering and the
log's )(G slots: frame 0x4e2 runs CC01, CC04, CC02, CC03 across its bits. The
log's slot order follows the CC numbering everywhere except group 101, and
neither the wire order nor its reverse explains 101 without breaking group
100. Those two channels stay candidates, and anyone tempted to promote them
from this file should read aim_xrk.STREAM_CHANNELS first.

Nothing here judges a configuration and nothing here reads a LOG. This says
what the dash was told to receive; what actually arrived is aim_xrk's problem.
"""
import pathlib
import struct
import xml.etree.ElementTree as ET

#: The vendor key as it appears in AiM's own tooling: 12 ASCII bytes, zero
#: padded to the 16 AES-128 needs. A literal because that is what it is —
#: there is no derivation to show and no salt to look for.
KEY_SEED = b"CrIP/xml/xC1"

#: The AES S-box. A table rather than a construction, so that a transcription
#: error fails the FIPS-197 vector in test_aim_xc1.py rather than producing
#: plausible garbage on one file.
SBOX = bytes.fromhex(
    "637c777bf26b6fc53001672bfed7ab76ca82c97dfa5947f0add4a2af9ca472c0"
    "b7fd9326363ff7cc34a5e5f171d8311504c723c31896059a071280e2eb27b275"
    "09832c1a1b6e5aa0523bd6b329e32f8453d100ed20fcb15b6acbbe394a4c58cf"
    "d0efaafb434d338545f9027f503c9fa851a3408f929d38f5bcb6da2110fff3d2"
    "cd0c13ec5f974417c4a77e3d645d197360814fdc222a908846eeb814de5e0bdb"
    "e0323a0a4906245cc2d3ac629195e479e7c8376d8dd54ea96c56f4ea657aae08"
    "ba78252e1ca6b4c6e8dd741f4bbd8b8a703eb5664803f60e613557b986c11d9e"
    "e1f8981169d98e949b1e87e9ce5528df8ca1890dbfe6426841992d0fb054bb16")
INV_SBOX = bytes(SBOX.index(i) for i in range(256))

RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36)


def _gmul(a, b):
    """Multiply in GF(2^8). Used to BUILD the tables below and never in the
    decryption path itself, which is why it can stay this obvious."""
    out = 0
    for _ in range(8):
        if b & 1:
            out ^= a
        b >>= 1
        a = ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else a << 1
    return out


#: InvMixColumns as four 256-entry tables of packed 32-bit words. The naive
#: form calls _gmul sixteen times per column, which is 145 million inner
#: iterations on the PDM32's 504 KB CAN1 stream and takes a minute and a half.
#: As lookups it is four loads and three XORs per column.
_IMC = tuple(
    tuple((_gmul(a, m[0]) << 24) | (_gmul(a, m[1]) << 16)
          | (_gmul(a, m[2]) << 8) | _gmul(a, m[3]) for a in range(256))
    for m in ((14, 9, 13, 11), (11, 14, 9, 13), (13, 11, 14, 9), (9, 13, 11, 14)))

#: InvShiftRows as a fixed permutation: output byte r+4c comes from input byte
#: r + 4*((c-r) mod 4). Precomputed so the round applies it as one indexed
#: comprehension fused with the S-box lookup.
_ISR = tuple(r + 4 * ((c - r) % 4) for c in range(4) for r in range(4))


def _expand_key(key):
    """The 11 sixteen-byte round keys of AES-128."""
    w = [list(key[i:i + 4]) for i in range(0, 16, 4)]
    for i in range(4, 44):
        t = list(w[i - 1])
        if i % 4 == 0:
            t = [SBOX[b] for b in t[1:] + t[:1]]
            t[0] ^= RCON[i // 4 - 1]
        w.append([w[i - 4][j] ^ t[j] for j in range(4)])
    return [bytes(sum(w[4 * r:4 * r + 4], [])) for r in range(11)]


def _xor16(a, b):
    """XOR two 16-byte strings as one big integer — one operation in C rather
    than sixteen in Python."""
    return (int.from_bytes(a, "big") ^ int.from_bytes(b, "big")).to_bytes(16, "big")


def _decrypt_block(block, rk):
    s = _xor16(block, rk[10])
    for rnd in range(9, 0, -1):
        # InvShiftRows and InvSubBytes fused, then AddRoundKey, then
        # InvMixColumns off the packed tables.
        s = _xor16(bytes([INV_SBOX[s[i]] for i in _ISR]), rk[rnd])
        out = bytearray(16)
        for c in range(0, 16, 4):
            v = (_IMC[0][s[c]] ^ _IMC[1][s[c + 1]]
                 ^ _IMC[2][s[c + 2]] ^ _IMC[3][s[c + 3]])
            out[c] = v >> 24
            out[c + 1] = (v >> 16) & 0xFF
            out[c + 2] = (v >> 8) & 0xFF
            out[c + 3] = v & 0xFF
        s = bytes(out)
    return _xor16(bytes([INV_SBOX[s[i]] for i in _ISR]), rk[0])


def aes128_ecb_decrypt(data, key):
    """Decrypt-only AES-128 in ECB.

    Pure stdlib on purpose: every other parser here runs on a bare Python and
    this one should not be the reason a fresh clone needs a wheel.

    ECB is the vendor's choice and not a recommendation. It is also, for once,
    useful: identical plaintext blocks encrypt identically, so a block already
    decrypted need not be decrypted again. parsers/README.md measured the
    consequence before anyone could read a byte of it — the PDM32's CAN1 body
    is 63,022 blocks with only 11,640 distinct, one repeating 730 times — and
    memoising on the block turns that observation into a five-fold speedup.
    The same property is what makes ECB unfit for anything that matters.
    """
    if len(key) != 16:
        raise ValueError("AES-128 needs a 16-byte key")
    if len(data) % 16:
        raise ValueError(f"ciphertext is {len(data)} bytes, not a multiple of 16")
    rk = _expand_key(key)
    seen = {}
    out = bytearray(len(data))
    for i in range(0, len(data), 16):
        blk = data[i:i + 16]
        got = seen.get(blk)
        if got is None:
            got = seen[blk] = _decrypt_block(blk, rk)
        out[i:i + 16] = got
    return bytes(out)


def decrypt(data):
    """The .xc1 container: 4-byte little-endian plaintext length, then the
    ciphertext. Returns the plaintext XML bytes cut to that length."""
    if len(data) < 20:
        raise ValueError("too short to be an .xc1")
    plain_len = struct.unpack_from("<I", data, 0)[0]
    body = data[4:]
    if len(body) % 16:
        raise ValueError(f"body is {len(body)} bytes, not a multiple of the "
                         f"16-byte AES block - not a supported .xc1")
    if plain_len > len(body):
        raise ValueError(f"declared plaintext {plain_len} exceeds the "
                         f"{len(body)}-byte body")
    return aes128_ecb_decrypt(body, KEY_SEED.ljust(16, b"\0"))[:plain_len]


def _p(e):
    """Property dict of an AiM <e> element; None gives {}.

    The None test is explicit because an Element's truth value is its CHILD
    COUNT, and `x or ET.Element("e")` — which is what the call sites used until
    25 Aug 2026 — is deprecated from Python 3.12 and slated to raise. It was
    only ever a warning here and never a wrong answer: a falsy element has no
    subelements, so it has no <p> children either, and this returned {} for it
    exactly as the empty stand-in did. Recorded because the first read of it
    called it a latent correctness bug, which it is not.
    """
    return {} if e is None else {p.get("n"): (p.text or "")
                                 for p in e.findall("p")}


def _num(s):
    if s is None or not str(s).strip():
        return None
    try:
        v = float(s)
    except ValueError:
        return s
    return int(v) if v == int(v) else v


def _first(root, cls):
    for e in root.iter("e"):
        if e.get("c") == cls:
            return e
    return None


def _child(e, cls):
    for x in e:
        if x.get("c") == cls:
            return x
    return None


def _conversion(conv):
    """gain and offset, from the two `Punto` entries AiM stores them as.

    The pair is (input 0 -> offset, input 1 -> gain) and NOT two points on a
    line. Read as a line through (0,-50) and (1,0.1), ChargeT would have a
    slope of 50.1 per count on a coolant temperature; read as gain/offset it
    is `raw * 0.1 - 50`, and a raw zero is -50.0 C exactly, which is the
    constant that channel carries in both Watkins Glen logs. Any file storing
    a different shape keeps its points and sets neither.
    """
    if conv is None:
        return {"gain": None, "offset": None, "points": []}
    pts = []
    for p in conv.iter("e"):
        if p.get("c") != "Punto":
            continue
        d = _p(p)
        pts.append({"input": _num(d.get("CoordX")),
                    "output": _num(d.get("CoordY"))})
    gain = offset = None
    if len(pts) == 2:
        by = {p["input"]: p["output"] for p in pts}
        if set(by) == {0, 1}:
            offset, gain = by[0], by[1]
    return {"gain": gain, "offset": offset, "points": pts}


def parse_bytes(data, name=""):
    """One .xc1 as a dict. `name` is carried for reporting only — this reads
    the bytes and nothing about where they came from, so the same function
    serves a standalone file and a member of a .zconfig archive.

    An EMPTY stream is a success, not a failure: RaceStudio writes a valid
    document with no channels for a slot nothing is configured on, and that is
    exactly what the archive's file sizes could only hint at.
    """
    xml = decrypt(data)
    root = ET.fromstring(xml)
    if root.tag != "canali_ecu":
        raise ValueError(f"decrypted, but the root is <{root.tag}>, "
                         f"not <canali_ecu>")
    cfg = _p(_first(root, "GConfParam"))
    bus = _p(_first(root, "BusConfiguration"))
    man, mod = cfg.get("manlabel", ""), cfg.get("modlabel", "")

    channels = []
    for ch in root.iter("e"):
        if ch.get("c") != "Canale":
            continue
        d = _p(ch)
        sd = _p(_child(ch, "SENS"))
        cd = _p(_child(ch, "CANP"))
        conv = _child(ch, "CANUserConv")
        ius = _num(d.get("IuS"))
        channels.append({
            "id": d.get("CHID", ""),
            "enabled": d.get("ChAbil") == "1",
            "name": d.get("ShortName", ""),
            "long_name": d.get("LongName", ""),
            "quantity": sd.get("PhysicalQuantity", ""),
            # The conversion's own output unit where it has one, the sensor's
            # display unit otherwise. These differ, and the difference is the
            # point: on the MXG's EMTRON the pressures are kPa on the wire and
            # bar on the dash, so a unit read off a screenshot of the DISPLAY
            # is not the unit a raw CAN value is in.
            "unit": (_p(conv).get("dvOutUnit") if conv is not None else "")
                    or sd.get("UIV", ""),
            "hz": round(1e6 / ius, 3) if isinstance(ius, (int, float)) and ius else None,
            "frame": cd.get("CID", ""),
            "start_bit": _num(cd.get("sBit")),
            "bit_length": _num(cd.get("bLen")),
            # byte-order/format flag; 0 is big-endian ("High to Low" in
            # Race Studio), proven on the Maserati's own screenshot
            "cflg": _num(cd.get("CFlg")),
            "decimals": _num(d.get("NumDec")),
            **_conversion(conv),
        })
    return {
        "name": name,
        "manufacturer": man,
        "model": mod,
        "ecu": (man + " - " + mod).strip(" -"),
        "driver": cfg.get("drvtype", ""),
        "note": cfg.get("CustECUNote", ""),
        "bitrate": _num(bus.get("bitrate")),
        "silent": bus.get("silent") == "1",
        "terminated": cfg.get("R120abil") == "1",
        "channels": channels,
        "enabled": sum(1 for c in channels if c["enabled"]),
        "configured": bool(channels),
        "plaintext_bytes": len(xml),
    }


def parse(path):
    """A standalone .xc1 on disk."""
    path = pathlib.Path(path)
    return parse_bytes(path.read_bytes(), path.name)


if __name__ == "__main__":
    import sys
    for arg in sys.argv[1:]:
        d = parse(arg)
        print(f"{d['name']}  {d['ecu'] or '(nothing configured)'}")
        print(f"  driver {d['driver']}  bitrate {d['bitrate']}  "
              f"120R {d['terminated']}  silent {d['silent']}")
        print(f"  {d['enabled']} of {len(d['channels'])} channels enabled")
        for c in d["channels"]:
            if not c["enabled"]:
                continue
            print(f"    {c['id']:<6} {c['long_name'][:20]:<20} {c['unit']:<6} "
                  f"{c['frame']:<12} bit {str(c['start_bit']):>3} "
                  f"len {str(c['bit_length']):>3}  "
                  f"gain {c['gain']} offset {c['offset']}")
