#!/usr/bin/env python3
"""The house style: the colours, the type, and the components every car's page
is built from.

One stylesheet, written once. Each car adds only what is genuinely its own — the
M3 has an ECU-assignment column and a computed pin grid, the Z4 has confidence
markers and offset-map cards — and those overrides are appended after this base,
so where the two disagree the cascade resolves it in the car's favour.

The custom properties are the contract. A car supplies its own signal-legend
colours as --c-<key> variables; everything else is shared, including the three
semantic colours (crit, warn, good) that must mean the same thing on every page.

Deliberately plain concatenation rather than f-strings: CSS is mostly braces, and
escaping every one of them to interpolate two values is how a stylesheet acquires
a typo nobody sees until a page renders wrong.
"""
NL = chr(10)

LIGHT = 'color-scheme:light;--s1:#fcfcfb;--pg:#f9f9f7;--tp:#0b0b0b;--ts:#52514e;--tm:#898781;\n--gl:#e1e0d9;--bl:#c3c2b7;--bd:rgba(11,11,11,.10);--crit:#d03b3b;--warn:#fab219;--good:#0ca30c;'

DARK = ':root:where(:not([data-theme=light])){color-scheme:dark;\n--s1:#1a1a19;--pg:#0d0d0d;--tp:#fff;--ts:#c3c2b7;--tm:#898781;--gl:#2c2c2a;--bl:#383835;\n--bd:rgba(255,255,255,.10);'

DARK_THEME = 'color-scheme:dark;--s1:#1a1a19;--pg:#0d0d0d;--tp:#fff;--ts:#c3c2b7;\n--tm:#898781;--gl:#2c2c2a;--bl:#383835;--bd:rgba(255,255,255,.10);'

# Two closing braces: the inner :root:where rule, then the @media block
# itself. Getting this to one brace silently swallows every rule that
# follows, which is exactly what it did the first time.
MEDIA_SUFFIX = '}}'

BASE = '*{box-sizing:border-box}\nbody{margin:0;background:var(--pg);color:var(--tp);\nfont:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased}\n.wrap{max-width:1400px;margin:0 auto;padding:32px 24px 64px}\nh1{font-size:24px;margin:0 0 4px;letter-spacing:-.01em}\n.sub{color:var(--ts);margin:0 0 4px}\n.meta{color:var(--tm);font-size:12px;margin:0 0 24px}\nh2{font-size:16px;margin:40px 0 12px;padding-bottom:6px;border-bottom:1px solid var(--gl)}\n.legend{display:flex;flex-wrap:wrap;gap:6px 16px;padding:12px 14px;background:var(--s1);\nborder:1px solid var(--bd);border-radius:8px;margin-bottom:20px}\n.lg{display:flex;align-items:center;gap:7px;font-size:12px;color:var(--ts);white-space:nowrap}\n.lg i{width:11px;height:11px;border-radius:3px;flex:none}\n.conn header{padding:11px 14px;border-bottom:1px solid var(--gl)}\n.conn h3{margin:0;font-size:14px}\n.conn header p{margin:2px 0 0;font-size:11.5px;color:var(--tm)}\n.grid{display:flex;flex-direction:column}\n.pin:last-child{border-bottom:0}\n.hd{font-size:10.5px;letter-spacing:.05em;text-transform:uppercase;color:var(--tm);\nbackground:var(--pg);padding-top:6px;padding-bottom:6px}\n.pn{font-variant-numeric:tabular-nums;color:var(--tm);text-align:right}\n.f-crit{background:color-mix(in srgb,var(--crit) 11%,transparent)}\n.f-warn{background:color-mix(in srgb,var(--warn) 13%,transparent)}\n.note{background:var(--s1);border:1px solid var(--bd);border-left:3px solid var(--crit);\nborder-radius:8px;padding:12px 15px;margin:0 0 16px;font-size:13px;color:var(--ts)}\n.note b{color:var(--tp)}\n.note.w{border-left-color:var(--warn)}\ncode{font:11.5px ui-monospace,SFMono-Regular,Menlo,monospace;background:var(--pg);\npadding:1px 5px;border-radius:4px;border:1px solid var(--gl)}\nth{text-align:left;font-size:10.5px;letter-spacing:.05em;text-transform:uppercase;\ncolor:var(--tm);padding:8px 12px;background:var(--pg);border-bottom:1px solid var(--gl)}\ntd{padding:5px 12px;border-bottom:1px solid var(--gl);color:var(--ts);vertical-align:top}\ntd:first-child{font-weight:600;color:var(--tp);white-space:nowrap}\ntr:last-child td{border-bottom:0}\nfooter{margin-top:44px;padding-top:14px;border-top:1px solid var(--gl);font-size:11.5px;color:var(--tm)}\n'


def tokens(legend_light, legend_dark):
    """The custom properties in all three colour paths: light, the dark media
    query, and the explicit data-theme override that lets a toggle beat it."""
    return (":root{" + LIGHT + legend_light + "}" + NL +
            "@media(prefers-color-scheme:dark){" + DARK + legend_dark + MEDIA_SUFFIX + NL +
            ":root[data-theme=dark]{" + DARK_THEME + legend_dark + "}" + NL)


def stylesheet(legend_light, legend_dark, extra=""):
    """The complete stylesheet for one car's page. `extra` is that car's own
    rules and goes last on purpose — an equal-specificity override only works if
    it comes after the thing it overrides."""
    return tokens(legend_light, legend_dark) + BASE + extra
