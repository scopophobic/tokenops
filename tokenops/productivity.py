from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any


def productivity_estimate(
    summary: dict[str, Any],
    token_usage: dict[str, Any],
    intents: list[dict[str, Any]],
    *,
    project_path: Path | None = None,
    quality: dict[str, Any] | None = None,
) -> dict[str, Any]:
    observed = token_usage.get("observed") or {}
    scored = token_usage.get("scored") or {}
    git = git_signals(project_path) if project_path else empty_git_signals()
    quality_data = quality or {"checks": 0, "passed": 0, "failed": 0, "latest": []}

    nodes_shipped = int(summary.get("nodes_shipped") or 0)
    average_score = float(summary.get("average_score") or 0)
    scored_sessions = int(summary.get("scored_sessions") or 0)
    observed_sessions = int(observed.get("sessions") or 0)
    proven_sessions = int(scored.get("proven_sessions") or scored_sessions)

    components = {
        "output": min(100, nodes_shipped * 4),
        "ai_efficiency": max(0, min(100, average_score)),
        "task_evidence": min(100, proven_sessions * 25),
        "quality_signal": _quality_signal(git, quality_data),
        "data_coverage": _coverage_score(proven_sessions, observed_sessions),
    }
    weights = {
        "output": 0.35,
        "ai_efficiency": 0.25,
        "task_evidence": 0.20,
        "quality_signal": 0.10,
        "data_coverage": 0.10,
    }
    score = round(sum(components[key] * weights[key] for key in weights))
    return {
        "score": score,
        "confidence": _confidence(proven_sessions, observed_sessions, nodes_shipped),
        "components": components,
        "weights": weights,
        "git": git,
        "quality": quality_data,
        "notes": _notes(summary, token_usage, git, quality_data),
    }


def git_signals(project_path: Path) -> dict[str, Any]:
    files = _git_changed_files(project_path)
    numstat = _git_numstat(project_path)
    return {
        "available": bool(files) or _is_git_repo(project_path),
        "changed_files": len(files),
        "source_files": sum(_is_source_file(path) for path in files),
        "test_files": sum(_is_test_file(path) for path in files),
        "doc_files": sum(_is_doc_file(path) for path in files),
        "config_files": sum(_is_config_file(path) for path in files),
        "insertions": numstat["insertions"],
        "deletions": numstat["deletions"],
        "commits_last_7_days": _git_commit_count(project_path, "7 days ago"),
    }


def empty_git_signals() -> dict[str, Any]:
    return {
        "available": False,
        "changed_files": 0,
        "source_files": 0,
        "test_files": 0,
        "doc_files": 0,
        "config_files": 0,
        "insertions": 0,
        "deletions": 0,
        "commits_last_7_days": 0,
    }


def _coverage_score(proven_sessions: int, observed_sessions: int) -> int:
    if observed_sessions <= 0:
        return 0
    return round((proven_sessions / observed_sessions) * 100)


def _quality_signal(git: dict[str, Any], quality: dict[str, Any]) -> int:
    latest = quality.get("latest") or []
    if latest:
        latest_statuses = [str(row.get("status") or "") for row in latest[:3]]
        if latest_statuses and all(status == "passed" for status in latest_statuses):
            return 95
        if any(status == "passed" for status in latest_statuses):
            return 65
        return 25
    if int(git.get("test_files") or 0) > 0:
        return 80
    if int(git.get("source_files") or 0) > 0 and int(git.get("doc_files") or 0) > 0:
        return 55
    if int(git.get("source_files") or 0) > 0:
        return 40
    return 20


def _confidence(proven_sessions: int, observed_sessions: int, nodes_shipped: int) -> str:
    if proven_sessions >= 20 and nodes_shipped >= 50:
        return "high"
    if proven_sessions >= 5 and nodes_shipped >= 10:
        return "medium"
    if proven_sessions > 0 and observed_sessions > 0:
        return "low"
    return "none"


def _notes(
    summary: dict[str, Any],
    token_usage: dict[str, Any],
    git: dict[str, Any],
    quality: dict[str, Any],
) -> list[str]:
    scored = token_usage.get("scored") or {}
    notes: list[str] = []
    ignored_sessions = int(scored.get("ignored_sessions") or summary.get("ignored_sessions") or 0)
    if ignored_sessions:
        notes.append(f"{ignored_sessions} zero-node session(s) are excluded from efficiency until graph attribution exists.")
    if int(quality.get("checks") or 0) <= 0 and int(git.get("test_files") or 0) <= 0:
        notes.append("No changed test files detected, so quality confidence is limited.")
    if int(quality.get("failed") or 0) > 0:
        notes.append("Some recorded quality checks failed.")
    notes.append("This is an estimate, not a performance review metric.")
    return notes


def _git_changed_files(project_path: Path) -> list[str]:
    try:
        result = subprocess.run(
            ["git", "diff", "--name-only", "HEAD"],
            cwd=project_path,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if result.returncode != 0:
        return []
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def _git_numstat(project_path: Path) -> dict[str, int]:
    try:
        result = subprocess.run(
            ["git", "diff", "--numstat", "HEAD"],
            cwd=project_path,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {"insertions": 0, "deletions": 0}
    insertions = 0
    deletions = 0
    for line in result.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
            insertions += int(parts[0])
            deletions += int(parts[1])
    return {"insertions": insertions, "deletions": deletions}


def _git_commit_count(project_path: Path, since: str) -> int:
    try:
        result = subprocess.run(
            ["git", "rev-list", "--count", f"--since={since}", "HEAD"],
            cwd=project_path,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return 0
    if result.returncode != 0 or not result.stdout.strip().isdigit():
        return 0
    return int(result.stdout.strip())


def _is_git_repo(project_path: Path) -> bool:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=project_path,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and result.stdout.strip() == "true"


def _is_source_file(path: str) -> bool:
    return Path(path).suffix.lower() in {".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".java", ".rb", ".php"}


def _is_test_file(path: str) -> bool:
    lowered = path.lower()
    return "test" in Path(lowered).name or "/tests/" in lowered or lowered.startswith("tests/")


def _is_doc_file(path: str) -> bool:
    return Path(path).suffix.lower() in {".md", ".mdx", ".rst"}


def _is_config_file(path: str) -> bool:
    return Path(path).suffix.lower() in {".toml", ".yaml", ".yml", ".json", ".ini"}
