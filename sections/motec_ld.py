"""MoTeC logged data -> sections. The one format that documents itself: every
channel states its own name, unit, rate and scaling. Samples are values(),
not sections — a log's data belongs to analysis, not to a device page."""
from . import kv, table


def sections(path, d, device):
    return [
        kv("Log", [("File", d["file"]), ("Date", d["date"]), ("Time", d["time"]),
                   ("Label", d["label"]), ("Size", f'{d["size"]:,} bytes'),
                   ("Channels", len(d["channels"]))]),
        table("Channels", ["Channel", "Short", "Unit", "Hz", "Samples"],
              [[c["name"], c["short"], c["unit"], c["freq"], c["n"]]
               for c in d["channels"]],
              note="Ids here are the shared M800 channel id space — a log is "
                   "a free id-to-name anchor table written by ECU Manager "
                   "itself."),
    ]
