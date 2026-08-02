# tools/

## `aim_audit.py` — AiM configuration audit

Reads an AiM RaceStudio 3 archive out of `source/` and reports what is
configured, what is missing, and what to add. No dependencies, plain Python 3,
same as `schematic/build.py`.

```
python3 tools/aim_audit.py "source/M3 PDM32.zconf2"
python3 tools/aim_audit.py "source/M3 PDM32.zconf2" --md docs/04-config-audit.md
python3 tools/aim_audit.py "source/M3 PDM32.zconf2" --html audit.html --quiet
python3 tools/aim_audit.py "source/M3 PDM32.zconf2" --json audit.json
python3 tools/aim_audit.py "source/M3 PDM32.zconf2" --check     # exit 1 on CRIT
```

It takes several archives at once and reports each in turn, so a `.zconf2` and
a `.zconfig` can be audited together.

### What it reads

A `.zconfig` / `.zconf2` is a zip of XML plus the firmware-side `.cff` files
RaceStudio compiles for the device. The tool reads both — XML for structure,
`.cff` for the things only the compiled form records, like CAN bitrate and the
120 Ω termination flag.

| In the archive | What comes out |
|---|---|
| `.aimcfg` | identity, version history, flash state, the channel table |
| `.aimdev2` | device type, which features are switched on |
| `pwrout.to.xml` | 32 power outputs: load, current limit, protection, trigger |
| the channel table | the trigger expressions, decoded to readable text |
| `overlay.ov3.xml` | display pages and every channel bound to a field |
| `trmsgs` `tricons` `trleds` `troutcmds` | alarms, icons, commands as configured |
| `shlights.sl.xml` | shift light and predictive-time LED thresholds |
| `*.cff` | bus bitrates, termination, transmitted frames |

### Trigger decoding

AiM stores triggers as a postfix expression: `g15,0,9,0;c50;o40;zv5515,1091,4,0;zcON;o54;o31;`
The tool resolves the channel references, substitutes the threshold the engineer
typed (in display units, taken from the configuration's own condition tree), and
prints `RPM 01 > 50 rpm OR Fuel Pump == ON`.

It recognises four shapes:

- **simple** — comparisons joined by AND/OR, fully decoded
- **const** — `c0;` or `c1;`, meaning the output is hard off or hard on
- **latch** — a set/reset pair, both halves decoded, as the rad fans use
- **partial** — arithmetic or state machinery it will not linearise

Anything **partial** is printed as the raw expression and flagged, never guessed
at. The completeness score counts only what was decoded, so the number goes down
when the tool is unsure rather than up.

### The profile

Every judgement about *this car* lives in `audit_profile.json`, not in the
script — the same split as `schematic/build.py` and `schematic/data/`:

- `redline_rpm` — what the shift-light check measures against
- `inductive_loads` — output names that should carry the inductive flag
- `expansion_channels` — channels that need hardware the config does not declare
- `label_units` — a warning called "Voltage" must be driven by something in volts
- `synonyms`, `generic_words` — so "ALT OVER CHARGING" on "ECU V BATT" is not
  reported as a mismatch, while "High_Beam" on "Cabin Fan" is
- `alarms` — the set worth having, with the channel each needs and a starting
  threshold
- `screens` — pages worth building and what belongs on each

Change the profile when the car changes. The script should not need editing.

### The three checks worth knowing about

**Wrong-channel warnings.** A warning whose name promises one quantity and whose
source channel carries another unit is reported CRIT — that is not a naming
quibble, it is the wrong row picked from a long list. Where the units agree but
the names do not, it drops to WARN.

**Dead keypad buttons.** Every keypad channel is referenced a fixed number of
times by the keypad's own state machine. Buttons still at their factory names
(`K01`, `K44`…) establish that baseline; a *renamed* button sitting at the
baseline has a label the driver will trust and nothing behind it.

**Alarmed but not displayed.** A measurement that raises an alarm and appears on
no page gives the driver a light and no number — no way to say how bad it is or
whether it is recovering.

### Limits

- It reports the **file**. A fault here is a fault on the car only if this
  configuration is what was flashed — which is why the flash-state check is the
  first thing it prints.
- Output IDs are the PDM's own numbering. It does not map them to connector
  pins; `schematic/data/pdm32.json` does that.
- Thresholds are shown in display units only where the configuration records
  what the engineer typed. Where it does not, the raw value is printed with no
  unit rather than a converted guess.
