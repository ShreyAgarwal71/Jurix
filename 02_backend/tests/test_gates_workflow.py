"""T-91's "the workflow file validated" (US-07-H): .github/workflows/gates.yml, the checks every
pull request and every push to main must pass (T-89), read as YAML and checked for its triggers,
its two jobs and a step of its own for each gate.

PyYAML is not a dependency of the project: it comes with uvicorn[standard], so it is in the venv
and in CI's locked sync (uv sync --locked) without one being added for this test.
"""

import yaml

from app.core.config import REPO_ROOT

WORKFLOW = REPO_ROOT / ".github" / "workflows" / "gates.yml"


def load_workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def step_names(job: dict) -> set[str]:
    """The names of a job's steps; the checkout and setup steps have none, only `uses`."""
    return {step["name"] for step in job["steps"] if "name" in step}


def test_the_workflow_runs_on_every_pull_request_and_every_push_to_main():
    # YAML 1.1, which PyYAML reads, takes the key `on` for the boolean true.
    triggers = load_workflow()[True]

    assert "pull_request" in triggers
    assert triggers["push"] == {"branches": ["main"]}


def test_the_two_jobs_keep_the_names_the_branch_rule_requires():
    jobs = load_workflow()["jobs"]

    assert jobs["backend"]["name"] == "Backend gates"
    assert jobs["frontend"]["name"] == "Frontend gates"


def test_each_gate_is_a_step_of_its_own():
    jobs = load_workflow()["jobs"]

    assert {"ruff check", "ruff format", "pytest"} <= step_names(jobs["backend"])
    assert {"next build", "tsc", "eslint", "vitest"} <= step_names(jobs["frontend"])
