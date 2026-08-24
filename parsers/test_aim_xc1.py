#!/usr/bin/env python3
"""Tests for the AiM .xc1 reader.

    python3 parsers/test_aim_xc1.py

Two kinds of check, and the first matters more than it looks. The AES here is
hand-written, and a wrong S-box byte or a transposed InvMixColumns coefficient
does not raise — it returns confident garbage, which is this repo's recurring
failure shape. So the cipher is pinned against the FIPS-197 vector BEFORE any
real file is opened, and the real files are then asked for facts that a
mis-decryption could not produce by chance.

No framework. Failures raise.
"""
import pathlib
import sys
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
from parsers import aim_xc1

ROOT = pathlib.Path(__file__).parents[1]
MXG = ROOT / "cars/e46-canada/source/MXG 1.2.zconfig"
PDM = ROOT / "cars/m3/source/M3 PDM32.zconf2"

ok = 0


def check(label, got, want=True):
    global ok
    if got != want:
        raise AssertionError(f"{label}\n  got  {got!r}\n  want {want!r}")
    ok += 1


def streams(archive):
    z = zipfile.ZipFile(archive)
    out = {}
    for n in z.namelist():
        if n.endswith(".xc1"):
            out[n.split("/")[-2].rsplit("_", 2)[0]] = z.read(n)
    return out


# ------------------------------------------------------------------ the cipher
# FIPS-197 appendix C.1. If this fails nothing below is worth reading.
check("AES-128 matches the FIPS-197 vector",
      aim_xc1.aes128_ecb_decrypt(
          bytes.fromhex("69c4e0d86a7b0430d8cdb78070b4c55a"),
          bytes.fromhex("000102030405060708090a0b0c0d0e0f")).hex(),
      "00112233445566778899aabbccddeeff")
check("the S-box and its inverse are inverses",
      all(aim_xc1.INV_SBOX[aim_xc1.SBOX[i]] == i for i in range(256)))
check("a known S-box entry", aim_xc1.SBOX[0x53], 0xED)
check("the key is the vendor's ASCII seed, zero padded",
      aim_xc1.KEY_SEED.ljust(16, b"\0"),
      b"CrIP/xml/xC1\x00\x00\x00\x00")

# A body that is not a whole number of blocks must raise rather than decode
# part of itself.
for bad, why in ((b"\x04\x00\x00\x00" + b"x" * 20, "multiple of the"),
                 (b"\xff\xff\xff\xff" + b"x" * 16, "exceeds")):
    try:
        aim_xc1.decrypt(bad)
        raise AssertionError(f"a body {why} should not decode")
    except ValueError as exc:
        check(f"a body that {why} is refused", why in str(exc))


# --------------------------------------------------------------- the MXG's ECU
mxg = streams(MXG)
emtron = aim_xc1.parse_bytes(mxg["CAN1V2 Stream"], "CAN1V2")
check("the MXG's loaded stream is the EMTRON", emtron["ecu"], "EMTRON - CAN")
check("all 40 channels, all enabled",
      (len(emtron["channels"]), emtron["enabled"]), (40, 40))
check("at 1 Mbit/s", emtron["bitrate"], 1000000)
check("terminated, and not silent",
      (emtron["terminated"], emtron["silent"]), (True, False))

by = {c["id"]: c for c in emtron["channels"]}

# The two conversions that corroborate readings this repo reached the hard way.
# ChargeT's constant is -50.0 in both logs; as gain/offset that is a raw zero.
check("ChargeT is raw x0.1 - 50, so a raw zero is -50.0 C exactly",
      (by["CC06"]["gain"], by["CC06"]["offset"]), (0.1, -50))
# Baro: the wire is kPa at 0.1, which is what makes the stored value x0.1 bar.
check("Baro is kPa on the wire, not bar",
      (by["CC28"]["unit"], by["CC28"]["gain"]), ("kPa", 0.1))
check("and so is oil pressure, which the dash displays in psi",
      by["CC11"]["unit"], "kPa")

# The frame layout is a THIRD ordering, and the test says so rather than
# leaving the next reader to assume it matches the log's slots. Frame 0x4e2
# runs CC01, CC04, CC02, CC03 across its four 16-bit fields.
frame = sorted((c["start_bit"], c["id"]) for c in emtron["channels"]
               if c["frame"] == "0x000004e2")
check("the wire order within a frame is not the CC order",
      [i for _, i in frame], ["CC01", "CC04", "CC02", "CC03"])
check("every enabled channel is a 16-bit field",
      {c["bit_length"] for c in emtron["channels"]}, {16})

# The empty streams. A valid document with no channels is the ANSWER, and the
# distinction this repo keeps getting wrong is that it is not the same as a
# stream that failed to decode.
for name in ("CAN1 Stream", "CAN2 Stream", "CAN2V2 Stream"):
    empty = aim_xc1.parse_bytes(mxg[name], name)
    check(f"{name} decrypts and is genuinely empty",
          (empty["configured"], len(empty["channels"])), (False, 0))

# ------------------------------------------------------- the PDM32's three ECUs
pdm = streams(PDM)
m1 = aim_xc1.parse_bytes(pdm["CAN1 Stream"], "CAN1")
check("the PDM32's CAN1 is the MoTeC M1", m1["ecu"], "MOTEC - M1")
check("79 of its 85 channels are enabled",
      (m1["enabled"], len(m1["channels"])), (79, 85))
check("the keypad is on CAN2",
      aim_xc1.parse_bytes(pdm["CAN2 Keypad"], "kp")["ecu"],
      "AIM_TECH - BlinkMarine_Keypad")
check("and the tyre pressure monitors with it",
      aim_xc1.parse_bytes(pdm["CAN2 Stream"], "tpms")["ecu"],
      "Trailbrake - TPMS_RevB")
# Not every channel is 16 bits once a second device is looked at — the M1's
# gear is 4. A reader that assumed the EMTRON's uniform width would be wrong
# on the very next file, which is why the check above is scoped to the EMTRON.
m1by = {c["id"]: c for c in m1["channels"]}
check("the M1's gear is a 4-bit field", m1by["CC68"]["bit_length"], 4)

# --------------------------------------------------- the archive reader agrees
# The size heuristic that stood in for reading these files was right, and the
# decode is what proves it. If a future archive disagrees, this fails and the
# note on the page has to be rewritten rather than quietly left standing.
from parsers import aim_zconf                                   # noqa: E402

for archive in (MXG, PDM):
    d = aim_zconf.parse(archive)
    xc1 = [s for s in d["streams"] if s.get("decoded") is not None]
    check(f"{archive.name}: every .xc1 decoded", [s for s in xc1 if s["error"]], [])
    check(f"{archive.name}: the size test agreed with the decode every time",
          [s["name"] for s in xc1
           if s["looks_loaded"] != s["decoded"]["configured"]], [])

print(f"{ok} checks passed")
