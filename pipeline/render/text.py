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


# Tabs and line breaks are drawn as spaces; characters that never show (variation
# selectors, zero-width marks) are left out. Neither has a glyph, and neither is a
# reason to stop the page.
_PLAIN = {**{ord(char): " " for char in "\t\n\r\f\v"},
          **{code: None for code in (0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF, *range(0xFE00, 0xFE10))}}


@lru_cache(maxsize=8192)
def _shape(text: str, font: str, size: float, weight: int, tracking: float) -> tuple[tuple[Glyph, ...], float]:
    glyphs: list[Glyph] = []
    pen_x = 0.0
    text = text.translate(_PLAIN)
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


class _OutlinePen:
    """Collects a glyph outline as compact SVG path data.

    Coordinates are whole font units with y pointing down. After the first
    move every command is relative to the last *rounded* point, so rounding
    never adds up along the outline.
    """

    def __init__(self) -> None:
        self.parts: list[str] = []
        self.at = (0, 0)
        self.start = (0, 0)

    @staticmethod
    def _point(point) -> tuple[int, int]:
        return round(point[0]), -round(point[1])

    def _emit(self, command: str, *numbers: int) -> None:
        text = command
        for i, number in enumerate(numbers):
            text += ("" if i == 0 or number < 0 else " ") + str(number)
        self.parts.append(text)

    def moveTo(self, point) -> None:
        x, y = self._point(point)
        if self.parts:
            self._emit("m", x - self.at[0], y - self.at[1])
        else:
            self._emit("M", x, y)
        self.at = self.start = (x, y)

    def lineTo(self, point) -> None:
        x, y = self._point(point)
        dx, dy = x - self.at[0], y - self.at[1]
        if dy == 0:
            self._emit("h", dx)
        elif dx == 0:
            self._emit("v", dy)
        else:
            self._emit("l", dx, dy)
        self.at = (x, y)

    def qCurveTo(self, *points) -> None:
        # HarfBuzz gives one control point per curve; a longer run implies on-curve midpoints
        controls, end = [self._point(point) for point in points[:-1]], self._point(points[-1])
        for i, control in enumerate(controls):
            if i + 1 < len(controls):
                following = controls[i + 1]
                target = (round((control[0] + following[0]) / 2), round((control[1] + following[1]) / 2))
            else:
                target = end
            self._emit("q", control[0] - self.at[0], control[1] - self.at[1],
                       target[0] - self.at[0], target[1] - self.at[1])
            self.at = target
        if not controls:
            self.lineTo(points[-1])

    def curveTo(self, first, second, end) -> None:
        (x1, y1), (x2, y2), (x, y) = self._point(first), self._point(second), self._point(end)
        ax, ay = self.at
        self._emit("c", x1 - ax, y1 - ay, x2 - ax, y2 - ay, x - ax, y - ay)
        self.at = (x, y)

    def closePath(self) -> None:
        self.parts.append("z")
        self.at = self.start

    def endPath(self) -> None:
        pass


@lru_cache(maxsize=None)
def glyph_path(font: str, weight: int, gid: int) -> str:
    """SVG path data for one glyph in font units, with y pointing down. Empty for a glyph with no outline."""
    pen = _OutlinePen()
    _font(font, weight).draw_glyph_with_pen(gid, pen)
    return "".join(pen.parts)
