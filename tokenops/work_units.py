from __future__ import annotations

from datetime import datetime
from pathlib import PurePath
from typing import Any


def group_sessions(sessions: list[dict[str, Any]], *, branch: str = "", commit: str = "") -> list[dict[str, Any]]:
    """Group sessions only when direct scope/provider evidence connects them."""
    groups: list[list[dict[str, Any]]] = []
    for session in sorted(sessions, key=lambda row: (str(row.get("timestamp") or ""), int(row["id"]))):
        if groups and _connected(groups[-1], session):
            groups[-1].append(session)
        else:
            groups.append([session])
    return [_build(group, branch, commit) for group in groups]


def _connected(group: list[dict[str, Any]], candidate: dict[str, Any]) -> bool:
    previous = group[-1]
    same_provider_session = bool(
        candidate.get("session_id")
        and candidate.get("session_id") == previous.get("session_id")
        and candidate.get("provider") == previous.get("provider")
    )
    overlap = _files(candidate) & set().union(*(_files(row) for row in group))
    same_cwd = bool(candidate.get("cwd") and candidate.get("cwd") == previous.get("cwd"))
    return same_provider_session or bool(overlap) or (same_cwd and _minutes_apart(previous, candidate) <= 30)


def _build(group: list[dict[str, Any]], branch: str, commit: str) -> dict[str, Any]:
    files = sorted(set().union(*(_files(row) for row in group)))
    tokens = sum(int(row.get("total_tokens") or 0) for row in group)
    title = _title(group, files)
    confidence = 0.95 if len({str(row.get("session_id")) for row in group}) == 1 else 0.8 if files else 0.55
    return {
        "generated_title": title,
        "started_at": str(group[0].get("timestamp") or ""),
        "ended_at": str(group[-1].get("timestamp") or ""),
        # A commit is observable delivery evidence. Its absence does not prove
        # that work is still active, so the automatic state stays unknown.
        "status": "completed" if commit else "unknown",
        "grouping_confidence": confidence,
        "branch_name": branch,
        "commit_sha": commit,
        "task_type": str(group[-1].get("task_type") or "other"),
        "outcome": "code_changed" if any(int(row.get("weighted_delta") or 0) > 0 for row in group) else "no_structural_change",
        "session_ids": [int(row["id"]) for row in group],
        "files": files,
        "total_tokens": tokens,
    }


def _title(group: list[dict[str, Any]], files: list[str]) -> str:
    prompt = str(group[-1].get("prompt_text") or "").strip().replace("\n", " ")
    if prompt:
        words = prompt.split()
        return " ".join(words[:9]) + ("…" if len(words) > 9 else "")
    if files:
        return f"Work on {PurePath(files[0]).name}"
    return f"{group[-1].get('provider', 'AI')} coding activity"


def _files(row: dict[str, Any]) -> set[str]:
    return {str(path).replace("\\", "/") for path in row.get("referenced_files") or [] if path}


def _minutes_apart(left: dict[str, Any], right: dict[str, Any]) -> float:
    try:
        a = datetime.fromisoformat(str(left.get("timestamp") or "").replace("Z", "+00:00"))
        b = datetime.fromisoformat(str(right.get("timestamp") or "").replace("Z", "+00:00"))
        return abs((b - a).total_seconds()) / 60
    except ValueError:
        return 10_000
