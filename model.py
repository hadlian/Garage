#!/usr/bin/env python3
"""The normalised model: fields that carry where they came from, merged, with
disagreements reported rather than resolved.

The argument for the shape is written up in cars/z4/docs/01-model-provenance.md.
The short version: every field carries two independent things.

  origin      parsed   a parser read it from a source; re-running reproduces it
              entered  a human typed it from a document; only that document checks it
              inferred the pipeline computed it; never authoritative, always recomputed

  confidence  confirmed / probable / candidate, meaning the same as in the Z4
              offset maps but applied to the value rather than to the offset

They are not one axis. Every value a binary parser emits is `parsed`, and those
values differ only in how well the offset that produced them is understood; a
wire colour typed off a printed harness sheet is `entered` and can still be the
most reliable fact on the page. Written together as "entered/confirmed".

This module is deliberately about one thing: given several sources' claims about
the same field, decide what to show and say what disagreed. That is the join the
multi-car pipeline needs, and it already exists in miniature as apply_ecu() in
build.py, hard-wired to one pair of sources.

It lives at the repo root because both cars use it — the M3's harness/ECU
reconciliation and the Z4's IO page both reduce to reconcile().
"""

ORIGINS = ("parsed", "entered", "inferred")
CONFIDENCES = ("confirmed", "probable", "candidate")

# Precedence when sources disagree and something must still be drawn.
# Confidence outranks origin on purpose: a `candidate` offset read out of a
# binary is a worse fact than a `confirmed` line off the harness drawing, even
# though the first is machine-read and the second is typed.
_CONF_RANK = {c: i for i, c in enumerate(CONFIDENCES)}
_ORIGIN_RANK = {o: i for i, o in enumerate(ORIGINS)}


def display_name(devices, filename):
    """What a page should PRINT for a source file, which is not always its name.

    Data keeps the real filename. Provenance has to be exact -- a page that
    cannot be traced back to a byte-identical file on disk is worth nothing --
    so car.json, the derived data files and every hash go on naming the file as
    it is. This is a rendering concern only: a device may declare `display`,
    and every renderer that prints a filename asks here instead of printing the
    raw value.

    What forced it: a vendor export named after a person, published on the
    car's pages. CONVENTIONS.md forbids renaming anything under source/ -- the
    old name is the record of what was true before, and a diff of the data has
    nothing to point back to without it -- and a real re-export is a trip to
    the car. So the file keeps its name, the manifest records both, and only
    the page changes.

    It resolves BY FILENAME rather than by role so that a builder printing a
    provenance string it read out of a derived data file gets the same answer
    as one printing car.json's own field. Anything else and the override would
    hold on one page and not another, which is worse than not having it.
    """
    for dev in (devices or {}).values():
        if dev.get("file") == filename and dev.get("display"):
            return dev["display"]
        shown = (dev.get("display_files") or {}).get(filename)
        if shown:
            return shown
    return filename


def relabel(text, devices):
    """The same overrides applied to free text.

    Evidence strings name the files they were won from -- "byte-identical to
    Frank.e35", "99.2% identical to Z4 config 12_19_25test.e35" -- and that
    naming is the evidence, so it cannot be dropped. But a filename in a
    sentence is still a filename on a public page, and display_name only
    reaches values a renderer prints on their own.

    Longest name first, so a file whose name contains another's is not half
    replaced.
    """
    pairs = []
    for dev in (devices or {}).values():
        if dev.get("file") and dev.get("display"):
            pairs.append((dev["file"], dev["display"]))
        pairs += list((dev.get("display_files") or {}).items())
        # Names that are not filenames but live INSIDE a file - a dash
        # configuration titled after its owner, say. Same rule: the file keeps
        # them, the page prints the label.
        pairs += list((dev.get("display_names") or {}).items())
    for raw, shown in sorted(pairs, key=lambda kv: -len(kv[0])):
        text = text.replace(raw, shown)
    return text


def parse_provenance(s, default=("entered", "candidate")):
    """'parsed/confirmed' -> ('parsed', 'confirmed'). Either half may be omitted."""
    origin, confidence = default
    for part in str(s or "").split("/"):
        part = part.strip().lower()
        if part in ORIGINS:
            origin = part
        elif part in CONFIDENCES:
            confidence = part
    return origin, confidence


class Claim:
    """One source's assertion about one field.

    A Claim with an empty value is a source saying "nothing here", which is a
    different statement from the source not mentioning the field at all. The
    whole harness/ECU reconciliation turns on that distinction: the calibration
    lists a resource with no function assigned, and that blank is the finding.
    """

    __slots__ = ("path", "value", "origin", "confidence", "source")

    def __init__(self, path, value, provenance="", source=""):
        self.path = path
        self.value = "" if value is None else str(value).strip()
        self.origin, self.confidence = parse_provenance(provenance)
        self.source = source

    @property
    def rank(self):
        return (_CONF_RANK[self.confidence], _ORIGIN_RANK[self.origin])

    def __repr__(self):
        return (f"Claim({self.path!r}, {self.value!r}, "
                f"{self.origin}/{self.confidence}, from={self.source!r})")


class Finding:
    """A disagreement between sources about one field. Not an error — the point.

    kind is one of:
      conflict   two sources both populated the field, with different values
      unmatched  one source populated it and another that speaks to it did not
    """

    __slots__ = ("path", "kind", "claims", "have", "lack")

    def __init__(self, path, kind, claims, have=None, lack=None):
        self.path = path
        self.kind = kind
        self.claims = claims
        self.have = have          # the Claim that carries a value, if asymmetric
        self.lack = lack          # the Claim that is blank, if asymmetric

    def __repr__(self):
        return f"Finding({self.path!r}, {self.kind}, {len(self.claims)} claims)"


def reconcile(claims, comparable=True):
    """Merge every claim about one field. Returns (value, provenance, findings).

    Never silently picks. When sources disagree the highest-ranked claim is
    returned so there is something to draw, and a Finding is raised alongside it
    — the finding is what stops the pick being silent.

    `comparable=False` means two populated claims must not be compared for
    equality, only for presence. That is not a shortcut: the harness sheet and
    the M1 calibration name the same pin in two different vocabularies, so
    "AT5 / IAT plenum" and "Analogue Temperature Input 5" agreeing is not
    something a string test can establish. Presence still reconciles; wording is
    left to a human.
    """
    claims = list(claims)
    if not claims:
        return "", ("", ""), []

    populated = [c for c in claims if c.value]
    blank = [c for c in claims if not c.value]
    findings = []

    if populated and blank:
        for b in blank:
            findings.append(Finding(claims[0].path, "unmatched", claims,
                                    have=max(populated, key=lambda c: c.rank),
                                    lack=b))
    if comparable and len({c.value for c in populated}) > 1:
        findings.append(Finding(claims[0].path, "conflict", claims))

    if not populated:
        best = min(claims, key=lambda c: c.rank)
        return "", (best.origin, best.confidence), findings

    best = min(populated, key=lambda c: c.rank)
    return best.value, (best.origin, best.confidence), findings


def reconcile_all(claims_by_path, comparable=lambda path: True):
    """reconcile() over a {path: [Claim, ...]} mapping, in sorted path order.

    Returns ({path: (value, provenance)}, [Finding, ...]).
    """
    resolved, findings = {}, []
    for path in sorted(claims_by_path):
        value, prov, found = reconcile(claims_by_path[path], comparable(path))
        resolved[path] = (value, prov)
        findings.extend(found)
    return resolved, findings


def field_provenance(record, attribute, default):
    """Provenance for one attribute of one record: the record's sparse `prov`
    override if it has one, otherwise the file-level default.

    Sparse on purpose. Provenance is uniform across a whole hand-maintained file
    — every pin in m150.json came off the same drawing — so declaring it 120
    times would be noise, and noise in a file a human edits by hand is a cost
    with no payer.
    """
    override = (record.get("prov") or {}).get(attribute)
    return override or default
