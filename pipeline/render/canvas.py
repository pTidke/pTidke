"""A small SVG builder for the page's panes.

Colours are theme tokens resolved through CSS classes, so one file serves both
themes. Text is drawn as glyph outlines: each distinct glyph is defined once in
<defs> and placed with <use>. Text that does not fit its box is an error unless
the caller asks for it to be cut with an ellipsis.
"""

from __future__ import annotations

from xml.sax.saxutils import escape

from . import text as T
from .theme import DARK, FIXED, stylesheet


class LayoutError(Exception):
    """Something was drawn outside the room it was given."""


def n(value: float) -> str:
    """Format a number compactly and deterministically."""
    out = f"{value:.2f}".rstrip("0").rstrip(".")
    return "0" if out in ("-0", "") else out


class Canvas:
    def __init__(self, width: int, height: int, title: str, mode: str = "auto"):
        self.width, self.height, self.title, self.mode = width, height, title, mode
        self._body: list[str] = []
        self._css: list[str] = []
        self._glyphs: dict[tuple[str, int, int], str] = {}
        self._used: set[tuple[str, str]] = set()

    # ── colours ────────────────────────────────────────────────────────────
    def _cls(self, fill: str | None, stroke: str | None, extra: str = "") -> str:
        names = []
        for kind, token in (("f", fill), ("s", stroke)):
            if token is None:
                continue
            if token not in DARK and token not in FIXED:
                raise KeyError(f"unknown colour token: {token}")
            self._used.add((kind, token))
            names.append(f"{kind}-{token}")
        if extra:
            names.append(extra)
        return f' class="{" ".join(names)}"' if names else ""

    # ── shapes ─────────────────────────────────────────────────────────────
    def rect(self, x, y, w, h, fill=None, stroke=None, sw=1.0, cls="") -> None:
        attrs = self._cls(fill, stroke, cls)
        if fill is None:
            attrs += ' fill="none"'
        if stroke is not None and sw != 1:
            attrs += f' stroke-width="{n(sw)}"'
        self._body.append(f'<rect x="{n(x)}" y="{n(y)}" width="{n(w)}" height="{n(h)}"{attrs}/>')

    def line(self, x1, y1, x2, y2, stroke, sw=1.0) -> None:
        attrs = self._cls(None, stroke)
        if sw != 1:
            attrs += f' stroke-width="{n(sw)}"'
        self._body.append(f'<line x1="{n(x1)}" y1="{n(y1)}" x2="{n(x2)}" y2="{n(y2)}"{attrs}/>')

    def circle(self, cx, cy, r, fill, cls="") -> None:
        self._body.append(f'<circle cx="{n(cx)}" cy="{n(cy)}" r="{n(r)}"{self._cls(fill, None, cls)}/>')

    def path(self, d, stroke=None, fill=None, sw=1.0, cls="") -> None:
        attrs = self._cls(fill, stroke, cls)
        if fill is None:
            attrs += ' fill="none"'
        if stroke is not None and sw != 1:
            attrs += f' stroke-width="{n(sw)}"'
        self._body.append(f'<path d="{d}"{attrs}/>')

    # ── text ───────────────────────────────────────────────────────────────
    def text(self, x, y, s, *, font=T.SANS, size=13.0, weight=400, fill="ink", anchor="start",
             max_width=None, ellipsis=False, tracking=0.0) -> float:
        """Draw one line of text with its baseline at y. Returns the drawn width."""
        if max_width is not None and ellipsis:
            s = T.fit(s, font, size, weight, max_width) if not tracking else self._fit_tracked(
                s, font, size, weight, max_width, tracking)
        glyphs, width = T.shape(s, font, size, weight, tracking)
        if max_width is not None and width > max_width + 0.01:
            raise LayoutError(f"{s!r} is {width:.1f}px wide but has {max_width:.1f}px in '{self.title}'")
        if not glyphs:
            return 0.0
        if anchor == "end":
            x -= width
        elif anchor == "middle":
            x -= width / 2
        elif anchor != "start":
            raise ValueError(f"unknown anchor: {anchor}")
        if x < -0.5 or x + width > self.width + 0.5 or y - size * 0.7 < 0 or y > self.height:
            raise LayoutError(f"{s!r} leaves the canvas of '{self.title}' ({self.width}×{self.height}) "
                              f"at x {x:.1f}–{x + width:.1f}, baseline {y:.1f}")
        uses = []
        for g in glyphs:
            if not T.glyph_path(g.font, g.weight, g.gid):
                continue  # a space takes room but has nothing to draw
            scale = size / T.units_per_em(g.font)
            ref = self._glyph(g)
            pos = f' x="{n(g.x / scale)}"' if g.x else ""
            pos += f' y="{n(g.y / scale)}"' if g.y else ""
            uses.append(f'<use href="#{ref}"{pos}/>')
        scale = size / T.units_per_em(glyphs[0].font)
        self._body.append(
            f'<g{self._cls(fill, None)} transform="translate({n(x)} {n(y)}) scale({scale:.5g})">{"".join(uses)}</g>'
        )
        return width

    @staticmethod
    def _fit_tracked(s, font, size, weight, max_width, tracking) -> str:
        while s and T.measure(s, font, size, weight, tracking) > max_width:
            s = s[:-2].rstrip() + T.ELLIPSIS if len(s) > 2 else ""
        return s

    def _glyph(self, g: T.Glyph) -> str:
        key = (g.font, g.weight, g.gid)
        if key not in self._glyphs:
            self._glyphs[key] = f"g{len(self._glyphs)}"
        return self._glyphs[key]

    # ── extras ─────────────────────────────────────────────────────────────
    def css(self, rules: str) -> None:
        self._css.append(rules)

    def raw(self, fragment: str) -> None:
        self._body.append(fragment)

    def use_token(self, kind: str, token: str) -> str:
        """Register a colour class for hand-written fragments and return its name."""
        return self._cls(token if kind == "f" else None, token if kind == "s" else None).split('"')[1]

    def render(self) -> str:
        defs = "".join(
            f'<path id="{ref}" d="{T.glyph_path(font, weight, gid)}"/>'
            for (font, weight, gid), ref in self._glyphs.items()
        )
        style = stylesheet(self.mode, self._used) + "".join(self._css)
        w, h = self.width, self.height
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img">'
            f"<title>{escape(self.title)}</title><style>{style}</style><defs>{defs}</defs>"
            f'{"".join(self._body)}</svg>'
        )
