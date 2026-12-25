"""Shared fixtures: dbt is run once per bronze variant for the whole test session."""

import copy
import json
import shutil
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
BRONZE = FIXTURES / "bronze"
NOW = datetime(2026, 12, 25, 4, 30, tzinfo=timezone.utc)  # two hours after the fixtures were recorded


RUNNER_VARIABLES = ("GITHUB_ACTIONS", "GITHUB_RUN_NUMBER", "GITHUB_OUTPUT", "GITHUB_TOKEN", "GITHUB_REPOSITORY_OWNER")


@pytest.fixture(scope="session", autouse=True)
def no_runner_environment():
    """The pipeline reads a few variables GitHub Actions sets. Tests must not: a test that
    wants one sets it itself, so the suite gives the same answer on a laptop and on a runner,
    and never writes into the runner's own output file."""
    with pytest.MonkeyPatch.context() as patch:
        for name in RUNNER_VARIABLES:
            patch.delenv(name, raising=False)
        yield


def _edit(path: Path, change) -> None:
    data = json.loads(path.read_text())
    data = change(data) or data
    path.write_text(json.dumps(data))


def make_edge_bronze(target: Path) -> Path:
    """A quiet month on GitHub and a sparse project in the portfolio.

    No commits in any repo, one repo without a default branch, contributions on
    exactly the three days before NOW's date, and a project with no metrics, no
    links, no status and a single stack item.
    """
    shutil.copytree(BRONZE, target)

    def quiet_repos(pages):
        nodes = [node for page in pages for node in page["data"]["user"]["repositories"]["nodes"]]
        for node in nodes:
            node["defaultBranchRef"]["target"]["history"] = {"totalCount": 0, "nodes": []}
        nodes[0]["defaultBranchRef"] = None

    def three_day_streak(calendar):
        cal = calendar["data"]["user"]["contributionsCollection"]["contributionCalendar"]
        days = {d["date"]: d for week in cal["weeks"] for d in week["contributionDays"]}
        today = NOW.date()
        for offset, count in ((0, 0), (1, 2), (2, 1), (3, 5), (4, 0)):
            date = (today - timedelta(days=offset)).isoformat()
            if date not in days:
                days[date] = {"date": date}
                cal["weeks"][-1]["contributionDays"].append(days[date])
            days[date]["contributionCount"] = count

    def sparse_project(content):
        project = copy.deepcopy(content["projects"][-1])
        project.update(name="Sparse", file="sparse.sql", slug="sparse", id="sparse",
                       approach="One sentence without a full stop", metrics=[], links=[], stack=["Python"])
        project.pop("status", None)
        content["projects"].append(project)

    _edit(target / "github" / "repos.json", quiet_repos)
    _edit(target / "github" / "contributions.json", three_day_streak)
    _edit(target / "portfolio" / "content.json", sparse_project)
    return target


def make_broken_bronze(target: Path) -> Path:
    """The portfolio renamed a field the page needs: projects' `name` became `title`."""
    shutil.copytree(BRONZE, target)

    def rename(content):
        for project in content["projects"]:
            project["title"] = project.pop("name")

    _edit(target / "portfolio" / "content.json", rename)
    return target


def make_renamed_bronze(target: Path) -> Path:
    """The portfolio renamed fields that only some items carry, so no not_null test can see it."""
    shutil.copytree(BRONZE, target)
    renames = {
        "projects": {"metrics": "numbers", "links": "urls", "stack": "tech", "status": "state"},
        "experience": {"client": "customer"},
        "skills": {"tools": "toolset"},
        "certificates": {"href": "url"},
    }

    def rename(content):
        for name, fields in renames.items():
            for item in content[name]:
                for old, new in fields.items():
                    if old in item:
                        item[new] = item.pop(old)

    _edit(target / "portfolio" / "content.json", rename)
    return target


def make_warned_bronze(target: Path) -> Path:
    """Nothing is wrong, two things deserve a look: no project carries a status, one repo is past the commit page."""
    shutil.copytree(BRONZE, target)

    def no_status(content):
        for project in content["projects"]:
            project.pop("status", None)

    def busy_repo(pages):
        node = next(node for page in pages for node in page["data"]["user"]["repositories"]["nodes"]
                    if node["defaultBranchRef"])
        node["defaultBranchRef"]["target"]["history"]["totalCount"] = 150

    _edit(target / "portfolio" / "content.json", no_status)
    _edit(target / "github" / "repos.json", busy_repo)
    return target


def make_bad_link_bronze(target: Path) -> Path:
    """One credential link in the portfolio is not an https address."""
    shutil.copytree(BRONZE, target)

    def script_link(content):
        content["certificates"][0]["href"] = "javascript:alert(1)"

    _edit(target / "portfolio" / "content.json", script_link)
    return target


@dataclass(frozen=True)
class Built:
    ok: bool
    results: dict
    build: Path
    silver: Path
    gold: Path


def _build(bronze: Path, work: Path) -> Built:
    from pipeline.transform import export_csv, run_dbt

    ok, results = run_dbt(bronze, now=NOW, build_dir=work / "build")
    if ok:
        export_csv(work / "build", work / "silver", work / "gold")
    return Built(ok, results, work / "build", work / "silver", work / "gold")


@pytest.fixture(scope="session")
def built(tmp_path_factory) -> Built:
    return _build(BRONZE, tmp_path_factory.mktemp("main"))


@pytest.fixture(scope="session")
def built_edge(tmp_path_factory) -> Built:
    work = tmp_path_factory.mktemp("edge")
    return _build(make_edge_bronze(work / "bronze"), work)


@pytest.fixture(scope="session")
def built_broken(tmp_path_factory) -> Built:
    work = tmp_path_factory.mktemp("broken")
    return _build(make_broken_bronze(work / "bronze"), work)


@pytest.fixture(scope="session")
def built_renamed(tmp_path_factory) -> Built:
    work = tmp_path_factory.mktemp("renamed")
    return _build(make_renamed_bronze(work / "bronze"), work)


@pytest.fixture(scope="session")
def built_warned(tmp_path_factory) -> Built:
    work = tmp_path_factory.mktemp("warned")
    return _build(make_warned_bronze(work / "bronze"), work)


@pytest.fixture(scope="session")
def built_bad_link(tmp_path_factory) -> Built:
    work = tmp_path_factory.mktemp("bad_link")
    return _build(make_bad_link_bronze(work / "bronze"), work)


@pytest.fixture(scope="session")
def gold(built) -> dict[str, list[dict]]:
    """The gold tables built from the recorded data, as lists of string dicts."""
    import csv

    tables = {}
    for path in sorted(built.gold.glob("*.csv")):
        with open(path, newline="", encoding="utf-8") as handle:
            tables[path.stem] = list(csv.DictReader(handle))
    return tables


@pytest.fixture(scope="session")
def lineage(built):
    from pipeline.transform import read_lineage

    return read_lineage(built.build)


@pytest.fixture(scope="session")
def run_info():
    from pipeline.transform import RunInfo

    return RunInfo(run_number="142", run_at=NOW, passed=187, warned=0, errored=0, tests_passed=159,
                   elapsed_s=1.42, portfolio_sha="bd50609130e54d2b87b8accb21a4220be7c4915f")
