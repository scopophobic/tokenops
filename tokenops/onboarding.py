from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any


def inspect_project(project_path: Path) -> dict[str, Any]:
    root = project_path.expanduser().resolve()
    return {
        "path": str(root),
        "is_git_repository": _is_git_repository(root),
        "languages": detect_languages(root),
        "validation_suggestions": suggest_validations(root),
    }


def detect_languages(root: Path) -> list[str]:
    markers = {
        "Python": ("*.py",),
        "TypeScript": ("*.ts", "*.tsx"),
        "JavaScript": ("*.js", "*.jsx", "*.mjs"),
        "Go": ("*.go",),
        "Rust": ("*.rs",),
        "Java": ("*.java",),
    }
    languages = []
    for language, patterns in markers.items():
        if any(next(root.rglob(pattern), None) for pattern in patterns):
            languages.append(language)
    return languages


def suggest_validations(root: Path) -> list[dict[str, str]]:
    suggestions: list[dict[str, str]] = []
    if (root / "pyproject.toml").exists():
        suggestions.extend(
            [
                {"type": "test", "command": "python3 -m pytest"},
                {"type": "lint", "command": "ruff check ."},
                {"type": "type_check", "command": "mypy ."},
            ]
        )
    elif (root / "tests").exists():
        suggestions.append({"type": "test", "command": "python3 -m unittest discover -s tests"})
    package_json = root / "package.json"
    if package_json.exists():
        try:
            scripts = (json.loads(package_json.read_text(encoding="utf-8")).get("scripts") or {})
        except (OSError, json.JSONDecodeError):
            scripts = {}
        for name, kind in (("test", "test"), ("lint", "lint"), ("build", "build"), ("typecheck", "type_check")):
            if name in scripts:
                suggestions.append({"type": kind, "command": f"npm run {name}"})
    if (root / "go.mod").exists():
        suggestions.append({"type": "test", "command": "go test ./..."})
    if (root / "Cargo.toml").exists():
        suggestions.extend(
            [{"type": "test", "command": "cargo test"}, {"type": "lint", "command": "cargo clippy"}]
        )
    if (root / "pom.xml").exists():
        suggestions.append({"type": "test", "command": "mvn test"})
    if (root / "build.gradle").exists() or (root / "build.gradle.kts").exists():
        suggestions.append({"type": "test", "command": "./gradlew test"})
    return _dedupe_commands(suggestions)


def _is_git_repository(root: Path) -> bool:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"], cwd=root, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=2, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and result.stdout.strip() == "true"


def _dedupe_commands(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    seen: set[str] = set()
    return [row for row in rows if not (row["command"] in seen or seen.add(row["command"]))]
