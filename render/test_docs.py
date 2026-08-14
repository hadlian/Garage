"""The rendered docs pages, for every car that has them.

`test_index.py` holds the root index to "every link must resolve". These pages
are read the same way — at the car, on a phone, offline — so they are held to it
too. A dead link there is worse than on a desktop: there is no going back to the
markdown to find out what was meant.

The case that motivated this: the M3's docs README links to
`04-config-audit.html`, which is correct while the README is read in place but
dangles once the page is rendered a directory lower. Nothing caught it but a
manual check.
"""
import pathlib
import re
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from render import docs as render_docs  # noqa: E402

HREF = re.compile(r'href="([^"]+)"')


def rendered_pages():
    return sorted(ROOT.glob("cars/*/docs/html/*.html"))


class TestRenderedDocs(unittest.TestCase):
    def test_there_are_some(self):
        self.assertTrue(rendered_pages(), "no car renders its docs — expected at "
                                          "least one cars/*/docs/html/")

    def test_every_local_link_resolves(self):
        for page in rendered_pages():
            for href in HREF.findall(page.read_text(encoding="utf-8")):
                if href.startswith(("http://", "https://", "#", "mailto:")):
                    continue
                target = (page.parent / href.split("#")[0]).resolve()
                with self.subTest(page=str(page.relative_to(ROOT)), href=href):
                    self.assertTrue(target.exists(),
                                    f"dead link {href} in {page.name}")

    def test_every_md_is_reachable_from_its_index(self):
        """A doc nobody links to is a doc nobody opens."""
        for index in sorted(ROOT.glob("cars/*/docs/html/index.html")):
            docs = index.parent.parent
            hrefs = set(HREF.findall(index.read_text(encoding="utf-8")))
            for md in sorted(docs.glob("*.md")):
                if md.name == "README.md":
                    continue
                expected = {md.stem + ".html", f"../{md.stem}.html"}
                with self.subTest(car=docs.parent.name, doc=md.name):
                    self.assertTrue(expected & hrefs,
                                    f"{md.name} is not linked from the index")

    def test_a_purpose_built_html_is_not_rendered_over(self):
        """A .md whose .html sibling came from a real tool is left alone."""
        with tempfile.TemporaryDirectory() as tmp:
            d = pathlib.Path(tmp)
            (d / "README.md").write_text("# T\n\n[a](audit.md)\n", encoding="utf-8")
            (d / "audit.md").write_text("# Audit\n\ntext\n", encoding="utf-8")
            (d / "audit.html").write_text("<p>built by its own tool</p>",
                                          encoding="utf-8")
            render_docs.build(d)
            self.assertFalse((d / "html" / "audit.html").exists(),
                             "rendered over a purpose-built page")
            self.assertEqual((d / "audit.html").read_text(encoding="utf-8"),
                             "<p>built by its own tool</p>", "clobbered it")
            index = (d / "html" / "index.html").read_text(encoding="utf-8")
            self.assertIn('href="../audit.html"', index,
                          "index does not point at the real page")

    def test_plain_docs_still_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = pathlib.Path(tmp)
            (d / "README.md").write_text("# T\n\n[one](01-one.md)\n", encoding="utf-8")
            (d / "01-one.md").write_text("# One\n\nbody\n", encoding="utf-8")
            render_docs.build(d)
            self.assertTrue((d / "html" / "01-one.html").exists())
            index = (d / "html" / "index.html").read_text(encoding="utf-8")
            self.assertIn('href="01-one.html"', index)


if __name__ == "__main__":
    unittest.main()
