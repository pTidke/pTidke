import csv
from datetime import date, timedelta

import pytest

from pipeline.transform import failure_summary, read_lineage, read_run_info

from conftest import NOW

GOLD = {
    "mart_about": "name,title,tagline,open_to_work,site_url,resume_url,email,linkedin_url,github_url",
    "mart_about_rows": "position,key,value",
    "mart_headline_facts": "node,node_position,position,value,label",
    "mart_experience": "position,file,role,employer,span,tenure,highlight_value,highlight_label",
    "mart_projects": "position,file,name,summary,metric_value,metric_label,stack_1,stack_2,stack_3,note,link_url,"
                     "last_commit_date",
    "mart_skills": "position,domain,accent,tools,tool_count",
    "mart_certificates": "issuer_position,issuer,position,title,href",
    "mart_activity_grid": "row_position,label,is_total,day,commits,level",
    "mart_activity_summary": "contributions_12mo,current_streak_days,repos_active_28d,window_start,window_end",
    "mart_language_mix": "position,language,pct",
}


def rows(folder, name):
    with open(folder / f"{name}.csv", newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def by(items, key):
    return {item[key]: item for item in items}


# ── the recorded data ──────────────────────────────────────────────────────

def test_the_build_passes_on_the_recorded_data(built):
    assert built.ok, failure_summary(built.results)


@pytest.mark.parametrize("mart", sorted(GOLD))
def test_every_gold_table_is_exported_with_its_contract_columns(built, mart):
    text = (built.gold / f"{mart}.csv").read_text(encoding="utf-8")
    assert text.splitlines()[0] == GOLD[mart]
    assert "\r" not in text


def test_gold_holds_nothing_but_the_contracted_marts(built):
    assert sorted(p.stem for p in built.gold.glob("*.csv")) == sorted(GOLD)


def test_silver_holds_the_staging_models(built):
    names = [p.stem for p in built.silver.glob("*.csv")]
    assert names and all(name.startswith(("stg_github__", "stg_portfolio__")) for name in names)
    assert "stg_portfolio__projects" in names and "stg_github__repos" in names


def test_about_carries_the_profile_and_full_urls(built):
    about = rows(built.gold, "mart_about")
    assert len(about) == 1
    assert about[0]["name"] == "Prajwal Tidke"
    assert about[0]["open_to_work"] == "true"
    assert about[0]["resume_url"] == "https://www.prajwaltidke.me/Prajwal_Tidke_Resume_DE.pdf"
    assert about[0]["linkedin_url"] == "https://linkedin.com/in/ptidke9"
    assert [r["key"] for r in rows(built.gold, "mart_about_rows")] == ["focus", "based", "now"]


def test_projects_get_a_one_sentence_summary(built):
    projects = by(rows(built.gold, "mart_projects"), "name")
    assert len(projects) == 7
    assert projects["RAGnaroq"]["summary"] == (
        "An open-source Python package that turns a folder of PDF, Office, web, and data files into cited chunks."
    )
    assert projects["Risk Pulse"]["summary"].endswith("embedded DuckDB.")


def test_projects_show_their_accent_metric_and_first_three_tools(built):
    ragnaroq = by(rows(built.gold, "mart_projects"), "name")["RAGnaroq"]
    assert (ragnaroq["metric_value"], ragnaroq["metric_label"]) == ("1,072 → 632", "lines to check by hand")
    assert [ragnaroq[f"stack_{i}"] for i in (1, 2, 3)] == ["Python", "Tesseract OCR", "BM25"]


def test_project_note_and_link_follow_status_then_live_then_repo(built):
    projects = by(rows(built.gold, "mart_projects"), "name")
    assert projects["Allyvation"]["note"] == "private · pre-launch"
    assert projects["Allyvation"]["link_url"] == "https://www.prajwaltidke.me"
    assert projects["RAGnaroq"]["note"] == "PyPI ↗"
    assert projects["RAGnaroq"]["link_url"] == "https://pypi.org/project/ragnaroq/"
    assert projects["Medi-Vu"]["note"] == "live ↗"
    assert projects["Risk Pulse"]["note"] == "repo ↗"
    assert projects["Risk Pulse"]["link_url"] == "https://github.com/pTidke/RiskPulse"


def test_projects_pick_up_the_last_commit_date_of_their_repo(built):
    projects = by(rows(built.gold, "mart_projects"), "name")
    assert date.fromisoformat(projects["RAGnaroq"]["last_commit_date"]) >= NOW.date() - timedelta(days=28)
    assert projects["Allyvation"]["last_commit_date"] == ""


def test_headline_facts_are_derived_for_each_lineage_node(built):
    facts = {(f["node"], f["value"], f["label"]) for f in rows(built.gold, "mart_headline_facts")}
    assert ("projects", "7", "case studies") in facts
    assert ("projects", "4", "live to try") in facts
    assert ("about", "15", "certificates & awards") in facts
    assert ("about", "M.S.", "Big Data Analytics") in facts
    assert ("experience", "$650K", "saved a year") in facts


def test_experience_names_the_client_beside_the_employer(built):
    experience = rows(built.gold, "mart_experience")
    assert [e["position"] for e in experience] == ["1", "2", "3", "4"]
    assert experience[1]["employer"] == "TresVista · client: CPP Investments"
    assert experience[0]["employer"] == "SDSU · LINC Lab"


def test_skills_join_their_tools(built):
    skills = rows(built.gold, "mart_skills")
    assert len(skills) == 6
    assert skills[0]["tools"].startswith("Python · PySpark · SQL")
    assert skills[0]["tool_count"] == "8"


def test_certificates_are_grouped_by_issuer_in_first_appearance_order(built):
    certificates = rows(built.gold, "mart_certificates")
    assert len(certificates) == 15
    issuers = list(dict.fromkeys(c["issuer"] for c in sorted(certificates, key=lambda c: int(c["issuer_position"]))))
    assert issuers == ["Microsoft", "dbt Labs", "DataCamp", "Databricks", "LTIMindtree"]
    assert not any(c["title"].startswith("Academy Accreditation") for c in certificates)
    assert "Platform Administrator" in {c["title"] for c in certificates}


def test_activity_grid_has_28_days_per_row_and_ends_with_all_activity(built):
    grid = rows(built.gold, "mart_activity_grid")
    labels = list(dict.fromkeys(g["label"] for g in sorted(grid, key=lambda g: int(g["row_position"]))))
    assert labels[-1] == "all activity"
    assert labels[0] == "ragnaroq"
    assert 2 <= len(labels) <= 6
    for label in labels:
        assert len([g for g in grid if g["label"] == label]) == 28
    assert {g["is_total"] for g in grid if g["label"] == "all activity"} == {"true"}
    assert max(date.fromisoformat(g["day"]) for g in grid) == NOW.date()
    assert sum(int(g["commits"]) for g in grid if g["label"] == "ragnaroq") >= 11


def test_activity_levels_follow_the_commit_thresholds(built):
    for cell in rows(built.gold, "mart_activity_grid"):
        commits, level = int(cell["commits"]), int(cell["level"])
        expected = 0 if commits == 0 else 1 if commits == 1 else 2 if commits <= 3 else 3 if commits <= 6 else 4
        assert level == expected


def test_activity_summary_reports_the_year_and_the_window(built):
    summary = rows(built.gold, "mart_activity_summary")[0]
    assert summary["contributions_12mo"] == "796"
    assert summary["repos_active_28d"] == "3"
    assert summary["window_end"] == NOW.date().isoformat()
    assert summary["window_start"] == (NOW.date() - timedelta(days=27)).isoformat()


def test_language_mix_sums_to_100(built):
    mix = rows(built.gold, "mart_language_mix")
    assert 1 <= len(mix) <= 4
    assert sum(int(m["pct"]) for m in mix) == 100
    assert [m["position"] for m in mix] == [str(i + 1) for i in range(len(mix))]


def test_lineage_runs_from_sources_to_the_readme_exposure(built):
    lineage = read_lineage(built.build)
    assert {node.layer for node in lineage.nodes} == {"source", "staging", "mart", "exposure"}
    exposure = next(node for node in lineage.nodes if node.layer == "exposure")
    assert exposure.label == "github_profile_readme"
    marts = {node.id for node in lineage.nodes if node.layer == "mart"}
    assert len(marts) == len(GOLD)
    assert {src for src, dst in lineage.edges if dst == exposure.id} == marts
    ids = {node.id for node in lineage.nodes}
    assert all(src in ids and dst in ids for src, dst in lineage.edges)


def test_run_info_counts_the_dbt_results(built):
    info = read_run_info(built.build, run_number="local", run_at=NOW, portfolio_sha="abc1234")
    assert info.errored == 0
    assert info.tests_passed >= 40
    assert info.passed > info.tests_passed
    assert info.elapsed_s > 0
    assert (info.run_number, info.run_at, info.portfolio_sha) == ("local", NOW, "abc1234")


# ── a quiet month and a sparse project ─────────────────────────────────────

def test_a_quiet_window_still_builds(built_edge):
    assert built_edge.ok, failure_summary(built_edge.results)
    grid = rows(built_edge.gold, "mart_activity_grid")
    assert {g["label"] for g in grid} == {"all activity"}
    assert len(grid) == 28
    assert rows(built_edge.gold, "mart_activity_summary")[0]["repos_active_28d"] == "0"


def test_streak_counts_back_from_yesterday_when_today_is_empty(built_edge):
    assert rows(built_edge.gold, "mart_activity_summary")[0]["current_streak_days"] == "3"


def test_a_project_with_no_metrics_links_or_status_still_gets_a_row(built_edge):
    sparse = by(rows(built_edge.gold, "mart_projects"), "name")["Sparse"]
    assert sparse["summary"] == "One sentence without a full stop."
    assert (sparse["metric_value"], sparse["metric_label"]) == ("", "")
    assert (sparse["stack_1"], sparse["stack_2"], sparse["stack_3"]) == ("Python", "", "")
    assert sparse["link_url"] == "https://www.prajwaltidke.me"
    assert sparse["note"] == "portfolio ↗"


# ── the portfolio changed shape ────────────────────────────────────────────

def test_a_renamed_portfolio_field_fails_the_build_and_names_the_column(built_broken):
    assert not built_broken.ok
    summary = failure_summary(built_broken.results)
    assert "stg_portfolio__projects" in summary
    assert "name" in summary


# ── what the review found ─────────────────────────────────────────────────

def test_a_renamed_field_that_only_some_items_carry_fails_the_build_and_is_named(built_renamed):
    assert not built_renamed.ok
    summary = failure_summary(built_renamed.results)
    for field in ("projects.metrics", "projects.links", "projects.stack", "skills.tools", "experience.client",
                  "certificates.href"):
        assert field in summary, f"{field} is not named in:\n{summary}"


def test_projects_without_any_status_and_a_full_commit_page_are_warnings(built_warned):
    assert built_warned.ok
    warned = {result["test"] for result in built_warned.results["results"] if result["status"] == "warn"}
    assert warned == {"portfolio_still_marks_project_status", "no_repo_hit_the_commit_page_cap"}
    status = next(r for r in built_warned.results["results"] if r["test"] == "portfolio_still_marks_project_status")
    assert status["rows"] and status["rows"][0]["field"] == "projects.status"


def test_a_link_that_is_not_https_fails_the_build_and_is_quoted(built_bad_link):
    assert not built_bad_link.ok
    lines = failure_summary(built_bad_link.results).splitlines()
    assert lines[0].startswith("links_are_absolute_urls")  # a test over several models names itself, not one of them
    assert any("mart_certificates.href" in line and "javascript:alert(1)" in line for line in lines[1:])


def test_the_activity_grid_keeps_the_whole_repo_name(built):
    labels = {cell["label"] for cell in rows(built.gold, "mart_activity_grid")}
    assert "iconnect-calls-releases" in labels and "iconnect-calls" not in labels
