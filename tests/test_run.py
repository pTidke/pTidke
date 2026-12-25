import csv
import shutil
from pathlib import Path

import pytest

from pipeline.run import main

from conftest import BRONZE, make_broken_bronze

RAW_SNAKE = Path(__file__).parent / "fixtures" / "snake-raw.svg"
NOW = "2026-12-25T04:30:00Z"


def run(root: Path, *extra: str, bronze: Path = BRONZE, now: str = NOW) -> int:
    return main(["--offline", str(bronze), "--root", str(root), "--now", now, *extra])


def history(root: Path) -> list[dict]:
    with open(root / "data" / "gold" / "run_history.csv", newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def snapshot(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*"))
            if p.is_file() and "build" not in p.relative_to(root).parts}


@pytest.fixture(scope="module")
def published(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("repo")
    assert run(root, "--snake-raw", str(RAW_SNAKE)) == 0
    return root


def test_an_offline_run_publishes_the_page_and_its_data(published):
    for path in ("README.md", "assets/about.svg", "assets/snake.svg", "data/gold/mart_projects.csv",
                 "data/silver/stg_portfolio__projects.csv", "data/bronze/github/repos.json",
                 "data/bronze/portfolio/_meta.json"):
        assert (published / path).is_file(), path
    assert "@keyframes" in (published / "assets" / "snake.svg").read_text(encoding="utf-8")


def test_a_run_records_itself_in_the_history(published):
    rows = history(published)
    assert list(rows[0]) == ["run_number", "run_at", "duration_s", "tests_passed", "portfolio_sha"]
    assert len(rows) == 1
    assert rows[0]["run_number"] == "local" and rows[0]["run_at"] == NOW
    assert int(rows[0]["tests_passed"]) >= 150 and float(rows[0]["duration_s"]) > 0
    assert rows[0]["portfolio_sha"] == "bd50609130e54d2b87b8accb21a4220be7c4915f"


def test_a_second_run_adds_a_row_and_keeps_the_snake_when_none_is_generated(published, tmp_path):
    root = tmp_path / "repo"
    shutil.copytree(published, root)
    snake_before = (root / "assets" / "snake.svg").read_bytes()
    assert run(root, "--snake-raw", str(tmp_path / "no-such-file.svg")) == 0
    assert len(history(root)) == 2
    assert (root / "assets" / "snake.svg").read_bytes() == snake_before
    assert 'src="assets/snake.svg"' in (root / "README.md").read_text(encoding="utf-8")


def test_a_failed_build_names_the_problem_and_leaves_the_page_untouched(tmp_path, capsys):
    root = tmp_path / "repo"
    (root / "assets").mkdir(parents=True)
    (root / "README.md").write_text("the page as last published\n")
    (root / "assets" / "about.svg").write_text("<svg/>")
    before = snapshot(root)
    code = run(root, bronze=make_broken_bronze(tmp_path / "bronze"))
    output = capsys.readouterr()
    assert code != 0
    assert "stg_portfolio__projects" in output.err and "name" in output.err
    assert snapshot(root) == before


def test_stale_bronze_is_refused(tmp_path, capsys):
    root = tmp_path / "repo"
    assert run(root, now="2026-12-28T04:30:00Z") != 0
    assert "sources_fetched_within_26_hours" in capsys.readouterr().err
    assert not (root / "README.md").exists() and not (root / "data").exists()


def test_a_live_run_without_a_token_stops_before_doing_anything(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    assert main(["--root", str(tmp_path)]) != 0
    assert "GITHUB_TOKEN" in capsys.readouterr().err
    assert snapshot(tmp_path) == {}


def test_the_run_reports_its_test_count_to_the_workflow(tmp_path, monkeypatch):
    output = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("GITHUB_RUN_NUMBER", "77")
    assert run(tmp_path / "repo", "--skip-snake") == 0
    assert "tests_passed=" in output.read_text()
    assert history(tmp_path / "repo")[0]["run_number"] == "77"
    assert not (tmp_path / "repo" / "assets" / "snake.svg").exists()
