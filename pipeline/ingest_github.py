"""Ingest: GitHub's GraphQL API to bronze.

Bronze is the API's responses exactly as they arrived. Only public data is
asked for, and only commits authored by the profile's owner, so the pipeline's
own daily bot commits never count as activity.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

API = "https://api.github.com/graphql"

CALENDAR_QUERY = """
query($login: String!) {
  user(login: $login) {
    id
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""

REPOS_QUERY = """
query($login: String!, $since: GitTimestamp!, $authorId: ID!, $cursor: String) {
  user(login: $login) {
    repositories(first: 50, after: $cursor, ownerAffiliations: OWNER, privacy: PUBLIC,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        name
        url
        isFork
        isArchived
        pushedAt
        primaryLanguage { name }
        defaultBranchRef {
          target {
            ... on Commit {
              committedDate
              history(first: 100, since: $since, author: {id: $authorId}) {
                totalCount
                nodes { committedDate }
              }
            }
          }
        }
      }
    }
  }
}
"""

Post = Callable[[str, dict], dict]


def iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def http_post(token: str) -> Post:
    def post(query: str, variables: dict) -> dict:
        request = urllib.request.Request(
            API,
            data=json.dumps({"query": query, "variables": variables}).encode(),
            headers={"Authorization": f"bearer {token}", "User-Agent": "profile-pipeline"},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.URLError as error:
            raise RuntimeError(f"GitHub API request failed: {error}") from error

    return post


def _checked(response: dict) -> dict:
    if response.get("errors") or not (response.get("data") or {}).get("user"):
        raise RuntimeError(f"GitHub API returned an error: {json.dumps(response.get('errors') or response)[:500]}")
    return response


def write_atomically(out_dir: Path, files: dict[str, object]) -> None:
    """Write every file or none: all go to temporary names first, then are renamed into place."""
    out_dir.mkdir(parents=True, exist_ok=True)
    staged: list[tuple[Path, Path]] = []
    try:
        for name, payload in files.items():
            tmp = out_dir / f".{name}.tmp"
            tmp.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
            staged.append((tmp, out_dir / name))
        for tmp, final in staged:
            os.replace(tmp, final)
    finally:
        for tmp, _ in staged:
            tmp.unlink(missing_ok=True)


def ingest_github(out_dir: Path, *, login: str, token: str, now: datetime, window_days: int = 28,
                  post: Post | None = None) -> None:
    post = post or http_post(token)
    calendar = _checked(post(CALENDAR_QUERY, {"login": login}))
    variables = {
        "login": login,
        "since": iso(now - timedelta(days=window_days)),
        "authorId": calendar["data"]["user"]["id"],
        "cursor": None,
    }
    pages = []
    while True:
        page = _checked(post(REPOS_QUERY, dict(variables)))
        pages.append(page)
        info = page["data"]["user"]["repositories"]["pageInfo"]
        if not info["hasNextPage"]:
            break
        variables["cursor"] = info["endCursor"]
    write_atomically(out_dir, {
        "contributions.json": calendar,
        "repos.json": pages,
        "_meta.json": {"fetched_at": iso(now), "login": login, "window_days": window_days},
    })
