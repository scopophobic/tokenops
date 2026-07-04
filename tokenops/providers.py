from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import logs
from .config import default_claude_log_roots, default_codex_log_roots, default_opencode_log_roots


@dataclass(frozen=True)
class ProviderStatus:
    name: str
    roots: tuple[Path, ...]
    files: int
    events: int
    matched_events: int
    skipped_events: int
    available: bool


def provider_roots() -> dict[str, tuple[Path, ...]]:
    return {
        "claude-code": default_claude_log_roots(),
        "codex": default_codex_log_roots(),
        "opencode": default_opencode_log_roots(),
    }


def inspect_providers(project_path: Path | None = None) -> list[ProviderStatus]:
    statuses: list[ProviderStatus] = []
    for name, roots in provider_roots().items():
        files = logs.discover_log_files(roots)
        events = _events_for_provider(roots, name)
        matched = events
        skipped = 0
        if project_path is not None:
            matched, skipped = logs.filter_project_events(events, project_path, include_unknown=False)
        statuses.append(
            ProviderStatus(
                name=name,
                roots=roots,
                files=len(files),
                events=len(events),
                matched_events=len(matched),
                skipped_events=skipped,
                available=any(root.exists() for root in roots),
            )
        )
    return statuses


def _events_for_provider(roots: tuple[Path, ...], provider: str) -> list[dict[str, Any]]:
    return [event for event in logs.parse_logs(roots) if event.get("provider") == provider]
