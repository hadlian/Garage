#!/usr/bin/env python3
"""MaxxECU calibration (.MaxxECU-save), as saved by MaxxECU MTune.

Structured, and the second format here after the PDM that names every value
itself. The file is XML:

    <MaxxECUSettingsFile>
      <Fileinfo>  Softwareversion ECUHWVersion ECUFWVersion ECUFeatures
                  ECUSerial EcuHWType Edittime  </Fileinfo>
      <ECUSettingsItem name="Engine Cylcount">6</ECUSettingsItem>     x ~9,700
      <DynamicTable name="VE Table 1 data" ...>                       x ~280
        <DynamicTableAxis name="X|Y|Z" AxisCellCount= AxisDataSource=>v,v,..
        <DynamicTableData XSize= YSize=>row 0 \\n row 1 \\n ...
      </DynamicTable>

Values are already in engineering units (TPS Voltage Closed 1.924, not 1924).
A list setting is comma-separated; a table's data is one comma-separated row
per LINE, which is why a naive split on commas comes up Y-1 cells short.

Row i of a table pairs with Y-axis cell i, and column j with X cell j. The
order is read straight off the file, and that row 0 is the FIRST Y cell rather
than the last is confirmed against the ECU itself: a log's embedded tune, read
this way, reproduces the logged lambda target sample for sample (see
formats/maxxecu_map.json table_row_order and test_maxxecu.py).

AxisDataSource is a realtime channel index - the same id space the logs carry
in their column headers ("RPM [61]") and ecuRealtimeDataDefinitions.xml
defines. That is what names an axis.

Two traps, both observed on every file from this car:

- The declaration says encoding="utf-16" and the bytes are single-byte. An XML
  parser handed the bytes believes the declaration and fails. The text is
  decoded here by what the bytes ARE (a BOM means UTF-16, otherwise cp1252,
  which every byte observed is ASCII under anyway) and the declaration dropped.
- Option settings are numbers with no labels. "Engine Type" is 0; what 0 means
  is not in any definitions file MTune ships (they give range, scale and type
  only), so it is reported as 0 and nothing here names it.

MTune's own definitions - type, scale, range, unit class, and the firmware
version that introduced each setting - are vendored into
formats/maxxecu_defs.json by build_defs(), so a clone without MTune installed
reads the same. Regenerate after an MTune update:

    python parsers/maxxecu_save.py --build-defs "C:\\Program Files (x86)\\MaxxECU MTune"
"""
import hashlib, json, pathlib, re, sys
import xml.etree.ElementTree as ET

DEFS_PATH = pathlib.Path(__file__).parents[1] / "formats" / "maxxecu_defs.json"

#: Files build_defs reads from an MTune install. The settings file covers the
#: ECU; PDM1..n entries in a tune are defined by the PDM file. The v108 file is
#: for pre-1.08 firmware and is not read.
DEF_FILES = ("ecuSettingsDefinitions.xml", "pdmSettingsDefinitions.xml",
             "ecuRealtimeDataDefinitions.xml")

_DECL = re.compile(r"^\s*<\?xml[^>]*\?>")


def _defs():
    if not hasattr(_defs, "cache"):
        _defs.cache = json.loads(DEFS_PATH.read_text(encoding="utf-8"))
    return _defs.cache


def read_text(path):
    """The file as text, decoded by its bytes and not its declaration."""
    return decode(pathlib.Path(path).read_bytes())


def decode(raw):
    """Bytes to text, by what the bytes are - see the module docstring."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = raw.decode("utf-16")
    elif raw[:3] == b"\xef\xbb\xbf":
        text = raw[3:].decode("utf-8")
    else:
        text = raw.decode("cp1252")
    return _DECL.sub("", text, count=1)


def _value(text, kind):
    """A setting's text as a number, a list of numbers, a table (rows of
    numbers), or the string itself. Strings are kept whole: a name may contain
    a comma. A "table" setting is one row per line, like a DynamicTable's data
    - the 914's Trim Fuel Table is 6 x 6 - and came back as raw text until
    28 Oct 2026."""
    text = (text or "").strip()
    if kind == "string":
        return text
    if kind == "table":
        try:
            return [_nums(line) for line in text.splitlines() if line.strip()]
        except ValueError:
            return text
    parts = text.split(",")
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        return text
    nums = [int(n) if n.is_integer() else n for n in nums]
    return nums if len(parts) > 1 or kind == "list" else nums[0]


def _nums(text):
    return [int(n) if n.is_integer() else n
            for n in (float(p) for p in text.replace("\n", ",").split(",") if p.strip())]


def parse_root(root, name=""):
    """Everything in one parsed <MaxxECUSettingsFile>. Split out so the log
    reader can parse the tune embedded in a log archive the same way."""
    if root.tag != "MaxxECUSettingsFile":
        raise ValueError(f"root is <{root.tag}>, not <MaxxECUSettingsFile>")
    info = {c.tag: (c.text or "").strip() for c in (root.find("Fileinfo") or [])}

    settings, tables = {}, []
    for el in root:
        if el.tag == "ECUSettingsItem":
            n = el.get("name")
            settings[n] = _value(el.text, (definition(n) or {}).get("type"))
        elif el.tag == "DynamicTable":
            axes = {}
            for a in el.findall("DynamicTableAxis"):
                axes[a.get("name")] = {
                    "count": int(a.get("AxisCellCount")),
                    "source": int(a.get("AxisDataSource")),
                    "step": a.get("StepMode") == "True",
                    "values": _nums(a.text or "")}
            d = el.find("DynamicTableData")
            xs, ys = int(d.get("XSize")), int(d.get("YSize"))
            rows = [_nums(line) for line in (d.text or "").strip().splitlines()]
            tables.append({
                "name": el.get("name"), "x_size": xs, "y_size": ys,
                "axes": axes, "rows": rows,
                "shape_ok": len(rows) == ys and all(len(r) == xs for r in rows),
                "settings_bits": int(el.get("tableSettingsBits") or 0)})

    return {
        "file": name,
        "software": info.get("Softwareversion", ""),
        "firmware": info.get("ECUFWVersion", ""),
        "hw_version": info.get("ECUHWVersion", ""),
        "hw_type": info.get("EcuHWType", ""),
        "serial": info.get("ECUSerial", ""),
        "features": info.get("ECUFeatures", ""),
        "edit_time": info.get("Edittime", ""),
        "settings": settings,
        "tables": tables,
        # Names the current definitions do not cover. On this car's tunes these
        # are whole families MTune has since dropped or renamed (TracMod,
        # CANMOD Trac, CAN PDM, PDMGPO) - settings an older firmware carried,
        # not a gap in the reader. Their values are still read.
        "undefined": sorted(n for n in settings if definition(n) is None),
    }


def definition(name):
    """MTune's definition of a setting, or None. The PDM file defines PDM1
    only; PDM2..n are the same settings for further PDMs, so they resolve to
    PDM1's entry."""
    defs = _defs()
    d = defs["settings"].get(name) or defs["pdm_settings"].get(name)
    if d is None and re.match(r"PDM\d+ ", name):
        d = defs["pdm_settings"].get(re.sub(r"^PDM\d+ ", "PDM1 ", name))
    return d


def parse(path):
    path = pathlib.Path(path)
    out = parse_root(ET.fromstring(read_text(path)), path.name)
    out["size"] = path.stat().st_size
    return out


def channel_name(index):
    """A realtime channel index (an axis source, a log column id) by name."""
    ch = _defs()["realtime"].get(str(index))
    return ch["name"] if ch else f"channel {index}"


# ------------------------------------------------------------ vendoring defs

def _attrs(el, keys):
    out = {}
    for k in keys:
        v = el.get(k)
        if v is None:
            continue
        try:
            f = float(v)
            out[k] = int(f) if f.is_integer() and "." not in v else f
        except ValueError:
            out[k] = v
    return out


def build_defs(install):
    """Read MTune's definition files into the vendored JSON shape."""
    install = pathlib.Path(install)
    src = {}
    for f in DEF_FILES:
        b = (install / f).read_bytes()
        src[f] = {"bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}

    def settings(f):
        root = ET.parse(install / f).getroot()
        return {e.get("name"): _attrs(e, ("type", "length", "scale", "minValue",
                                          "maxValue", "unitClass", "version"))
                for e in root.iter("ECUSetting")}

    rt_root = ET.parse(install / "ecuRealtimeDataDefinitions.xml").getroot()
    groups = {g.get("groupID"): g.get("name")
              for g in rt_root.iter("ECURealtimeGroupDesc")}
    realtime = {}
    for g in rt_root.iter("ECURealtimeGroup"):
        for e in g.iter("ECURealtimeDataItem"):
            entry = _attrs(e, ("name", "unit", "type", "scale", "minValue",
                               "maxValue", "unitClass", "lookup"))
            entry["group"] = groups.get(e.get("group") or g.get("groupID"), "")
            realtime[e.get("index")] = entry

    version = ""
    try:  # the MaxxECU.exe version, for the record; absent off Windows
        import subprocess
        version = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             f"(Get-Item '{install / 'MaxxECU.exe'}').VersionInfo.FileVersion"],
            capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:
        pass

    return {
        "about": ("MaxxECU MTune's own definitions, vendored so a clone without "
                  "MTune reads tunes and logs the same. Generated - do not edit; "
                  "rerun parsers/maxxecu_save.py --build-defs <install>. What "
                  "has been verified about the format is in maxxecu_map.json."),
        "source": {"install": str(install), "mtune_version": version, "files": src},
        "settings": settings("ecuSettingsDefinitions.xml"),
        "pdm_settings": settings("pdmSettingsDefinitions.xml"),
        "realtime": realtime,
    }


#: Where a car keeps its transcribed pinout is the car's business: car.json
#: names it on the ecu device as "connectors", and --build-pinout is told the
#: path. Nothing here names a car.
PINOUT_PAGE = "webhelp/wirings-maxxecu_pinout.html"

#: Which column of which table in MTune's GEN1 pinout page is which connector.
#: The page carries one table per connector with a column per model; these are
#: the RACE columns, matched by their header text exactly.
PINOUT_COLUMNS = {"connector 1": "V1/RACE/PRO function",
                  "connector 2": "RACE connector 2 function"}


def _html_tables(text):
    import html as _h
    clean = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", "", s))).strip()
    for t in re.findall(r"<table[^>]*>(.*?)</table>", text, re.S):
        yield [[clean(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
               for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S)]


def build_pinout(install):
    """The GEN1 RACE connector pinout, read from MTune's own manual page."""
    install = pathlib.Path(install)
    raw = (install / PINOUT_PAGE).read_bytes()
    conns = {}
    for rows in _html_tables(raw.decode("utf-8", "replace")):
        head = rows[0] if rows else []
        for conn, col in PINOUT_COLUMNS.items():
            if col in head and conn not in conns:
                i = head.index(col)
                conns[conn] = [{"pin": r[0], "function": r[i],
                                "note": r[-1] if len(r) > len(head) - 1 and r[-1] != r[i] else ""}
                               for r in rows[1:] if len(r) > i and re.fullmatch(r"[A-M]\d", r[0])]
    missing = set(PINOUT_COLUMNS) - set(conns)
    if missing:
        raise ValueError(f"{PINOUT_PAGE}: no table with column(s) "
                         f"{[PINOUT_COLUMNS[m] for m in sorted(missing)]}")
    return {
        "about": ("MaxxECU GEN1 RACE connector pinout, transcribed by "
                  "parsers/maxxecu_save.py --build-pinout from MTune's offline "
                  "manual. Generated - do not edit. The pin functions are the "
                  "hardware's; which tune setting drives each pin is joined on "
                  "the car's page, from the current tune, in "
                  "sections/maxxecu_save.py."),
        "source": {"install": str(install), "page": PINOUT_PAGE,
                   "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()},
        "hardware": "GEN1 RACE",
        "applies_to": {
            "EcuHWType": "RACE",
            "status": "probable",
            "evidence": ("MTune 1.161 ships two default tunes whose Fileinfo "
                         "says EcuHWType RACE and GEN2 RACE, so the type string "
                         "distinguishes the generations and a plain RACE is GEN1. "
                         "Not checked against an ECU label. GEN2 RACE has a "
                         "different pinout (MX1/MX2, pins 1-34) on "
                         "wirings-maxxecu_gen2_pinout.html, not transcribed.")},
        "connectors": conns,
    }


def write_defs(defs, path=DEFS_PATH):
    """One entry per line, so an MTune update diffs as the settings it changed."""
    lines = ["{"]
    top = list(defs)
    for i, k in enumerate(top):
        v, end = defs[k], "," if i < len(top) - 1 else ""
        if k in ("settings", "pdm_settings", "realtime"):
            lines.append(f"  {json.dumps(k)}: {{")
            items = list(v.items())
            for j, (n, e) in enumerate(items):
                sep = "," if j < len(items) - 1 else ""
                lines.append(f"    {json.dumps(n, ensure_ascii=False)}: "
                             f"{json.dumps(e, ensure_ascii=False)}{sep}")
            lines.append("  }" + end)
        else:
            lines.append(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}{end}")
    lines.append("}")
    pathlib.Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--build-defs":
        d = build_defs(sys.argv[2])
        write_defs(d)
        print(f"wrote {DEFS_PATH.name}: {len(d['settings'])} settings, "
              f"{len(d['pdm_settings'])} PDM settings, {len(d['realtime'])} "
              f"realtime channels (MTune {d['source']['mtune_version']})")
    elif len(sys.argv) == 4 and sys.argv[1] == "--build-pinout":
        # python parsers/maxxecu_save.py --build-pinout <MTune install> <out.json>
        p, out = build_pinout(sys.argv[2]), pathlib.Path(sys.argv[3])
        out.write_text(json.dumps(p, indent=1, ensure_ascii=False) + "\n",
                       encoding="utf-8")
        print(f"wrote {out}: " + ", ".join(
            f"{c} {len(v)} pins" for c, v in p["connectors"].items()))
    elif len(sys.argv) == 2:
        p = parse(sys.argv[1])
        print(f"{p['file']}: fw {p['firmware']} {p['hw_type']}, "
              f"{len(p['settings'])} settings, {len(p['tables'])} tables, "
              f"{len(p['undefined'])} undefined")
    else:
        raise SystemExit(__doc__)
