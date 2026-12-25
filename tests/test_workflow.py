"""The workflow's access rules: only a job that runs no project or third-party code may write to the repo."""

import re
from pathlib import Path

import pytest
import yaml

WORKFLOW = Path(__file__).parent.parent / ".github" / "workflows" / "profile-pipeline.yml"


@pytest.fixture(scope="module")
def workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def can_write(job: dict) -> bool:
    return (job.get("permissions") or {}).get("contents") == "write"


def test_the_default_token_is_read_only(workflow):
    assert workflow["permissions"] == {"contents": "read"}


def test_only_the_publish_job_can_write_and_it_runs_no_project_code(workflow):
    jobs = workflow["jobs"]
    assert [name for name, job in jobs.items() if can_write(job)] == ["publish"]
    publish = jobs["publish"]
    assert publish["needs"] == "build"
    assert "pull_request" in publish["if"]
    for step in publish["steps"]:
        assert step.get("uses", "actions/").startswith("actions/"), step
        assert not re.search(r"\b(uv|npx|npm|node|python|pip)\b", step.get("run", "")), step


def test_the_build_job_hands_the_page_over_as_an_artifact(workflow):
    steps = workflow["jobs"]["build"]["steps"]
    uploads = [step for step in steps if step.get("uses", "").startswith("actions/upload-artifact@")]
    assert len(uploads) == 1
    assert {"README.md", "assets/", "data/"} <= set(uploads[0]["with"]["path"].split())
    checkout = next(step for step in steps if step.get("uses", "").startswith("actions/checkout@"))
    assert checkout["with"]["persist-credentials"] is False


def test_it_runs_daily_and_the_snake_step_may_fail(workflow):
    triggers = workflow[True]  # YAML reads the bare key `on` as a boolean
    assert triggers["schedule"] == [{"cron": "30 4 * * *"}]
    snake = next(step for step in workflow["jobs"]["build"]["steps"] if "snk" in step.get("uses", ""))
    assert snake["continue-on-error"] is True
