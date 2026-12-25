"""The frame every pane shares: border, tab bar and an optional status dock."""

from __future__ import annotations

from .canvas import Canvas
from .text import MONO

TAB_H, DOCK_H, PAD = 30, 28, 18
TAB_BASELINE = 19
DOCK_TEXT = 10.5


def pane(width: int, height: int, *, file: str, dot: str, note: str = "", lights: bool = False,
         dock: bool = False, title: str, mode: str = "auto") -> Canvas:
    """A canvas with the pane frame drawn. Body content goes between `TAB_H` and `dock_top(...)`."""
    c = Canvas(width, height, title, mode)
    c.rect(0, 0, width, height, fill="card")
    c.rect(0, 0, width, TAB_H, fill="chrome")
    c.line(0, TAB_H + 0.5, width, TAB_H + 0.5, stroke="line")

    x = 12.0
    if lights:
        for colour in ("light-red", "light-yellow", "light-green"):
            c.circle(x + 4, TAB_H / 2, 4, colour)
            x += 13
        x += 5
    c.circle(x + 3.5, TAB_H / 2, 3.5, dot)
    x += 15

    note_width = 0.0
    if note:
        # the note may take at most half of the tab; the file name gets the rest
        note_width = c.text(width - 12, TAB_BASELINE, note, font=MONO, size=10.5, fill="ink-low", anchor="end",
                            max_width=(width - x) * 0.5, ellipsis=True)
    room = width - 12 - note_width - (14 if note else 0) - x
    c.text(x, TAB_BASELINE, file, font=MONO, size=11.5, weight=500, fill="ink-muted", max_width=room, ellipsis=True)

    if dock:
        c.rect(0, height - DOCK_H, width, DOCK_H, fill="panel")
        c.line(0, height - DOCK_H - 0.5, width, height - DOCK_H - 0.5, stroke="line")
    c.rect(0.5, 0.5, width - 1, height - 1, stroke="line")
    return c


def dock_baseline(height: int) -> float:
    """Baseline for status text in a pane's dock."""
    return height - DOCK_H + 18
