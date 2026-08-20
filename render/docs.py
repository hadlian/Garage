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
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import model
from render.md import CSS, body, title_of
from render.page import document
from render.style import stylesheet


def build(docs):
    """Render docs/*.md into docs/html/.

    A .md that already has an .html next to it in docs/ is left alone: that
    sibling was written by a tool built for the job — the M3's config audit
    renders its own page, with a scorecard the markdown does not carry — and
    rendering the markdown over the top would publish two differently-styled
    copies of one document that drift the moment only one is regenerated.
    Links to it point at the real page instead.
    """
    out_dir = docs / "html"
    out_dir.mkdir(exist_ok=True)
    mds = sorted(p for p in docs.glob("*.md"))
    purpose_built = {p.name for p in mds if (docs / (p.stem + ".html")).exists()}
    # A page in html/ is one level below the docs folder, so every link to a
    # file that stays up there needs "../" — including .html links the source
    # markdown already writes, which are correct when the .md is read in place
    # and would otherwise dangle once rendered.
    links = {h.name: f"../{h.name}" for h in docs.glob("*.html")}
    for p in mds:
        if p.name in purpose_built:
            links[p.name] = f"../{p.stem}.html"
        elif p.name == "README.md":
            links[p.name] = "index.html"
        else:
            links[p.name] = p.stem + ".html"
    # A doc may name a source file that the car's manifest says should be
    # PRINTED under a different label — an export named after a person, say.
    # Applied here so an author writes the real filename, which is what makes
    # the evidence checkable, and the published page shows the label. Any car
    # without an override is unaffected: relabel with no pairs is identity.
    car_json = docs.parent / "car.json"
    devices = (json.loads(car_json.read_text(encoding="utf-8")).get("devices")
               if car_json.exists() else None)

    def resolve(href):
        """Where a link in the .md should point once the page is in html/.

        The map above covers the docs' own files. This covers the rest: a
        rendered page sits ONE LEVEL BELOW the folder its source lives in, so a
        target that already climbs out of docs/ needs one more level to land
        where it does when the .md is read in place. Without this a doc could
        cite a data file it sits beside — which is exactly what a doc about a
        data file wants to do — and the link would be dead only in the rendered
        copy, which is the copy that gets published.
        """
        if href in links:
            return links[href]
        if href.startswith("../"):
            return "../" + href
        return href

    css = stylesheet("", "", CSS)
    written = []
    for p in mds:
        if p.name in purpose_built:
            print(f"skipped {p.name} — {p.stem}.html is built by its own tool")
            continue
        md = model.relabel(p.read_text(encoding="utf-8"), devices)
        out_name = links[p.name]
        nav = "" if out_name == "index.html" else \
            '<p class="meta"><a href="index.html">&larr; all docs</a></p>'
        foot = (f"<footer>rendered from <code>{p.name}</code> — edit that, "
                "not this — <code>render/docs.py</code></footer>")
        page = document(title_of(md, p.stem), css,
                        nav + body(md, resolve) + foot)
        out = out_dir / out_name
        out.write_text(page, encoding="utf-8", newline="\n")
        written.append(out)
    for w in written:
        print(f"wrote {w}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(f"usage: {pathlib.Path(sys.argv[0]).name} <docs-dir>")
    build(pathlib.Path(sys.argv[1]).resolve())
