from __future__ import annotations

import hashlib
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def capture_repository(project_path: Path) -> dict[str, Any]:
    """Capture inspectable Git and working-tree evidence without changing the repo."""
    root = project_path.expanduser().resolve()
    branch = _git(root, "branch", "--show-current")
    commit = _git(root, "rev-parse", "HEAD")
    changes: list[dict[str, str]] = []
    status = _git(root, "status", "--porcelain=v1", "--untracked-files=all")
    for line in status.splitlines():
        if len(line) < 4:
            continue
        code, raw_path = line[:2], line[3:]
        path = raw_path.split(" -> ", 1)[-1].strip('"')
        change_type = _change_type(code)
        changes.append(
            {
                "file_path": path,
                "change_type": change_type,
                "before_hash": _head_hash(root, path) if change_type != "added" else "",
                "after_hash": _file_hash(root / path) if change_type != "deleted" else "",
                "status": "working_tree",
            }
        )
    return {
        "event_type": "repository_observed",
        "event_timestamp": datetime.now(timezone.utc).isoformat(),
        "branch_name": branch,
        "commit_sha": commit,
        "metadata": {"dirty_files": len(changes), "clean": not changes},
        "changes": changes,
    }


def _git(root: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", *args], cwd=root, text=True, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=4, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def _head_hash(root: Path, path: str) -> str:
    try:
        result = subprocess.run(
            ["git", "show", f"HEAD:{path}"], cwd=root, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=4, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return hashlib.sha256(result.stdout).hexdigest() if result.returncode == 0 else ""


def _file_hash(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except (OSError, ValueError):
        return ""


def _change_type(code: str) -> str:
    if "?" in code or "A" in code:
        return "added"
    if "D" in code:
        return "deleted"
    if "R" in code:
        return "renamed"
    return "modified"
