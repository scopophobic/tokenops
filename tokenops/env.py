from __future__ import annotations

import os
from pathlib import Path


def load_dotenv(start: Path | None = None) -> None:
    if os.getenv("TOKENOPS_DISABLE_DOTENV"):
        return

    for path in _candidate_paths(start or Path.cwd()):
        _load_file(path)


def _candidate_paths(start: Path) -> list[Path]:
    current = start.expanduser().resolve()
    candidates = [current / ".env"]
    candidates.extend(parent / ".env" for parent in current.parents)
    return candidates


def _load_file(path: Path) -> None:
    if not path.is_file():
        return

    for raw_line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key or key in os.environ:
            continue
        os.environ[key] = _clean_value(value)


def _clean_value(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    return value
