# parsers/

One module per **file format**, never one per car. Nothing here knows which
vehicle it is reading, and nothing here renders — a parser returns plain dicts
and lists, and what to draw with them is somebody else's problem.

| Module | Format | Kind |
|---|---|---|
| `motec_pdm.py` | MoTeC PDM configuration (`.pdm`) | XML — structured |
| `motec_c1212.py` | MoTeC C1212 dash (`.c1212v64`) | undocumented binary |
| `motec_e35.py` | MoTeC M800 calibration (`.e35`) | undocumented binary |
| `motec_ld.py` | MoTeC logged data (`.ld`) | binary, self-describing channel list |
| `motec_m1pkg.py` | MoTeC M1 package (`.m1pkg`, `.m1pkg-archive`) | zlib + tagged tree + XZ payloads |
| `aim_zconf.py` | AiM RaceStudio 3 archive (`.zconf2`, `.zconfig`) | zip of XML + compiled `.cff` |
| `aim_xrk.py` | AiM RaceStudio 3 logged data (`.xrk`) | undocumented binary, three record blocks |
| `aim_xc1.py` | AiM encrypted stream definition (`.xc1`) | AES-128-ECB under a fixed key, then XML |
| `maxxecu_save.py` | MaxxECU calibration (`.MaxxECU-save`) | XML, every value named — structured |
| `maxxecu_log.py` | MaxxECU logged data (`.MaxxECU-Zip-log`) | zip of tab-separated text + the running tune |
| `hp_tuners_hpt.py` | HP Tuners VCM Editor tune (`.hpt`) | proprietary opaque container |
| `hp_tuners_htt.py` | HP Tuners VCM Editor template (`.htt`) | counted binary records + length-prefixed UTF-8 TSV tables |
| `haltech_nsp.py` | Haltech NSP map (`.nexmap`) and tables copied out of NSP (`.nsptables`) | the map is an AES-256 zip: envelope and plaintext CRC only; read in order: the F4 function list first (what the map has switched on, transcribed per car), then the pins each enabled function's page names, then the tables - NSP's tab-separated clipboard copies, with axes written in the manifest |
| `hp_tuners_htt_compare.py` | Two `.htt` templates | compares by parameter ID: missing and extra IDs, changed records, table axes and cells; a tool, not a registered format |
| `haltech_map_xml.py` | Haltech map, unlocked (`_map` XML from inside a `.nexmap`) | id → hex entries, no names; tables are read only where a car's map-ids file says they sit. Unlocking happens outside this repo; the ECU serial is withheld |
| `haltech_map_locator.py` | An unlocked Haltech map against NSP copies or a map-ids file | `locate` (unique value match + own axis beside it, neighbour-axis collisions flagged), `audit` (an ids file on another firmware: hdef, entry sizes, axis headers in both layouts, monotonic axes), `draft` (a map-ids skeleton marked draft), `near` (single-number settings near an entry); a tool, not a registered format |
| `binary.py` | helpers the binary formats share | — |

What each has located, and the evidence for it, is in `formats/`. Confidence
markers belong to the map, not to the parser: a parser reports what the bytes
say, and how much to trust that is recorded next to the offset that produced it.

## The registry

`parsers/__init__.py` carries `REGISTRY` — the one place that knows which
extension is which format and how to call every parser the same way:

- `detect(path)` — format name by extension, or `None`. `None` is an answer,
  not an error: the M3's harness PDF detects as `None` and that is correct.
- `sniff(path)` — do the bytes corroborate the extension? `True`/`False`, or
  `None` where no content check is trustworthy (the `.c1212v64`: one sample
  file in the repo, and a signature inferred from one anchor is a mistake this
  repo has already made once).
- `parse(path, fmt=, car_dir=, device=)` — one signature for every format.
  The car context exists for what a parser may not reach for itself: the
  e35's sibling-tunes directory resolves from the device's `car.json` entry.

It exists for callers that dispatch on a file rather than import a format by
name — intake ("can the garage read this?"), the generic builder, the diff
command. Car builders keep importing their formats directly; the registry adds
a path, it does not replace one. `test_registry.py` sweeps every device the
committed cars declare, which is what keeps the registry keys and the
manifests from drifting apart.

## How far to trust `motec_e35.py` (the M800)

The most exercised parser in the repo, and the one asked to be reliable. What
it reads, and the evidence:

- **Eight calibration tables, read and verified.** `read_tables` returns Fuel
  Main, Ign Main, the Lambda aim table, Fuel AT/ET Comp and Ign AT/ET/MAP Comp,
  each anchored to an ECU Manager screenshot and matching it cell for cell.
  `write_table_cell` is **round-trip proven**: a cell written by this code opens
  in ECU Manager showing the value written, nothing else moved.
- **The IO and comms fields.** Rev limit, CAN 0/1/2 addresses, auxiliary output
  functions, the lambda sensor config, the digital/analog input function table
  with its filter and diagnostic arrays, the custom data sets, the config name —
  each located by a controlled edit (change one field in ECU Manager, save,
  diff) or a screen anchor.
- **~59% of the file structurally typed.** `formats/e35_schema.json` is ECU
  Manager's own parameter table, mined from `WinEMP.exe` and validated 12/12
  against the screenshot and log anchors; `read_block` serves any typed record
  by offset. Typed is not named — the schema gives shape and scale, never
  meaning. The exe's own *name* list was mined too (`formats/e35_names.json`)
  and deliberately carries no offsets: binding names to records positionally
  was tried on 10 Aug 2026 and **fails**, matching three controlled-edit
  anchors before contradicting four. Names still cost one screenshot each.
- **Verified against the live config.** On 2026-08-09 the file the car runs was
  read end to end: byte-identical to the tracked copy, every read path clean
  (0 errors, 0 warnings), every anchor value matching ECU Manager.
- **All three lineages read.** The factory calibration and the 4.0-litre tune
  used to refuse five tables each; hunting that down (2026-08-09) found the
  ign load axis's true storage (0x0AF84, the exe-schema slot after the RPM
  axis) and the empty-allocation semantics: all-zero means the 21-site default
  where the default cannot fit the slots, and a single-site one-row axis on
  the comp tables. Every committed .e35 now reads 8/8 tables warning-free,
  and each axis reports whether it was stored, defaulted, or single-site.
- **Held there by `parsers/test_e35.py`.** The test sweeps every committed
  tune — all of them 8/8, no warnings — pins the screenshot-anchored values,
  the writer's round trip, and the factory/4.0 reads that prove the axis
  semantics. Run it after any change to the parser or the map.

The honest limits, because reliable means saying them: ~40% of the file is
unmapped; a few tables are located but unnamed (a 20×11 fuel-ish table at
`0x57B4` among them); and the logs show a warm-up ignition advance no visible
compensation table accounts for. Every field carries `confirmed` / `probable`
/ `candidate`, and the parser never presents a guess as fact — the two times
this project *did* guess a table's name, the anchors caught it.

For the standing purpose — comparing a fresh log against the tune the car is
running — the tables that matter (Fuel Main, Lambda aim, Ign Main) are
confirmed and verified, and `cars/z4/tools/fuel_correction.py` reads exactly
those straight from the live config.

Every format the garage reads is now here. What is *not* here, deliberately, is
judgement: `aim_zconf.py` will tell you a trigger is a constant zero, and
`cars/m3/tools/aim_audit.py` is what decides that means an output can never turn
on and says so in red.

**Look inside the compressed parts before concluding anything.** 68% of an M1
package sits behind four XZ streams, and a scan of the outer tree alone reads as
nearly empty — which produced a confidently wrong negative result in this repo
once already. `motec_m1pkg.payloads()` exists because of it.

**Then name each stream by what it is, not by the first document you find in
it.** Three of the four were unread until 28 Aug 2026, and the first attempt at
naming them called a 324,722-byte record tree an `<Objs>` stream because that is
where `<?xml` first appears — 318,036 bytes in, for a 6,493-byte document with
more records after it. `classify_payload()` slices to the root close-tag and
reports the document length beside the payload length, so the two can never
again be quoted as one number.

**Count elements, not tags.** Two figures in `formats/m1pkg_map.json` were taken
by counting occurrences of a tag, so every element with a closing tag was
counted twice: `BuiltIn.IOResourceValueInput` read 1,676 against a true 838, and
`<Value>` read 13,328 against a true 13,661. `<Address>` escaped only because it
is self-closing. Both numbers had been printed for two weeks and neither was
reproducible by anything in the repo; `parse_tune_config_xml()` now produces
them and `test_m1pkg.py` fails if a tag is ever counted twice again.

## How far to trust `aim_zconf.py` (the PDM32 archive)

Most of an AiM `.zconf2` is plain XML plus firmware-side `.cff` files in a
`key=value|` format, which is why the PDM decode took an afternoon. Outputs,
their trigger formulas, alarms, display pages, shift lights and the keypad all
come out readable, and every channel a trigger reads resolves by `(FID, IDFis)`.

**One part used to be unreadable, and it was the part the M3's open question 3
needed.** The received-CAN definitions — which ECU protocol a stream is set to,
and which CAN ID and byte each channel is read from — live in the `.xc1` files.
**They are readable as of 24 Aug 2026: see `aim_xc1.py`.** The container is a
4-byte little-endian plaintext length followed by **AES-128 in ECB with no
padding**, under the fixed key `b"CrIP/xml/xC1"` zero-padded to 16 bytes, and
it decrypts to plain XML rooted at `canali_ecu`.

This section previously ended "that is ECB with a 64-bit block cipher under a
fixed vendor key, and no amount of reading the archive will change it," and the
way it was wrong is worth more than the way it was right. Every observation in
it was true:

- 4-byte little-endian plaintext length, then a body padded to a multiple of 8
- no standard container decompresses it at any offset
- CAN1 and CAN1V2 share **exactly 304 identical leading bytes**, block-aligned,
  because both begin with the same plaintext
- the CAN1 body is 63 022 blocks with only 11 640 distinct, one repeating 730×

ECB was right. A fixed vendor key was right. **The block size was not**, and
nothing in the evidence ever fixed it: a body that is a multiple of 8 is also a
multiple of 16 whenever it is a multiple of 16, and 304 bytes is 19 whole AES
blocks exactly as neatly as it is 38 eight-byte ones. Two observations
*consistent with* a 64-bit block were written down as *establishing* one. The
conclusion then inherited that error and hardened it into "no amount of reading
will change it" — but the key was never a cryptanalysis problem at all. It is an
ASCII string in the vendor's own tooling, which Harry had and this repo did not
ask for.

The lesson is not "try harder at ciphers". It is that **a negative result must
record what would overturn it**, and this one did not. It stated a wall instead
of stating the question the wall was hiding.

The repeated-block observation did earn its keep: ECB means identical plaintext
blocks decrypt identically, so `aes128_ecb_decrypt` memoises on the block and
the measurement above *is* the speedup — 63 022 blocks, 11 640 distinct.

The `.kff` companions are still obfuscated (byte range 1–159, not plaintext) and
nothing here reads them. Nothing needs to.

**What it does not license is the converse.** A device with no `ChTipoFeatCont=14`
channel is not a device with no ECU stream: on the MXG the received-CAN channels
are not in `channels.ch.xml` at all, and reading that absence as proof put "there
is no ECU on this car" into this repo and onto the published pages before it was
retracted. The tell was in the archive listing the whole time, and it is the file
size — a loaded stream is 233,236 bytes on the MXG and 504,180 on the PDM32,
where every genuinely empty stream in the same two archives is about 1.2 KB
(1,188, 1,172), and the `.kff` beside a loaded stream runs 18,389 and 37,899
against 246–255 beside an empty one. A stream announces itself by size even when
nothing can read its contents.

That size test has now been checked against the thing that replaced it, which is
the honest way to retire a heuristic: on all 14 stream files across both
archives, "bigger than the empty floor" and "decrypts to a configured stream"
agree every time. `test_aim_xc1.py` asserts it, so a future archive that breaks
the rule fails a test instead of quietly contradicting this paragraph.

## How far to trust `aim_xrk.py` (the logged data)

The newest parser and the one that has been wrong most often, which is worth
saying first: every correction below was to an answer that already looked
right. Structural work adapted from the reader in `hadlian/DSSS-Driver-Coach`;
the corrections and the evidence are this repo's.

**A log is three blocks, not one, and the channel table describes only the
first.** That is the whole shape of the format and the reason this parser kept
under-reading it:

| Block | What it carries | How it was found |
|---|---|---|
| `)(S` / `)(M` | the channels the table declares — dash inputs, digital, inertial | the table declares them |
| `)(G` | an ECU stream, 40 channels of CAN at 10 Hz | nothing declares it; 66,246 records |
| `<hGPS` | position, velocity, satellites, GPS time at 25 Hz | nothing declares it; 15,850 records |

Only the first arrives under a `)(` tag, so a walker that scans for sample tags
steps over the other two one byte at a time and reports the log as containing
neither. On the one MXG log in the garage that was 35% of the data region.

**Confirmed, with what settled each**

- **A `)(S` value is as wide as its channel declares** — 11 or 13 bytes to
  match. Reading u32 for everything makes 2-byte channels decode to `0x28290000`,
  the `)(` of the next record. Fixing it turned about thirty digital channels
  into clean 0/1 and nothing else changed.
- **dtype 20 is a half-precision float in SI base units** — bar, °C, mV — and
  wants no divisor. Six anchors on one screenshot with no free parameters, then
  corroborated from a different file by a different code path: the `.zconfig`'s
  alarm thresholds read "Battery < 12000" on a channel displayed in volts.
- **+64 is a sample period in microseconds, not a rate.** The old "Hz, or mHz
  once it gets large" rule reported a 10 Hz channel at 100 Hz. It now matches
  the configuration's declared rate on every channel the config names.
- **`)(G` is an EMTRON CAN stream**, and its 40 positions are the ECU page's own
  own `<hGRP` records, ten of them, each mapping a group to four channel-table
  indices — the names were in the table all along and the order was in these.
  4 confirmed, 10 probable, 26 candidates.
- **`<hGPS` carries ECEF position in centimetres and ECEF velocity in cm/s.**
  Found by magnitude rather than by trying units, then checked against the
  world: the trace lands on Watkins Glen and the lap measures 3.360, 3.361 and
  3.362 miles on three successive laps against a circuit published at 3.4.
- **A GPS week number and a time of week make the log date itself.** So do
  `<hTMD` and `<hTMT`, which carry a local date and time with no zone — and
  which nothing read until 20 Aug 2026 because the reader looked for `<hDAT`
  and `<hTIM`, tags this device does not write. The two agree to the second on
  both logs held here. `session_utc()` returns the GPS instant, and
  `garage.py add-log` records it — in UTC, because the file does not carry the
  circuit's offset and deriving one from the longitude would be inventing
  evidence.

**Not confirmed — do not build on these**

- The divisor for a channel that is **not** dtype 20. `SCALE` carries `VBat` and
  `IBat` with divisors fitted across 20 files and no field in the log explains
  them.
- **The log stores no unit anywhere.** The display unit is a fact about the
  CONFIGURATION, and a caller that wants to label these numbers has to bring it
  from there — `analysis/log_inventory.config_units` is how.
- 26 of the 40 stream channels are placed by `<hGRP` and corroborated by
  nothing in the data, because the ECU is enabled to send them and nothing feeds
  them. Group 101 also disagrees with `<hGRP` — both its anchors sit one slot
  later than declared — and which two of its four channels occupy the two
  unreadable slots is open.
- Four things in the GPS payload are unnamed — the high half of the week word,
  the small mover at +44, the two u16 at +48, and two words that are always zero
  — and **9.1% of the data region is still unattributed** after all three blocks
  are read. Returned, not dropped.
- **Rates must be measured, not read.** The declared period is what the device
  was told to do; this file does something else on four channels, and the
  lowest-numbered channel of each rate group is short — `Fuel_Pressure` delivers
  3,245 samples where its three neighbours deliver 6,340. `measured_rates()`
  counts what is there.

**The standing lesson, three times on one car**

The ECU stream was declared absent because the dash's channel catalog has no
received-CAN entries. The ECU itself was declared absent because its CAN stream
definition is encrypted — see the `.zconf2` wall above, which still stands. The
GPS channels were declared "not in the .xrk at all" because they are not `)(S`
samples. Every one of those was a reader's limit written down as a fact about
the car, and each was caught by something outside the reader: a screenshot, a
file size, a byte count that did not add up.

Where a negative result is real, say what was tested. Where it is only "I could
not find it", say that instead — they are different claims and this parser has
published the wrong one three times.

## How far to trust `hp_tuners_hpt.py`

It identifies and fingerprints an `.hpt`; it does **not** decode the tune. The
one available 1,542,472-byte Corvette sample starts with `HPT ` and everything
after that measures 7.999869 bits/byte with all 256 byte values represented.
That establishes an opaque high-entropy envelope, not whether it is encryption,
compression, or both. Three aligned words after the magic are returned unnamed
for future controlled comparisons. An attempted compressed-record reading of
those words fails at the predicted next record, so the parser does not publish
that attractive guess as a format.

The useful next evidence is a one-change pair made in VCM Editor: save the same
tune twice with only Notes changed, then repeat with one harmless scalar. Until
that exists, VIN, controller identity and calibration values remain unreadable.
`formats/hpt_map.json` records the measurements and the exact sample hash.

## Two things worth knowing before adding one

**A parser takes no car-specific paths.** `parse_ecu` needs a directory of
sibling tunes to survey, and it takes that as an argument rather than reaching
for one, because which tunes are siblings is a fact about a car. Anything a
parser cannot learn from the file in front of it belongs in the caller.

**Formats can genuinely depend on each other** — but check *which* space you are
in. `motec_c1212` imports `ANCHORS` from `motec_e35`, and that import is still
correct, because `ANCHORS` is the **dash's** 1-based space: dash id 1 is RPM,
id 5 Engine Temp, confirmed against the dash's own channel records.

What was wrong until 11 Aug 2026 is the sentence that used to sit here — that
the two devices *share* that space. They do not. The **M800's** ids are
**0-based** into ECU Manager's own list: `.e35` id 1 is Throttle Position, and
RPM is id 0. The two lists also diverge past id 16, where ECU Manager inserts
Vertical G Force and expands two obsolete exhaust-temperature entries into
eight. Both faults hid behind the same thing — the head of both lists is
MoTeC's standard order, so every anchor anyone checked agreed.

Use `channel_name()` for an `.e35` id and `ANCHORS` / `parse_master_chl()` for a
dash id. They are one apart at the head and unrelated further out.

## Why parse rather than read documentation

The MoTeC PDM's operator codes are documented nowhere and were recovered from the
vendor's own sample configurations. `master.chl`, the documentation-shaped route,
gave confident wrong answers — per-cylinder lambda channels on an engine with two
sensors. The M800 aux encoding is a case where the manual actively misleads:
ECU Manager numbers the functions 0–9 then 101–129, and the file stores the
function number — directly for 0–9, minus 90 for the 100-series (101 → 0x0B).
Reading the manual's numbers as the stored bytes maps every output wrong; so
does the "list position" rule this repo briefly believed, which fit the single
aux-5 anchor by coincidence and was corrected once every output was named.

And the cheapest decode in this repo needed no controlled edit at all. The
C1212's CAN message layouts fell out of solving the dash binary against the PDM's
XML, which states which channel it reads from which byte. Look for a known answer
in another device before booking a trip to the car.
