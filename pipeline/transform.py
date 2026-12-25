"""Transform: bronze to silver and gold with dbt on DuckDB, then export to CSV.

`dbt build` creates the staging views (silver) and marts (gold) and runs every
test. Nothing downstream runs unless it passes. The tables are then written out
as CSV so the data behind the page can be read in the repo.
"""

from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from .ingest_github import iso

PROFILE_DIR = Path(__file__).resolve().parent.parent / "profile"
DATABASE = "profile.duckdb"
TARGET = "dbt_target"

_PASSED = {"success", "pass"}
_WARNED = {"warn"}
_FAILED = {"error", "fail", "runtime error"}


@dataclass(frozen=True)
class RunInfo:
    run_number: str
    run_at: datetime
    passed: int
    warned: int
    errored: int
    tests_passed: int
    elapsed_s: float
    portfolio_sha: str


@dataclass(frozen=True)
class LNode:
    id: str
    layer: str  # source | staging | mart | exposure
    label: str


@dataclass(frozen=True)
class Lineage:
    nodes: tuple[LNode, ...]
    edges: tuple[tuple[str, str], ...]


def _load(build_dir: Path, name: str) -> dict:
    return json.loads((build_dir / TARGET / name).read_text(encoding="utf-8"))


def _digest(build_dir: Path) -> dict:
    """run_results joined with the manifest, so each result knows its model, column and test."""
    run_results, manifest = _load(build_dir, "run_results.json"), _load(build_dir, "manifest.json")
    results = []
    for result in run_results["results"]:
        node = manifest["nodes"].get(result["unique_id"], {})
        is_test = node.get("resource_type") == "test"
        attached = node.get("attached_node") or next(iter(node.get("depends_on", {}).get("nodes", [])), None)
        results.append({
            "unique_id": result["unique_id"],
            "resource_type": node.get("resource_type", result["unique_id"].split(".")[0]),
            "status": result["status"],
            "message": result.get("message"),
            "model": attached.split(".")[-1] if is_test and attached else node.get("name"),
            "column": node.get("column_name"),
            "test": (node.get("test_metadata") or {}).get("name") or node.get("name") if is_test else None,
        })
    return {"results": results, "elapsed_time": run_results.get("elapsed_time", 0.0)}


def run_dbt(bronze_dir: Path, *, now: datetime, build_dir: Path) -> tuple[bool, dict]:
    """Build every model and run every test. Returns (ok, digested results)."""
    build_dir = Path(build_dir).resolve()  # dbt runs from the project folder, so every path is absolute
    build_dir.mkdir(parents=True, exist_ok=True)
    database = build_dir / DATABASE
    for stale in (database, database.with_suffix(".duckdb.wal")):
        stale.unlink(missing_ok=True)
    shutil.rmtree(build_dir / TARGET, ignore_errors=True)

    command = [
        sys.executable, "-c", "from dbt.cli.main import cli; cli()", "build",
        "--project-dir", str(PROFILE_DIR), "--profiles-dir", str(PROFILE_DIR),
        "--target-path", str(build_dir / TARGET), "--log-path", str(build_dir / "dbt_logs"),
        "--vars", json.dumps({"bronze_dir": str(Path(bronze_dir).resolve()), "now": iso(now)}),
        "--no-use-colors",
    ]
    env = {**os.environ, "PROFILE_DUCKDB_PATH": str(database),
           "DBT_SEND_ANONYMOUS_USAGE_STATS": "false", "DO_NOT_TRACK": "1"}
    process = subprocess.run(command, capture_output=True, text=True, env=env, cwd=PROFILE_DIR, timeout=600)
    output = process.stdout + process.stderr
    (build_dir / "dbt_output.log").write_text(output, encoding="utf-8")

    try:
        digest = _digest(build_dir)
    except (OSError, json.JSONDecodeError, KeyError):
        # dbt stopped before it ran anything, for example on a project that does not parse
        return False, {"results": [], "elapsed_time": 0.0, "error": output.strip()[-1500:]}
    failed = any(result["status"] in _FAILED for result in digest["results"])
    if process.returncode != 0 and not failed:
        digest["error"] = output.strip()[-1500:]
    return process.returncode == 0 and not failed, digest


def failure_summary(run_results: dict) -> str:
    """One line per failed node: `model.column: test — message`."""
    lines = []
    for result in run_results.get("results", []):
        if result["status"] not in _FAILED:
            continue
        where = ".".join(part for part in (result["model"], result["column"]) if part)
        what = " — ".join(part for part in (result["test"], result["message"]) if part)
        lines.append(f"{where}: {what}")
    if run_results.get("error"):
        lines.append(run_results["error"])
    return "\n".join(lines)


def read_run_info(build_dir: Path, *, run_number: str, run_at: datetime, portfolio_sha: str) -> RunInfo:
    digest = _digest(build_dir)
    statuses = [(result["status"], result["resource_type"]) for result in digest["results"]]
    return RunInfo(
        run_number=run_number,
        run_at=run_at,
        passed=sum(status in _PASSED for status, _ in statuses),
        warned=sum(status in _WARNED for status, _ in statuses),
        errored=sum(status in _FAILED for status, _ in statuses),
        tests_passed=sum(status == "pass" and kind == "test" for status, kind in statuses),
        elapsed_s=float(digest["elapsed_time"]),
        portfolio_sha=portfolio_sha,
    )


def read_lineage(build_dir: Path) -> Lineage:
    """Sources, models and the README exposure, with the edges between them."""
    manifest = _load(build_dir, "manifest.json")
    nodes: list[LNode] = []
    parents: dict[str, list[str]] = {}
    for uid, source in manifest["sources"].items():
        nodes.append(LNode(uid, "source", f"{source['source_name']}.{source['name']}"))
    for uid, node in manifest["nodes"].items():
        if node["resource_type"] != "model":
            continue
        nodes.append(LNode(uid, "staging" if node["name"].startswith("stg_") else "mart", node["name"]))
        parents[uid] = node["depends_on"]["nodes"]
    for uid, exposure in manifest["exposures"].items():
        nodes.append(LNode(uid, "exposure", exposure["name"]))
        parents[uid] = exposure["depends_on"]["nodes"]
    order = {"source": 0, "staging": 1, "mart": 2, "exposure": 3}
    nodes.sort(key=lambda node: (order[node.layer], node.label))
    known = {node.id for node in nodes}
    edges = sorted((parent, child) for child, deps in parents.items() for parent in deps if parent in known)
    return Lineage(tuple(nodes), tuple(edges))


def _cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%dT%H:%M:%SZ")
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def export_csv(build_dir: Path, silver_dir: Path, gold_dir: Path) -> None:
    """Write staging models to silver and marts to gold, rows in a fixed order."""
    import duckdb

    for folder in (silver_dir, gold_dir):
        folder.mkdir(parents=True, exist_ok=True)
    connection = duckdb.connect(str(build_dir / DATABASE), read_only=True)
    try:
        names = [row[0] for row in connection.execute(
            "select table_name from information_schema.tables where table_schema = 'main' order by table_name"
        ).fetchall()]
        for name in names:
            folder = silver_dir if name.startswith("stg_") else gold_dir if name.startswith("mart_") else None
            if folder is None:
                continue
            cursor = connection.execute(f'select * from "{name}" order by all')
            header = [column[0] for column in cursor.description]
            with open(folder / f"{name}.csv", "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(header)
                writer.writerows([_cell(value) for value in row] for row in cursor.fetchall())
    finally:
        connection.close()
