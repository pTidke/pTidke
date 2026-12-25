import re
import xml.etree.ElementTree as ET
from pathlib import Path

from pipeline.render.theme import DARK, LIGHT
from pipeline.snake import load_raw, recolour, snake_pane

RAW_PATH = Path(__file__).parent / "fixtures" / "snake-raw.svg"
RAW = RAW_PATH.read_text(encoding="utf-8")
LIGHT_BLOCK = re.compile(r"@media \(prefers-color-scheme: light\)\{:root\{[^}]*\}\}")


def test_recolour_gives_the_snake_the_page_palette_in_both_themes():
    out = recolour(RAW)
    light = LIGHT_BLOCK.search(out)
    assert light, "no light-theme palette"
    assert out.count(":root{") == 2 and out.replace(light.group(0), "").count(":root{") == 1
    assert DARK["violet"] in out and DARK["act3"] in out
    assert LIGHT["violet"] in light.group(0) and LIGHT["act3"] in light.group(0)
    assert "#00ff41" not in out.lower()


def test_recolour_keeps_every_animation_step():
    assert RAW.count("@keyframes") == 100
    assert recolour(RAW).count("@keyframes") == 100


def test_recolour_squares_the_corners_and_carries_no_link():
    out = recolour(RAW)
    assert " rx=" not in out and " ry=" not in out
    assert "http" not in out.replace('xmlns="http://www.w3.org/2000/svg"', "")


def test_recolour_stops_the_snake_for_reduced_motion():
    rule = re.search(r"@media \(prefers-reduced-motion:\s*reduce\)\{([^@]*?)\}\}", recolour(RAW))
    assert rule and "animation:none" in rule.group(1)


def test_snake_pane_frames_the_snake_at_full_width():
    svg, alt = snake_pane(RAW)
    root = ET.fromstring(svg)
    assert root.get("width") == "820"
    assert "snake" in alt.lower() and "contributions" in alt.lower()
    nested = [el for el in root.iter("{http://www.w3.org/2000/svg}svg") if el is not root]
    assert len(nested) == 1 and nested[0].get("viewBox") == "-16 -32 880 192"
    assert float(nested[0].get("x")) + float(nested[0].get("width")) <= 820
    assert float(nested[0].get("y")) + float(nested[0].get("height")) <= float(root.get("height"))
    assert svg.count("@keyframes") == 100
    assert svg.count('xmlns="http://www.w3.org/2000/svg"') == 1
    assert "http" not in svg.replace('xmlns="http://www.w3.org/2000/svg"', "")


def test_snake_pane_is_repeatable():
    assert snake_pane(RAW) == snake_pane(RAW)


def test_load_raw_reads_a_generated_snake():
    assert load_raw(RAW_PATH) == RAW


def test_load_raw_refuses_a_missing_empty_or_foreign_file(tmp_path):
    assert load_raw(tmp_path / "nothing.svg") is None
    (tmp_path / "empty.svg").write_text("")
    assert load_raw(tmp_path / "empty.svg") is None
    (tmp_path / "other.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><rect/></svg>')
    assert load_raw(tmp_path / "other.svg") is None
    (tmp_path / "cut.svg").write_text(RAW[: len(RAW) // 2])
    assert load_raw(tmp_path / "cut.svg") is None
