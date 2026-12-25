"""Ingest: the portfolio repo's content file to bronze.

The portfolio keeps every visible string in one TypeScript file. This stage
checks out that file, loads it with a small Node script and writes the exported
objects as JSON, with the commit they came from.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

from .ingest_github import iso, write_atomically

SCRIPT = Path(__file__).resolve().parent / "dump_portfolio.mts"
TSX = "tsx@4.23.16"


_CREDENTIAL = re.compile(r"TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|PRIVATE_KEY|API_KEY|ACCESS_KEY", re.IGNORECASE)


def child_env() -> dict[str, str]:
    """The environment for git and for the portfolio's own code, without anything that looks like a credential.

    The content file is TypeScript from another repo, run by a package fetched from
    npm. Neither gets to read the token this pipeline was started with.
    """
    return {name: value for name, value in os.environ.items()
            if not _CREDENTIAL.search(name) and not name.startswith("ACTIONS_") and name != "SSH_AUTH_SOCK"}


def _run(command: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True, timeout=180, env=child_env(), **kwargs)


def dump_portfolio(data_ts: Path) -> dict:
    result = _run(["npx", "--yes", TSX, str(SCRIPT), str(data_ts)])
    if result.returncode != 0:
        raise RuntimeError(f"could not read the portfolio content file: {result.stderr.strip()[-600:]}")
    return json.loads(result.stdout)


def _head(checkout: Path) -> str:
    result = _run(["git", "-C", str(checkout), "rev-parse", "HEAD"])
    inside = _run(["git", "-C", str(checkout), "rev-parse", "--show-toplevel"])
    is_own_repo = inside.returncode == 0 and Path(inside.stdout.strip()).resolve() == checkout.resolve()
    return result.stdout.strip() if result.returncode == 0 and is_own_repo else "local"


def _sparse_clone(repo_url: str, target: Path) -> None:
    for command in (
        ["git", "clone", "--quiet", "--depth", "1", "--filter=blob:none", "--sparse", repo_url, str(target)],
        ["git", "-C", str(target), "sparse-checkout", "set", "lib"],
    ):
        result = _run(command)
        if result.returncode != 0:
            raise RuntimeError(f"could not fetch the portfolio repo: {result.stderr.strip()[-600:]}")


def ingest_portfolio(out_dir: Path, *, repo_url: str, now: datetime, checkout: Path | None = None) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        if checkout is None:
            checkout = Path(tmp) / "portfolio"
            _sparse_clone(repo_url, checkout)
        content = dump_portfolio(checkout / "lib" / "data.ts")
        sha = _head(checkout)
    write_atomically(out_dir, {
        "content.json": content,
        "_meta.json": {"fetched_at": iso(now), "repo": repo_url, "commit_sha": sha},
    })
