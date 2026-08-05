"""Parsers, one per FILE FORMAT — never one per car.

A car's builder imports what it needs from here. Nothing in this package knows
which vehicle it is reading, and nothing in it renders: a parser returns plain
dicts and lists, and what to draw is somebody else's problem.

    motec_pdm     MoTeC PDM configuration (.pdm) — XML, fully documented by itself
    motec_c1212   MoTeC C1212 dash (.c1212v64) — undocumented binary
    motec_e35     MoTeC M800 calibration (.e35) — undocumented binary
    motec_m1pkg   MoTeC M1 package (.m1pkg, .m1pkg-archive)
    binary        low-level helpers the binary formats share

The offset maps that say what has been located inside the undocumented formats,
and the evidence for each entry, live in formats/ beside this package.
"""
