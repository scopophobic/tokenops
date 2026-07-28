from __future__ import annotations

import ast
import hashlib
import os
import subprocess
from pathlib import Path
from typing import Any


NODE_WEIGHTS = {
    "function": 1,
    "class": 3,
    "module": 2,
    "api_endpoint": 2,
    "interface": 2,
}


def snapshot_codebase(project_path: Path) -> list[dict[str, Any]]:
    backend = os.getenv("TOKENOPS_AST_BACKEND", "python").lower()
    if backend in {"auto", "cognee"}:
        from .cognee_adapter import snapshot_codebase as cognee_snapshot

        nodes = cognee_snapshot(project_path)
        if nodes or backend == "cognee":
            return nodes

    nodes: list[dict[str, Any]] = []
    for path in sorted(project_path.rglob("*.py")):
        if _skip(path):
            continue
        nodes.extend(parse_python_file(project_path, path))
    return nodes


def snapshot_python_codebase(project_path: Path) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    for path in sorted(project_path.rglob("*.py")):
        if _skip(path):
            continue
        nodes.extend(parse_python_file(project_path, path))
    return nodes


def parse_python_file(project_path: Path, path: Path) -> list[dict[str, Any]]:
    rel = str(path.relative_to(project_path))
    try:
        source = path.read_text(encoding="utf-8")
    except (SyntaxError, UnicodeDecodeError):
        return []
    return parse_python_source(rel, source)


def parse_python_source(rel: str, source: str) -> list[dict[str, Any]]:
    try:
        tree = ast.parse(source, filename=rel)
    except SyntaxError:
        return []

    nodes = [_node("module", rel, Path(rel).stem, 1, _hash_text(ast.dump(tree, include_attributes=False)))]
    for item in ast.walk(tree):
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            node_type = "api_endpoint" if _is_api_endpoint(item) else "function"
            nodes.append(_node(node_type, rel, item.name, item.lineno, _hash_ast(item)))
        elif isinstance(item, ast.ClassDef):
            node_type = "interface" if _is_interface(item) else "class"
            nodes.append(_node(node_type, rel, item.name, item.lineno, _hash_ast(item)))
    return nodes


def snapshot_git_head(project_path: Path) -> list[dict[str, Any]]:
    try:
        files = subprocess.run(
            ["git", "ls-files", "*.py"],
            cwd=project_path,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if files.returncode != 0:
        return []

    nodes: list[dict[str, Any]] = []
    for rel in [line.strip() for line in files.stdout.splitlines() if line.strip()]:
        try:
            blob = subprocess.run(
                ["git", "show", f"HEAD:{rel}"],
                cwd=project_path,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=3,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if blob.returncode == 0:
            nodes.extend(parse_python_source(rel, blob.stdout))
    return nodes


def weighted_delta(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> tuple[int, list[dict[str, Any]]]:
    before_by_key: dict[str, dict[str, Any]] = {}
    for node in before:
        for key in _node_keys(node):
            before_by_key[key] = node
    changed_nodes: list[dict[str, Any]] = []
    for node in after:
        prior = next((before_by_key[key] for key in _node_keys(node) if key in before_by_key), None)
        if prior is None:
            changed_nodes.append({**node, "change_type": "added"})
            continue
        if _is_modified(prior, node):
            changed_nodes.append({**node, "change_type": "modified"})
    return sum(int(node["weight"]) for node in changed_nodes), changed_nodes


def _node(node_type: str, file_path: str, name: str, line: int, content_hash: str) -> dict[str, Any]:
    raw_id = f"{file_path}:{node_type}:{name}:{line}"
    identity_key = f"{file_path}:{node_type}:{name}"
    return {
        "node_id": hashlib.sha1(raw_id.encode("utf-8")).hexdigest(),
        "identity_key": identity_key,
        "content_hash": content_hash,
        "node_type": node_type,
        "name": name,
        "file_path": file_path,
        "line": line,
        "weight": NODE_WEIGHTS.get(node_type, 1),
    }


def _hash_ast(node: ast.AST) -> str:
    return _hash_text(ast.dump(node, include_attributes=False))


def _hash_text(value: str) -> str:
    return hashlib.sha1(value.encode("utf-8")).hexdigest()


def _node_keys(node: dict[str, Any]) -> list[str]:
    keys: list[str] = []
    for value in (node.get("identity_key"), node.get("node_id")):
        if isinstance(value, str) and value and value not in keys:
            keys.append(value)
    return keys


def _is_modified(before: dict[str, Any], after: dict[str, Any]) -> bool:
    if before.get("node_type") == "module":
        return False
    before_hash = before.get("content_hash")
    after_hash = after.get("content_hash")
    return bool(before_hash and after_hash and before_hash != after_hash)


def _is_api_endpoint(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for decorator in node.decorator_list:
        text = ast.unparse(decorator)
        if any(marker in text for marker in (".get", ".post", ".put", ".delete", ".patch", ".route")):
            return True
    return False


def _is_interface(node: ast.ClassDef) -> bool:
    return any("Protocol" in ast.unparse(base) or "ABC" in ast.unparse(base) for base in node.bases)


def _skip(path: Path) -> bool:
    parts = set(path.parts)
    return bool(parts & {".git", ".venv", "venv", "__pycache__", "node_modules", "dist", "build"})
