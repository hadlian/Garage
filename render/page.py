#!/usr/bin/env python3
"""The document a car's page is wrapped in.

Small on purpose. Everything two cars' pages had in common outside the
stylesheet turned out to be these four lines of scaffolding — the doctype, the
charset, the viewport, and the `.wrap` container. That is worth having in one
place anyway: it is the part nobody looks at, which is exactly the part that
drifts between two copies without anyone noticing.

The output is a single self-contained file with no network dependency, because
what it is for is being opened on a phone in a garage.
"""
NL = chr(10)

HEAD = ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">' + NL +
        '<meta name="viewport" content="width=device-width,initial-scale=1">' + NL)


def document(title, stylesheet, body):
    """Wrap one car's body in the shared skeleton.

    `title` is the browser-tab title, `stylesheet` the full CSS from
    render.style, and `body` everything inside `.wrap` — which is where a page
    stops being generic and starts being about a particular car.
    """
    return (HEAD +
            "<title>" + title + "</title>" + NL +
            "<style>" + stylesheet + "</style></head><body>" +
            '<div class="wrap">' + NL + body + "</div></body></html>")
