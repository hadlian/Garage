#!/usr/bin/env python3
"""Tests for the garage's front page.

    python3 render/test_index.py

The strongest check is the link one: every href on the page must resolve to a
file in the repo. The page is discovered, not registered, so a broken link
means a discovery rule went wrong — and a library whose links dangle is worse
than no library.

No framework. Failures raise.
"""
import pathlib
import re
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
from render.index import build_index

ROOT = pathlib.Path(__file__).parents[1]

ok = 0


def check(label, got, want=True):
    global ok
    if got != want:
        raise AssertionError(f"{label}\n  got  {got!r}\n  want {want!r}")
    ok += 1


with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)
    out = build_index(date_str="10 Aug 2026", out=td / "index.html")
    page = out.read_text(encoding="utf-8")

    check("both cars are on the page",
          "BMW E46 M3" in page and "BMW Z4" in page)

    # hrefs are written relative to the repo root, where the real page lives
    hrefs = re.findall(r'href="([^"]+)"', page)
    check("the page links pages", len(hrefs) >= 6)
    dangling = [h for h in hrefs if not (ROOT / h).exists()]
    check("every link resolves to a file in the repo", dangling, [])

    check("devices come from the manifests", "MoTeC M800 calibration" in page)
    check("the harness is honestly unparseable", "hand-entered" in page)
    check("run data state is the catalog's, not the disk's",
          "no run data cataloged" in page)
    check("unflashed is said, not blank", "nothing recorded" in page)

    again = build_index(date_str="10 Aug 2026", out=td / "again.html")
    check("rebuild is byte-identical", out.read_bytes(), again.read_bytes())

    # with no date given, an existing page's stamp is reused - any-day determinism
    third = build_index(out=td / "index.html")
    check("the embedded date is reused", third.read_bytes(), out.read_bytes())

print(f"{ok} checks passed")
