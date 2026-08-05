# tools/

Things that read and render the car, never change it.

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

Works on the dash file too — pass `--map ../../../formats/c1212_map.json`.
