"""Sections: what a parsed device looks like on a page, format by format.

The layer between parsers/ and render/. A parser returns plain dicts and must
not render; the renderer knows the house style and must not know formats. This
package is the adapter that knows both vocabularies: each module takes one
format's parser output and returns a list of section dicts — data, not HTML —
for the generic builder to draw.

One module per FILE FORMAT, named exactly as in parsers.REGISTRY, never one
per car. Anything true of only one car does not belong here.

The section vocabulary, deliberately small:

    kv      titled facts as label/value pairs — device identity, counts
    table   headers and string rows
    note    a paragraph of caveat or context; tone "w" renders as a warning
    legend  titled swatch/label pairs naming a colour class vocabulary

A table cell may also be a (text, class) pair; the class names a signal
colour the renderer draws as a swatch beside the text, and a legend section
is what explains those classes. A page that colours cells without a legend
explaining them is the failure the legend kind exists to prevent.

Confidence travels with the data: where a parser's own docstring warns that a
read is indicative (the C1212 string scan) or a map records a field as
candidate, the section carries that as a note or a status column rather than
dropping it — the house rule is to state the confidence, and a default page
that laundered a guess into a clean table would be worse than no page.

These sections are the garage's DEFAULT rendering — what a car gets before
anyone writes it a bespoke builder. They aim for serviceable and honest, not
for the M3's reconciliation or the Z4's offset-map cards.
"""
import importlib


def kv(title, items, note=""):
    """Titled label/value facts. Empty values are dropped, not rendered blank."""
    return {"kind": "kv", "title": title,
            "items": [(l, v) for l, v in items if str(v or "").strip()],
            "note": note}


def table(title, headers, rows, note=""):
    return {"kind": "table", "title": title, "headers": headers,
            "rows": rows, "note": note}


def note(text, tone=""):
    return {"kind": "note", "text": text, "tone": tone}


def legend(title, items, note=""):
    """Swatch/label pairs: items are (class, label), the class naming a
    --c-<class> colour the renderer supplies. Emit one before any table whose
    cells carry that class."""
    return {"kind": "legend", "title": title, "items": items, "note": note}


def device_sections(fmt, path, parsed, device):
    """The sections for one parsed device. fmt names both the parser and the
    module here; path is passed on because some formats read more than the
    first parse returns (the e35's mapped fields)."""
    mod = importlib.import_module(f"sections.{fmt}")
    return mod.sections(path, parsed, device or {})
