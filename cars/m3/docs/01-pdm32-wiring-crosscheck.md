# Ravin M3 — Wiring Cross-Check Report

**Date:** 2026-08-01

> ## ⚠️ STATUS: PARTLY SUPERSEDED BY REV 01 — read this first
>
> This pass was written **before** the RMod harness pinout (REV 01, 18 Jan 2026)
> arrived. Its ECU-side statements come from the old **"M150 M3"** sheet, which
> REV 01 supersedes, and at least one of them is now known to be wrong:
>
> - **CAN1 does not go to the PDM.** The row in §1 reading
>   `B30/31 | CAN1 | to ECU (M150 CAN1 = D17/D18) ✓` is wrong. REV 01 puts the
>   **Racespec wideband** on M150 CAN1 (D17/D18) and the **PDM on CAN3**
>   (A28/A29). `data/m150.json` carries the corrected bus map; the schematic
>   renders it.
>
> **The PDM32 findings in this document are unaffected** — they were decoded from
> `M3 PDM32.zconf2` and cross-checked against the AiM pinout, neither of which
> REV 01 touches. Both confirmed faults were first found here.
>
> Start from `02-full-wiring-analysis.md`, which was written against REV 01. This
> file is kept for the PDM decode and for the reasoning trail. Annotated
> 12 Aug 2026.
**Sources compared:**
- `M3 PDM32.zconf2` — AiM PDM32 config (RaceStudio, extracted XML/CFF)
- `Ravin M3 PDM32 layout.xlsx` — pin layout spreadsheet (Google Drive)
- `E46 M3 Ravin.pdf` — 4-sheet schematic (PDM32 pinout, channels, keypad, SmartyCam)
- `GPRP Pro (M150) [01.06.0552, July 2022] T1 - M3 S54.m1pkg-archive` — MoTeC M1 package (metadata only; calibration is encrypted, per-pin ECU assignments not extractable)

The PDM32 config's internal hardware tags (HP/MP/LP/HBP short names) were decoded, so every enabled output below is matched to its physical pin using the official pinout on sheet 2 of the PDF. B = Black 35-pin, G = Grey 35-pin.

---

## 1. Confirmed matches (config ↔ spreadsheet agree)

| Pin(s) | Output | Config channel | Trigger logic in config |
|---|---|---|---|
| B1+13 | HighPO1 20A | Starter | Start key ON |
| B2 / B3 | MidPO1/2 15A | Fuel Pump1 / Fuel Pump2 | (RPM sig > 50) OR Fuel_Pump key |
| B4 / B5 | MidPO3/4 15A | Rad Fan1 / Rad Fan2 | Coolant >90.6 °C on / <85 °C off, OR Rad_Fan key |
| B6 / B7 | MidPO5/6 15A | Ign On 1 / Ign On2 | IGNITION key ON |
| B8 | MidPO7 15A | Bk Tail | **always ON** (see issue 6) |
| B9 | MidPO8 15A | Cabin Fan | Cabin_Air key |
| B12+23 | HighPO2 20A | Headlights | **constant OFF — bug** (see issue 1) |
| B14 / B15 | LowPO1/2 10A | Wiper HS / LS | Wiper key pos 2 / pos 1 |
| B16 | LowPO3 10A | Defrost | Defroster key |
| B20 | LowPO7 10A | Can2 AccPo | always ON |
| B21 | LowPO8 10A | WiperPark | Wiper key OFF |
| B24+25 | HighPO3 20A | EPS1 | Power_Steering key |
| B34+35 | HighPO4 20A | EPS2 | Power_Steering key |
| G9 | MidPO12 15A | Caveman Sw | always ON |
| G10 | LowPO12 10A | EPSTrigger | Power_Steering key |
| G23 | Ignition wake | — | from battery cutoff ✓ |
| B10/11/22/32/33 | GND/CAN0/+Vb | GPS patch | matches AiM GPS08 guide note ✓ |
| B30/31 | CAN1 | ~~to ECU (M150 CAN1 = D17/D18)~~ — **wrong, see the banner.** The PDM is on M150 **CAN3** (A28/A29); D17/D18 is the Racespec wideband |

Keypad mapping in config: K1 IGNITION, K2 Start, K3 Power Steering, K4 Wiper (3-pos), K6 Fuel Pump, K7 Rad Fan, K8 Cabin Air, K9 Defroster, K11 Compressor Power, K12 Next Display Page (K5, K10 unused).

---

## 2. Issues found

### Config bugs (in the PDM32 itself)

1. **Headlights can never turn on.** HighPO2 (B12+23) is enabled at 20 A, but its trigger math channel is hard-coded to constant `0`. No keypad key, triggered command, or other logic drives it anywhere in the config. Either the trigger formula was wiped, or headlight control was never finished.

2. **PCM12Vpwr2 (HBP3, G24+25, 35 A) turns ON when IGNITION is OFF.** Its twin, PCM 12VPWR (HBP1, G1+2), is ON when ignition is ON. If both feed the DME/PCM, the second output is live the entire time the PDM is awake with ignition off. If the intent was a redundant second feed, the trigger is inverted by mistake; if it's a deliberate keep-alive, confirm and document it.

3. **"Compressor Power" keypad key (K11) is orphaned.** AIR SHIFT COMP (HBP4, G34+35, 35 A) triggers on battery >12 V AND ignition ON — it never references the K11 key. Either the key or the automatic logic is leftover; as configured, the compressor runs whenever the engine's up, and the keypad button does nothing.

4. **High Beam dash indicator reads the wrong channel.** The `High_Beam` display channel references the *Cabin Fan* output state (channel 1037) instead of Headlights (1048). Copy/paste error — the icon will light when the cabin fan runs.

### Documentation gaps (config has it, spreadsheet doesn't)

5. **Four enabled outputs are missing from the layout spreadsheet:**
   - **PCM 12VPWR** — HBP1, Grey 1+2, 35 A (sheet shows the pins blank)
   - **PCM12Vpwr2** — HBP3, Grey 24+25, 35 A (sheet lists as unused "Half Bridge Output 3")
   - **AIR SHIFT COMP** — HBP4, Grey 34+35, 35 A (sheet blank)
   - **Transponder** — LowPO10, Grey 6, 10 A, always-ON (sheet blank)

   The grey connector is doing far more than the sheet says — all three used half-bridge pairs carry 35 A circuits.

### Duplication / conflict risks

6. **Brake/tail output is always-on.** B8 ("brake/tail light → wires near steering column") is constant-ON whenever the PDM is awake. Fine for tail/running lights; wrong if the circuit includes brake lamps (no brake switching exists in the config). Verify what that wire actually feeds.

7. **CAN2 accessories are powered from two places.** The sheet feeds "CAN 2, smartycam" from B20 (LowPO7, switched output, always-ON in config) *and* wires Grey 17 (+Vb OUT) / Grey 18 (GND) to "CAN 2" — already flagged "CHECK MAY BE WRONG" in the sheet. The SmartyCam additionally shows external power on sheet 4/4. Two 12 V sources on the same bus risks backfeeding an off output; pick one supply per device.

8. **EPS labels are self-contradictory.** The sheet calls B24/25 "EPS 3 / EPS 4" and B34/35 "EPS 1 / EPS 2"; the config has only EPS1 (on B24+25) and EPS2 (on B34+35). It's really two 20 A outputs, all four pins spliced, feeding one pump. Suggest relabeling: B24+25 = EPS1, B34+35 = EPS2, splice noted once.

9. **Paralleled distinct channels** (deliberate, but worth a note in the doc): fuel pump = B2+B3 spliced, rad fan = B4+B5 spliced, ECU ign = B6+B7 spliced, EPS = B24/25+B34/35 spliced. Trigger logic for each pair is identical in the config ✓, so they switch together — but each half is a separately-protected channel; if one trips, its partner carries the full load. Also, both "Rad Fan" channels share one physical fan with the same thresholds — no staging.

### Minor

10. Spreadsheet header typo: Low Power Output rating shows **"10:00 AM"** (Excel auto-formatted "10 A").
11. Config short names on the always-on grey outputs ("Caveman Sw", "transponde") would benefit from real circuit descriptions in the sheet.

---

## 3. M150 side

The M1 package identifies as **GPRP Pro (M150) [01.06.0552, July 2022]**, VehicleId **T1**, with a `Comment` naming the owner and the engine (the exact string is in `ecu/resources.json`; it is not reproduced here because these pages are public) — its calibration (including ECU pin assignments) is encrypted and can't be read outside MoTeC Tune. *(Still true as of 14 Aug 2026, and now confirmed from the other side: the 15.7 MB TuneConfig gives 140 IO resource parameters a real address — `<Address Base="0" Offset="0x…"/>` — and a decode attempt found nothing at any of them in the readable payloads. The values are in the encrypted section `formats/m1pkg_map.json` documents. M1 Tune decrypts its own format, so it will display these bindings from the package alone; see `03` for why that matters.)* The "M150 M3" sheet currently has empty Function columns for all A/B/C/D connector pins, so there is no ECU-side wiring documentation to cross-check yet. Recommend filling in at least: injectors/coils (S54 = 6 cyl), CAN1 to PDM, sensor inputs in use, and the legacy "Power/Sensor Connector" sheets marked as superseded to avoid confusion.

---

## 4. Suggested next actions

1. Fix the Headlights trigger in RaceStudio (assign a keypad key or input — none is currently free-labeled for it).
2. Confirm/flip the PCM12Vpwr2 ignition-off trigger.
3. Decide keypad-vs-auto for the air shift compressor (K11 currently dead).
4. Fix the High Beam indicator source channel.
5. Update the layout sheet: add the four undocumented grey-connector circuits, fix EPS labels, fix the "10:00 AM" typo, resolve the CAN2 dual-power question.
