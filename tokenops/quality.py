from __future__ import annotations

import shlex
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_CHECKS = (
    ("tests", "python3 -m unittest discover -s tests"),
)


def run_quality_checks(project_path: Path, commands: list[str] | None = None) -> list[dict[str, Any]]:
    checks = [(f"check-{index + 1}", command) for index, command in enumerate(commands or [])]
    if not checks:
        checks = list(DEFAULT_CHECKS)
    return [_run_check(project_path, name, command) for name, command in checks]


def _run_check(project_path: Path, name: str, command: str) -> dict[str, Any]:
    started = time.monotonic()
    try:
        result = subprocess.run(
            shlex.split(command),
            cwd=project_path,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=120,
            check=False,
        )
        exit_code = int(result.returncode)
        output = result.stdout[-4000:]
    except (OSError, subprocess.TimeoutExpired) as exc:
        exit_code = 124
        output = str(exc)[-4000:]
    duration_ms = round((time.monotonic() - started) * 1000)
    return {
        "name": name,
        "command": command,
        "status": "passed" if exit_code == 0 else "failed",
        "exit_code": exit_code,
        "duration_ms": duration_ms,
        "output": output,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
