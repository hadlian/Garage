# Maserati Biturbo

Haltech Elite 750 (firmware V3.07.1, as NSP shows it). See `car.json` for which
device is which file; conventions are the repo's `CONVENTIONS.md`.

The `.nexmap` is encrypted and nothing here reads its values. The tables come
from NSP's own clipboard copies, listed in `source/maserati.nsptables` with
their axes and where those were read. To add a table:

1. In NSP, click a cell of the table, Ctrl+A, Ctrl+C, paste into Notepad and
   save it in `source/` as `<table-name>.txt`.
2. Screenshot the same table, with its axes, for the check.
3. Add an entry to `source/maserati.nsptables`: name, NSP tree path, file,
   unit, limits (NSP's help pane), rows and cols with their breakpoints, and
   `axes_provenance`.
4. `python garage.py test`, then `python garage.py build maserati-biturbo`.

How the copy was decoded, and why the M800-style file diff does not work on
this format: `formats/haltech_nsp_map.json`.
