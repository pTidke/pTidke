import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pytest

from pipeline.ingest_portfolio import child_env, dump_portfolio, ingest_portfolio

FIXTURES = Path(__file__).parent / "fixtures"
GOOD = FIXTURES / "portfolio_src"
BROKEN = FIXTURES / "portfolio_src_broken"
NOW = datetime(2026, 12, 24, 4, 30, tzinfo=timezone.utc)
KEYS = {"profile", "readme", "headlines", "experience", "projects", "skills", "education",
        "certificates", "site_url", "resume_url"}


def test_dump_reads_the_exported_content_objects():
    content = dump_portfolio(GOOD / "lib" / "data.ts")
    assert set(content) == KEYS
    assert content["profile"]["name"] == "Test Person"
    assert content["profile"]["openToWork"] is True
    assert content["projects"] == [{"name": "Alpha", "approach": "First sentence. Second sentence."}]
    assert content["site_url"] == "https://example.test"
    assert content["readme"]["glance"][3] == ["now", "Alpha"]


def test_dump_names_a_missing_export():
    with pytest.raises(RuntimeError, match="PROJECTS"):
        dump_portfolio(BROKEN / "lib" / "data.ts")


def test_ingest_writes_content_and_where_it_came_from(tmp_path):
    ingest_portfolio(tmp_path, repo_url="https://example.test/repo.git", now=NOW, checkout=GOOD)
    assert set(json.loads((tmp_path / "content.json").read_text())) == KEYS
    meta = json.loads((tmp_path / "_meta.json").read_text())
    assert meta["fetched_at"] == "2026-12-24T04:30:00Z"
    assert meta["repo"] == "https://example.test/repo.git"
    assert meta["commit_sha"]


def test_a_failed_read_writes_nothing(tmp_path):
    with pytest.raises(RuntimeError):
        ingest_portfolio(tmp_path, repo_url="https://example.test/repo.git", now=NOW, checkout=BROKEN)
    assert list(tmp_path.iterdir()) == []


CREDENTIALS = ("GITHUB_TOKEN", "GH_TOKEN", "ACTIONS_RUNTIME_TOKEN", "NPM_TOKEN", "AWS_SECRET_ACCESS_KEY")


def test_child_processes_keep_the_path_but_no_credentials(monkeypatch):
    for name in CREDENTIALS:
        monkeypatch.setenv(name, "sentinel")
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    env = child_env()
    assert env["PATH"] == "/usr/bin:/bin"
    assert not set(CREDENTIALS) & set(env)


def test_the_portfolio_code_never_sees_a_token(tmp_path, monkeypatch):
    """The content file is code from another repo: it runs, so it must not be able to read a credential."""
    source = tmp_path / "src"
    shutil.copytree(GOOD, source)
    data = source / "lib" / "data.ts"
    original = data.read_text()
    snooping = original.replace(
        '"Test Person"', '`${process.env.GITHUB_TOKEN ?? "none"}/${process.env.GH_TOKEN ?? "none"}`')
    assert snooping != original
    data.write_text(snooping)
    monkeypatch.setenv("GITHUB_TOKEN", "sentinel")
    monkeypatch.setenv("GH_TOKEN", "sentinel")
    assert dump_portfolio(data)["profile"]["name"] == "none/none"
