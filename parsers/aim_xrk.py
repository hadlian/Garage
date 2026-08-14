#!/usr/bin/env python3
"""AiM RaceStudio 3 logged data (.xrk) — pure Python, no vendor DLL.

Adapted from the reverse-engineered reader in hadlian/DSSS-Driver-Coach, which
did the structural work: the header grammar, the channel table, the sample
record tags, GPS and laps. What is added here is a corrected sample-width rule
and an explicit statement of what is and is not trustworthy.

The container is the same `<hXXXX size flags>` record grammar `aim_zconf.py`
already reads inside a `.zconf2` — the same vendor, the same idea — so the
header side needed no guessing:

    <hCNF ...>      the configuration block; channel table lives inside it
    <hCHS ...>      one 112-byte channel definition, repeated
    <hVEH/<hNDV/    vehicle, driver, track, session type, date, time
    <hTRK/<hVTY
    <hGPS ...>      GPS fix, 56 bytes of payload
    <hLAP ...>      lap boundary and duration
    )(S             one sample: tag3 + timestamp4 + channel2 + value
    )(M             a batch of int16 samples for one channel

CONFIRMED, and how

- **A `)(S` value is as wide as its channel's `bytes_per_sample`, and the record
  is 11 or 13 bytes to match.** The reference read a u32 for every channel and
  advanced 13 always. On the sample file that made every 2-byte channel decode
  to ≈673,775,616 — which is 0x28290000, the `)(` of the *following* record
  bleeding into the value. Reading the declared width instead takes the record
  count on that file from 219,232 to 410,579, and — the part that settles it —
  turns roughly thirty digital channels (`DSC Off`, `Headlights`, every `BUTT
  …`) into clean 0/1. Nothing else about the file changed.

NOT CONFIRMED — do not build on these

- **Analogue channels come out as raw counts, not engineering units, and the
  scale is not in this file.** It was looked for: the one float pair in the
  channel block that could be an offset and a scale (+96, +100) reads 0.0 and
  1.0 on all 204 channels, which is identity and therefore explains nothing,
  and no other field tracks the divisors the anchors imply — about 2000 for
  `External Voltage` to reach a believable 14.7 V, about 1000 for `LoggerTemp`
  to reach 20.3 °C. The likeliest reading is that the divisor follows the
  channel's measure type and RaceStudio resolves it from its own tables. See
  `formats/aim_xrk_map.json`, which records what was tested and what would
  settle it.
- **`)(M` batch records.** The sample file contains none, so that path has been
  read but never exercised.
- **GPS scaling** is carried over from the reference unchanged and unverified.
- **The float pair at +104/+108 IS confirmed** — a low/high limit, lo < hi on all
  204 channels, and legible where finite (`LoggerTemp` −99.9 … 999.9).

So: channel names, units, rates, sample counts, laps, session metadata and
digital channels are usable now. Analogue *values* are not.
"""
import pathlib
import struct

CHS_BLOCK = 112
GPS_PAYLOAD = 56

#: Divisor and unit per channel, keyed by the short name AiM uses. NOT read from
#: the file — the file declares no scaling (see formats/aim_xrk_map.json). These
#: are recovered from physical anchors across every .xrk available, which is the
#: only honest way to get them and is why each entry states its evidence.
#:
#: Add an entry only when a channel's true value is known independently and the
#: divisor holds across files from different cars. One file is an anchor; the
#: repo has been wrong from a single anchor before.
SCALE = {
    "VBat": (2000.0, "V",
             "20 files, many different cars: /2000 gives 12.78-14.71 V, and the "
             "spread is bimodal — the B Spec cars sit at 12.78 (not charging) "
             "and the rest at 14.7 (alternator on). /1000 would give 25-29 V."),
    "IBat": (2000.0, "V",
             "19 files: /2000 gives 13.77-13.84 V and barely moves between "
             "cars, which is what a logger's own internal supply should do."),
}

#: The zero-offset at +96 applies to these; see OFFSET_FIELD in the format map.
#: session metadata tags -> the key they land on
META_TAGS = {
    b"<hVEH": "vehicle", b"<hNDV": "driver", b"<hTRK": "track",
    b"<hVTY": "session", b"<hCMP": "competition", b"<hCMT": "comment",
    b"<hDAT": "date", b"<hTIM": "time",
}


def _u32(d, o):
    return struct.unpack_from("<I", d, o)[0]


def _u16(d, o):
    return struct.unpack_from("<H", d, o)[0]


def _str(d, o, n):
    raw = d[o:o + n]
    p = raw.find(b"\x00")
    return (raw[:p] if p >= 0 else raw).decode("ascii", "replace").strip()


def _unit(s):
    return "".join(c for c in s.replace("@AIM", "").replace("@B", "")
                   if c.isprintable()).strip()


def _rate_hz(raw):
    """The stored rate is Hz, or mHz once it gets large. Reference behaviour."""
    if not raw:
        return 0.0
    return raw / 1000.0 if raw >= 10000 else float(raw)


def _channels(data, end):
    out, pos = [], 0
    while pos < end:
        i = data.find(b"<hCHS", pos)
        if i < 0 or i >= end:
            break
        b = i + 12
        try:
            out.append({
                "index": _u32(data, b),
                "short": _str(data, b + 24, 8),
                "name": _str(data, b + 32, 32),
                "unit": _unit(_str(data, b + 76, 12)),
                "declared_samples": _u32(data, b + 16),
                "freq": _rate_hz(_u32(data, b + 64)),
                "width": _u32(data, b + 72),
                "dtype": _u32(data, b + 20),
                "group": _u32(data, b + 8),
                # +96 is a zero-offset calibration; +100 is 1.0 in every channel
                # of every file seen, so its meaning stays unproven. +104/+108
                # are a low/high limit.
                "zero_offset": struct.unpack_from("<f", data, b + 96)[0],
                "unproven_gain": struct.unpack_from("<f", data, b + 100)[0],
                "limits": struct.unpack_from("<2f", data, b + 104),
                "offset": i,
            })
        except struct.error:
            break
        pos = i + CHS_BLOCK + 12
    return out


def _meta(data):
    """Every session-metadata block in the file, in file order.

    A `.xrk` can carry more than one. The sample file has two — one near the
    head naming Jim Keown in car 111 "Sabine M2 TBR S" at a Race, and one near
    the tail naming Frank McCleneghen in car 49 at a BMWCCA test — and its own
    filename matches the second. Taking the first hit for each tag, which is
    the obvious thing to do and what both earlier readers did, attributes the
    log to the wrong driver and the wrong car.

    So nothing is picked here. Blocks come back whole and in order, and the
    caller decides — with the filename as the tie-breaker it clearly is.
    """
    found = []
    for tag, key in META_TAGS.items():
        pos = 0
        while True:
            i = data.find(tag, pos)
            if i < 0:
                break
            pos = i + 5
            gt = data.find(b">", i)
            if gt < 0 or gt > i + 30:
                continue
            j = gt + 1
            while j < len(data) and data[j] not in (0x00, 0x3C):
                j += 1
            val = data[gt + 1:j].decode("ascii", "replace").strip()
            if val:
                found.append((i, key, val))
    found.sort()
    # Group by position: tags of one block sit within a few hundred bytes.
    blocks, cur, last = [], {}, None
    for off, key, val in found:
        if last is not None and off - last > 4096:
            blocks.append(cur)
            cur = {}
        cur.setdefault(key, val)
        cur.setdefault("_offset", off)
        last = off
    if cur:
        blocks.append(cur)
    return blocks


def parse_log(path):
    """Header facts, the channel table, laps and metadata. Samples are values().

    Shaped like `motec_ld.parse_log` so a caller can treat the two the same.
    """
    path = pathlib.Path(path)
    data = path.read_bytes()
    if data[:5] != b"<hCNF":
        raise ValueError(f"not an .xrk: {path.name} does not start with <hCNF")

    cnf_end = data.find(b"<CNF", 0x0800)
    if cnf_end < 0:
        cnf_end = data.find(b"<CNF")
    if cnf_end < 0:
        cnf_end = min(0x1000, len(data))

    blocks = _meta(data)
    # The filename is the tie-breaker when a file carries more than one block.
    stem = path.stem.lower()
    scored = sorted(blocks, key=lambda b: -sum(
        1 for k, v in b.items() if k != "_offset" and str(v).lower() in stem))
    meta = scored[0] if scored else {}
    laps = []
    pos = 0
    while True:
        i = data.find(b"<hLAP", pos)
        if i < 0:
            break
        try:
            ms = _u32(data, i + 16)
        except struct.error:
            break
        laps.append({"lap": len(laps), "duration_ms": ms})
        pos = i + 5

    return {
        "file": path.name, "size": len(data),
        "date": meta.get("date", ""), "time": meta.get("time", ""),
        "label": " · ".join(v for v in (meta.get("driver"), meta.get("track"),
                                        meta.get("session")) if v),
        "meta": meta,
        "meta_blocks": blocks,
        "laps": laps,
        "header_end": cnf_end,
        "channels": _channels(data, cnf_end),
    }


def samples(path_or_data, log):
    """Every channel's samples, keyed by channel index.

    RAW COUNTS for analogue channels — see the module docstring. Digital
    channels come out as 0/1 and are trustworthy; anything with a unit is not,
    until the scale field in <hCHS is found.
    """
    data = (path_or_data if isinstance(path_or_data, (bytes, bytearray))
            else pathlib.Path(path_or_data).read_bytes())
    width = {c["index"]: c["width"] for c in log["channels"]}
    out = {c["index"]: [] for c in log["channels"]}

    pos = data.find(b"<CNF")
    pos = pos + 10 if pos >= 0 else log["header_end"]
    end = len(data)
    # Bounds are checked per record, not once for the widest: a trailing
    # 11-byte record is real and a `< end - 13` loop silently drops it.
    while pos < end - 2:
        tag = data[pos:pos + 3]
        if tag == b")(S":
            if pos + 9 > end:
                break
            cid = _u16(data, pos + 7)
            w = width.get(cid, 4)
            if pos + 9 + w > end:
                break
            if w == 2:
                out.setdefault(cid, []).append(struct.unpack_from("<h", data, pos + 9)[0])
                pos += 11
            else:
                out.setdefault(cid, []).append(struct.unpack_from("<f", data, pos + 9)[0])
                pos += 13
        elif tag == b")(M":
            if pos + 11 > end:
                break
            cid, cnt = _u16(data, pos + 7), _u16(data, pos + 9)
            if 0 < cnt <= 200 and pos + 11 + cnt * 2 <= end:
                out.setdefault(cid, []).extend(
                    struct.unpack_from(f"<{cnt}h", data, pos + 11))
                pos += 11 + cnt * 2
            else:
                pos += 1
        else:
            pos += 1
    return out


def scaled(ch, raw):
    """(values, unit) in engineering units where the divisor is known.

    Applies the channel's own zero-offset — confirmed, it is what RaceStudio's
    stationary calibration writes — and then a divisor from SCALE if there is
    one for this channel. Returns the raw counts and an empty unit when there is
    not, so a caller can always tell the two apart rather than being handed
    plausible-looking numbers of unknown provenance.
    """
    off = ch.get("zero_offset") or 0.0
    ent = SCALE.get(ch.get("short"))
    if not ent:
        return ([v - off for v in raw] if off else list(raw)), ch.get("unit", "")
    div, unit, _ = ent
    return [(v - off) / div for v in raw], unit


def values(path_or_data, log, ch):
    """One channel's samples, by its channel dict. Raw counts — see samples()."""
    return samples(path_or_data, log).get(ch["index"], [])


if __name__ == "__main__":
    import sys
    log = parse_log(sys.argv[1])
    print(f"{log['file']}  {log['size']:,} bytes")
    if len(log["meta_blocks"]) > 1:
        print(f"  !! {len(log['meta_blocks'])} metadata blocks in this file; "
              f"the filename picks one:")
        for b in log["meta_blocks"]:
            print(f"     @0x{b.get('_offset', 0):06x} "
                  + ", ".join(f"{k}={v}" for k, v in b.items() if k != "_offset"))
    for k, v in log["meta"].items():
        if k != "_offset":
            print(f"  {k}: {v}")
    print(f"  {len(log['channels'])} channels, {len(log['laps'])} laps")
    data = pathlib.Path(sys.argv[1]).read_bytes()
    got = samples(data, log)
    for c in log["channels"]:
        n = len(got.get(c["index"], []))
        if n:
            print(f"  {c['index']:>4} {c['short']:>10} {c['name'][:26]:<26} "
                  f"{c['unit']:<8} n={n:<7} {c['freq']:.0f} Hz  w={c['width']}")
