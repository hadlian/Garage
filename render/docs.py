#!/usr/bin/env python3
"""Render a docs/ folder of markdown into house-style HTML.

One page per .md plus an index built from README.md, into docs/html/ —
self-contained files in the same style as the schematic, for reading on a
phone without a markdown viewer. Cross-links between the docs are rewritten
to the .html versions; everything else is left alone.

    python render/docs.py <docs-dir>      # e.g. cars/m3/docs

This belongs to no car. It lived in `cars/z4/tools/` while the Z4 was the only
car rendering its docs, which made it look like the Z4's; the moment the M3
turned its own docs on, that was a shared renderer sitting inside one car's
folder — the shape this repo has already been bitten by. `garage.py` runs it
for any car that has a `docs/html/` directory.

The .md files stay the source of truth. Some are themselves generated from
formats/*.json — this renders whatever is current, so run it after
schematic/build.py when the maps changed.
"""
import pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from render.md import CSS, body, title_of
from render.page import document
from render.style import stylesheet


def build(docs):
    out_dir = docs / "html"
    out_dir.mkdir(exist_ok=True)
    mds = sorted(p for p in docs.glob("*.md"))
    links = {p.name: ("index.html" if p.name == "README.md" else p.stem + ".html")
             for p in mds}
    css = stylesheet("", "", CSS)
    written = []
    for p in mds:
        md = p.read_text(encoding="utf-8")
        out_name = links[p.name]
        nav = "" if out_name == "index.html" else \
            '<p class="meta"><a href="index.html">&larr; all docs</a></p>'
        foot = (f"<footer>rendered from <code>{p.name}</code> — edit that, "
                "not this — <code>render/docs.py</code></footer>")
        page = document(title_of(md, p.stem), css,
                        nav + body(md, links) + foot)
        out = out_dir / out_name
        out.write_text(page, encoding="utf-8", newline="\n")
        written.append(out)
    for w in written:
        print(f"wrote {w}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(f"usage: {pathlib.Path(sys.argv[0]).name} <docs-dir>")
    build(pathlib.Path(sys.argv[1]).resolve())
