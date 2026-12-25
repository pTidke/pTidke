"""The contribution snake: read the generated SVG, give it the page's colours and frame it.

The animation itself is drawn by Platane/snk, which the workflow runs as a
step before the pipeline. This module never runs the generator; it only reads
the file that step leaves behind, and treats a missing or broken file as "keep
the snake that is already published".
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from .render.canvas import n
from .render.chrome import TAB_H, pane
from .render.theme import DARK, LIGHT

WIDTH = 820
_SIDE, _GAP = 10, 6
_ROOT = re.compile(r":root\{[^}]*\}")
_OPENING = re.compile(r'<svg[^>]*\bviewBox="([^"]+)"[^>]*>')
_REDUCED = "@media (prefers-reduced-motion:reduce){.c,.s,.u{animation:none!important}}"


def load_raw(path: Path) -> str | None:
    """The generator's SVG, or None when it is missing, cut short or not a snake."""
    try:
        text = Path(path).read_text(encoding="utf-8")
        ET.fromstring(text)
    except (OSError, UnicodeDecodeError, ET.ParseError):
        return None
    return text if _ROOT.search(text) and _OPENING.search(text) and "@keyframes" in text else None


def _palette(theme: dict[str, str]) -> str:
    levels = "".join(f"--c{i}:{theme[f'act{i}']};" for i in range(5))
    return f":root{{--cb:transparent;--cs:{theme['violet']};--ce:{theme['act0']};{levels[:-1]}}}"


def recolour(raw_svg: str) -> str:
    """Swap the generator's palette for the page's ramp in both themes, square the corners, drop its link."""
    palette = f"{_palette(DARK)}@media (prefers-color-scheme: light){{{_palette(LIGHT)}}}{_REDUCED}"
    out = _ROOT.sub(lambda _: palette, raw_svg, count=1)
    out = re.sub(r"<desc>.*?</desc>", "", out, flags=re.S)
    return re.sub(r' r[xy]="[^"]*"', "", out)


def snake_pane(raw_svg: str) -> tuple[str, str]:
    """The snake nested in a full-width pane."""
    snake = recolour(raw_svg)
    opening = _OPENING.search(snake)
    _, _, box_w, box_h = (float(value) for value in opening.group(1).split())
    width = WIDTH - 2 * _SIDE
    height = box_h * width / box_w
    total = round(TAB_H + 2 * _GAP + height)

    alt = "Off the clock: a snake eats the last twelve months of contributions, one square at a time."
    c = pane(WIDTH, total, file="snake.consumer", dot="d-violet", note="eats contributions · last 12 months",
             title=alt)
    body = snake[opening.end():snake.rindex("</svg>")]
    c.raw(f'<svg x="{_SIDE}" y="{TAB_H + _GAP}" width="{n(width)}" height="{n(height)}" '
          f'viewBox="{opening.group(1)}">{body}</svg>')
    return c.render(), alt
