#!/usr/bin/env python3
"""Low-level helpers shared by the undocumented binary formats.

Nothing here knows a format. `ascii_runs` and `cstr` are how both the C1212 and
the M800 are read at all — neither file carries a schema, so the first thing you
can do with one is find the text in it.
"""
import re, struct


def ascii_runs(path, minlen=5):
    data = path.read_bytes()
    return data, [(m.start(), m.group().decode("ascii"))
                  for m in re.finditer(rb"[\x20-\x7e]{%d,}" % minlen, data)]



def cstr(data, off, limit=48):
    """Null-terminated ASCII at a fixed offset, or '' if it isn't text."""
    end = data.find(b"\x00", off, off + limit)
    if end < 0:
        return ""
    s = data[off:end]
    return s.decode("ascii") if s and all(0x20 <= b <= 0x7e for b in s) else ""


GUID_RE = re.compile(r"^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}"
                     r"-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$")
PIN_CLASSES = {"CInputPin": "input", "COutputPin": "output", "CSpeedPin": "speed"}
CAL_LABEL = {
    "CBasicCalTableStyleCalibration": "table",
    "CAvLinearAccCalibration": "linear (accelerometer)",
    "CDigBoolCalibration": "digital on/off",
    "CSpeedImplCalibration<CDigBoolCalibration>": "speed (digital pickup)",
}


def lp_strings(data, start):
    """The VIMCOM blob is a <uint32 length><ascii> stream. Yields (offset, text)."""
    out, i = [], start
    while i < len(data) - 4:
        n = struct.unpack_from("<I", data, i)[0]
        if 4 <= n <= 96 and i + 4 + n <= len(data):
            s = data[i + 4:i + 4 + n]
            if all(0x20 <= b <= 0x7e for b in s):
                out.append((i, s.decode("ascii")))
                i += 4 + n
                continue
        i += 1
    return out


