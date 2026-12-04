"""Haltech NSP map (.nexmap) -> sections.

The map is encrypted, so the page says what the envelope establishes and
points at where the values actually come from. Nothing here pretends to have
read a calibration value.
"""
from . import kv, note


def sections(path, d, device):
    m = next((x for x in d["members"] if x["name"] == "_map"), d["members"][0])
    aes = m.get("aes") or {}
    return [
        kv("Map file", [
            ("Format", d["format"]),
            ("Member", m["name"]),
            ("Encryption", f'WinZip {aes.get("version", "?")}, AES-{aes.get("bits", "?")}'
             if m["encrypted"] else "none"),
            ("Tune data", f'{m["size"]:,} bytes, unencrypted size'),
            ("Tune CRC-32", m["plain_crc32"] or "not recorded (AE-2)"),
            ("SHA-256", d["sha256"][:16] + "…"),
        ]),
        note("Every calibration value in this file is encrypted and nothing here reads "
             "it. The CRC-32 above is the checksum of the unencrypted tune, which the zip "
             "keeps in the clear: two maps with the same CRC and size hold the same tune. "
             "The tables on this page come from NSP's own copies of them - see the table "
             "exports device.", tone="w"),
    ]
