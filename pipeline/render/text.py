"""Text shaping, measuring, wrapping and outlines for the two page fonts.

Text on the page is drawn as outlines, so every device shows the same shapes and
no font is fetched. HarfBuzz does the shaping (kerning included) and hands back
each glyph's outline; a character missing from the requested font is taken from
the other one, and a character missing from both stops the render.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

SANS, MONO = "sans", "mono"
ELLIPSIS = "…"

_FONT_DIR = Path(__file__).resolve().parent.parent / "fonts"
_FILES = {SANS: "IBMPlexSans-VF.ttf", MONO: "JetBrainsMono-VF.ttf"}
_OTHER = {SANS: MONO, MONO: SANS}


class MissingGlyph(Exception):
    """A character that neither font can draw."""


@dataclass(frozen=True)
class Glyph:
    font: str
    weight: int
    gid: int
    x: float
    y: float


@lru_cache(maxsize=None)
def _face(font: str) -> hb.Face:
    return hb.Face(hb.Blob.from_file_path(str(_FONT_DIR / _FILES[font])))


@lru_cache(maxsize=None)
def _font(font: str, weight: int) -> hb.Font:
    f = hb.Font(_face(font))
    f.set_variations({"wght": float(weight)})
    return f


def units_per_em(font: str) -> int:
    return _face(font).upem


@lru_cache(maxsize=None)
def _has(font: str, char: str) -> bool:
    return bool(_font(font, 400).get_nominal_glyph(ord(char)))


def _runs(text: str, font: str) -> list[tuple[str, str]]:
    """Split text into (font, substring) runs, falling back per character."""
    runs: list[tuple[str, str]] = []
    for char in text:
        if _has(font, char):
            use = font
        elif _has(_OTHER[font], char):
            use = _OTHER[font]
        else:
            raise MissingGlyph(f"no glyph for {char!r} (U+{ord(char):04X}) in either font; text: {text!r}")
        if runs and runs[-1][0] == use:
            runs[-1] = (use, runs[-1][1] + char)
        else:
            runs.append((use, char))
    return runs


@lru_cache(maxsize=8192)
def _shape(text: str, font: str, size: float, weight: int, tracking: float) -> tuple[tuple[Glyph, ...], float]:
    glyphs: list[Glyph] = []
    pen_x = 0.0
    for run_font, run_text in _runs(text, font):
        scale = size / units_per_em(run_font)
        buf = hb.Buffer()
        buf.add_str(run_text)
        buf.guess_segment_properties()
        hb.shape(_font(run_font, weight), buf)
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            glyphs.append(
                Glyph(run_font, weight, info.codepoint, pen_x + pos.x_offset * scale, -pos.y_offset * scale)
            )
            pen_x += pos.x_advance * scale + tracking
    if glyphs and tracking:
        pen_x -= tracking  # tracking sits between letters, not after the last one
    return tuple(glyphs), pen_x


def shape(text: str, font: str, size: float, weight: int = 400, tracking: float = 0) -> tuple[list[Glyph], float]:
    glyphs, width = _shape(text, font, float(size), int(weight), float(tracking))
    return list(glyphs), width


def measure(text: str, font: str, size: float, weight: int = 400, tracking: float = 0) -> float:
    return _shape(text, font, float(size), int(weight), float(tracking))[1]


def fit(text: str, font: str, size: float, weight: int, max_width: float) -> str:
    """Return text unchanged if it fits, else the longest prefix that fits with an ellipsis."""
    if measure(text, font, size, weight) <= max_width:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if measure(text[:mid].rstrip() + ELLIPSIS, font, size, weight) <= max_width:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo].rstrip() + ELLIPSIS


def wrap(
    text: str, font: str, size: float, weight: int, max_width: float, max_lines: int | None = None
) -> list[str]:
    """Greedy word wrap. When max_lines clips the text, the last line ends with an ellipsis."""
    words = text.split()
    lines: list[str] = []
    current = ""
    for i, word in enumerate(words):
        candidate = f"{current} {word}" if current else word
        if not current or measure(candidate, font, size, weight) <= max_width:
            current = candidate
            continue
        if max_lines is not None and len(lines) == max_lines - 1:
            # everything left goes on the last line; it is too wide, so fit() marks the cut
            lines.append(fit(" ".join([current, *words[i:]]), font, size, weight, max_width))
            return lines
        lines.append(fit(current, font, size, weight, max_width))
        current = word
    if current:
        lines.append(fit(current, font, size, weight, max_width))
    return lines


@lru_cache(maxsize=None)
def glyph_path(font: str, weight: int, gid: int) -> str:
    """SVG path data for one glyph in font units, with y pointing down."""
    pen = SVGPathPen(None, ntos=lambda v: f"{v:g}")
    _font(font, weight).draw_glyph_with_pen(gid, TransformPen(pen, (1, 0, 0, -1, 0, 0)))
    return pen.getCommands()
