#!/usr/bin/env python3
"""Markdown, rendered into the house style.

A deliberate subset, not a markdown engine: exactly the constructs the docs in
this repo actually use — headings, paragraphs, tables, fenced code, quotes,
lists, rules, and the inline trio of code/bold/links. Anything fancier should
prompt a look at whether the DOC needs it before this file grows to serve it.
No third-party markdown package, for the same reason the pages are single
files with no network dependency: this repo gets read on machines nobody
provisioned.
"""
import html
import re

# Components the base stylesheet does not cover: fenced code, quotes, lists.
CSS = (
    "h3{font-size:14px;margin:28px 0 8px}h4{font-size:13px;margin:20px 0 6px}\n"
    "p{max-width:76ch}li{max-width:72ch;margin:3px 0}ul,ol{padding-left:24px;color:var(--ts)}\n"
    "pre{background:var(--s1);border:1px solid var(--bd);border-radius:8px;"
    "padding:12px 15px;overflow-x:auto}\n"
    "pre code{border:0;background:none;padding:0;font-size:12px;line-height:1.5}\n"
    "blockquote{margin:12px 0;padding:2px 16px;border-left:3px solid var(--bl);"
    "color:var(--ts)}\n"
    ".tbl{overflow-x:auto}table{border-collapse:collapse;min-width:50%}\n"
    "hr{border:0;border-top:1px solid var(--gl);margin:32px 0}\n"
    "a{color:inherit}\n")


def _inline(s, links=None):
    """Inline markup on an already-escaped line. Code spans are lifted out
    first so a literal * inside backticks never becomes emphasis."""
    spans = []
    s = re.sub(r"`([^`]+)`", lambda m: spans.append(m.group(1)) or f"\x00{len(spans)-1}\x00", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<![\w*])\*([^*\s][^*]*)\*(?![\w*])", r"<i>\1</i>", s)

    def link(m):
        text, href = m.group(1), m.group(2)
        if callable(links):
            href = links(href)
        elif links and href in links:
            href = links[href]
        return f'<a href="{href}">{text}</a>'
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, s)
    return re.sub(r"\x00(\d+)\x00", lambda m: f"<code>{spans[int(m.group(1))]}</code>", s)


def body(md, links=None):
    """The markdown's HTML body, house-style classes and nothing else.

    `links` maps link targets to replacements — how a doc set's `*.md`
    cross-links become `*.html` without the docs having to know they get
    rendered. A dict is looked up exactly; a CALLABLE is asked about every
    target, which is what lets a caller answer for links it could not enumerate
    in advance — a path out of the docs folder, say.
    """
    out, lines, i = [], md.splitlines(), 0
    while i < len(lines):
        ln = lines[i]
        if not ln.strip():
            i += 1
            continue
        if ln.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            code = html.escape("\n".join(lines[i + 1:j]))
            out.append(f"<pre><code>{code}</code></pre>")
            i = j + 1
            continue
        m = re.match(r"(#{1,4}) +(.*)", ln)
        if m:
            n = len(m.group(1))
            out.append(f"<h{n}>{_inline(html.escape(m.group(2)), links)}</h{n}>")
            i += 1
            continue
        if re.fullmatch(r"-{3,}", ln.strip()):
            out.append("<hr>")
            i += 1
            continue
        if ln.lstrip().startswith("|"):
            j = i
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                j += 1
            rows = [[c.strip() for c in r.strip().strip("|").split("|")]
                    for r in lines[i:j]]
            rows = [r for r in rows if not all(re.fullmatch(r":?-+:?", c) for c in r)]
            head = "".join(f"<th>{_inline(html.escape(c), links)}</th>" for c in rows[0])
            body_rows = "".join(
                "<tr>" + "".join(f"<td>{_inline(html.escape(c), links)}</td>" for c in r) + "</tr>"
                for r in rows[1:])
            out.append(f'<div class=tbl><table><thead><tr>{head}</tr></thead>'
                       f"<tbody>{body_rows}</tbody></table></div>")
            i = j
            continue
        if ln.lstrip().startswith(">"):
            j = i
            q = []
            while j < len(lines) and lines[j].lstrip().startswith(">"):
                q.append(lines[j].lstrip()[1:].lstrip())
                j += 1
            inner = "<br>".join(_inline(html.escape(x), links) for x in q if x)
            out.append(f"<blockquote>{inner}</blockquote>")
            i = j
            continue
        m = re.match(r"(\s*)([-*]|\d+\.) +", ln)
        if m:
            tag = "ol" if m.group(2)[0].isdigit() else "ul"
            j, items = i, []
            while j < len(lines):
                lm = re.match(r"\s*(?:[-*]|\d+\.) +(.*)", lines[j])
                if lm:
                    items.append(lm.group(1))
                elif lines[j].startswith(("  ", "\t")) and lines[j].strip() and items:
                    items[-1] += " " + lines[j].strip()
                else:
                    break
                j += 1
            lis = "".join(f"<li>{_inline(html.escape(x), links)}</li>" for x in items)
            out.append(f"<{tag}>{lis}</{tag}>")
            i = j
            continue
        j, para = i, []
        while j < len(lines) and lines[j].strip() and not re.match(
                r"(#{1,4} )|(```)|(\s*\|)|(\s*>)|(\s*([-*]|\d+\.) )", lines[j]):
            para.append(lines[j].strip())
            j += 1
        out.append(f"<p>{_inline(html.escape(' '.join(para)), links)}</p>")
        i = j
    return "\n".join(out)


def title_of(md, fallback):
    m = re.search(r"^# +(.+)$", md, re.M)
    return re.sub(r"[*`]", "", m.group(1)) if m else fallback
