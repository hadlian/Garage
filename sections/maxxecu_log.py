"""MaxxECU logged data -> sections. The channel list and the run's shape;
samples are series(), and belong to analysis rather than to a device page."""
from . import kv, table


def sections(path, d, device):
    return [
        kv("Log", [("File", d["file"]), ("Date", d["date"]), ("Time", d["time"]),
                   ("Rate", f'{1 / d["rate_s"]:g} Hz' if d["rate_s"] else ""),
                   ("Duration", f'{d["duration_s"]:,} s' if d["duration_s"] else ""),
                   ("Channels", len(d["channels"])),
                   ("Running tune", d["embedded_tune"])]),
        table("Channels", ["Channel", "Index", "Unit", "Group"],
              [[c["name"], c["id"], c["unit"] or c["unit_class"], c["group"]]
               for c in d["channels"]],
              note="Index is MaxxECU's realtime channel id - the same id a "
                   "tune's table axes point at. A unit class in place of a unit "
                   "is one whose stored unit is not yet established; see "
                   "formats/maxxecu_map.json log_units."),
    ]
