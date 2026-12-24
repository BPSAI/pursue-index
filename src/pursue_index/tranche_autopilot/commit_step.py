"""The commit step's work: collect paths, refuse strays, commit.

``steps.commit`` wraps this in the step's record keeping and turns a
:class:`GitError` into the step's failure.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pursue_index.tranche_autopilot.child_env import git_env
from pursue_index.tranche_autopilot.gitops import (
    GitError,
    changed_paths,
    commit_paths,
    untracked_paths,
)
from pursue_index.tranche_autopilot.result import commit_message
from pursue_index.tranche_autopilot.runner import Runner

# A promote of a metadata-only tranche rewrites the manifest and its derived
# payloads. Tracked files may change anywhere under COMMITTABLE_TOP_DIRS; a NEW
# file must sit under NEW_FILE_PREFIXES (data, published site data, generated
# site sources), so build or test byproducts are refused, not committed.
COMMITTABLE_TOP_DIRS = frozenset({"data", "web"})
NEW_FILE_PREFIXES = ("data/", "web/public/", "web/src/")


def commit_changes(runner: Runner, repo_root: Path, env: Mapping[str, str], tranche_sha: str,
                   eligibility: Any) -> tuple[list[str], str]:
    """Commit the run's changed paths; return ``(paths, commit sha)``."""
    genv = git_env(env)
    paths = changed_paths(runner, repo_root, env=genv)
    if not paths:
        raise GitError("promote and ship-ready left no changes to commit")
    stray = [p for p in paths if p.split("/", 1)[0] not in COMMITTABLE_TOP_DIRS]
    stray += [p for p in untracked_paths(runner, repo_root, env=genv)
              if not p.startswith(NEW_FILE_PREFIXES) and p not in stray]
    if stray:
        raise GitError(f"refusing to commit paths outside {sorted(COMMITTABLE_TOP_DIRS)}: "
                       f"{', '.join(stray[:10])}")
    message = commit_message(tranche_sha, eligibility.summary, eligibility.fields_changed)
    return paths, commit_paths(runner, repo_root, paths, message, env=genv)
