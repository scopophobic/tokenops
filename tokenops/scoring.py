from __future__ import annotations

from pathlib import PurePath
from typing import Any


def score_session(session: dict[str, Any], weighted_delta: int, recent_sessions: list[dict[str, Any]]) -> dict[str, Any]:
    total_tokens = max(int(session.get("total_tokens") or 0), 1)
    churn, confidence = semantic_churn(session, recent_sessions)
    raw_efficiency = weighted_delta / total_tokens
    adjusted = raw_efficiency * (1 / (1 + churn))
    score = min(100, round(adjusted * 100000))
    return {
        "session_row_id": session["id"],
        "weighted_delta": weighted_delta,
        "semantic_churn": churn,
        "total_tokens": total_tokens,
        "raw_efficiency": raw_efficiency,
        "score": score,
        "confidence": confidence,
    }


def assign_weighted_deltas(sessions: list[dict[str, Any]], new_nodes: list[dict[str, Any]]) -> dict[int, int]:
    return {session_id: stats["weight"] for session_id, stats in assign_change_stats(sessions, new_nodes).items()}


def assign_change_stats(sessions: list[dict[str, Any]], changed_nodes: list[dict[str, Any]]) -> dict[int, dict[str, int]]:
    stats = {int(session["id"]): {"weight": 0, "count": 0} for session in sessions}
    if not sessions:
        return stats

    fallback_id = int(sessions[-1]["id"])
    for node in changed_nodes:
        target_id = _best_session_for_node(sessions, node) or fallback_id
        stats.setdefault(target_id, {"weight": 0, "count": 0})
        stats[target_id]["weight"] += int(node.get("weight") or 0)
        stats[target_id]["count"] += 1
    return stats


def semantic_churn(session: dict[str, Any], recent_sessions: list[dict[str, Any]]) -> tuple[int, str]:
    scope = _scope(session)
    if not scope:
        return 0, "low"
    churn = 0
    for prior in reversed(recent_sessions[-8:]):
        if prior.get("id") == session.get("id"):
            continue
        prior_scope = _scope(prior)
        if prior_scope == scope:
            churn += 1
        elif prior_scope:
            break
    return churn, "medium" if ":" in scope else "low"


def _best_session_for_node(sessions: list[dict[str, Any]], node: dict[str, Any]) -> int | None:
    best_id: int | None = None
    best_score = 0
    for session in reversed(sessions):
        score = _node_session_match_score(session, node)
        if score > best_score:
            best_score = score
            best_id = int(session["id"])
    return best_id


def _node_session_match_score(session: dict[str, Any], node: dict[str, Any]) -> int:
    score = 0
    node_file = str(node.get("file_path") or "")
    node_name = str(node.get("name") or "").lower()
    files = [str(file) for file in session.get("referenced_files") or []]
    text = str(session.get("prompt_text") or "").lower()

    if any(_same_or_nested_path(file, node_file) for file in files):
        score += 4
    if node_file and (node_file.lower() in text or PurePath(node_file).name.lower() in text):
        score += 2
    if node_name and node_name in text:
        score += 1
    return score


def _same_or_nested_path(candidate: str, target: str) -> bool:
    if not candidate or not target:
        return False
    left = candidate.replace("\\", "/").lower().strip()
    right = target.replace("\\", "/").lower().strip()
    if left == right:
        return True
    if left.endswith(f"/{right}") or right.endswith(f"/{left}"):
        return True
    return PurePath(left).name == PurePath(right).name


def _scope(session: dict[str, Any]) -> str:
    files = session.get("referenced_files") or []
    if files:
        return str(files[0])
    text = session.get("prompt_text") or ""
    for token in text.replace("`", " ").replace(",", " ").split():
        if "/" in token or token.endswith((".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs")):
            return token.strip(":.")
    return ""
