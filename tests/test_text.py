import pytest

from pipeline.render.text import (
    MONO,
    SANS,
    MissingGlyph,
    fit,
    glyph_path,
    measure,
    shape,
    units_per_em,
    wrap,
)

LONG = (
    "A real-time Kafka pipeline computing 5-min VWAP, volatility, and drawdown alerts "
    "into a date-partitioned Parquet lake on embedded DuckDB, with dbt marts under "
    "enforced data contracts and a retrieval layer for natural-language risk queries."
)


def test_measure_gives_a_plausible_width_for_the_name():
    assert 200 < measure("Prajwal Tidke", SANS, 36, 600) < 260


def test_measure_scales_linearly_with_size():
    assert measure("Data Engineer", SANS, 32) == pytest.approx(2 * measure("Data Engineer", SANS, 16), abs=0.01)


def test_mono_font_gives_every_character_the_same_advance():
    assert measure("iiii", MONO, 12) == pytest.approx(measure("MMMM", MONO, 12), abs=0.001)


def test_kerning_pulls_a_pair_closer_than_its_separate_letters():
    assert measure("AV", SANS, 100) < measure("A", SANS, 100) + measure("V", SANS, 100)


def test_heavier_weight_is_wider():
    assert measure("Prajwal Tidke", SANS, 36, 600) > measure("Prajwal Tidke", SANS, 36, 400)


def test_tracking_adds_space_between_letters_only():
    plain = measure("ABCD", MONO, 10)
    assert measure("ABCD", MONO, 10, tracking=2) == pytest.approx(plain + 3 * 2, abs=0.001)


def test_wrap_keeps_every_line_inside_the_width():
    lines = wrap(LONG, SANS, 13, 400, 340)
    assert len(lines) > 1
    assert all(measure(line, SANS, 13) <= 340 for line in lines)
    assert " ".join(lines) == LONG


def test_wrap_clips_to_max_lines_with_an_ellipsis():
    lines = wrap(LONG, SANS, 13, 400, 340, max_lines=3)
    assert len(lines) == 3
    assert lines[-1].endswith("…")
    assert all(measure(line, SANS, 13) <= 340 for line in lines)


def test_wrap_leaves_short_text_alone():
    assert wrap("Built with a collaborator.", SANS, 13, 400, 340, max_lines=3) == ["Built with a collaborator."]


def test_wrap_cuts_a_single_word_that_is_wider_than_the_line():
    lines = wrap("Supercalifragilisticexpialidocious", SANS, 18, 600, 120)
    assert len(lines) == 1
    assert lines[0].endswith("…")
    assert measure(lines[0], SANS, 18, 600) <= 120


def test_fit_cuts_long_text_and_marks_the_cut():
    out = fit("a very long project name indeed", SANS, 18, 600, 120)
    assert out.endswith("…")
    assert measure(out, SANS, 18, 600) <= 120


def test_fit_returns_short_text_unchanged():
    assert fit("RAGnaroq", SANS, 18, 600, 120) == "RAGnaroq"


@pytest.mark.parametrize("font", [SANS, MONO])
def test_symbols_used_on_the_page_have_real_glyphs(font):
    glyphs, width = shape("→ ↗ − é ’ · … ✓ ↓ $ %", font, 12)
    assert width > 0
    assert all(g.gid != 0 for g in glyphs)


def test_a_character_in_neither_font_raises():
    with pytest.raises(MissingGlyph):
        shape("snake \U0001F40D", SANS, 12)


def test_shape_positions_run_left_to_right_and_end_at_the_width():
    glyphs, width = shape("dbt build", MONO, 10)
    xs = [g.x for g in glyphs]
    assert xs == sorted(xs)
    assert xs[0] == 0
    assert xs[-1] < width


def test_glyph_path_is_svg_path_data_and_stable():
    glyphs, _ = shape("A", SANS, 12)
    g = glyphs[0]
    first = glyph_path(g.font, g.weight, g.gid)
    assert first.startswith("M")
    assert first == glyph_path(g.font, g.weight, g.gid)


def test_units_per_em_is_reported_for_scaling():
    assert units_per_em(SANS) == 1000
    assert units_per_em(MONO) == 1000


def test_glyph_outlines_are_compact_whole_numbers():
    import re

    glyphs, _ = shape("Rag8&é→", SANS, 12, 600)
    for g in glyphs:
        path = glyph_path(g.font, g.weight, g.gid)
        assert re.fullmatch(r"M[MmLlHhVvQqCcZz0-9 -]+", path), path


def test_glyph_outlines_keep_the_shape_the_font_defines():
    import uharfbuzz as hb
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.svgLib.path import parse_path

    from pipeline.render.text import _font

    for font, weight in ((SANS, 400), (SANS, 600), (MONO, 500)):
        glyphs, _ = shape("Bg@%8Q&ésw", font, 10, weight)
        for g in glyphs:
            pen = BoundsPen(None)
            parse_path(glyph_path(g.font, g.weight, g.gid), pen)
            left, top, right, bottom = pen.bounds
            extents = _font(g.font, g.weight).get_glyph_extents(g.gid)
            want = (extents.x_bearing, -extents.y_bearing, extents.x_bearing + extents.width,
                    -(extents.y_bearing + extents.height))
            assert (left, top, right, bottom) == pytest.approx(want, abs=1.5)


def test_a_space_has_no_outline():
    glyphs, _ = shape(" ", SANS, 12)
    assert glyph_path(glyphs[0].font, glyphs[0].weight, glyphs[0].gid) == ""


def test_tabs_and_line_breaks_are_drawn_as_spaces():
    assert measure("a\tb\nc\r\nd", SANS, 12) == measure("a b c  d", SANS, 12)


def test_invisible_characters_are_left_out():
    assert measure("ok\ufe0f\u200b\u200d\ufeff", SANS, 12) == measure("ok", SANS, 12)
