from __future__ import annotations

from typing import Any


def generate(work_units: list[dict[str, Any]], quality: dict[str, Any]) -> list[dict[str, Any]]:
    """Create recommendations whose evidence is present in the local database."""
    insights: list[dict[str, Any]] = []
    for unit in work_units:
        tokens = int(unit.get("total_tokens") or 0)
        files = unit.get("files") or []
        if tokens >= 50_000 and unit.get("outcome") == "no_structural_change":
            insights.append(_row(unit, "high_tokens_no_change", "High-context work produced no structural change", f"{tokens:,} tokens across {unit.get('session_count', 0)} session(s); no changed code node was attributed.", "Large context without an observed code outcome can signal exploration, blocked work, or missing evidence.", "Split exploration from implementation and record a validation or commit when the outcome is ready.", "high"))
        if len(files) >= 12:
            insights.append(_row(unit, "broad_scope", "This work unit spans a broad file set", f"{len(files)} referenced or changed files: {', '.join(files[:5])}.", "Broad scope makes review and attribution less reliable.", "Split the task into smaller outcomes or commit coherent slices.", "medium"))
        if int(unit.get("session_count") or 0) >= 4:
            insights.append(_row(unit, "repeated_context", "Repeated sessions stayed in one work scope", f"{unit['session_count']} connected sessions were grouped by provider session, file overlap, or nearby same-directory evidence.", "Repeated context can indicate churn, but may also be intentional iteration.", "Review the earliest failed assumption and keep a short task note for the next prompt.", "medium"))
    if work_units and int(quality.get("checks") or 0) == 0:
        insights.append({"work_unit_id": None, "insight_type": "validation_missing", "title": "No validation evidence is recorded", "evidence": f"{len(work_units)} work unit(s) exist and zero quality checks are stored.", "why_it_matters": "Token and code-change evidence cannot establish correctness.", "recommendation": "Run `tokenops quality --cmd \"<your test command>\"` after a meaningful change.", "confidence": "high"})
    return insights


def _row(unit: dict[str, Any], kind: str, title: str, evidence: str, why: str, recommendation: str, confidence: str) -> dict[str, Any]:
    return {"work_unit_id": unit.get("id"), "insight_type": kind, "title": title, "evidence": evidence, "why_it_matters": why, "recommendation": recommendation, "confidence": confidence}
