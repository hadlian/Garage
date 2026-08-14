"""The Z4's signal palette — one definition, two readers.

`cars/z4/schematic/build.py` draws the schematic's legends from this, and
`render/generic.py` draws the default car page's from it, so a class is the same
colour wherever it appears. It used to be written out in both files with a
comment in one asking the other to be kept in step, which is the arrangement
this repo keeps getting bitten by: a repaint of the palette moved one copy and
would have left the other behind, silently, because nothing compares them.

`din`, `dspd` and `dout` are the dash's names for classes the signal legend
already has. They are aliases, not colours of their own — the dash section and
the signal section genuinely mean the same thing, and a reader who has learnt
one should not have to learn the other.

Colours are (light, dark). Chosen to stay apart under protanopia and
deuteranopia as well as normal vision; `render/cvd.py` measures it and
`render/test_palette.py` fails the suite if a legend regresses.
"""

SIGNAL = {
    "eng":   ("#992e15", "#c1502f"),
    "fuel":  ("#b18004", "#dba71d"),
    "abs":   ("#4e87c3", "#8cc1f6"),
    "light": ("#5c3f89", "#8970ae"),
    "cab":   ("#61a387", "#7ed5b0"),
    "in":    ("#65645e", "#848379"),
}

# dash class -> the signal class it restates
ALIASES = {"din": "abs", "dspd": "cab", "dout": "eng"}

#: every class either page can name, aliases resolved
ALL = {**SIGNAL, **{k: SIGNAL[v] for k, v in ALIASES.items()}}


def css_vars():
    """(light, dark) `--c-<class>` declarations for every class."""
    return ("".join(f"--c-{k}:{v[0]};" for k, v in ALL.items()),
            "".join(f"--c-{k}:{v[1]};" for k, v in ALL.items()))
