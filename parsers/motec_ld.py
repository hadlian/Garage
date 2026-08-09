#!/usr/bin/env python3
"""MoTeC logged data (.ld), as downloaded from the ECU.

Unlike the .e35 this format carries its own schema: every channel states its
name, unit, rate and scaling in a 124-byte metadata block, and the blocks form
a doubly-linked list the header points at. Verified against the Z4's own M800
logs (E6X V3.54E firmware, WinEMP 3.5.4.2 — the same ECU Manager that writes
the tunes): 59 channels each, every decoded range physically sensible.

Layout, confirmed on those files:

    header   0x08  u32 meta_ptr — first channel block
             0x0C  u32 data_ptr — first channel's samples
             0x5E  date string, 0x7E time string, 0x15E a free-text label
    channel  <IIII  prev_ptr next_ptr data_ptr n_samples
              HHHH  id dtype size freq
              hhhh  shift mul scale dec
              32s 8s 12s 40x> name, short name, unit

The first H is the M800 CHANNEL ID, and it matters beyond this file: RPM=1,
Air Temp=4, Engine Temp=5, Lambda 1=6, Bat V=26 — exactly the anchors the
.e35 work validated against Z4.cml. A log is therefore a free id->name anchor
table written by ECU Manager itself (this one carries 59 pairs, including the
300s lambda block and 1101+ comp channels), where master.chl stopped being
trustworthy past id 26.

Samples are stored contiguously per channel (not interleaved). dtype is 3
(signed) or 4 (unsigned) 2-byte ints on everything observed; both decode here
as signed because the ECU marks invalid samples 0xFFFF, which is meaningful as
-1 and nonsense as 65535. dtype 7 is decoded as float on the word of the open
ldparser project — no observed file exercises it. Engineering value:

    value = (raw / scale) * 10^-dec * mul + shift * mul

with the Z4's logs using scale/mul/dec only, shift 0, verified end to end
(e.g. Fuel Actual Pulse Width: scale 1000, mul 2000, dec 3 -> 12.4 ms peaks
at 57.6% injector duty, which agree with each other at the logged RPM).
"""
import pathlib, struct

from .binary import cstr

CHAN_FMT = "<IIIIHHHHhhhh32s8s12s40x"
CHAN_LEN = struct.calcsize(CHAN_FMT)          # 124


def _s(raw):
    return cstr(raw + b"\x00", 0, len(raw) + 1)


def parse_log(path):
    """Header facts and every channel's metadata; sample decoding is values()."""
    path = pathlib.Path(path)
    data = path.read_bytes()
    meta_ptr, data_ptr = struct.unpack_from("<II", data, 8)
    out = {
        "file": path.name, "size": len(data),
        "date": _s(data[0x5E:0x6E]), "time": _s(data[0x7E:0x88]),
        "label": _s(data[0x15E:0x19E]),
        "channels": [],
    }
    seen, ptr = set(), meta_ptr
    while ptr and ptr not in seen and ptr + CHAN_LEN <= len(data):
        seen.add(ptr)
        (prev, nxt, dptr, n, cid, dtype, size, freq,
         shift, mul, scale, dec, name, short, unit) = struct.unpack_from(CHAN_FMT, data, ptr)
        out["channels"].append({
            "name": _s(name), "short": _s(short), "unit": _s(unit),
            "id": cid, "freq": freq, "n": n, "data_ptr": dptr, "size": size,
            "dtype": dtype,
            "shift": shift, "mul": mul, "scale": scale, "dec": dec,
        })
        ptr = nxt
    return out


def values(data, ch):
    """One channel's samples in engineering units, as plain floats."""
    if ch["dtype"] == 7:
        fmt = "f" if ch["size"] == 4 else "e"
    else:
        fmt = {2: "h", 4: "i"}[ch["size"]]
    raw = struct.unpack_from(f"<{ch['n']}{fmt}", data, ch["data_ptr"])
    k = (10.0 ** -ch["dec"]) * ch["mul"] / ch["scale"]
    off = ch["shift"] * ch["mul"]
    return [x * k + off for x in raw]


def channel(log, data, name):
    """values() by channel name, with the metadata alongside."""
    ch = next((c for c in log["channels"] if c["name"] == name), None)
    return (ch, values(data, ch)) if ch else (None, None)
