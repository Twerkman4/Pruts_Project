"""Readable layout of official ESRS paragraph text (step 62, review point 6a). Layout only: the words stay exactly as
in the reference file; nothing is added, removed or reworded.

The reference file keeps each paragraph as one line (line breaks of the PDF are joined). In the regulation the points
(a), (b), ... and the sub-points (i), (ii), ... stand on their own lines. This module puts them back on their own
lines: a point starts only after a colon or a semicolon (optionally followed by "and" or "or"), so that a reference
such as "paragraph 42 (d)" inside a sentence stays inline. Footnote numbers such as "(22)" become superscript.
"""

import re
from dataclasses import dataclass, field

from django.utils.html import escape
from django.utils.safestring import mark_safe

# A candidate point: "(a) " or a roman sub-point "i. ". Whether it really starts a point is decided by what stands
# before it (see _starts_point), so that "paragraph 30(a)(i)" or "Article 8 (2)" stay inline.
_CANDIDATE = re.compile(r"\(([a-z]{1,4})\)\s+|(?<![\w.])([ivx]{1,4})\.\s+")
_FOOTNOTE = re.compile(r"(?<=[A-Za-z’'\)])\s?\((\d{1,3})\)(?=[\s,.;:])")
_ROMAN = ("i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii")


@dataclass
class Point:
    label: str
    text: str
    sub: list = field(default_factory=list)
    roman_dot: bool = False  # written as "i." in the regulation, not "(i)"

    @property
    def marker(self):
        return f"{self.label}." if self.roman_dot else f"({self.label})"


@dataclass
class Layout:
    intro: str
    points: list


def _next_letter(label):
    return chr(ord(label) + 1) if len(label) == 1 else ""


def _before(text, start):
    return text[:start].rstrip()


def _after_list_break(before):
    """A point starts after a colon or a semicolon, optionally followed by 'and' or 'or'."""
    for tail in (":", ";", "; and", "; or", ": and", ": or"):
        if before.endswith(tail):
            return True
    return False


def _tokens(text):
    """(start, end, label) of each point in the text, in order."""
    out = []
    expected, last_point_has_sub = "a", False
    for m in _CANDIDATE.finditer(text):
        label = m.group(1) or m.group(2)
        before = _before(text, m.start())
        if not before:
            ok = True
        elif _after_list_break(before):
            ok = True
        else:  # after a full stop only the next letter of the list may start a point: "... per category. (b) disclose"
            ok = before.endswith(".") and label == expected
        if not ok:
            continue
        out.append((m.start(), m.end(), label))
        if label == expected:
            expected = _next_letter(label)
    return out


def parse(text: str) -> Layout:
    """Split a paragraph into its introduction and its points, with sub-points under the point they belong to."""
    text = (text or "").strip()
    tokens = _tokens(text)
    intro = text[:tokens[0][0]].strip() if tokens else text
    points: list[Point] = []
    expected, in_sub = "a", False
    for n, (start, end, label) in enumerate(tokens):
        body = text[end:tokens[n + 1][0] if n + 1 < len(tokens) else len(text)].strip()
        roman_next = _ROMAN[len(points[-1].sub)] if points and len(points[-1].sub) < len(_ROMAN) else ""
        if label == expected and not (in_sub and label == roman_next):
            points.append(Point(label, body))
            expected, in_sub = _next_letter(label), False
        elif points and label == roman_next:
            points[-1].sub.append(Point(label, body, roman_dot=text[start] != "("))
            in_sub = True
        else:  # an unexpected label: keep it as a point of its own, never drop words
            points.append(Point(label, body, roman_dot=text[start] != "("))
            expected, in_sub = _next_letter(label), False
    return Layout(intro, points)


def _inline(text):
    """Escaped text with footnote numbers as superscript."""
    out, last = [], 0
    for m in _FOOTNOTE.finditer(text):
        out.append(escape(text[last:m.start()]))
        out.append(f'<sup class="footnote">{escape(m.group(1))}</sup>')
        last = m.end()
    out.append(escape(text[last:]))
    return "".join(out)


def _points_html(points, css):
    items = []
    for p in points:
        sub = _points_html(p.sub, "legal-sub") if p.sub else ""
        items.append(f'<li><span class="enum">{escape(p.marker)}</span> <span class="point">{_inline(p.text)}</span>{sub}</li>')
    return f'<ol class="{css}">' + "".join(items) + "</ol>"


def to_html(text: str):
    """Safe HTML of a paragraph: the introduction as a paragraph, the points as a list."""
    layout = parse(text)
    html = f'<p class="legal-intro">{_inline(layout.intro)}</p>' if layout.intro else ""
    if layout.points:
        html += _points_html(layout.points, "legal-list")
    return mark_safe(html)


def plain_words(text: str) -> str:
    """All words of the layout in order, for the test that nothing is lost."""
    layout = parse(text)
    parts = [layout.intro]
    for p in layout.points:
        parts.append(f"{p.marker} {p.text}")
        parts.extend(f"{s.marker} {s.text}" for s in p.sub)
    return " ".join(" ".join(parts).split())
