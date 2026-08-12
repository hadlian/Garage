#!/usr/bin/env python3
"""MoTeC M800 calibration (.e35), ECU Manager 3.5.

Undocumented binary, fixed 72 KB, and it carries no field names at all — not one
channel, sensor or output name as text. Everything known about it was won by
controlled edit: change one setting in ECU Manager, Save As, diff. The offsets
and the evidence are in formats/e35_map.json.

Channel names come from ECU Manager's own list, mined out of WinEMP.exe into
formats/e35_names.json, and the .e35's channel ids index it ZERO-BASED: id 0 is
RPM. That resolves 78 of this car's 79 data-set entries.

It used to resolve 17. Names were taken from MoTeC's master.chl — the DASH's
list, and 1-based — which agrees with ECU Manager's for the first sixteen
entries and then diverges, so naming had to stop at id 26 and everything past
it printed as a bare number. Both the off-by-one and the divergence were
invisible while only the head was checked. Anything holding an .e35 id belongs
in channel_name(); ANCHORS and parse_master_chl are the dash's space.
"""
import json, pathlib, re, struct

from .binary import ascii_runs, cstr

FORMATS = pathlib.Path(__file__).parents[1] / "formats"


EMPTY = 0x7FFF

# Reference data, committed rather than read from a MoTeC install. See
# formats/m800_channels.json for how it was derived and why names stop where they do.
CHANNELS_JSON = FORMATS / "m800_channels.json"
_CH = (json.loads(CHANNELS_JSON.read_text(encoding="utf-8"))
       if CHANNELS_JSON.exists() else {})
# ANCHORS is the DASH's id space, not the M800's — 1-based, from master.chl and
# validated against ECU Manager's Layouts/Z4.cml. motec_c1212 imports it for
# exactly that reason. Do NOT resolve an .e35 channel id through it: the two
# spaces differ by one, and the head of the two lists agreeing is what hid that
# for months. dash id 1 is RPM; .e35 id 1 is Throttle Position.
ANCHOR_MAX = _CH.get("anchor_max", 26)
ANCHORS = {int(k): v for k, v in (_CH.get("anchors") or
                                  {"1": "RPM", "3": "MAP", "4": "Air Temp",
                                   "5": "Engine Temp", "6": "Lambda 1",
                                   "26": "Bat V"}).items()}

# ECU Manager's own channel list, mined from WinEMP.exe. This is the M800's id
# space and it is ZERO-BASED: id 0 is RPM. See formats/e35_map.json,
# channel_id_base, for the evidence — a Custom Data Sets screenshot resolving
# 16 of 18 rows, the diag arrays' channel order, the Input Pins "Other" tab's
# row order, and the pin array decoding 25 of 25 assignments through it.
NAMES_JSON = FORMATS / "e35_names.json"


def _channel_list():
    if not NAMES_JSON.exists():
        return []
    for run in json.loads(NAMES_JSON.read_text(encoding="utf-8")).get("runs", []):
        if run["names"][:1] == ["RPM"]:
            return run["names"]
    return []


CHANNELS = _channel_list()


def channel_name(cid, default=None):
    """.e35 channel id -> name. Zero-based into ECU Manager's own list.

    Returns `default` past the end of the extracted run rather than guessing;
    this car's data sets reach id 391 while the run holds 376 names, so a
    handful still come out bare, and bare is the honest answer for those.
    """
    return CHANNELS[cid] if 0 <= cid < len(CHANNELS) else default


def parse_master_chl(path=None):
    """id -> channel name in the DASH's 1-based space, from master.chl.

    Kept for the dash and for provenance. It was used to name .e35 channels
    until 2026-08-11 and was wrong to be — off by one, and diverging outright
    past id 16, which is why naming had to stop at ANCHOR_MAX. Use
    channel_name() for anything holding an .e35 id.
    """
    return {int(k): v for k, v in (_CH.get("names") or {}).items()}


DSET_BASE, DSET_COUNT, DSET_LEN = 0x3A, 2, 64


def parse_datasets(data, base=DSET_BASE, count=DSET_COUNT, size=DSET_LEN):
    """M800 custom data sets: `count` fixed sets of `size` 16-bit channel ids.

    The region is 0x3A–0x139 — 128 slots — and 0x7FFF marks an unused slot.

    TWO sets of 64, corrected 2026-08-11 from a screenshot of ECU Manager's
    own Custom Data Sets dialog. It had been read as EIGHT sets of 16, on
    three observations that were all real and none of which actually chose
    between the two readings:

      * a partly-filled set keeps its empties at the END — true either way;
      * a whole 16-slot run can be empty with populated slots on both sides —
        that run is slots 48-63, which under 2 x 64 is simply set 1's trailing
        empties before set 2 begins at slot 64;
      * the same id appears twice (5 and 6 at slots 5-6 and again at 36-37) —
        under 8 x 16 that is "two different sets", under 2 x 64 it is one set
        listing two channels twice, which a logging template may legitimately do.

    What settles it is the dialog: it has exactly TWO tabs, Custom Set 1 and
    Custom Set 2, and Custom Set 1 shows at least 18 items — more than a
    16-slot set can hold. Item N of the dialog is slot N-1 of the region, and
    item 18 is slot 17, which holds id 34. The 8 x 16 reading cannot produce an
    18th item at all.

    This is why the region reads 79 entries "across 5 sets": 48 used in set 1
    (slots 0-47) and 31 in set 2 (slots 64-94). Under the old reading those
    same bytes looked like five populated 16-slot sets with gaps.

    Slot 0 of set 0 holds 0 rather than 0x7FFF on both populated tunes, and the
    dialog confirms it: item 1 of Custom Set 1 is RPM, which is channel id 0.
    It is a real id, not a placeholder — see CHANNEL_NAMES for the id base.
    """
    sets = []
    for s in range(count):
        off = base + s * size * 2
        slots = [struct.unpack_from("<H", data, off + 2 * i)[0] for i in range(size)]
        ids = [x for x in slots if x != EMPTY]
        sets.append({"n": s, "off": off, "ids": ids,
                     "trailing_gap": ids != [x for x in slots[:len(ids)]]})
    return sets



_SIZES = {"u8": 1, "u16": 2}


PIN_BASE = 0x08932          # + channel id, one byte per channel


def decode_input_resource(v):
    """Stored byte -> the input pin, in ECU Manager's own naming.

    Solved 2026-08-11 against a full set of Input Pins Setup screenshots: the
    codes interleave the M800's two analog families, then run through its own
    digital inputs and the expander's.

        1..16   odd  -> AV1..AV8   ((v+1)//2)
                even -> AT1..AT8   (v//2)
        17..20       -> Dig1..Dig4      (the M800's own digital inputs)
        21..24       -> Ex D1..Ex D4    (the E888's digital inputs)
        25..40       -> Ex A1..Ex A16   (the E888's analog; A9-A14 are TC1-TC6)
        0            -> not configured

    The Dig/Ex D boundary is the part that had to be earned. Both blocks are
    four consecutive codes and either split reproduces most of a screenshot;
    what separates them is that Lambda 1 and 2 read Dig1/Dig2 on screen while
    the four wheel speeds read Ex D1..D4, and only this split puts both right
    at once. With it, the decode matches all 25 assignments legible across the
    seven tabs, with nothing left over.
    """
    if not v:
        return None
    if v <= 16:
        return ("AV%d" if v % 2 else "AT%d") % ((v + 1) // 2 if v % 2 else v // 2)
    if v <= 20:
        return "Dig%d" % (v - 16)
    if v <= 24:
        return "Ex D%d" % (v - 20)
    return "Ex A%d" % (v - 24)


def read_input_pins(data, names=None, limit=64):
    """Which pin each channel reads from — the pinout, straight out of the file.

    One byte per channel at PIN_BASE + channel id, zero meaning unconfigured.
    This repo spent a long time believing the .e35 could not answer this: the
    map's own prose said the pinout "is not recoverable here", and the Z4's was
    kept as a hand transcription of photographs. It is recoverable, and this
    reads it.

    Two things pinned the index, both stronger than a value fit. The pattern of
    zeros matches the pattern of unconfigured channels on the screens for 42 of
    42 channels — every blank row zero, every populated row not. And two blocks
    33 positions apart, the six EGTs and the four wheel speeds, land at the same
    channel-id offset, which no coincidence of alignment produces.

    Returns {channel id: pin}, configured channels only.
    """
    out = {}
    for cid in range(limit):
        o = PIN_BASE + cid
        if o >= len(data):
            break
        pin = decode_input_resource(data[o])
        if pin:
            out[cid] = pin
    return out


def read_mapped(data, map_path=None):
    """Read every simple field the offset map locates, using the map as the spec.

    This is the map earning its keep. Its offsets, element types and counts were
    won by controlled edit and written down as documentation; here they are used
    as the reader, so a page showing "the aux table reads 05 06 09 09 0B 03"
    shows what is in the file in front of it rather than what someone typed
    after looking once. Open a different tune and the numbers follow.

    Fields whose stride is not their element size are skipped — the custom data
    sets are 8 groups of 16 at a 32-byte stride and have parse_datasets for
    exactly that reason. Skipped fields are returned with values=None rather
    than dropped, so nothing goes quiet.
    """
    spec = json.loads((pathlib.Path(map_path) if map_path else
                       FORMATS / "e35_map.json").read_text(encoding="utf-8"))
    out = {}
    for f in spec.get("fields", []):
        elem, off = f.get("element"), f.get("offset")
        rec = {"offset": off, "element": elem, "status": f.get("status"),
               "encoding": f.get("encoding"), "index_base": f.get("index_base", 0),
               "group": f.get("group"), "values": None}
        try:
            base = int(str(off), 16)
        except (TypeError, ValueError):
            out[f["name"]] = rec
            continue
        size = _SIZES.get(elem)
        stride = f.get("stride", size)
        count = f.get("count", 1)
        if elem == "asciiz":
            rec["values"] = [cstr(data, base, 64)]
        elif size and stride == size and base + count * size <= len(data):
            fmt = "<B" if size == 1 else "<H"
            rec["values"] = [struct.unpack_from(fmt, data, base + i * stride)[0]
                             for i in range(count)]
        out[f["name"]] = rec
    return out


def aux_function_names(map_path=None):
    """The auxiliary-output function list, in ECU Manager's screen order.

    Display order only — the stored byte is the FUNCTION NUMBER (directly for
    0-9, the function minus 90 for the 100-series), not a position in this
    list; the position+1 rule is retired. See formats/e35_map.json,
    encodings.aux_function.
    """
    spec = json.loads((pathlib.Path(map_path) if map_path else
                       FORMATS / "e35_map.json").read_text(encoding="utf-8"))
    enc = (spec.get("encodings") or {}).get("aux_function") or {}
    return enc.get("order") or []


def digital_input_functions(data, map_path=None):
    """Dig In 1-4 and Sw In 1-6, and what each is set to.

    Returns [(input name, stored byte, function name or None)]. The function
    name is read as the byte's position in ECU Manager's Digital Input
    Functions list, and only ONE value is anchored — 1, Speed Measure, which
    the input resource array corroborates by putting the four wheel-speed
    channels on Dig1-Dig4. Everything else is the same inference that was wrong
    for the aux outputs, so unanchored values come back flagged rather than
    named as fact. See formats/e35_map.json, encodings.digital_input_function.
    """
    spec = _load_map(map_path)
    enc = (spec.get("encodings") or {}).get("digital_input_function") or {}
    names, anchored = enc.get("names") or {}, enc.get("anchored") or {}
    order = enc.get("input_order") or []
    out = []
    for i, label in enumerate(order):
        b = data[0x06FA4 + i]
        nm = names.get(str(b))
        # A trailing "?" is the whole point: it separates the two values this
        # repo can defend from the thirty it is merely reading off a list.
        out.append((label, b, nm if str(b) in anchored else
                    (nm + "?" if nm else None)))
    return out


def _load_map(map_path=None):
    return json.loads((pathlib.Path(map_path) if map_path else
                       FORMATS / "e35_map.json").read_text(encoding="utf-8"))


def _axis_sites(data, off, window, fmt, default_raw=None):
    """Used sites of an axis, and where they came from.

    Returns (raw sites, source). A stored axis is the strictly-ascending run
    from slot 0 — the run, not a trailing-zero trim, because unused table
    slots hold stale leftovers: fuel row 0 reads real values through column 18
    and a stale 22.0 at column 19, exactly where the axis run ends. See the
    map's calibration_tables.leftover_values.

    An ALL-ZERO allocation is not garbage, it is a state. Where the map gives
    default_raw it means "the default axis, too big to fit this allocation" —
    the ign load axis's 21 default sites in an 11-slot record (the factory
    file's 21 rows of 10.0 deg prove it). Without default_raw it means a
    single-site axis, load 0 only — the non-lineage files zero the comp load
    slots and confine comp content to row 0, while files whose axis IS the
    storable default store it explicitly.
    """
    vals = [struct.unpack_from(fmt, data, off + 2 * i)[0] for i in range(window)]
    if not any(vals):
        if default_raw is not None:
            return list(default_raw), "default"
        return [0], "single-site"
    n = 1
    for i in range(1, window):
        if vals[i] > vals[i - 1]:
            n += 1
        else:
            break
    return vals[:n], "stored"


_FMT = {"u16": "<H", "s16": "<h", "u8": "<B", "s8": "<b"}


def read_tables(data, map_path=None):
    """The main fuel and ignition tables, sized by their axes.

    Returns {table name: {unit, x, y, rows, warnings}} where rows[i][j] is the
    scaled value at y site i, x site j — row 0 is the BOTTOM row of the ECU
    Manager grid. Everything (offsets, strides, scales, axis windows) comes from
    the map's calibration_tables.tables, so this reads whatever the evidence
    says and nothing more.

    Axis semantics cover every file lineage seen so far: a stored axis is the
    ascending run, an all-zero allocation is the default axis where the map
    declares one (ign load: 21 default sites cannot fit the 11-slot record)
    and a single-site axis where it does not (the comp tables' load-0-only
    state). Each axis reports its source. When an allocation holds nonzero
    values with no ascending run — genuine garbage or a wrong offset — the
    table is returned empty with a warning rather than sized by a guess.
    """
    spec = _load_map(map_path)
    out = {}
    for t in (spec.get("calibration_tables") or {}).get("tables", []):
        base = int(t["values_offset"], 16)
        stride = int(t["row_stride"], 16)
        vfmt = _FMT[t.get("element", "s16")]
        vscale = t.get("scale", 1)
        axes, warnings = {}, []
        for key in ("x_axis", "y_axis"):
            a = t[key]
            sites, source = _axis_sites(data, int(a["offset"], 16), a["window"],
                                        _FMT[a.get("element", "u16")],
                                        a.get("default_raw"))
            axes[key] = {"name": a["name"], "source": source,
                         "values": [v * a.get("scale", 1) for v in sites]}
            if source == "stored" and len(sites) < 2:
                warnings.append(f"{a['name']} axis at {a['offset']} has no "
                                "ascending run — garbage or a wrong offset; "
                                "table not read")
        rows = []
        if not warnings:
            if len(axes["x_axis"]["values"]) > t["col_slots"]:
                warnings.append("x axis run exceeds the table's column slots")
            else:
                esz = struct.calcsize(vfmt)   # comp tables are one byte per cell
                for r in range(len(axes["y_axis"]["values"])):
                    off = base + r * stride
                    rows.append([struct.unpack_from(vfmt, data, off + esz * c)[0]
                                 * vscale
                                 for c in range(len(axes["x_axis"]["values"]))])
        out[t["name"]] = {"unit": t.get("unit"), "status": t.get("status"),
                          "scale": vscale,
                          "x": axes["x_axis"], "y": axes["y_axis"],
                          "rows": rows, "warnings": warnings}
    return out


def write_table_cell(data, table, y_value, x_value, value, map_path=None):
    """A new calibration with one cell of one main table changed.

    Addressed by AXIS VALUES (y_value=0, x_value=500 is the load-0 500-RPM
    cell), which must match a site exactly — no interpolation, because a near
    miss here would silently tune the wrong cell. Returns (new bytes, old
    scaled value). The input is never modified; writing a FILE is the caller's
    decision and overwriting one should be nobody's.

    There is no checksum to maintain — the map's no_global_checksum is what
    makes this a two-byte operation.
    """
    spec = _load_map(map_path)
    t = next(x for x in spec["calibration_tables"]["tables"]
             if x["name"] == table)
    tab = read_tables(data, map_path)[table]
    if tab["warnings"]:
        raise ValueError(f"{table}: axes unresolved for this file: "
                         f"{'; '.join(tab['warnings'])}")
    try:
        r = tab["y"]["values"].index(y_value)
        c = tab["x"]["values"].index(x_value)
    except ValueError:
        raise ValueError(
            f"{table} has no site ({tab['y']['name']}={y_value}, "
            f"{tab['x']['name']}={x_value}); sites are "
            f"{tab['y']['values']} by {tab['x']['values']}") from None
    vfmt = _FMT[t.get("element", "s16")]
    off = (int(t["values_offset"], 16) + r * int(t["row_stride"], 16)
           + struct.calcsize(vfmt) * c)
    raw = int(round(value / t.get("scale", 1)))
    new = bytearray(data)
    struct.pack_into(vfmt, new, off, raw)
    return bytes(new), tab["rows"][r][c]


SCHEMA_JSON = FORMATS / "e35_schema.json"


def load_schema(path=None, include_conflicts=False):
    """The typed-but-unnamed structure records mined from WinEMP.exe.

    Each record types a region — offset, cols x rows, cell size, scale,
    display limits — and names nothing. Records flagged conflicts_anchor
    describe an OLDER firmware's layout of the same addresses and are
    excluded unless asked for; the flag was set by checking every record
    against the twelve screenshot/log anchors. See formats/e35_schema.json
    for provenance and the extraction story.
    """
    p = pathlib.Path(path) if path else SCHEMA_JSON
    if not p.exists():
        return []
    recs = json.loads(p.read_text(encoding="utf-8")).get("records", [])
    return [r for r in recs if include_conflicts or not r.get("conflicts_anchor")]


def schema_record(e35_offset, path=None):
    """The schema record whose region starts at this offset, or None."""
    return next((r for r in load_schema(path) if r["e35"] == e35_offset), None)


def read_block(data, rec):
    """One schema record's region as rows of scaled values.

    Full ALLOCATION, not used extent — the schema knows how big a table is,
    never how much of it the current axes reach; that linkage still lives
    only in the named map entries. Signedness follows the record's display
    minimum, which reproduces every named table's encoding.
    """
    base = {1: "b", 2: "h", 4: "i"}[rec["size"]]
    fmt = "<" + (base if rec["min"] < 0 else base.upper())
    stride = rec["cols"] * rec["size"]
    return [[struct.unpack_from(fmt, data, rec["e35"] + r * stride + c * rec["size"])[0]
             * rec["scale"] for c in range(rec["cols"])]
            for r in range(rec["rows"])]


def block_state(rows):
    """zero | uniform | flat-rows | shaped — the cheapest useful triage."""
    flat = [v for row in rows for v in row]
    if not any(flat):
        return "zero"
    if len(set(flat)) == 1:
        return "uniform"
    if len(rows) > 1 and all(r == rows[0] for r in rows[1:]):
        return "flat-rows"
    return "shaped"


def set_config_name(data, name, map_path=None):
    """A copy of the calibration with the config name string replaced.

    Every written test file gets a new name because ECU Manager's title bar
    shows the INTERNAL name, not the filename — a verification copy that kept
    the original's name proved indistinguishable from the original on screen,
    and one wrong-file reading cost an afternoon. See the map's
    calibration_tables.round_trip.
    """
    f = next(x for x in _load_map(map_path)["fields"]
             if x["name"] == "Config name string")
    lo, hi = int(f["offset"], 16), int(f["end"], 16)
    raw = name.encode("ascii")[:hi - lo]
    new = bytearray(data)
    new[lo:hi + 1] = raw + b"\x00" * (hi + 1 - lo - len(raw))
    return bytes(new)


def parse_ecu(path, tunes_dir=None):
    data, runs = ascii_runs(path, 4)
    name = next((s for o, s in runs if 0x2c00 < o < 0x2d00), "?")
    notes = [s for o, s in runs if 0x80f0 <= o < 0x8200 and any(c.isalpha() for c in s)]
    # most printable runs in this file are table data that happens to be ASCII;
    # require real lexical variety and drop the config name, shown separately
    ident = [s for o, s in runs
             if (o < 0x80f0 or o >= 0x8200)
             and re.fullmatch(r"[A-Za-z][\w ]{3,}", s)
             and len(set(s.strip())) >= 5 and s != name]
    sets = parse_datasets(data)
    chans, n = [], 0
    for t in sets:
        for x in t["ids"]:
            n += 1
            # id 0 is RPM, not "not established". It used to be rendered as the
            # latter because naming was 1-based and a zero id had nowhere to go.
            chans.append({"n": n, "set": t["n"], "id": x,
                          "name": channel_name(x, ""),
                          "beyond": channel_name(x) is None, "zero": False})

    # Sibling tunes: how many channels each selects. This is what establishes the
    # region as a user-built list rather than fixed data — the factory Start.e35
    # leaves it empty. The directory is the caller's to name, because which tunes
    # are siblings is a fact about a car and not about the format.
    peers = []
    tunes_dir = pathlib.Path(tunes_dir) if tunes_dir else None
    for p in sorted(tunes_dir.glob("*.e35")) if tunes_dir and tunes_dir.is_dir() else []:
        try:
            ps = parse_datasets(p.read_bytes())
            peers.append({"file": p.name,
                          "n": sum(len(t["ids"]) for t in ps),
                          "sets": [t["ids"] for t in ps],
                          "ids": [x for t in ps for x in t["ids"]]})
        except OSError:
            pass

    return {"size": len(data), "name": name, "notes": notes, "other": ident,
            "sets": sets, "channels": chans, "peers": peers,
            "have_names": bool(CHANNELS)}

