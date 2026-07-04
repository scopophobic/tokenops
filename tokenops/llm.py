from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import PurePath
from typing import Any

from .env import load_dotenv


DEFAULT_GEMINI_MODEL = "gemini-3.5-flash"
GEMINI_INTERACTIONS_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
INTENT_ACTIONS = {"add", "fix", "refactor", "test", "document", "design", "work"}
INTENT_TASK_TYPES = {"frontend", "backend", "tests", "docs", "config", "database", "other"}
INTENT_CONFIDENCE = {"low", "medium", "high"}


def gemini_suggestions(
    summary: dict[str, Any],
    sessions: list[dict[str, Any]],
    scores: list[dict[str, Any]],
    *,
    timeout: float = 8,
) -> list[dict[str, str]]:
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        return []

    payload = {
        "model": os.getenv("TOKENOPS_GEMINI_MODEL", DEFAULT_GEMINI_MODEL),
        "system_instruction": (
            "You write concise, specific coaching suggestions for an AI coding efficiency dashboard. "
            "Return JSON only: an array of 1 to 3 objects with severity, title, and body strings. "
            "Severity must be info, warning, or success. Do not mention unavailable private details."
        ),
        "input": json.dumps(_redacted_context(summary, sessions, scores), separators=(",", ":")),
        "generation_config": {"temperature": 0.2, "thinking_level": "low"},
    }
    try:
        body = _post_json(GEMINI_INTERACTIONS_URL, api_key, payload, timeout)
    except (OSError, urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return []

    output = str(body.get("output_text") or "")
    return _parse_suggestions(output)


def gemini_intent(session: dict[str, Any], *, timeout: float = 8) -> dict[str, Any] | None:
    load_dotenv()
    if not _env_enabled("TOKENOPS_GEMINI_INTENTS"):
        return None
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        return None

    payload = {
        "model": os.getenv("TOKENOPS_GEMINI_MODEL", DEFAULT_GEMINI_MODEL),
        "system_instruction": (
            "Classify one AI coding prompt for a local developer analytics tool. "
            "Return JSON only with action, target, scope, task_type, and confidence. "
            f"action must be one of {sorted(INTENT_ACTIONS)}. "
            f"task_type must be one of {sorted(INTENT_TASK_TYPES)}. "
            f"confidence must be one of {sorted(INTENT_CONFIDENCE)}. "
            "Use short target and scope strings. Do not include source code."
        ),
        "input": json.dumps(_intent_context(session), separators=(",", ":")),
        "generation_config": {"temperature": 0.1, "thinking_level": "low"},
    }
    try:
        body = _post_json(GEMINI_INTERACTIONS_URL, api_key, payload, timeout)
    except (OSError, urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None
    return _parse_intent(body.get("output_text"), session)


def _post_json(url: str, api_key: str, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _redacted_context(
    summary: dict[str, Any],
    sessions: list[dict[str, Any]],
    scores: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "summary": summary,
        "recent_sessions": [_redact_session(session) for session in sessions[:20]],
        "score_series": scores[-20:],
        "privacy": "Raw prompts, source code, and full file paths are intentionally excluded.",
    }


def _redact_session(session: dict[str, Any]) -> dict[str, Any]:
    files = session.get("referenced_files") or []
    extensions = sorted(
        {
            PurePath(str(file)).suffix.lower() or "[none]"
            for file in files
            if str(file).strip()
        }
    )
    return {
        "provider": session.get("provider"),
        "model": session.get("model"),
        "timestamp": session.get("timestamp"),
        "input_tokens": session.get("input_tokens"),
        "output_tokens": session.get("output_tokens"),
        "total_tokens": session.get("total_tokens"),
        "referenced_file_count": len(files),
        "referenced_extensions": extensions,
    }


def _intent_context(session: dict[str, Any]) -> dict[str, Any]:
    files = [str(file) for file in session.get("referenced_files") or [] if str(file).strip()]
    return {
        "prompt_text": str(session.get("prompt_text") or "")[:4000],
        "provider": session.get("provider"),
        "model": session.get("model"),
        "referenced_file_names": [PurePath(file).name for file in files[:20]],
        "referenced_extensions": sorted({PurePath(file).suffix.lower() or "[none]" for file in files}),
        "privacy": "This opt-in classification may include the raw prompt text, but not source code or full file paths.",
    }


def _parse_suggestions(output: str) -> list[dict[str, str]]:
    output = output.strip()
    if output.startswith("```"):
        output = output.strip("`")
        if output.startswith("json"):
            output = output[4:].strip()
    try:
        rows = json.loads(output)
    except json.JSONDecodeError:
        return []
    if not isinstance(rows, list):
        return []

    suggestions: list[dict[str, str]] = []
    for row in rows[:3]:
        if not isinstance(row, dict):
            continue
        severity = str(row.get("severity") or "info")
        if severity not in {"info", "warning", "success"}:
            severity = "info"
        title = str(row.get("title") or "").strip()
        body = str(row.get("body") or "").strip()
        if title and body:
            suggestions.append({"severity": severity, "title": title, "body": body})
    return suggestions


def _parse_intent(output: object, session: dict[str, Any]) -> dict[str, Any] | None:
    text = _json_text(output)
    if not text:
        return None
    try:
        row = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(row, dict):
        return None

    action = _allowed(row.get("action"), INTENT_ACTIONS, "work")
    task_type = _allowed(row.get("task_type"), INTENT_TASK_TYPES, "other")
    confidence = _allowed(row.get("confidence"), INTENT_CONFIDENCE, "low")
    return {
        "session_row_id": session["id"],
        "action": action,
        "target": str(row.get("target") or "").strip()[:120],
        "scope": str(row.get("scope") or task_type).strip()[:80],
        "task_type": task_type,
        "confidence": confidence,
    }


def _json_text(output: object) -> str:
    text = str(output or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:].strip()
    return text


def _allowed(value: object, allowed: set[str], fallback: str) -> str:
    text = str(value or "").strip().lower()
    return text if text in allowed else fallback


def _env_enabled(name: str) -> bool:
    return str(os.getenv(name) or "").strip().lower() in {"1", "true", "yes", "on"}
