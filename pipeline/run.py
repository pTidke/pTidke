"""Run the whole pipeline: ingest, transform, snake, render, publish.

    python -m pipeline.run                       a live run (needs GITHUB_TOKEN)
    python -m pipeline.run --offline DIR         rebuild from bronze files already on disk

Everything is written to build/stage first. README.md, assets/ and data/ are
only replaced after dbt's tests and the renderer's checks have all passed, so a
failed run leaves the published page exactly as it was.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from . import snake
from .ingest_github import ingest_github, iso
from .ingest_portfolio import ingest_portfolio
from .render.build import ASSET_BUDGET, RenderError, build_all, load_gold
from .render.canvas import LayoutError
from .render.text import MissingGlyph
from .transform import export_csv, failure_summary, read_lineage, read_run_info, run_dbt, warnings

REPO_ROOT = Path(__file__).resolve().parent.parent
PORTFOLIO_REPO = "https://github.com/pTidke/portfolio-pnt.git"
DEFAULT_LOGIN = "pTidke"
HISTORY = Path("data") / "gold" / "run_history.csv"
HISTORY_HEADER = "run_number,run_at,duration_s,tests_passed,portfolio_sha\n"
PUBLISHED_FOLDERS = ("assets", "data/bronze", "data/silver", "data/gold")


class Stop(Exception):
    """The run cannot go on; the message says why. Nothing has been published."""


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m pipeline.run", description=__doc__.splitlines()[0])
    parser.add_argument("--offline", metavar="BRONZE_DIR", type=Path,
                        help="skip the ingest and build from this bronze folder")
    parser.add_argument("--root", type=Path, default=REPO_ROOT, help="where README.md, assets/ and data/ live")
    parser.add_argument("--now", help="ISO time to use instead of the clock")
    parser.add_argument("--login", default=os.environ.get("GITHUB_REPOSITORY_OWNER") or DEFAULT_LOGIN)
    parser.add_argument("--portfolio-repo", default=PORTFOLIO_REPO)
    parser.add_argument("--snake-raw", metavar="SVG", type=Path,
                        help="the snake generator's file; if missing or broken the published snake is kept")
    parser.add_argument("--skip-snake", action="store_true", help="do not look for a new snake")
    return parser.parse_args(argv)


def _say(message: str) -> None:
    print(message, flush=True)


def _warn(message: str) -> None:
    """Something worth a look that does not stop the run. On GitHub it shows as a warning on the run page."""
    print(f"::warning::{message}" if os.environ.get("GITHUB_ACTIONS") else f"warning: {message}", flush=True)


def _preflight(args: argparse.Namespace) -> None:
    """Stop before anything is written when the run cannot possibly work."""
    if args.offline:
        if not args.offline.is_dir():
            raise Stop(f"bronze folder not found: {args.offline}")
    elif not os.environ.get("GITHUB_TOKEN"):
        raise Stop("GITHUB_TOKEN is not set. A live run needs it to read the GitHub API; "
                   "use --offline BRONZE_DIR to rebuild from files.")


def _ingest(args: argparse.Namespace, bronze: Path, now: datetime) -> None:
    if args.offline:
        shutil.copytree(args.offline, bronze)
        _say(f"ingest    skipped, using {args.offline}")
        return
    try:
        ingest_github(bronze / "github", login=args.login, token=os.environ["GITHUB_TOKEN"], now=now)
        ingest_portfolio(bronze / "portfolio", repo_url=args.portfolio_repo, now=now)
    except RuntimeError as error:
        raise Stop(f"ingest failed: {error}") from error
    _say("ingest    github and portfolio fetched")


def _portfolio_sha(bronze: Path) -> str:
    try:
        return json.loads((bronze / "portfolio" / "_meta.json").read_text(encoding="utf-8"))["commit_sha"]
    except (OSError, ValueError, KeyError):
        return "unknown"


def _publish(stage: Path, root: Path, history_row: str) -> None:
    """Swap the staged output into place. Called only after every check has passed.

    The run history is completed inside the stage first, so it travels with the
    data. Each folder is then swapped by renaming: the old one moves aside and the
    new one takes its name. Nothing is ever copied into a folder that is still
    there, and a folder that cannot be moved raises instead of being half replaced.
    """
    history = root / HISTORY
    earlier = history.read_text(encoding="utf-8") if history.exists() else HISTORY_HEADER
    (stage / HISTORY).write_text(earlier + history_row, encoding="utf-8")

    retired = stage.parent / "retired"
    shutil.rmtree(retired, ignore_errors=True)
    for folder in PUBLISHED_FOLDERS:
        target, aside = root / folder, retired / folder
        if target.exists():
            aside.parent.mkdir(parents=True, exist_ok=True)
            os.replace(target, aside)
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(stage / folder, target)
    os.replace(stage / "README.md", root / "README.md")
    shutil.rmtree(retired, ignore_errors=True)


def _run(args: argparse.Namespace) -> None:
    started = time.monotonic()
    now = (datetime.fromisoformat(args.now.replace("Z", "+00:00")) if args.now
           else datetime.now(timezone.utc)).astimezone(timezone.utc).replace(microsecond=0)
    root = args.root.resolve()
    work = root / "build"
    stage = work / "stage"
    _preflight(args)
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True)

    bronze = stage / "data" / "bronze"
    _ingest(args, bronze, now)

    ok, results = run_dbt(bronze, now=now, build_dir=work / "dbt")
    if not ok:
        raise Stop("dbt build failed, nothing was published:\n" + failure_summary(results))
    export_csv(work / "dbt", stage / "data" / "silver", stage / "data" / "gold")
    run = read_run_info(work / "dbt", run_number=os.environ.get("GITHUB_RUN_NUMBER") or "local", run_at=now,
                        portfolio_sha=_portfolio_sha(bronze))
    _say(f"transform PASS={run.passed} WARN={run.warned} ERROR={run.errored} ({run.tests_passed} tests)")
    for line in warnings(results):
        _warn(line)

    wanted = bool(args.snake_raw) and not args.skip_snake
    fresh = snake.load_raw(args.snake_raw) if wanted else None
    published = root / "assets" / "snake.svg"
    previous = published.read_text(encoding="utf-8") if published.exists() else None

    try:
        built = build_all(load_gold(stage / "data" / "gold"), run, read_lineage(work / "dbt"), fresh, stage,
                          previous_snake=previous)
    except (RenderError, LayoutError, MissingGlyph, KeyError, IndexError, ValueError) as error:
        raise Stop(f"render failed, nothing was published: {type(error).__name__}: {error}") from error
    _say("snake     " + {"new": "new animation", "kept": "keeping the published one", "none": "none"}[built.snake])
    if built.snake_problem:
        _warn(f"the new snake could not be framed ({built.snake_problem}); the page goes out without it")
    elif wanted and fresh is None:
        _warn(f"no usable snake at {args.snake_raw}; the page goes out without a new one")
    _say(f"render    {len(list((stage / 'assets').iterdir()))} images, {built.weight / 1000:.0f} KB")
    if built.weight > ASSET_BUDGET:
        _warn(f"assets/ weighs {built.weight / 1000:.0f} KB, over the {ASSET_BUDGET // 1000} KB budget")

    duration = time.monotonic() - started
    try:
        _publish(stage, root, f"{run.run_number},{iso(now)},{duration:.1f},{run.tests_passed},{run.portfolio_sha}\n")
    except OSError as error:
        raise Stop(f"publish failed part-way: {error}. README.md, assets/ and data/ in {root} may not belong "
                   "together: put them back from git before the next run.") from error
    _say(f"publish   README.md, assets/ and data/ updated in {root}")

    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as handle:
            handle.write(f"tests_passed={run.tests_passed}\n")


def main(argv: list[str] | None = None) -> int:
    try:
        _run(_arguments(argv))
    except Stop as stop:
        print(str(stop), file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
