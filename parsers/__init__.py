"""Parsers, one per FILE FORMAT — never one per car.

A car's builder imports what it needs from here. Nothing in this package knows
which vehicle it is reading, and nothing in it renders: a parser returns plain
dicts and lists, and what to draw is somebody else's problem.

    motec_pdm     MoTeC PDM configuration (.pdm) — XML, fully documented by itself
    motec_c1212   MoTeC C1212 dash (.c1212v64) — undocumented binary
    motec_e35     MoTeC M800 calibration (.e35) — undocumented binary
    motec_m1pkg   MoTeC M1 package (.m1pkg, .m1pkg-archive)
    motec_ld      MoTeC logged data (.ld) — binary, self-describing channel list
    aim_zconf     AiM RaceStudio 3 archive (.zconf2, .zconfig) — zip of XML
    aim_xrk       AiM RaceStudio 3 logged data (.xrk) — undocumented binary
    maxxecu_save  MaxxECU calibration (.MaxxECU-save) — XML, every value named
    maxxecu_log   MaxxECU logged data (.MaxxECU-Zip-log) — zip of tab-separated text
    hp_tuners_hpt HP Tuners VCM Editor tune (.hpt) — opaque vendor container
    hp_tuners_htt HP Tuners VCM Editor template (.htt) — structured values/tables
    haltech_nsp   Haltech NSP map (.nexmap) — AES-encrypted zip, envelope only;
                  and the tables copied out of NSP (.nsptables manifest + text)
    binary       low-level helpers the binary formats share

The offset maps that say what has been located inside the undocumented formats,
and the evidence for each entry, live in formats/ beside this package.

REGISTRY below is the one place that knows which extension is which format and
how to call each parser uniformly. It exists for the callers that dispatch on a
file rather than import a format by name — the intake step that answers "can
the garage read this?", the generic builder, the diff command. Car builders
keep importing their formats directly; the registry adds a path, it does not
replace one.

The uniform entry point is parse(path, car_dir=..., device=...): every format
is called the same way, and the two context arguments exist because of the rule
stated in README.md — a parser takes no car-specific paths, so anything a
parser needs beyond the file (the e35's sibling-tunes directory) must be handed
in by a caller that knows the car. Here that means resolving it from the
device's own car.json entry.
"""
import importlib
import pathlib
import struct

# --------------------------------------------------------------- content checks
# A sniff answers "do these bytes look like this format?" from the head of the
# file alone. True/False is evidence, None means the format has no check worth
# trusting. Extension decides the format; the sniff only corroborates — it is
# what lets the intake step warn when a file's name and its bytes disagree.
#
# Each check states its basis, per the house rule. Two formats have none:
# .c1212v64 because the repo holds exactly one sample and a signature inferred
# from one file is the one-anchor mistake this repo has already made once, and
# nothing here for formats/ to cite.

def _sniff_zconf(head, size):
    # Zip local-file-header magic. The archive is a zip of XML + compiled .cff.
    # A Haltech .nexmap is a zip too; its one member is refused by name.
    return head[:4] == b"PK\x03\x04" and not _sniff_nexmap(head, size)


def _sniff_nexmap(head, size):
    # A zip whose first member is `_map` (name length 4 at byte 26, name at
    # 30), encrypted (flag bit 0) with WinZip AES (method 99 at byte 8). One
    # map observed, in three copies - advisory, see formats/haltech_nsp_map.json.
    if len(head) < 34 or head[:4] != b"PK\x03\x04":
        return False
    flags, method = struct.unpack_from("<HH", head, 6)
    namelen = struct.unpack_from("<H", head, 26)[0]
    return namelen == 4 and head[30:34] == b"_map" and bool(flags & 1) and method == 99


def _sniff_nsptables(head, size):
    # Our own manifest, so the check is ours to define: a JSON object naming
    # its format as "haltech_nsp_tables" inside the 64-byte head.
    h = head[3:] if head[:3] == b"\xef\xbb\xbf" else head
    return h.lstrip()[:1] == b"{" and b'"haltech_nsp_tables"' in h


def _sniff_pdm(head, size):
    # The .pdm is a plain XML document; every export observed starts with the
    # declaration. Tolerate a UTF-8 BOM and leading whitespace.
    # Any XML passes, because the repo holds one .pdm and a root element read
    # off one file is the one-anchor mistake. A MaxxECU tune is XML too, and its
    # root is known, so that one is refused by name.
    h = head[3:] if head[:3] == b"\xef\xbb\xbf" else head
    return h.lstrip()[:5] == b"<?xml" and b"<MaxxECUSettingsFile" not in head


def _sniff_m1pkg(head, size):
    # The two container forms motec_m1pkg.unwrap() accepts: the compressed
    # archive (ffff0000 + "Mo" outer header) and the bare record tree ("Mo").
    return (head[:4] == b"\xff\xff\x00\x00" and head[4:6] == b"Mo") \
        or head[:2] == b"Mo"


def _sniff_e35(head, size):
    # Observed on all 16 committed tunes, 2021–2025, three lineages: bytes 0–1
    # are zero and bytes 4–7 read 0x15E little-endian. Advisory — an
    # observation over this repo's files, not a documented magic.
    return head[:2] == b"\x00\x00" and head[4:8] == b"\x5e\x01\x00\x00"


def _sniff_maxxecu_save(head, size):
    # Every tune observed (this car's two, the log's embedded one, MTune's
    # shipped defaults and all 113 of its engine base maps) is single-byte XML
    # whose root,
    # <MaxxECUSettingsFile>, ends at byte 62 - inside the 64-byte head. A BOM'd
    # UTF-16 file would push it out of reach; none has been seen, so that case
    # answers None rather than guess.
    if head[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return None
    return head.lstrip()[:5] == b"<?xml" and b"<MaxxECUSettingsFile" in head


def _sniff_maxxecu_log(head, size):
    # A zip whose first member is one of the three an MTune log archive holds.
    # The local header puts the member name at byte 30; only its start fits in
    # the head, so this matches on the observed prefixes. A .zconf2's first
    # member is not named any of these.
    if head[:4] != b"PK\x03\x04":
        return False
    return head[30:].startswith((b"Embedded Tune ", b"log_", b"fileinfo"))


def _sniff_xrk(head, size):
    # Every .xrk observed opens with the configuration record. Same <hXXXX
    # grammar the .zconf2's compiled .cff files use — same vendor.
    return head[:5] == b"<hCNF"


def _sniff_xc1(head, size):
    # Structural: a 4-byte little-endian plaintext length that fits inside the
    # body, and a body that is a whole number of 16-byte AES blocks. Not a
    # magic number — the format has none, the file is ciphertext from byte 4.
    if len(head) < 8 or size < 20:
        return False
    plain = struct.unpack_from("<I", head, 0)[0]
    return (size - 4) % 16 == 0 and 0 < plain <= size - 4


def _sniff_ld(head, size):
    # Structural, not magic: the header's two pointers (meta at +0x08, data at
    # +0x0C — see motec_ld) must be nonzero and land inside the file, with room
    # for at least one 124-byte channel block. Text and other binaries read as
    # huge or tiny pointers and fail.
    if len(head) < 16:
        return False
    meta_ptr, data_ptr = struct.unpack_from("<II", head, 8)
    return 0 < meta_ptr and meta_ptr + 124 <= size and 0 < data_ptr <= size


def _htt_layout(head):
    # A template's last three header words are zero and its first enum record
    # (u16 count, u32 ID, u8 length, text) is readable; the one .hpt sample has
    # non-zero bytes at 8..19. One sample of each, so a corroborator, not proof.
    if len(head) < 22 or any(head[8:20]):
        return False
    count = int.from_bytes(head[20:22], "little")
    if count == 0:
        return True
    if len(head) < 27:
        return False
    text = head[27:27 + head[26]]
    return bool(text) and all(32 <= b < 127 for b in text)


def _sniff_hpt(head, size):
    # Both HP Tuners containers open with "HPT "; a saved tune is the one
    # without the template's structure. hpt_map.json keeps the one-sample limit.
    return head[:4] == b"HPT " and not _htt_layout(head)


def _sniff_htt(head, size):
    return size >= 22 and head[:4] == b"HPT " and _htt_layout(head)


# ------------------------------------------------------------- parse adapters
# Lazy imports: dispatching callers should not pay for (or depend on) every
# format module just to read one file, and existing direct imports are
# untouched either way.

def _parse_zconf(path, car_dir, device):
    return importlib.import_module("parsers.aim_zconf").parse(path)


def _parse_pdm(path, car_dir, device):
    return importlib.import_module("parsers.motec_pdm").parse_pdm(path)


def _parse_c1212(path, car_dir, device):
    return importlib.import_module("parsers.motec_c1212").parse_dash(path)


def _parse_e35(path, car_dir, device):
    # Which tunes are siblings is a fact about a car, recorded in its car.json
    # device entry; resolved here so the parser itself never reaches for one.
    tunes = None
    if car_dir and device and device.get("siblings"):
        tunes = pathlib.Path(car_dir) / "source" / device["siblings"]
    return importlib.import_module("parsers.motec_e35").parse_ecu(path, tunes)


def _parse_m1pkg(path, car_dir, device):
    return importlib.import_module("parsers.motec_m1pkg").describe(path)


def _parse_xc1(path, car_dir, device):
    return importlib.import_module("parsers.aim_xc1").parse(path)


def _parse_ld(path, car_dir, device):
    return importlib.import_module("parsers.motec_ld").parse_log(path)


def _parse_xrk(path, car_dir, device):
    return importlib.import_module("parsers.aim_xrk").parse_log(path)


def _parse_maxxecu_save(path, car_dir, device):
    return importlib.import_module("parsers.maxxecu_save").parse(path)


def _parse_maxxecu_log(path, car_dir, device):
    return importlib.import_module("parsers.maxxecu_log").parse_log(path)


def _parse_hp_tuners_hpt(path, car_dir, device):
    return importlib.import_module("parsers.hp_tuners_hpt").parse(path)


def _parse_hp_tuners_htt(path, car_dir, device):
    # VCM Editor's names export is a separate file the car keeps beside the
    # template; car.json names it, as it names the e35's sibling tunes.
    names = None
    if car_dir and device and device.get("catalog"):
        names = pathlib.Path(car_dir) / "source" / device["catalog"]
    return importlib.import_module("parsers.hp_tuners_htt").parse(path, names)


def _parse_haltech_nexmap(path, car_dir, device):
    return importlib.import_module("parsers.haltech_nsp").describe_nexmap(path)


def _parse_haltech_nsp_tables(path, car_dir, device):
    return importlib.import_module("parsers.haltech_nsp").parse_tables(path)


# The format names are the ones car.json already uses in its "format" fields —
# the registry keys and the manifests must agree, and test_registry.py checks
# that they do. "map" names the formats/ file carrying the evidence for what
# has been located inside the format, "" where knowledge lives in the parser's
# own docstring instead.
REGISTRY = {
    "aim_zconf": {
        "label": "AiM RaceStudio 3 archive",
        "ext": (".zconf2", ".zconfig"),
        "kind": "structured",
        "map": "",
        "sniff": _sniff_zconf,
        "parse": _parse_zconf,
    },
    "motec_pdm": {
        "label": "MoTeC PDM configuration",
        "ext": (".pdm",),
        "kind": "structured",
        "map": "pdm_operators.json",
        "sniff": _sniff_pdm,
        "parse": _parse_pdm,
    },
    "motec_c1212": {
        "label": "MoTeC C1212 dash",
        "ext": (".c1212v64",),
        "kind": "opaque",
        "map": "c1212_map.json",
        "sniff": None,
        "parse": _parse_c1212,
    },
    "motec_e35": {
        "label": "MoTeC M800 calibration",
        "ext": (".e35",),
        "kind": "opaque",
        "map": "e35_map.json",
        "sniff": _sniff_e35,
        "parse": _parse_e35,
    },
    "motec_m1pkg": {
        "label": "MoTeC M1 package",
        "ext": (".m1pkg", ".m1pkg-archive"),
        "kind": "structured",
        "map": "m1pkg_map.json",
        "sniff": _sniff_m1pkg,
        "parse": _parse_m1pkg,
    },
    "motec_ld": {
        "label": "MoTeC logged data",
        "ext": (".ld",),
        "kind": "structured",
        "map": "",
        "logs": True,
        "sniff": _sniff_ld,
        "parse": _parse_ld,
    },
    "aim_xc1": {
        "label": "AiM encrypted stream definition",
        "ext": (".xc1",),
        "kind": "structured",
        "map": "",
        "sniff": _sniff_xc1,
        "parse": _parse_xc1,
    },
    "aim_xrk": {
        "label": "AiM RaceStudio 3 logged data",
        "ext": (".xrk",),
        "kind": "opaque",
        "map": "aim_xrk_map.json",
        "logs": True,
        "sniff": _sniff_xrk,
        "parse": _parse_xrk,
    },
    # Extensions are lowercase because detect() lowercases the suffix; MTune
    # writes them as .MaxxECU-save and .MaxxECU-Zip-log.
    "maxxecu_save": {
        "label": "MaxxECU calibration",
        "ext": (".maxxecu-save",),
        "kind": "structured",
        "map": "maxxecu_map.json",
        "sniff": _sniff_maxxecu_save,
        "parse": _parse_maxxecu_save,
    },
    "maxxecu_log": {
        "label": "MaxxECU logged data",
        "ext": (".maxxecu-zip-log",),
        "kind": "structured",
        "map": "maxxecu_map.json",
        "logs": True,
        "sniff": _sniff_maxxecu_log,
        "parse": _parse_maxxecu_log,
    },
    "hp_tuners_hpt": {
        "label": "HP Tuners VCM Editor tune",
        "ext": (".hpt",),
        "kind": "opaque",
        "map": "hpt_map.json",
        "sniff": _sniff_hpt,
        "parse": _parse_hp_tuners_hpt,
    },
    "hp_tuners_htt": {
        "label": "HP Tuners VCM Editor template",
        "ext": (".htt",),
        "kind": "structured",
        "map": "htt_map.json",
        "sniff": _sniff_htt,
        "parse": _parse_hp_tuners_htt,
    },
    "haltech_nexmap": {
        "label": "Haltech NSP map",
        "ext": (".nexmap",),
        "kind": "opaque",
        "map": "haltech_nsp_map.json",
        "sniff": _sniff_nexmap,
        "parse": _parse_haltech_nexmap,
    },
    # A manifest this repo defines: NSP's table copies carry no axes, so the
    # car writes them down beside the text files. See parsers/haltech_nsp.py.
    "haltech_nsp_tables": {
        "label": "Haltech NSP table exports",
        "ext": (".nsptables",),
        "kind": "structured",
        "map": "haltech_nsp_map.json",
        "sniff": _sniff_nsptables,
        "parse": _parse_haltech_nsp_tables,
    },
}

_BY_EXT = {ext: name for name, f in REGISTRY.items() for ext in f["ext"]}

#: The formats that are RUN DATA rather than configuration. Which is which is
#: the registry's fact, for the same reason the extensions are: garage.py's
#: add-log has to refuse a config and accept any log, and it had been doing the
#: first half by naming ".ld" in its own code. That kept the .xrk out of the
#: catalog for as long as the reader existed, which is exactly the drift this
#: table exists to prevent.
LOG_FORMATS = tuple(n for n, f in REGISTRY.items() if f.get("logs"))


def detect(path):
    """Format name for a file, by extension. None means the garage cannot read
    it — which is an answer, not an error: the M3's harness PDF detects as None
    and that is correct, its facts are hand-entered."""
    return _BY_EXT.get(pathlib.Path(path).suffix.lower())


def sniff(path, fmt=None):
    """Do the file's bytes corroborate its format? True/False, or None when the
    format has no content check (or the file has no known format at all)."""
    fmt = fmt or detect(path)
    entry = REGISTRY.get(fmt)
    if entry is None or entry["sniff"] is None:
        return None
    path = pathlib.Path(path)
    with path.open("rb") as fh:
        head = fh.read(64)
    return entry["sniff"](head, path.stat().st_size)


def parse(path, fmt=None, car_dir=None, device=None):
    """Parse any known format through one signature.

    fmt defaults to detect(path). car_dir and device carry the car context a
    format may need (today: the e35's sibling-tunes directory, from the
    device's car.json entry); formats that need nothing ignore them.
    """
    fmt = fmt or detect(path)
    if fmt not in REGISTRY:
        known = ", ".join(sorted(x for e in REGISTRY.values() for x in e["ext"]))
        raise ValueError(
            f"no parser for {pathlib.Path(path).name!r} — known extensions: {known}")
    return REGISTRY[fmt]["parse"](pathlib.Path(path), car_dir, device)
