"""The git commit an evaluation ran on, and how it relates to the commit the API runs now
(US-07-H, T-90; 03_documents/05 API Contract.md, section 18, freshness).

The command stores describe()'s commit and dirty flag with each run (app/eval/run.py). The API
reads its own describe() once, when it starts (app/routers/evaluation.py), and freshness()
compares the two for every run it returns. So the API names the commit it started on, and is
restarted after a pull (README, "Evaluation").

What a reader must know:
- git runs as a subprocess. Without git on the PATH, outside a repository, or for a commit the
  repository does not have, the answer is "unknown" rather than an error: a deployment without
  .git shows its runs with freshness unknown, as the contract allows.
- Only git's standard output is read: on a Mac, git can print xcrun warnings on standard error.
- The status check passes --no-optional-locks, so that the API's check never takes
  .git/index.lock while a commit or a script runs in the same checkout.
"""

import re
import subprocess
from functools import cache
from pathlib import Path
from typing import NamedTuple

from app.schemas.evaluation import Freshness

# What `git rev-parse HEAD` prints for a commit: its full hash.
FULL_HASH = re.compile(r"[0-9a-f]{40}")


class GitState(NamedTuple):
    """A checkout's commit (the full hash; None when unknown) and whether its working tree had
    uncommitted changes."""

    commit: str | None
    dirty: bool


def run_git(repo_root: Path, *args: str) -> subprocess.CompletedProcess[str] | None:
    """`git -C repo_root args`, its output captured as text; None when git cannot be started
    (it is not on the PATH). A failing git command is returned with its exit code, not raised."""
    try:
        return subprocess.run(
            ["git", "-C", str(repo_root), *args], capture_output=True, text=True, check=False
        )
    except OSError:
        return None


def describe(repo_root: Path) -> GitState:
    """The commit checked out in `repo_root`, and whether its working tree has uncommitted
    changes: a changed, staged or untracked file counts, an ignored one does not.
    GitState(None, False) outside a repository or without git.
    """
    head = run_git(repo_root, "rev-parse", "HEAD")
    if head is None or head.returncode != 0 or not FULL_HASH.fullmatch(head.stdout.strip()):
        return GitState(None, False)
    status = run_git(repo_root, "--no-optional-locks", "status", "--porcelain")
    dirty = status is not None and status.stdout.strip() != ""
    return GitState(head.stdout.strip(), dirty)


@cache
def ancestry(repo_root: Path, old: str, new: str) -> tuple[str, int | None]:
    """How commit `old` relates to commit `new`: ("behind", n) when `old` is an ancestor of
    `new`, n being every commit reachable from `new` and not from `old` (a merged branch's
    commits included: that is what "n commits later" means here); ("different_history", None)
    when it is not an ancestor; ("unknown", None) when git cannot tell (a commit the repository
    does not have, or no git). Cached: how two commits relate never changes, and the list asks
    again for every run of the same commit.
    """
    check = run_git(repo_root, "merge-base", "--is-ancestor", old, new)
    if check is None:
        return ("unknown", None)
    if check.returncode == 1:  # git's answer "not an ancestor"; 128 is an error
        return ("different_history", None)
    if check.returncode != 0:
        return ("unknown", None)
    count = run_git(repo_root, "rev-list", "--count", f"{old}..{new}")
    if count is None or count.returncode != 0:
        return ("unknown", None)
    return ("behind", int(count.stdout.strip()))


def freshness(
    run_commit: str | None, run_dirty: bool, current: GitState, repo_root: Path
) -> Freshness:
    """How a run's commit relates to the API's own (`current`), in the contract's order: unknown
    when either commit is; dirty when either tree had uncommitted changes, since a dirty tree
    cannot claim an exact commit; up to date for the same commit; else what ancestry() finds.
    """
    if run_commit is None or current.commit is None:
        return Freshness(status="unknown", commits_behind=None)
    if run_dirty or current.dirty:
        return Freshness(status="dirty", commits_behind=None)
    if run_commit == current.commit:
        return Freshness(status="up_to_date", commits_behind=0)
    # Looked up in this module when called, so that a test can replace ancestry.
    status, behind = ancestry(repo_root, run_commit, current.commit)
    return Freshness(status=status, commits_behind=behind)
