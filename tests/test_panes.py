import re
import xml.etree.ElementTree as ET
from dataclasses import replace

import pytest

from pipeline.render import panes
from pipeline.transform import Lineage, LNode

SVG = "{http://www.w3.org/2000/svg}"


def check(result, width=408):
    """A pane is valid XML of the right width, draws no live text and loads nothing."""
    svg, alt = result
    root = ET.fromstring(svg)
    assert root.get("width") == str(width)
    assert alt.strip()
    assert root.find(f"{SVG}title").text == alt
    body = svg.replace('xmlns="http://www.w3.org/2000/svg"', "")
    assert "<text" not in body and "http" not in body and "url(" not in body
    return root


def height(result) -> int:
    return int(ET.fromstring(result[0]).get("height"))


def classes(root, name):
    return [el for el in root.iter() if name in (el.get("class") or "").split()]


def by_position(rows):
    return sorted(rows, key=lambda row: int(row["position"]))


# ── about and the page lineage ─────────────────────────────────────────────

def test_about_names_the_person_and_the_role(gold, run_info):
    result = panes.about(gold["mart_about"][0], by_position(gold["mart_about_rows"]), run_info)
    check(result)
    assert "Prajwal Tidke" in result[1] and "Data Engineer & AI Engineer" in result[1]
    assert "Open to work" in result[1]
    assert "187 passed" in result[1]


def test_about_pulses_only_when_open_to_work(gold, run_info):
    about, rows = gold["mart_about"][0], by_position(gold["mart_about_rows"])
    assert classes(check(panes.about(about, rows, run_info)), "pulse")
    closed = panes.about({**about, "open_to_work": "false"}, rows, run_info)
    assert not classes(check(closed), "pulse")
    assert "Open to work" not in closed[1]


def test_about_survives_a_long_name_and_tagline(gold, run_info):
    about = {**gold["mart_about"][0], "name": "Prajwal Narayanrao Tidke-Deshmukh the Third", "tagline": "word " * 80}
    check(panes.about(about, by_position(gold["mart_about_rows"]), run_info))


def test_home_lineage_has_a_node_per_group_and_moving_records(gold):
    result = panes.home_lineage(gold["mart_headline_facts"], source="src.prajwal")
    root = check(result)
    assert len(classes(root, "node")) == 4  # the source and three groups
    assert len(classes(root, "edge")) == 3
    assert len(classes(root, "rec")) >= 3
    assert "7 case studies" in result[1] and "$650K saved a year" in result[1]


def test_about_and_home_lineage_share_a_height(gold, run_info):
    about, rows = gold["mart_about"][0], by_position(gold["mart_about_rows"])
    left, right = panes.paired(
        lambda h: panes.about(about, rows, run_info, height=h),
        lambda h: panes.home_lineage(gold["mart_headline_facts"], height=h),
    )
    check(left), check(right)
    assert height(left) == height(right)


# ── experience and projects ────────────────────────────────────────────────

def test_experience_panes_name_role_and_employer_and_share_a_height(gold):
    results = [panes.experience(role) for role in by_position(gold["mart_experience"])]
    for result in results:
        check(result)
    assert "Senior Data Engineer" in results[1][1] and "TresVista · client: CPP Investments" in results[1][1]
    assert "1.2 TB/day" in results[1][1]
    assert len({height(result) for result in results}) == 1


def test_project_panes_name_the_project_and_its_metric_and_share_a_height(gold):
    projects = by_position(gold["mart_projects"])
    results = panes.uniform([lambda h, p=p: panes.project(p, height=h) for p in projects])
    for result in results:
        check(result)
    assert "RAGnaroq" in results[0][1] and "1,072 → 632" in results[0][1]
    assert len({height(result) for result in results}) == 1


def test_project_with_oversized_or_missing_content_still_fits(gold):
    base = by_position(gold["mart_projects"])[0]
    huge = {**base, "name": "N" * 90, "metric_value": "9" * 40, "metric_label": "label " * 12,
            "stack_1": "", "stack_2": "", "stack_3": "", "summary": "word " * 120, "note": "note " * 30}
    bare = {**base, "metric_value": "", "metric_label": "", "stack_2": "", "stack_3": "", "last_commit_date": ""}
    assert height(check_pair := panes.project(huge)) == height(panes.project(base))
    check(check_pair)
    check(panes.project(bare))
    assert height(panes.project(bare)) == height(panes.project(base))


def test_project_shows_the_year_for_an_old_commit(gold):
    from datetime import date

    base = {**by_position(gold["mart_projects"])[0], "last_commit_date": "2025-04-13"}
    assert "April 2025" in panes.project(base, today=date(2026, 12, 25))[1]
    recent = {**base, "last_commit_date": "2026-12-24"}
    assert "December 24" in panes.project(recent, today=date(2026, 12, 25))[1]


def test_more_projects_points_at_the_portfolio(gold):
    result = panes.more_projects(7, 4, "https://www.prajwaltidke.me")
    check(result)
    assert "prajwaltidke.me" in result[1] and "seven" in result[1].lower()
    assert height(result) == height(panes.project(by_position(gold["mart_projects"])[0]))


# ── skills ─────────────────────────────────────────────────────────────────

def test_skills_lists_every_domain(gold):
    domains = by_position(gold["mart_skills"])
    result = panes.skills(domains[:3], "1–3")
    check(result)
    for domain in domains[:3]:
        assert domain["domain"] in result[1].lower()


def test_skills_grows_when_a_domain_has_many_tools(gold):
    domains = by_position(gold["mart_skills"])[:3]
    crowded = [{**domains[0], "tools": " · ".join(f"Tool Number {i}" for i in range(20)), "tool_count": "20"},
               *domains[1:]]
    assert height(check_ok := panes.skills(crowded, "1–3")) > height(panes.skills(domains, "1–3"))
    check(check_ok)


# ── how the page is built ──────────────────────────────────────────────────

def test_pipeline_lineage_draws_every_node_and_edge(lineage, run_info):
    result = panes.pipeline_lineage(lineage, run_info)
    root = check(result)
    assert len(classes(root, "node")) == len(lineage.nodes)
    assert len(classes(root, "edge")) == len(lineage.edges)
    assert len(classes(root, "rec")) >= 1
    assert "159 tests passed" in result[1]


def test_pipeline_lineage_handles_a_different_graph(run_info):
    nodes = [LNode("s1", "source", "github.repos")]
    nodes += [LNode(f"t{i}", "staging", f"stg_github__model_{i}") for i in range(12)]
    nodes += [LNode("m1", "mart", "mart_one_with_a_very_long_name_indeed"), LNode("x", "exposure", "github_profile_readme")]
    edges = [("s1", f"t{i}") for i in range(12)] + [(f"t{i}", "m1") for i in range(12)] + [("m1", "x")]
    root = check(panes.pipeline_lineage(Lineage(tuple(nodes), tuple(edges)), run_info))
    assert len(classes(root, "node")) == 15


def test_activity_shows_each_repo_row(gold):
    result = panes.activity(gold["mart_activity_grid"], gold["mart_activity_summary"][0],
                            by_position(gold["mart_language_mix"]))
    root = check(result)
    assert len(classes(root, "cell")) == len(gold["mart_activity_grid"])
    assert "ragnaroq" in result[1] and "796" in result[1] and "Python 40%" in result[1]


def test_activity_renders_a_quiet_month(gold):
    quiet = [cell for cell in gold["mart_activity_grid"] if cell["is_total"] == "true"]
    root = check(panes.activity(quiet, gold["mart_activity_summary"][0], []))
    assert len(classes(root, "cell")) == 28


def test_pipeline_lineage_and_activity_share_a_height(gold, lineage, run_info):
    left, right = panes.paired(
        lambda h: panes.pipeline_lineage(lineage, run_info, height=h),
        lambda h: panes.activity(gold["mart_activity_grid"], gold["mart_activity_summary"][0],
                                 by_position(gold["mart_language_mix"]), height=h),
    )
    check(left), check(right)
    assert height(left) == height(right)


# ── buttons, motion, repeatability ─────────────────────────────────────────

def test_buttons_are_sized_to_their_label():
    short, long = panes.button("email"), panes.button("↓ résumé.pdf", primary=True)
    width = lambda result: int(ET.fromstring(result[0]).get("width"))
    check(short, width(short)), check(long, width(long))
    assert width(long) > width(short) > 40
    assert short[1] == "email"
    assert panes.button("email", primary=True)[0] != short[0]


def test_moving_panes_stop_for_reduced_motion(gold, lineage, run_info):
    moving = [
        panes.about(gold["mart_about"][0], by_position(gold["mart_about_rows"]), run_info),
        panes.home_lineage(gold["mart_headline_facts"]),
        panes.pipeline_lineage(lineage, run_info),
    ]
    for svg, _ in moving:
        rule = re.search(r"@media \(prefers-reduced-motion:\s*reduce\)\{([^@]*)\}", svg)
        assert rule and "animation:none" in rule.group(1)


def test_still_panes_carry_no_animation(gold):
    for svg, _ in (panes.experience(by_position(gold["mart_experience"])[0]),
                   panes.project(by_position(gold["mart_projects"])[0]), panes.button("email")):
        assert "animation" not in svg


def test_the_same_rows_draw_the_same_bytes(gold, lineage, run_info):
    first = panes.pipeline_lineage(lineage, run_info)
    assert first == panes.pipeline_lineage(lineage, replace(run_info))
    project = by_position(gold["mart_projects"])[2]
    assert panes.project(project) == panes.project(dict(project))


# ── what the review found ─────────────────────────────────────────────────

def test_alt_text_keeps_names_as_they_are_written(gold):
    ragnaroq = by_position(gold["mart_projects"])[0]
    assert "PyPI." in panes.project(ragnaroq)[1]
    alt = panes.skills(by_position(gold["mart_skills"])[3:], "4–6")[1]
    assert "AI SYSTEMS:" in alt and "Ai systems" not in alt


def test_activity_says_what_each_row_counts(gold):
    alt = panes.activity(gold["mart_activity_grid"], gold["mart_activity_summary"][0],
                         by_position(gold["mart_language_mix"]))[1]
    assert alt.startswith("My commits per day in public repos")
    assert "iconnect-calls-releases 1" in alt
    assert "All activity in that time: 193 contributions." in alt
