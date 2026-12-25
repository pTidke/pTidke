"""Colour tokens for both themes, taken from the portfolio's design system.

Dark is the default rule set; light values apply when the viewer prefers a light
colour scheme. FIXED colours are the same in both themes (dots, window lights).
"""

from __future__ import annotations

DARK: dict[str, str] = {
    "window": "#0a0f1c", "panel": "#0a1120", "chrome": "#0c1322", "card": "#0b1322", "inset": "#0c1626",
    "line": "#1c2740", "line-soft": "#131c2e", "line-mid": "#243049",
    "ink-bright": "#f1f5fb", "ink": "#e6ecf5", "ink-dim": "#b8c4d6", "ink-muted": "#9fb0c9",
    "ink-faint": "#8a97ad", "ink-low": "#5d6b88",
    "blue": "#5b9dff", "teal": "#2dd4bf", "amber": "#fbbf24", "green": "#4ade80", "violet": "#a78bfa",
    "act0": "#111a2c", "act1": "#173258", "act2": "#24518f", "act3": "#3b78d0", "act4": "#5b9dff",
}

LIGHT: dict[str, str] = {
    "window": "#ffffff", "panel": "#f6f8fc", "chrome": "#edf1f8", "card": "#ffffff", "inset": "#f0f4fa",
    "line": "#d3dbe8", "line-soft": "#e4e9f1", "line-mid": "#c4cddd",
    "ink-bright": "#0b1220", "ink": "#1b2333", "ink-dim": "#3b465f", "ink-muted": "#515d76",
    "ink-faint": "#5d6884", "ink-low": "#8b96ac",
    "blue": "#1a56db", "teal": "#0f766e", "amber": "#92610a", "green": "#177a3a", "violet": "#6d28d9",
    "act0": "#e9eef6", "act1": "#c5d8f8", "act2": "#93b8f3", "act3": "#5590ea", "act4": "#1a56db",
}

FIXED: dict[str, str] = {
    "d-blue": "#5b9dff", "d-teal": "#2dd4bf", "d-amber": "#fbbf24", "d-green": "#4ade80", "d-violet": "#a78bfa",
    "on-accent": "#04101f", "light-red": "#ff5f57", "light-yellow": "#febc2e", "light-green": "#28c840",
}

_PROPS = {"f": "fill", "s": "stroke"}


def _rules(values: dict[str, str], used: list[tuple[str, str]]) -> str:
    return "".join(f".{kind}-{token}{{{_PROPS[kind]}:{values[token]}}}" for kind, token in used if token in values)


def stylesheet(mode: str = "auto", used: set[tuple[str, str]] | None = None) -> str:
    """CSS classes `.f-<token>` (fill) and `.s-<token>` (stroke).

    mode "auto" holds both themes; "dark" or "light" holds one, so a pane can
    also be shipped as a <picture> pair. `used` limits output to those
    (kind, token) pairs; by default every token gets both classes.
    """
    if used is None:
        used = {(kind, token) for kind in _PROPS for token in (*DARK, *FIXED)}
    ordered = sorted(used)
    fixed = _rules(FIXED, ordered)
    if mode == "dark":
        return _rules(DARK, ordered) + fixed
    if mode == "light":
        return _rules(LIGHT, ordered) + fixed
    if mode != "auto":
        raise ValueError(f"unknown theme mode: {mode}")
    light = _rules(LIGHT, ordered)
    media = f"@media (prefers-color-scheme: light){{{light}}}" if light else ""
    return _rules(DARK, ordered) + fixed + media
