from __future__ import annotations

from typing import Any


def build_suggestions(summary: dict[str, Any], sessions: list[dict[str, Any]], scores: list[dict[str, Any]]) -> list[dict[str, str]]:
    suggestions: list[dict[str, str]] = []
    if summary["average_churn"] >= 2:
        suggestions.append(
            {
                "severity": "warning",
                "title": "High repeat scope churn",
                "body": "Several prompts revisit the same file or symbol. Add expected behavior and failure cases up front.",
            }
        )
    if summary["nodes_shipped"] == 0 and summary["total_tokens"] > 0:
        suggestions.append(
            {
                "severity": "warning",
                "title": "Tokens without structural output",
                "body": "Recent sessions consumed tokens but did not add detected functions, classes, modules, or endpoints.",
            }
        )
    if scores and max(row["score"] for row in scores) >= 70:
        suggestions.append(
            {
                "severity": "success",
                "title": "Strong high-efficiency session found",
                "body": "Use the prompt style from your best-scoring session as a template for similar tasks.",
            }
        )
    if not suggestions:
        suggestions.append(
            {
                "severity": "info",
                "title": "More data needed",
                "body": "Run a few coding sessions so TokenOps can compare token use against code structure changes.",
            }
        )
    return suggestions


def compute_badges(summary: dict[str, Any], scores: list[dict[str, Any]]) -> list[dict[str, str]]:
    badges: list[dict[str, str]] = []
    if summary["nodes_shipped"] >= 10:
        badges.append({"name": "Architect", "description": "Shipped 10+ weighted architecture nodes."})
    if scores:
        first_shot = [row for row in scores if row["semantic_churn"] <= 1 and row["weighted_delta"] > 0]
        if len(first_shot) / len(scores) >= 0.6:
            badges.append({"name": "First-shot", "description": "Most scored sessions shipped with low churn."})
        if summary["average_score"] >= 60:
            badges.append({"name": "Precise", "description": "Maintained a strong token-to-output score."})
    if summary["scored_sessions"] >= 5:
        badges.append({"name": "Persistent", "description": "Tracked at least five coding sessions."})
    return badges
