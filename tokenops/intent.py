from __future__ import annotations

from pathlib import PurePath
from typing import Any


ACTION_KEYWORDS = {
    "add": {"add", "create", "build", "implement", "generate", "scaffold"},
    "fix": {"fix", "debug", "repair", "resolve", "correct"},
    "refactor": {"refactor", "split", "rename", "cleanup", "restructure"},
    "test": {"test", "verify", "cover", "assert"},
    "document": {"document", "write", "explain", "update"},
    "design": {"design", "style", "layout", "ui", "frontend"},
}

TASK_TYPES = {
    "frontend": {".tsx", ".jsx", ".css", ".scss", ".html", ".vue", ".svelte"},
    "backend": {".py", ".go", ".rs", ".java", ".rb", ".php"},
    "tests": {"test", "tests", "spec"},
    "docs": {".md", ".mdx", ".rst"},
    "config": {".toml", ".yaml", ".yml", ".json", ".ini", ".env"},
    "database": {"sql", "db", "migration", "schema"},
}


def extract_intent(session: dict[str, Any]) -> dict[str, Any]:
    text = str(session.get("prompt_text") or "")
    files = [str(file) for file in session.get("referenced_files") or [] if str(file).strip()]
    tokens = _tokens(text)
    target = _target(files, tokens)
    task_type = _task_type(target, tokens)
    action = _action(tokens, task_type)
    scope = _scope(target, task_type)
    return {
        "session_row_id": session["id"],
        "action": action,
        "target": target,
        "scope": scope,
        "task_type": task_type,
        "confidence": _confidence(action, target, task_type),
    }


def _tokens(text: str) -> list[str]:
    cleaned = text.lower()
    for char in "`'\"()[]{}:,;":
        cleaned = cleaned.replace(char, " ")
    return [token.strip() for token in cleaned.split() if token.strip()]


def _action(tokens: list[str], task_type: str) -> str:
    for action, keywords in ACTION_KEYWORDS.items():
        if any(token in keywords for token in tokens):
            return action
    if task_type == "tests":
        return "test"
    if task_type == "docs":
        return "document"
    return "work"


def _target(files: list[str], tokens: list[str]) -> str:
    if files:
        return files[0]
    for token in tokens:
        if "/" in token or "." in PurePath(token).name:
            return token.strip(".")
    return ""


def _task_type(target: str, tokens: list[str]) -> str:
    lower_target = target.lower()
    suffix = PurePath(lower_target).suffix
    name = PurePath(lower_target).name
    for task_type, markers in TASK_TYPES.items():
        if suffix in markers or any(marker in name or marker in tokens for marker in markers):
            return task_type
    if any(token in {"api", "endpoint", "server", "route"} for token in tokens):
        return "backend"
    if any(token in {"ui", "page", "component", "button", "screen"} for token in tokens):
        return "frontend"
    return "other"


def _scope(target: str, task_type: str) -> str:
    if target:
        suffix = PurePath(target).suffix
        return suffix or PurePath(target).name
    return task_type


def _confidence(action: str, target: str, task_type: str) -> str:
    score = int(action != "work") + int(bool(target)) + int(task_type != "other")
    if score >= 3:
        return "high"
    if score == 2:
        return "medium"
    return "low"
