"""MaxxECU calibration -> sections. Every value in the file is named, so the
default page lists what the tune is set up as and which tables carry data;
what each option NUMBER means is not in any file MTune ships, and the page
says so rather than naming one."""
from . import kv, table, note
from parsers.maxxecu_save import channel_name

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
    # Raw, not turned into cylinder numbers: 255 plainly marks an unused slot,
    # but whether the rest are 0-based cylinders or output channels is not
    # established.
    fire = [s.get(f"Engine Fireorder {i}") for i in range(1, 13)]
    order = ", ".join(str(c) for c in fire if isinstance(c, int) and c != 255)
    out = [
        kv("ECU", [("Hardware", f'{d["hw_type"]} v{d["hw_version"]}'),
                   ("Firmware", d["firmware"]), ("Saved by MTune", d["software"]),
                   ("Last edited", d["edit_time"]),
                   ("Settings", f'{len(s):,}'), ("Tables", len(d["tables"]))]),
        # str(): kv() drops falsy values, and 0 is a real setting here.
        kv("Engine", [(n, str(s[n])) for n in BASICS if n in s]
           + [("Engine Fireorder 1..n", order)],
           note="As the tune stores them. Option settings such as Engine Type "
                "are numbers whose labels live only in MTune's screens."),
    ]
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
             f'with the Y axis from its first cell - probable, see '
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
