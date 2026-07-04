from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def codex_plan_status(root: Path | None = None) -> dict[str, Any]:
    root = root or Path.home() / ".codex"
    latest = _latest_codex_token_count(root)
    models = _codex_model_availability(root / "models_cache.json")
    return {
        "provider": "codex",
        "available": bool(latest or models),
        "usage": latest,
        "models": models,
        "source": "Codex local session logs and models_cache.json",
        "quota_note": (
            "Codex exposes rate-limit percentages and reset times locally. Exact token allowance "
            "or remaining subscription tokens are not present in the local cache."
        ),
    }


def _latest_codex_token_count(root: Path) -> dict[str, Any] | None:
    sessions = root / "sessions"
    if not sessions.exists():
        return None

    latest: dict[str, Any] | None = None
    latest_timestamp = ""
    for path in sorted(sessions.rglob("*.jsonl")):
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line_number, line in enumerate(lines, start=1):
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            payload = row.get("payload") or {}
            if payload.get("type") != "token_count":
                continue
            timestamp = str(row.get("timestamp") or "")
            if timestamp < latest_timestamp:
                continue
            info = payload.get("info") or {}
            rate_limits = payload.get("rate_limits") or {}
            latest_timestamp = timestamp
            latest = {
                "timestamp": timestamp,
                "source_file": str(path),
                "source_line": line_number,
                "plan_type": payload.get("plan_type") or rate_limits.get("plan_type"),
                "rate_limits": _normalize_rate_limits(rate_limits),
                "credits": _normalize_credits(payload.get("credits") or rate_limits.get("credits") or {}),
                "total_token_usage": info.get("total_token_usage") or {},
                "last_token_usage": info.get("last_token_usage") or {},
                "model_context_window": info.get("model_context_window"),
            }
    return latest


def _normalize_rate_limits(rate_limits: dict[str, Any]) -> dict[str, Any]:
    return {
        "limit_id": rate_limits.get("limit_id"),
        "limit_name": rate_limits.get("limit_name"),
        "primary": _normalize_window(rate_limits.get("primary") or {}),
        "secondary": _normalize_window(rate_limits.get("secondary") or {}),
        "individual_limit": rate_limits.get("individual_limit"),
        "rate_limit_reached_type": rate_limits.get("rate_limit_reached_type"),
    }


def _normalize_window(window: dict[str, Any]) -> dict[str, Any] | None:
    if not window:
        return None
    resets_at = window.get("resets_at")
    reset_at_iso = _unix_to_iso(resets_at)
    used_percent = window.get("used_percent")
    remaining_percent = None
    if isinstance(used_percent, int | float):
        remaining_percent = round(max(0.0, 100.0 - float(used_percent)), 2)
    return {
        "used_percent": used_percent,
        "remaining_percent": remaining_percent,
        "window_minutes": window.get("window_minutes"),
        "resets_at": resets_at,
        "resets_at_iso": reset_at_iso,
    }


def _normalize_credits(credits: dict[str, Any]) -> dict[str, Any]:
    return {
        "has_credits": credits.get("has_credits"),
        "unlimited": credits.get("unlimited"),
        "balance": credits.get("balance"),
    }


def _codex_model_availability(path: Path) -> list[dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []

    models = []
    for model in data.get("models") or []:
        visibility = model.get("visibility")
        if visibility == "hide":
            continue
        reasoning = [
            str(item.get("effort"))
            for item in model.get("supported_reasoning_levels") or []
            if item.get("effort")
        ]
        service_tiers = [
            {"id": tier.get("id"), "name": tier.get("name"), "description": tier.get("description")}
            for tier in model.get("service_tiers") or []
        ]
        upgrade = model.get("upgrade") or {}
        models.append(
            {
                "slug": model.get("slug"),
                "display_name": model.get("display_name") or model.get("slug"),
                "description": model.get("description"),
                "supported_in_api": bool(model.get("supported_in_api")),
                "context_window": model.get("context_window"),
                "max_context_window": model.get("max_context_window"),
                "reasoning_levels": reasoning,
                "service_tiers": service_tiers,
                "upgrade_to": upgrade.get("model"),
            }
        )
    return models


def _unix_to_iso(value: Any) -> str | None:
    if not isinstance(value, int | float):
        return None
    try:
        return datetime.fromtimestamp(value, timezone.utc).isoformat()
    except (OverflowError, OSError, ValueError):
        return None
