"""MaxxECU calibration -> sections. Every value in the file is named, so the
default page lists what the tune is set up as and which tables carry data;
what each option NUMBER means is not in any file MTune ships, and the page
says so rather than naming one."""
import json
import pathlib
import re

from . import kv, table, note
from parsers.maxxecu_save import channel_name

#: How a pin function in MTune's manual names the tune setting that drives it,
#: and how far that join is established. IGN/INJ: the manual and the setting
#: use the same words. GPO n -> AUX n: confirmed by MTune's Output Config
#: screen, which also names GP Out 9 the internal lambda heater - the pinout's
#: WBO2 Heater- (see formats/maxxecu_map.json gpo_aux_join). DIN/VR n -> DIN
#: PinFunc n: the numbering lines up but the words differ, so probable.
JOINS = [
    (r"(ign|inj)\s*(\d+)", lambda m: f"GPO PinFunc {m[1].upper()} {m[2]}", "name match"),
    (r"gpo\s*(\d+)", lambda m: f"GPO PinFunc AUX {m[1]}", "MTune screen"),
    (r"wbo2 heater", lambda m: "GPO PinFunc AUX 9", "MTune screen"),
    (r"din(?:/vr)?\s*(\d+)", lambda m: f"DIN PinFunc {m[1]}", "probable"),
]

#: Names for AUX output-function numbers, read off MTune's own screen. Only
#: the ones a screenshot has shown; the rest stay numbers.
_MAP = pathlib.Path(__file__).resolve().parents[1] / "formats" / "maxxecu_map.json"
_FIELDS = json.loads(_MAP.read_text(encoding="utf-8"))["fields"]
AUX_LABELS = _FIELDS["aux_function_labels"]["labels"]
#: INJ and IGN have function lists of their own (0 is the plain output there,
#: where AUX 10 is Disabled), so each family is looked up in its own.
FUNC_LABELS = {"AUX": AUX_LABELS, **_FIELDS["inj_ign_function_labels"]["labels"]}
OPTION_LABELS = _FIELDS["option_labels_seen"]["labels"]


def _option(setting, val):
    label = OPTION_LABELS.get(setting, {}).get(str(val))
    return f"{val} ({label})" if label else str(val)


def _value(setting, val):
    if val == "":
        return ""
    fam = setting.split()[2] if setting.startswith("GPO PinFunc ") else None
    label = FUNC_LABELS.get(fam, {}).get(str(val))
    return f"{val} ({label})" if label else str(val)


def _join(function):
    f = function.lower()
    for pat, name, status in JOINS:
        m = re.match(pat, f)
        if m:
            return name(m), status
    return "", ""


def _car_dir(path):
    for p in pathlib.Path(path).resolve().parents:
        if (p / "car.json").exists():
            return p
    return None


def _connectors(d, path, device):
    """One table per connector: the manual's pin function, the tune setting
    that drives it, and the value this tune gives it - raw, see BASICS. The
    pinout is the car's file, named on its device entry as "connectors"
    (not "pinout": render/generic.py draws a "pinout" file itself, and this
    page draws the joined table instead of a second, unjoined copy)."""
    name, car = device.get("connectors"), _car_dir(path)
    if not name or car is None:
        return []
    f = car / name
    if not f.exists():
        raise SystemExit(f"car.json names connectors that do not exist: {name}")
    p = json.loads(f.read_text(encoding="utf-8"))
    if d["hw_type"] != p["applies_to"]["EcuHWType"]:
        return [note(f'{name} is the {p["hardware"]} pinout, and this tune '
                     f'says hardware {d["hw_type"]!r}.', "w")]
    s, out, joined = d["settings"], [], set()
    for conn, pins in p["connectors"].items():
        rows = []
        for pin in pins:
            setting, status = _join(pin["function"])
            joined.add(setting)
            val = s.get(setting, "") if setting else ""
            rows.append([pin["pin"], pin["function"], setting,
                         _value(setting, val), status, pin["note"]])
        out.append(table(
            f'{p["hardware"]} {conn} ({len(pins)}-pin)',
            ["Pin", "Function (MTune manual)", "Tune setting", "Value", "Join", "Note"],
            rows))
    out.append(note(
        f'Pin functions are MTune\'s own GEN1 pinout page, transcribed into '
        f'{name}. That this ECU is GEN1 is '
        f'{p["applies_to"]["status"]}: {p["applies_to"]["evidence"]} '
        f'Values are function numbers, named where MTune\'s Output Config screen '
        f'has shown the name. The injector and ignition outputs are assigned in '
        f'firing order (1, 6, 2, 4, 3, 5): INJ out 2 is cylinder 6\'s injector, '
        f'IGN out 2 its coil - confirmed against that screen. Analogue inputs, CAN, sensor supplies and '
        f'grounds have no per-pin function setting and show none.'))
    # An output given a function that no pin on this hardware carries. Either
    # it drives nothing, or a join above is wrong - worth seeing either way.
    # "Given a function" = a value other than the one most of its family holds
    # (0 on INJ/IGN, 10 on AUX on this car); that is what the outputs left
    # alone hold, not a documented "off".
    fams = {}
    for n, v in s.items():
        m = re.match(r"(GPO PinFunc (?:AUX|INJ|IGN)) \d+$", n)
        if m:
            fams.setdefault(m[1], []).append((n, v))
    stray = []
    for fam, items in fams.items():
        vals = [v for _, v in items]
        common = max(set(vals), key=vals.count)
        stray += [f"{n} = {v}" for n, v in items if v != common and n not in joined]
    if stray:
        out.append(note(f'Set, but on no {p["hardware"]} pin: {", ".join(stray)}. '
                        f'The output is not wired on this hardware, or its pin '
                        f'is named differently in the pinout.', "w"))
    return out

#: Settings worth a line on the identity card, by MTune's own names. Values are
#: shown raw - see the option-labels note.
BASICS = ["Engine Cylcount", "Engine Volume", "Engine Type", "Engine Crank RPM",
          "Fuel Inj Type", "Trigger Wheeltype", "Trigger Toothcount",
          "Trigger Missingtoothcount"]


def _axis(t, a):
    ax = t["axes"].get(a)
    if not ax or ax["count"] <= 1:
        return ""
    v = ax["values"]
    return f'{channel_name(ax["source"])} ({ax["count"]}: {v[0]:g}..{v[-1]:g})'


def _live(t):
    cells = [c for r in t["rows"] for c in r]
    return len(set(cells)) > 1


def sections(path, d, device):
    s = d["settings"]
    # 0-based cylinders, 255 an unused slot - confirmed against MTune's
    # Engine settings screen (fire_order in formats/maxxecu_map.json).
    fire = [s.get(f"Engine Fireorder {i}") for i in range(1, 13)]
    order = ", ".join(str(c + 1) for c in fire if isinstance(c, int) and c != 255)
    out = [
        kv("ECU", [("Hardware", f'{d["hw_type"]} v{d["hw_version"]}'),
                   ("Firmware", d["firmware"]), ("Saved by MTune", d["software"]),
                   ("Last edited", d["edit_time"]),
                   ("Settings", f'{len(s):,}'), ("Tables", len(d["tables"]))]),
        # str(): kv() drops falsy values, and 0 is a real setting here.
        kv("Engine", [(n, _option(n, s[n])) for n in BASICS if n in s]
           + [("Firing order (cylinders)", order)],
           note="As the tune stores them. An option is a number, named where "
                "an MTune screen has shown its label; the rest stay numbers."),
    ]
    out += _connectors(d, path, device)
    live = [t for t in d["tables"] if t["x_size"] * t["y_size"] > 1 and _live(t)]
    out.append(table(
        "Tables with data", ["Table", "X axis", "Y axis", "Size", "Range"],
        [[t["name"].removesuffix(" data"), _axis(t, "X"), _axis(t, "Y"),
          f'{t["x_size"]} x {t["y_size"]}',
          "{:g} .. {:g}".format(min(c for r in t["rows"] for c in r),
                                max(c for r in t["rows"] for c in r))]
         for t in live],
        note=f'{len(live)} of {len(d["tables"])} tables hold more than one '
             f'distinct value; the rest are single cells or flat. A table '
             f'with data is not a feature in use - MTune fills nitrous, '
             f'transmission and the like with defaults, and whether each is '
             f'enabled is a separate setting. Rows pair '
             f'with the Y axis from its first cell - confirmed against the '
             f'ECU\'s own logged lambda target and ignition angle, see '
             f'formats/maxxecu_map.json table_row_order.'))
    bad = [t["name"] for t in d["tables"] if not t["shape_ok"]]
    if bad:
        out.append(note(f'{len(bad)} table(s) do not hold XSize x YSize cells '
                        f'and may be misread: {", ".join(bad)}', "w"))
    if d["undefined"]:
        fams = sorted({" ".join(n.split()[:2]) for n in d["undefined"]})
        out.append(note(
            f'{len(d["undefined"])} settings are not in the current MTune '
            f'definitions ({", ".join(fams[:8])}{"..." if len(fams) > 8 else ""}). '
            f'Their values are read; their type and range are not known.'))
    return out
