from __future__ import annotations

import math
from pathlib import PurePath
from typing import Any


def score_session(
    session: dict[str, Any],
    weighted_delta: int,
    recent_sessions: list[dict[str, Any]],
    *,
    changed_node_count: int | None = None,
    attribution: str | None = None,
) -> dict[str, Any]:
    total_tokens = max(int(session.get("total_tokens") or 0), 1)
    churn, confidence = semantic_churn(session, recent_sessions)
    output_evidence = _output_evidence(weighted_delta)
    raw_efficiency = output_evidence / total_tokens
    quality_proxy = _quality_proxy(session)
    relevance = _relevance_multiplier(session, attribution)
    maintainability = _maintainability_multiplier(weighted_delta, changed_node_count, churn)
    token_pressure = _token_pressure_multiplier(total_tokens)
    adjusted = raw_efficiency * quality_proxy * relevance * maintainability * token_pressure
    score = min(100, round(adjusted * 100000))
    evidence_coverage = _evidence_coverage(session, weighted_delta, attribution)
    return {
        "session_row_id": session["id"],
        "weighted_delta": weighted_delta,
        "semantic_churn": churn,
        "total_tokens": total_tokens,
        "raw_efficiency": raw_efficiency,
        "score": score,
        "confidence": _score_confidence(confidence, quality_proxy, relevance, maintainability),
        "attribution": attribution or "none",
        "evidence_coverage": evidence_coverage,
        "quality_multiplier": quality_proxy,
        "relevance_multiplier": relevance,
        "maintainability_multiplier": maintainability,
        "token_pressure_multiplier": token_pressure,
    }


def _evidence_coverage(session: dict[str, Any], weighted_delta: int, attribution: str | None) -> int:
    """How much direct evidence supports this score; separate from performance."""
    points = 0
    if int(session.get("total_tokens") or 0) > 0:
        points += 25
    if session.get("input_tokens") or session.get("output_tokens"):
        points += 15
    if session.get("cwd"):
        points += 15
    if session.get("referenced_files"):
        points += 15
    if weighted_delta > 0:
        points += 15
    if attribution == "matched":
        points += 15
    elif attribution == "fallback":
        points += 5
    return min(100, points)


def assign_weighted_deltas(sessions: list[dict[str, Any]], new_nodes: list[dict[str, Any]]) -> dict[int, int]:
    return {session_id: stats["weight"] for session_id, stats in assign_change_stats(sessions, new_nodes).items()}


def assign_change_stats(sessions: list[dict[str, Any]], changed_nodes: list[dict[str, Any]]) -> dict[int, dict[str, int]]:
    stats = {int(session["id"]): {"weight": 0, "count": 0, "matched": 0, "fallback": 0} for session in sessions}
    if not sessions:
        return stats

    fallback_id = int(sessions[-1]["id"])
    for node in changed_nodes:
        matched_id = _best_session_for_node(sessions, node)
        target_id = matched_id or fallback_id
        stats.setdefault(target_id, {"weight": 0, "count": 0, "matched": 0, "fallback": 0})
        stats[target_id]["weight"] += int(node.get("weight") or 0)
        stats[target_id]["count"] += 1
        stats[target_id]["matched" if matched_id else "fallback"] += 1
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


def _output_evidence(weighted_delta: int) -> float:
    """Capped, diminishing output evidence. Bigger code is not automatically better."""
    delta = max(0, int(weighted_delta or 0))
    if delta <= 8:
        return float(delta)
    return 8.0 + math.sqrt(delta - 8)


def _quality_proxy(session: dict[str, Any]) -> float:
    files = [str(file).lower() for file in session.get("referenced_files") or []]
    text = str(session.get("prompt_text") or "").lower()
    if any(_is_test_path(file) for file in files) or any(word in text for word in ("test", "tests", "lint", "typecheck")):
        return 1.08
    if any(_is_doc_path(file) for file in files):
        return 0.92
    return 1.0


def _relevance_multiplier(session: dict[str, Any], attribution: str | None) -> float:
    if attribution == "matched":
        return 1.0
    if attribution == "fallback":
        return 0.72
    if session.get("referenced_files") or _scope(session):
        return 0.92
    return 0.82


def _maintainability_multiplier(weighted_delta: int, changed_node_count: int | None, churn: int) -> float:
    multiplier = 1 / (1 + max(0, churn))
    nodes = int(changed_node_count or 0)
    delta = int(weighted_delta or 0)
    if nodes > 40 or delta > 80:
        multiplier *= 0.65
    elif nodes > 20 or delta > 40:
        multiplier *= 0.78
    elif nodes > 10 or delta > 24:
        multiplier *= 0.9
    return multiplier


def _token_pressure_multiplier(total_tokens: int) -> float:
    if total_tokens > 250_000:
        return 0.72
    if total_tokens > 100_000:
        return 0.84
    if total_tokens > 50_000:
        return 0.92
    return 1.0


def _score_confidence(base: str, quality_proxy: float, relevance: float, maintainability: float) -> str:
    levels = {"none": 0, "low": 1, "medium": 2, "high": 3}
    value = levels.get(base, 1)
    if quality_proxy >= 1.05 and relevance >= 0.92:
        value += 1
    if relevance < 0.9 or maintainability < 0.75:
        value -= 1
    labels = {0: "none", 1: "low", 2: "medium", 3: "high"}
    return labels[max(0, min(3, value))]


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


def _is_test_path(path: str) -> bool:
    lowered = path.lower()
    return "test" in PurePath(lowered).name or "/tests/" in lowered or lowered.startswith("tests/")


def _is_doc_path(path: str) -> bool:
    return PurePath(path.lower()).suffix in {".md", ".mdx", ".rst"}


def _scope(session: dict[str, Any]) -> str:
    files = session.get("referenced_files") or []
    if files:
        return str(files[0])
    text = session.get("prompt_text") or ""
    for token in text.replace("`", " ").replace(",", " ").split():
        if "/" in token or token.endswith((".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs")):
            return token.strip(":.")
    return ""
