import csv
import os
import shutil
from pathlib import Path

import pytest

from pipeline.run import main

from conftest import BRONZE, RUNNER_VARIABLES, make_broken_bronze, make_warned_bronze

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


def test_the_suite_does_not_see_the_runners_environment():
    assert not set(RUNNER_VARIABLES) & set(os.environ)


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


# ── what the review found ─────────────────────────────────────────────────

def a_published_page(root: Path) -> dict[str, bytes]:
    (root / "assets").mkdir(parents=True)
    (root / "README.md").write_text("the page as last published\n")
    (root / "assets" / "about.svg").write_text("<svg/>")
    return snapshot(root)


def test_a_failed_fetch_leaves_the_page_untouched(tmp_path, monkeypatch, capsys):
    before = a_published_page(tmp_path / "repo")

    def refuse(*args, **kwargs):
        raise RuntimeError("GitHub API answered 502")

    monkeypatch.setenv("GITHUB_TOKEN", "not-a-real-token")
    monkeypatch.setattr("pipeline.run.ingest_github", refuse)
    assert main(["--root", str(tmp_path / "repo")]) == 1
    assert "502" in capsys.readouterr().err
    assert snapshot(tmp_path / "repo") == before


def test_a_failed_render_leaves_the_page_untouched(tmp_path, monkeypatch, capsys):
    from pipeline.render.canvas import LayoutError

    before = a_published_page(tmp_path / "repo")

    def refuse(*args, **kwargs):
        raise LayoutError("'a long name' is 500.0px wide but has 100.0px in 'about.md'")

    monkeypatch.setattr("pipeline.run.build_all", refuse)
    assert run(tmp_path / "repo") == 1
    assert "about.md" in capsys.readouterr().err
    assert snapshot(tmp_path / "repo") == before


def test_publishing_swaps_folders_and_never_fills_the_old_ones(published, tmp_path, monkeypatch):
    root = tmp_path / "repo"
    shutil.copytree(published, root)
    (root / "assets" / "stale.svg").write_text("<svg/>")
    real = shutil.rmtree

    def cannot_remove_assets(path, ignore_errors=False, **kwargs):
        if Path(path).resolve() == (root / "assets").resolve():
            if ignore_errors:
                return None
            raise PermissionError(f"cannot remove {path}")
        return real(path, ignore_errors=ignore_errors, **kwargs)

    monkeypatch.setattr(shutil, "rmtree", cannot_remove_assets)
    assert run(root, "--skip-snake") == 0
    assert not (root / "assets" / "assets").exists()
    assert not (root / "assets" / "stale.svg").exists()
    assert (root / "assets" / "about.svg").is_file() and len(history(root)) == 2


def test_a_swap_that_fails_part_way_is_reported(published, tmp_path, monkeypatch, capsys):
    root = tmp_path / "repo"
    shutil.copytree(published, root)
    real = os.replace

    def locked_readme(source, target, **kwargs):
        if Path(target).name == "README.md" and Path(target).parent.resolve() == root.resolve():
            raise PermissionError("README.md is locked")
        return real(source, target, **kwargs)

    monkeypatch.setattr(os, "replace", locked_readme)
    assert run(root, "--skip-snake") == 1
    error = capsys.readouterr().err
    assert "publish" in error and "README.md is locked" in error


def test_a_snake_file_that_cannot_be_framed_keeps_the_old_snake_and_says_so(published, tmp_path, capsys):
    root = tmp_path / "repo"
    shutil.copytree(published, root)
    odd = tmp_path / "odd-snake.svg"
    odd.write_text(RAW_SNAKE.read_text(encoding="utf-8").replace('viewBox="-16 -32 880 192"',
                                                                 'viewBox="-16,-32,880,192"'))
    before = (root / "assets" / "snake.svg").read_bytes()
    assert run(root, "--snake-raw", str(odd)) == 0
    assert (root / "assets" / "snake.svg").read_bytes() == before
    assert "warning" in capsys.readouterr().out.lower()


def test_dbt_warnings_are_spelled_out(tmp_path, capsys):
    assert run(tmp_path / "repo", "--skip-snake", bronze=make_warned_bronze(tmp_path / "bronze")) == 0
    output = capsys.readouterr().out
    assert "portfolio_still_marks_project_status" in output and "projects.status" in output
