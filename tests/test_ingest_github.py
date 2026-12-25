import json
from datetime import datetime, timezone

import pytest

from pipeline.ingest_github import ingest_github

NOW = datetime(2026, 12, 24, 4, 30, tzinfo=timezone.utc)

CALENDAR = {"data": {"user": {"id": "U_1", "contributionsCollection": {"contributionCalendar": {
    "totalContributions": 3,
    "weeks": [{"contributionDays": [{"date": "2026-12-23", "contributionCount": 3}]}],
}}}}}


def repo_page(names, cursor=None):
    return {"data": {"user": {"repositories": {
        "pageInfo": {"hasNextPage": cursor is not None, "endCursor": cursor},
        "nodes": [{"name": name} for name in names],
    }}}}


class FakeApi:
    def __init__(self, pages, fail_on=None):
        self.pages, self.fail_on, self.calls = list(pages), fail_on, []

    def __call__(self, query, variables):
        self.calls.append((query, variables))
        if "contributionCalendar" in query:
            return CALENDAR
        if self.fail_on == "repos":
            return {"errors": [{"message": "API rate limit exceeded"}]}
        return self.pages.pop(0)


def run(tmp_path, api):
    ingest_github(tmp_path, login="pTidke", token="t", now=NOW, post=api)


def test_writes_the_raw_responses_and_a_meta_file(tmp_path):
    run(tmp_path, FakeApi([repo_page(["ragnaroq"])]))
    assert json.loads((tmp_path / "contributions.json").read_text()) == CALENDAR
    assert json.loads((tmp_path / "repos.json").read_text()) == [repo_page(["ragnaroq"])]
    meta = json.loads((tmp_path / "_meta.json").read_text())
    assert meta == {"fetched_at": "2026-12-24T04:30:00Z", "login": "pTidke", "window_days": 28}


def test_follows_repo_pages_until_the_last_one(tmp_path):
    api = FakeApi([repo_page(["a", "b"], cursor="c1"), repo_page(["c"])])
    run(tmp_path, api)
    pages = json.loads((tmp_path / "repos.json").read_text())
    assert [node["name"] for page in pages for node in page["data"]["user"]["repositories"]["nodes"]] == ["a", "b", "c"]
    repo_calls = [variables for query, variables in api.calls if "repositories" in query]
    assert [v["cursor"] for v in repo_calls] == [None, "c1"]


def test_asks_only_for_the_users_own_commits_inside_the_window(tmp_path):
    api = FakeApi([repo_page(["a"])])
    run(tmp_path, api)
    variables = next(v for q, v in api.calls if "repositories" in q)
    assert variables["since"] == "2026-11-26T04:30:00Z"
    assert variables["authorId"] == "U_1"
    assert variables["login"] == "pTidke"
    query = next(q for q, v in api.calls if "repositories" in q)
    assert "privacy: PUBLIC" in query and "ownerAffiliations: OWNER" in query


def test_an_api_error_raises_and_writes_nothing(tmp_path):
    with pytest.raises(RuntimeError, match="rate limit"):
        run(tmp_path, FakeApi([], fail_on="repos"))
    assert list(tmp_path.iterdir()) == []


def test_a_failed_run_leaves_earlier_files_untouched(tmp_path):
    (tmp_path / "repos.json").write_text("[\"yesterday\"]")
    with pytest.raises(RuntimeError):
        run(tmp_path, FakeApi([], fail_on="repos"))
    assert (tmp_path / "repos.json").read_text() == "[\"yesterday\"]"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["repos.json"]
