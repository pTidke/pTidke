import re
import xml.etree.ElementTree as ET

import pytest

from pipeline.render.canvas import Canvas, LayoutError
from pipeline.render.chrome import DOCK_H, TAB_H, pane
from pipeline.render.text import MONO, SANS, measure
from pipeline.render.theme import DARK, FIXED, LIGHT, stylesheet

SVG = "{http://www.w3.org/2000/svg}"


def parse(svg: str) -> ET.Element:
    return ET.fromstring(svg)


def test_stylesheet_is_dark_by_default_and_switches_to_light_on_preference():
    css = stylesheet()
    media_at = css.index("@media (prefers-color-scheme: light)")
    assert css.index(".f-ink{fill:#e6ecf5}") < media_at
    assert css.index("#1b2333") > media_at


def test_stylesheet_can_emit_a_single_theme_for_picture_pairs():
    assert "@media" not in stylesheet("dark")
    light = stylesheet("light")
    assert "@media" not in light
    assert ".f-ink{fill:#1b2333}" in light


def test_both_themes_define_the_same_tokens():
    assert set(DARK) == set(LIGHT)
    assert not set(DARK) & set(FIXED)


def test_canvas_draws_text_as_reused_glyph_outlines():
    c = Canvas(408, 100, "demo")
    c.text(10, 40, "aaa", font=MONO, size=12)
    root = parse(c.render())
    assert root.get("width") == "408"
    assert root.find(f"{SVG}title").text == "demo"
    assert len(root.find(f"{SVG}defs").findall(f"{SVG}path")) == 1
    assert len(root.findall(f".//{SVG}use")) == 3


def test_canvas_defines_one_outline_per_distinct_glyph():
    c = Canvas(408, 100, "demo")
    c.text(10, 40, "abca", font=MONO, size=12)
    c.text(10, 60, "cab", font=MONO, size=12)
    root = parse(c.render())
    assert len(root.find(f"{SVG}defs").findall(f"{SVG}path")) == 3


def test_text_wider_than_its_box_is_an_error():
    c = Canvas(408, 100, "demo")
    with pytest.raises(LayoutError):
        c.text(10, 40, "a string that cannot fit in twenty pixels", max_width=20)


def test_text_with_ellipsis_is_cut_to_its_box():
    c = Canvas(408, 100, "demo")
    width = c.text(10, 40, "a string that cannot fit in sixty pixels", max_width=60, ellipsis=True)
    assert 0 < width <= 60


def test_end_anchor_puts_the_right_edge_at_x():
    c = Canvas(408, 100, "demo")
    width = c.text(300, 40, "Dec 24", font=MONO, size=10.5, anchor="end")
    assert width == pytest.approx(measure("Dec 24", MONO, 10.5))
    start = float(re.search(r'translate\(([\d.]+)', c.render()).group(1))
    assert start + width == pytest.approx(300, abs=0.5)


def test_middle_anchor_centres_the_text_on_x():
    c = Canvas(408, 100, "demo")
    width = c.text(200, 40, "README", font=MONO, size=10, anchor="middle")
    start = float(re.search(r'translate\(([\d.]+)', c.render()).group(1))
    assert start + width / 2 == pytest.approx(200, abs=0.5)


def test_render_is_deterministic_and_self_contained():
    def build() -> str:
        c = Canvas(408, 100, "demo")
        c.rect(0.5, 0.5, 407, 99, fill="card", stroke="line")
        c.text(10, 40, "Prajwal Tidke", size=36, weight=600, fill="ink-bright")
        c.circle(20, 60, 3.5, "d-teal")
        return c.render()

    first = build()
    assert first == build()
    body = first.replace('xmlns="http://www.w3.org/2000/svg"', "")
    assert "http" not in body
    assert "<text" not in body
    assert all(ref.startswith("#") for ref in re.findall(r'href="([^"]*)"', body))


def test_canvas_only_ships_the_colour_rules_it_uses():
    c = Canvas(408, 100, "demo")
    c.rect(0, 0, 10, 10, fill="card")
    svg = c.render()
    assert ".f-card{" in svg
    assert ".f-amber{" not in svg
    assert "prefers-color-scheme: light" in svg


def test_unknown_colour_token_is_rejected():
    c = Canvas(408, 100, "demo")
    with pytest.raises(KeyError):
        c.rect(0, 0, 10, 10, fill="not-a-token")


def test_pane_frame_has_a_tab_strip_and_optional_dock():
    plain = pane(408, 150, file="experience/tresvista_cpp.sql", dot="d-teal", note="11 mo", title="t")
    root = parse(plain.render())
    assert root.get("width") == "408" and root.get("height") == "150"
    heights = [r.get("height") for r in root.findall(f".//{SVG}rect")]
    assert str(TAB_H) in heights
    assert str(DOCK_H) not in heights

    docked = pane(408, 150, file="about.md", dot="d-blue", note="COMPILED · 1 row", lights=True, dock=True, title="t")
    root = parse(docked.render())
    assert str(DOCK_H) in [r.get("height") for r in root.findall(f".//{SVG}rect")]
    assert len(root.findall(f".//{SVG}circle")) == 4  # three window lights and the file dot


def test_pane_cuts_a_file_name_that_would_run_into_the_note():
    p = pane(408, 150, file="projects/" + "very_long_project_file_name_" * 3 + ".sql", dot="d-amber",
             note="private · pre-launch", title="t")
    parse(p.render())  # no LayoutError and still valid XML


def test_pane_cuts_a_note_that_would_run_off_the_tab():
    p = pane(408, 150, file="projects/alpha.sql", dot="d-amber", note="private · " * 20, title="t")
    starts = [float(x) for x in re.findall(r'translate\((-?[\d.]+)', p.render())]
    assert min(starts) >= 12            # the file name is not pushed out of the tab
    assert max(starts) >= 408 * 0.45    # the note keeps to the right half


def test_spaces_take_room_but_draw_nothing():
    c = Canvas(408, 100, "demo")
    spaced = c.text(10, 40, "a a", font=MONO, size=12)
    root = parse(c.render())
    assert len(root.find(f"{SVG}defs").findall(f"{SVG}path")) == 1
    assert len(root.findall(f".//{SVG}use")) == 2
    assert spaced == pytest.approx(3 * measure("a", MONO, 12))


def test_text_that_leaves_the_canvas_is_an_error():
    with pytest.raises(LayoutError, match="leaves"):
        Canvas(100, 40, "t").text(60, 20, "far too long for what is left")
    with pytest.raises(LayoutError, match="leaves"):
        Canvas(100, 40, "t").text(20, 20, "starts before the left edge", anchor="end")
    with pytest.raises(LayoutError, match="leaves"):
        Canvas(100, 40, "t").text(10, 60, "below")
