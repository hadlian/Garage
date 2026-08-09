#!/usr/bin/env python3
"""Render a docs/ folder of markdown into house-style HTML.

One page per .md plus an index built from README.md, into docs/html/ —
self-contained files in the same style as the schematic, for reading on a
phone without a markdown viewer. Cross-links between the docs are rewritten
to the .html versions; everything else is left alone.

    python build_docs.py             # this car's ../docs
    python build_docs.py <docs-dir>  # any other docs folder (the M3's, say)

The .md files stay the source of truth. Two of them are themselves generated
from formats/*.json — this renders whatever is current, so run it after
schematic/build.py when the maps changed.
"""
import pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3]))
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
                "not this — <code>tools/build_docs.py</code></footer>")
        page = document(title_of(md, p.stem), css,
                        nav + body(md, links) + foot)
        out = out_dir / out_name
        out.write_text(page, encoding="utf-8", newline="\n")
        written.append(out)
    for w in written:
        print(f"wrote {w}")


if __name__ == "__main__":
    build(pathlib.Path(sys.argv[1]).resolve() if len(sys.argv) > 1
          else pathlib.Path(__file__).resolve().parents[1] / "docs")
