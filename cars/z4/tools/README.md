# tools/

Things that read and render the car, never change it. `e35_tables.py --set` is
the one deliberate exception: it writes a tune FILE — always a new one, never
an overwrite, never the ECU — because a reader that can never produce a
verifiable test file can never prove it reads correctly.

## e35_tables.py

Reads the M800's eight mapped calibration tables — offsets from
`formats/e35_map.json` (`calibration_tables.tables`), anchored by ECU Manager
screenshots on 2026-08-07. Prints in ECU Manager's orientation so a printout
and a screenshot read the same way up.

```bash
python3 e35_tables.py "../source/Z4 config 12_19_25test.e35"            # every mapped table
python3 e35_tables.py --all ../source/m800-tunes --csv out              # every tune, as CSVs
python3 e35_tables.py "tune.e35" --set "Fuel Main" --at 0 0 --value 17.0 --out "new.e35"
```

`--blocks` lists every schema-typed structure from `formats/e35_schema.json`
with its shape, scale and state; `--block 0x1FBA` prints one — by containing
region, so an offset inside a table answers with the table. Typed, unnamed.

`--set` changes one cell, addressed by axis values (`--at LOAD RPM`), and must
hit a site exactly — no interpolation, a near miss would tune the wrong cell.
Verify any written file with `diff_e35.py`: it should report exactly one run,
decoded to the cell you named. Axis offsets are established for the Z4 lineage
only; foreign tunes get a warning instead of a guess.

## build_docs.py

Renders `../docs/*.md` into `../docs/html/` — one house-style, self-contained
page per doc plus an index from the README, readable on a phone without a
markdown viewer. The `.md` files stay the source of truth; run this after
`schematic/build.py` when the maps changed, because two of the docs are
generated from them. Pass another docs folder to render a different car's.

## fuel_correction.py

The suggestions layer: bins logged lambda against the aim value onto the Fuel
Main grid and reports the per-cell correction the log asked for —
`STT + (lambda/aim - 1) x 100`, samples filtered to warm, steady, closed-loop
running. States its one assumption (Effcy % = TP, since this setup logs no MAP
or efficiency channel) at the top of every printout. Corrections describe the
ENGINE THAT WAS RUNNING when the log was taken — check the log date against
the engine timeline before applying anything.

```bash
python3 fuel_correction.py "tune.e35" "log1.ld" "log2.ld" --min-n 25
```

## e35_inventory.py

One page answering "what do we actually know about the file in the car":
identity and lineage, both main tables in full, every mapped field's value,
the data sets, the candidates, and a byte-coverage figure for how much of the
73728 bytes all of that accounts for. Markdown out; the map is the spec.

```bash
python3 e35_inventory.py "C:/Motec/M800-v35/tune.e35" --tunes ../source/m800-tunes > ../docs/04-e35-inventory.md
```

## e35_scan.py

The terrain scanner: catalogs every table-shaped structure OUTSIDE the mapped
regions — repeated-row blocks and ascending runs — tagged with value smells
and whether the bytes differ from factory. It names nothing; it says which
screenshot would. Feeds `docs/05-e35-terrain.md`.

```bash
python3 e35_scan.py "C:/Motec/M800-v35/tune.e35" > ../docs/05-e35-terrain.md
```

## diff_e35.py

Locates a setting inside an undocumented binary by comparing two configs that
differ by one deliberate change. Reads an offset map from `formats/` at the repo root,
annotates runs it already knows, and reports only what is new.

```bash
python3 diff_e35.py "../source/Z4 config 12_19_25test.e35" "../source/m800-tunes/new.e35" \
    --map ../../../formats/e35_map.json --survey ../source/m800-tunes --record "aux 1 changed"
```

`--record` appends unattributed runs to the map as candidates so it grows across
sessions. `--survey` cross-checks each run against every other tune, which
separates "this is the setting you changed" from "this byte varies anyway".
Runs inside the mapped fuel/ignition tables decode to the cell, by axis value:
`Fuel Main (Effcy % 5, RPM 2000): 12.5 -> 16.2 % IJPU`.

Works on the dash file too — pass `--map ../../../formats/c1212_map.json`.
