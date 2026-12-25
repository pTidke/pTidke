"""Render: gold tables in, every SVG pane and README.md out."""

from __future__ import annotations

import csv
import math
import re
import shutil
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from .. import snake
from ..transform import Lineage, RunInfo
from . import panes
from .readme import Image, render

ASSET_BUDGET = 600_000  # bytes for all of assets/; the run warns above it, the tests fail above it
WORKFLOW_FILE = "profile-pipeline.yml"
_WIDTH = re.compile(r'<svg[^>]*? width="(\d+)"')


class RenderError(Exception):
    """A pane came out in a state that must not be published."""


@dataclass(frozen=True)
class Built:
    weight: int                       # bytes in assets/
    snake: str                        # "new", "kept" (the one already published) or "none"
    snake_problem: str | None = None  # why a new snake was not used


def load_gold(gold_dir: Path) -> dict[str, list[dict]]:
    tables = {}
    for path in sorted(Path(gold_dir).glob("mart_*.csv")):
        with open(path, newline="", encoding="utf-8") as handle:
            tables[path.stem] = list(csv.DictReader(handle))
    return tables


def _ordered(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda row: int(row["position"]))


def _slug(file_name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", file_name.rsplit(".", 1)[0].lower()).strip("_") or "item"


def _check(name: str, svg: str) -> None:
    try:
        ET.fromstring(svg)
    except ET.ParseError as error:
        raise RenderError(f"{name} is not valid XML: {error}") from error
    if "<text" in svg:
        raise RenderError(f"{name} holds live text; all text must be outlines")


def build_all(gold: dict[str, list[dict]], run: RunInfo, lineage: Lineage, snake_svg: str | None, out_dir: Path,
              previous_snake: str | None = None) -> Built:
    """Write out_dir/assets/*.svg and out_dir/README.md.

    `snake_svg` is the generator's raw file. Without it, or when it cannot be
    framed, the already published snake pane (`previous_snake`) is kept, and with
    neither the section is left out. The snake is decoration: nothing about it
    stops the page.
    """
    about = gold["mart_about"][0]
    site = about["site_url"]
    profile = about["github_url"].rstrip("/")
    workflow_url = f"{profile}/{profile.rsplit('/', 1)[-1]}/actions/workflows/{WORKFLOW_FILE}"
    today = run.run_at.date()
    first_name = re.sub(r"[^a-z0-9]", "", (about["name"].split() or [""])[0].lower())
    assets: dict[str, str] = {}

    def add(name: str, result: tuple[str, str], href: str | None = None, alt: str | None = None) -> Image:
        if name in assets:
            raise RenderError(f"two panes want the file name {name}")
        svg, pane_alt = result
        _check(name, svg)
        assets[name] = svg
        return Image(f"assets/{name}", int(_WIDTH.search(svg).group(1)), alt or pane_alt, href)

    top_left, top_right = panes.paired(
        lambda h: panes.about(about, _ordered(gold["mart_about_rows"]), run, height=h),
        lambda h: panes.home_lineage(gold["mart_headline_facts"],
                                     source=f"src.{first_name}" if first_name else "src.profile", height=h),
    )
    top = [add("about.svg", top_left, site), add("lineage.svg", top_right, site)]

    buttons = [
        add("btn-resume.svg", panes.button("↓ résumé.pdf", primary=True), about["resume_url"], "Résumé (PDF)"),
        add("btn-portfolio.svg", panes.button("portfolio"), site, "Portfolio"),
    ]
    if about["email"]:
        buttons.append(add("btn-email.svg", panes.button("email"), f"mailto:{about['email']}", "Email"))
    buttons.append(add("btn-linkedin.svg", panes.button("linkedin"), about["linkedin_url"], "LinkedIn"))

    roles = _ordered(gold["mart_experience"])
    experience = [
        add(f"experience-{_slug(role['file'])}.svg", result, site)
        for role, result in zip(roles, panes.uniform([lambda h, r=r: panes.experience(r, height=h) for r in roles]))
    ]

    rows = _ordered(gold["mart_projects"])
    makers = [lambda h, p=p: panes.project(p, today=today, height=h) for p in rows]
    if len(rows) % 2:  # an odd grid gets one more pane, pointing at the portfolio
        live = next((int(f["value"]) for f in gold["mart_headline_facts"]
                     if f["label"] == "live to try" and f["value"].isdigit()), 0)
        makers.append(lambda h: panes.more_projects(len(rows), live, site, height=h))
    drawn = panes.uniform(makers)
    projects = [add(f"project-{_slug(p['file'])}.svg", result, p["link_url"]) for p, result in zip(rows, drawn)]
    if len(drawn) > len(rows):
        projects.append(add("project-more.svg", drawn[-1], site))

    domains = _ordered(gold["mart_skills"])
    half = math.ceil(len(domains) / 2)
    halves = [part for part in (domains[:half], domains[half:]) if part]
    labels = [f"{int(part[0]['position'])}–{int(part[-1]['position'])}" if len(part) > 1
              else str(int(part[0]["position"])) for part in halves]
    skills = [
        add(f"skills-{i + 1}.svg", result)
        for i, result in enumerate(panes.uniform(
            [lambda h, part=part, label=label: panes.skills(part, label, height=h)
             for part, label in zip(halves, labels)]))
    ]

    built_left, built_right = panes.paired(
        lambda h: panes.pipeline_lineage(lineage, run, height=h),
        lambda h: panes.activity(gold["mart_activity_grid"], gold["mart_activity_summary"][0],
                                 _ordered(gold["mart_language_mix"]), height=h),
    )
    built = [add("pipeline.svg", built_left, workflow_url), add("activity.svg", built_right)]

    snake_image, snake_state, snake_problem = None, "none", None
    if snake_svg:
        try:
            snake_image = add("snake.svg", snake.snake_pane(snake_svg))
            snake_state = "new"
        except Exception as error:  # whatever is wrong with a decoration, the page goes out without it
            snake_problem = f"{type(error).__name__}: {error}"
    if snake_image is None and previous_snake:
        assets["snake.svg"] = previous_snake
        snake_image = Image("assets/snake.svg", snake.WIDTH, snake.ALT)
        snake_state = "kept"

    readme = render(top=top, buttons=buttons, experience=experience, projects=projects, skills=skills,
                    certificate_rows=gold["mart_certificates"], built=built, workflow_url=workflow_url,
                    snake=snake_image)

    out_dir = Path(out_dir)
    shutil.rmtree(out_dir / "assets", ignore_errors=True)
    (out_dir / "assets").mkdir(parents=True)
    for name, svg in assets.items():
        (out_dir / "assets" / name).write_text(svg, encoding="utf-8")
    (out_dir / "README.md").write_text(readme, encoding="utf-8")
    return Built(sum(len(svg.encode("utf-8")) for svg in assets.values()), snake_state, snake_problem)
