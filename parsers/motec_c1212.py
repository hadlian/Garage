#!/usr/bin/env python3
"""MoTeC C1212 dash logger (.c1212v64).

Undocumented binary, 1.4 MB, no schema published. The last 7% is a sequence of
tagged sections which is what made it tractable; everything located in it, and
the evidence for each entry, is in formats/c1212_map.json.

Returns plain data. Confidence markers belong to the map, not to this file.
"""
import json, pathlib, re, struct

from . import binary
from .binary import ascii_runs, cstr, lp_strings, GUID_RE
# ANCHORS is the DASH's channel id space — 1-based, id 1 = RPM, id 5 = Engine
# Temp, confirmed against the dash's own records. It is imported here because
# this file needs exactly that, to name dash ids the dash stores no text for.
# It is NOT the M800's space: corrected 2026-08-11, the .e35's ids are 0-BASED
# (its id 1 is Throttle Position) and the two lists diverge past id 16. Both
# head lists start with MoTeC's standard order, which is what hid it. Use
# motec_e35.channel_name for an .e35 id and this for a dash id.
from .motec_e35 import ANCHORS


PIN_CLASSES = {"CInputPin": "input", "COutputPin": "output", "CSpeedPin": "speed"}
CAL_LABEL = {
    "CBasicCalTableStyleCalibration": "table",
    "CAvLinearAccCalibration": "linear (accelerometer)",
    "CDigBoolCalibration": "digital on/off",
    "CSpeedImplCalibration<CDigBoolCalibration>": "speed (digital pickup)",
}



# Connector names read off the Dash Manager Input Pins list and joined to the
# parsed bindings by channel name. A lookup, not a formula — ordinal 5 is skipped
# between AV 4 and AV 5, so the offset is not uniform.
CONNECTOR = {
    (1, 1): "AV 1 · pin 3",   (1, 2): "AV 2 · pin 4",   (1, 3): "AV 3 · pin 5",
    (1, 4): "AV 4 · pin 6",   (1, 6): "AV 5 · pin 12",  (1, 7): "AV 6 · pin 13",
    (1, 18): "AT1 · pin 16",  (1, 19): "AT2 · pin 17",
    (2, 9): "TC 1 · A1+",  (2, 10): "TC 2 · A3+",  (2, 11): "TC 3 · A14",
    (2, 12): "TC 4 · A12", (2, 13): "TC 5 · A18",  (2, 14): "TC 6 · A20",
}


def parse_pins(data, chan_ids=None):
    """C1212 pin objects, in serialised order, with any calibration attached.

    Each pin serialises as  <guid><class><parentGuid><parentClass>; each
    calibration as <guid><calClass><ownerGuid><ownerClass>[<name>]. Ordinals
    below are position within the device's pin manager, which is NOT the
    physical connector pin number — that mapping is not in the file.
    """
    chan_ids = chan_ids or {}
    raw = lp_strings(data, data.find(b"VIMCOM"))
    offs = [o for o, _ in raw]
    items = [t for _, t in raw]
    pins, cals, seen = [], {}, set()
    for k in range(len(items) - 4):
        s, c = items[k], items[k + 1]
        if not GUID_RE.match(s):
            continue
        if c in PIN_CLASSES and items[k + 3].startswith("CConcreteMotecDevice"):
            if s not in seen:
                seen.add(s)
                pins.append({"guid": s, "kind": PIN_CLASSES[c], "dev": items[k + 2],
                             "off": offs[k]})
        elif "Calibration" in c:      # incl. CSpeedImplCalibration<...>, which ends in '>'
            nm = items[k + 4] if k + 4 < len(items) else ""
            # reject the next class name / guid; real cal names contain a space
            if GUID_RE.match(nm) or nm == "NULL_PTR" or (nm[:1] == "C" and " " not in nm):
                nm = ""
            cals.setdefault(items[k + 2], {"cls": c, "name": nm})

    # Channel binding: each pin object holds a u16 id into the CHANL_D table.
    # The offset varies (+0x156 to +0x388) because the object stream is
    # variable-length, so take the LAST id > 100 that exists in the channel
    # table within the pin's span. Ids <= 100 are false positives — a counter at
    # +0x0BA equals (ordinal - 1), and 4 appears at +0x035 in every object.
    # Only CInputPin bindings are corroborated by the dash's own pin list. Speed
    # and digital pins carry built-in channels that are not CHANL_D records, and
    # the rule returns a type field instead — so do not report those.
    for i, p in enumerate(pins):
        end = pins[i + 1]["off"] if i + 1 < len(pins) else p["off"] + 0x400
        p["chan"] = ""
        if p["kind"] != "input":
            continue
        for o in range(p["off"], min(end, len(data)) - 1):
            v = struct.unpack_from("<H", data, o)[0]
            if v > 100 and chan_ids.get(v):
                p["chan"] = chan_ids[v]

    devs, order = {}, []
    for p in pins:
        d = devs.setdefault(p["dev"], {"pins": [], "n": 0})
        if not d["pins"]:
            order.append(p["dev"])
        d["n"] += 1
        cal = cals.get(p["guid"])
        d["pins"].append({
            "n": d["n"], "kind": p["kind"], "chan": p["chan"],
            "conn": CONNECTOR.get((len(order), d["n"]), ""),
            "cal": CAL_LABEL.get(cal["cls"], cal["cls"]) if cal else "",
            "sensor": cal["name"] if cal else "",
        })
    # biggest device first — that is the C1212 itself, the rest are expanders
    return [{"key": k, "pins": devs[k]["pins"]} for k in order]


FORMATS = pathlib.Path(__file__).parents[1] / "formats"
MAP_JSON = FORMATS / "c1212_map.json"


def _declared_sections():
    """(offset, tag) for every section the map pins to a fixed offset."""
    if not MAP_JSON.exists():
        return []
    spec = json.loads(MAP_JSON.read_text(encoding="utf-8"))
    return [(int(s["offset"], 16), s["tag"])
            for s in spec.get("sections", []) if s.get("tag")]


def validate_layout(data):
    """Do the map's fixed offsets actually apply to this file?

    Every offset in c1212_map.json was derived from ONE config, and the format
    is variable-length: 47 real configs of this car span 21 distinct sizes, and
    only the 8 at exactly 1,438,121 bytes carry the map's tagged sections where
    the map says. On the other 39 the offsets land in unrelated content and the
    reader returns plausible garbage rather than nothing — Demo.c1212v64 reports
    ZERO channels and the display-slot offset reads "LAP NUMBER".

    Checking the tags is stronger than checking the size, because it tests the
    thing that actually has to be true. Returns (ok, matched, total).
    """
    decl = _declared_sections()
    hit = sum(1 for off, tag in decl
              if data[off:off + len(tag)] == tag.encode())
    return (bool(decl) and hit == len(decl)), hit, len(decl)


def parse_dash(path, strict=True):
    """C1212 config. Record layout is not published; the two offsets used here
    (+0x12 long name, +0x30 short name after a CHANL_D tag) were derived from the
    file itself and hold for every one of the 113 records. Everything else is a
    plain string scan, so treat this section as indicative, not authoritative.

    REFUSES a file the map's offsets do not fit, rather than reading it wrongly.
    Pass strict=False to parse anyway, which is only sensible when you are
    deliberately exploring a different layout and expect the fixed-offset
    sections to be nonsense.
    """
    data, runs = ascii_runs(path)
    ok, hit, total = validate_layout(data)
    if strict and not ok:
        raise ValueError(
            f"{pathlib.Path(path).name}: this map's offsets do not fit this file "
            f"— only {hit} of {total} declared section tags are where "
            f"formats/c1212_map.json says ({len(data):,} bytes; the map was "
            f"derived from 1,438,121). The .c1212v64 is variable-length, so every "
            f"fixed offset in that map is specific to one layout. Reading anyway "
            f"returns plausible nonsense, which is why this raises. Pass "
            f"strict=False to override.")
    names = [s for _, s in runs]

    # CAN templates head each 0x2050-byte block in the first third of the file.
    #
    # DEDUPE BY BLOCK, NOT BY NAME. It was `s not in seen`, and TEMPLATE NAMES ARE
    # NOT UNIQUE: this config has TWO blocks both called "VCS TransmitCompound
    # full", at 0xCE7C and 0xEECC, and the name filter silently dropped the second
    # one. That is how a whole compound with ten bindings stayed invisible, and it
    # made the map's own addresses for it (0x0EFB6 and the identifier-5 slots at
    # 0x0F736/0x0F754) look like they belonged to no template at all. Dropping a
    # real message because something else shares its name is the same class of bug
    # as the width filter that deleted 0x504 and 0x525.
    canmsgs, taken = [], []
    for off, s in runs:
        if 0x1000 < off < 0x110000 and not s.startswith("ges selected") \
                and not any(o <= off < o + 0x2050 for o in taken):
            taken.append(off)
            # CAN id lives at +0x1FB4 in the 0x2050-byte template block; the low
            # 11 bits are the base id, the upper bits are undecoded flags
            raw = struct.unpack_from("<I", data, off + 0x1FB4)[0] \
                if off + 0x1FB8 <= len(data) else 0
            # "flagged", not "extended". The upper bits are UNDECODED — the map
            # says so and checklist save 2 exists to decode them. Calling this
            # `extended` invited exactly one wrong conclusion: the PDM's XML has
            # a real CANIdType field, and comparing it against this derived
            # boolean looked like a standard-vs-extended mismatch on 0x118. It
            # is not; neither side of that comparison was decoded.
            canmsgs.append({"name": s, "off": off, "raw": raw, "id": raw & 0x7FF,
                            "flagged": raw > 0x7FF,
                            "flags": struct.unpack_from("<I", data, off + 0x1FB8)[0]
                            if off + 0x1FBC <= len(data) else 0})

    # Channel bindings inside a template: a 0x1E-stride record array at +0x00EA.
    # word0 is the byte position within the message; word9 is the SOURCE channel
    # on a transmit template and word13 the DESTINATION on a receive one, with
    # exactly one of the two populated. Located against a known answer rather
    # than guessed: the PDM's XML says it reads 0x118 as RPM at byte 0, engine
    # temp at 2 and diff temp at 4, and those three ids land exactly there.
    #
    # That rule was re-tested across all 28 templates on 2026-08-11 and HOLDS,
    # including against templates that declare their own direction: 'Transmitt
    # to PDM' and 'VCS TransmitCompound' use word9; 'ABS_M4_0x24A Receive' and
    # 'Bosch M4 ABS Rx 0x5C0' use word13. 'Speed Sensors' 0x201 uses word9 and
    # is a transmit — the dash reads the four wheel speeds on its own speed
    # pins 28-31 and broadcasts them, so that is consistent, not a counterexample.
    #
    # What DID need fixing is the record filter. word1 is the field WIDTH in
    # bytes, and a genuine binding always has one: byte positions step by word1
    # across a template (0x118 is width 2 at positions 0/2/4, PDM Output Status
    # 0x504 is width 1 at 0/1/2/3...). Rows with word1 == 0 are a different
    # structure and are not bindings.
    #
    # Reading word13 out of them invented bindings that do not exist: the 0x433
    # 'Tire Pressure' template appeared to bind RF, LR and RR tyre pressures
    # purely from three width-less rows sitting at the last slot of each
    # 16-record group, and an entry in the dash checklist was written on the
    # strength of it before anyone dumped the bytes. Its three real records bind
    # nothing at all.
    #
    # The filter was briefly word1 == 2 and word2 == 0xFFFF, which was WRONG in
    # the other direction: it silently dropped the whole of 0x504 and 0x525,
    # whose records are width 1. Caught by counting rendered layout cards before
    # and after. A filter that removes a real message is worse than the bug it
    # fixes, so it checks for a width rather than for one particular width.
    # SUB-ARRAYS OF 16, 0x1E0 apart, one per compound identifier — established
    # 2026-08-12 by checklist save 3: two channels added to VCS
    # TransmitCompound's identifier 5 landed in slots 0 and 1 of the FIFTH
    # 16-record group.
    #
    # THE CAP WAS 48 AND THAT WAS THREE IDENTIFIERS' WORTH — far too few. It cut
    # VCS TransmitCompound full off at 9 records of 28, which is what made a
    # Communications Setup screenshot disagree with this reader on 2026-08-12 and
    # is how the undercount was finally caught. It was left at 48 on the grounds
    # that 256 admitted 57 more records, 22 of them with no preamble, plus a
    # phantom at slot 256 in nearly every template. That measurement PREDATED the
    # width filter above, which removes exactly that junk: with the filter in
    # place the record count is IDENTICAL at 160, 176 and 256 for all 28
    # templates in the tracked config. So the cap is now ten identifiers, which is
    # what the compound actually uses, and the peek reaches 256 — measured, not
    # guessed. Nothing in this config is truncated any more.
    def can_entries(base, limit=160):
        out = []
        for k in range(limit):
            o = base + 0x00EA + k * 0x1E
            if o + 0x1E > len(data):
                break
            w = [struct.unpack_from("<H", data, o + i)[0] for i in range(0, 0x1E, 2)]
            if not any(w):
                continue
            if not w[1]:
                continue
            out.append({"pos": w[0], "width": w[1], "src": w[9], "dst": w[13]})
        return out

    for m in canmsgs:
        m["chans"] = can_entries(m["off"])
        # Truncation is still reported rather than assumed away. The peek runs to
        # 256 because that is how far the count was measured flat; if a config
        # ever binds past ten identifiers this fires instead of reading short.
        m["truncated"] = len(can_entries(m["off"], 256)) > len(m["chans"])

    pairs, chan_recs = [], []
    for off, s in runs:
        if s == "CHANL_D":
            long = cstr(data, off + 0x12)
            short = cstr(data, off + 0x30)
            if long:
                pairs.append((long, short))
                chan_recs.append({"id": struct.unpack_from("<H", data, off + 0x10)[0],
                                  "long": long})
    chans = [f"{l} ({s})" if s and s != l else l for l, s in pairs]

    # Display field labels, segmented into screens. Within a screen the labels sit
    # at a regular 0x3E–0x44 spacing; between screens the gap jumps by an order of
    # magnitude. Segmenting on that is what recovers the grouping — the file has no
    # explicit page header. The five records at the end of the region are the
    # buttons and alarms, which share a 0xF2-stride record type, so they are split
    # off rather than counted as a screen.
    EVENTS = ("Ref Lap Reset", "Session Reset", "OVER RPM", "ENGINE HOT", "BATTERY LOW")

    # Event records: 5 at 0xF2 stride, name at +0xA6, threshold u16 at +0x00.
    # Base and field offsets pinned by a controlled edit; the per-alarm scale
    # follows the watched channel, so it is looked up rather than assumed.
    SCALE = {"OVER RPM":    (lambda v: f"{v * 6} rpm"),
             "ENGINE HOT":  (lambda v: f"{v / 10:g} °C ({v / 10 * 9 / 5 + 32:g} °F)"),
             "BATTERY LOW": (lambda v: f"{v / 100:.2f} V")}
    events = []
    ebase = 0x117728
    for i in range(5):
        rec = ebase + i * 0xF2
        nm = cstr(data, rec + 0xA6)
        if not nm:
            continue
        raw = struct.unpack_from("<H", data, rec)[0]
        events.append({"name": nm, "raw": raw, "offset": rec,
                       "value": SCALE[nm](raw) if nm in SCALE else "",
                       "kind": "alarm" if nm in SCALE else "button"})
    lab = [(o, s) for o, s in runs if 0x111000 <= o < 0x120000 and s not in EVENTS]
    screens, cur, prev = [], [], None
    for o, s in lab:
        if prev is not None and o - prev > 0x300 and cur:
            screens.append(cur)
            cur = []
        cur.append(s)
        prev = o
    if cur:
        screens.append(cur)
    fields, fseen = [], set()
    for _, s in lab:
        if s not in fseen:
            fseen.add(s)
            fields.append(s)

    # Resolve the ids the template records point at. Records name only the
    # user channels, so a built-in falls back to the M800 anchor list — the two
    # devices share the id space, which is what lets id 1 read as RPM here.
    byid = {c["id"]: c["long"] for c in chan_recs}
    for m in canmsgs:
        for e in m["chans"]:
            e["dir"] = "tx" if e["src"] else "rx" if e["dst"] else ""
            e["chan"] = e["src"] or e["dst"]
            e["label"] = byid.get(e["chan"]) or ANCHORS.get(e["chan"], "")

    return {
        "size": len(data),
        "name": next((s for o, s in runs if o == 0x14), "?"),
        "can": canmsgs,
        "channels": chans,
        "pairs": pairs,
        "fields": fields,
        "screens": screens,
        "events": events,
        "devices": parse_pins(data, {c["id"]: c["long"] for c in chan_recs}),
        "alarms": [s for s in names if s in ("OVER RPM", "ENGINE HOT", "BATTERY LOW")],
        "buttons": [s for s in names if s in ("Ref Lap Reset", "Session Reset")],
        "cals": sorted({s for s in names if s in (
            "Eclipse 100mm", "Eclipse 150mm", "Bosch 0 280 130 026",
            "E888 Expander Thermocouple", "C1xx Internal Battery Voltage",
            "C1xx Internal Temperature")}),
        "display": next((s for s in names if "Fixed Layout" in s), ""),
    }

