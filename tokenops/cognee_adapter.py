from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import inspect
import os
from pathlib import Path
from typing import Any


SUPPORTED_TYPES = {
    "function": "function",
    "functiondef": "function",
    "functiondefinition": "function",
    "method": "function",
    "class": "class",
    "classdef": "class",
    "classdefinition": "class",
    "module": "module",
    "file": "module",
    "codefile": "module",
    "api_endpoint": "api_endpoint",
    "route": "api_endpoint",
    "endpoint": "api_endpoint",
    "interface": "interface",
    "protocol": "interface",
}

NODE_WEIGHTS = {
    "function": 1,
    "class": 3,
    "module": 2,
    "api_endpoint": 2,
    "interface": 2,
}


def is_available() -> bool:
    return importlib.util.find_spec("cognee") is not None


def snapshot_codebase(project_path: Path) -> list[dict[str, Any]]:
    if not is_available():
        return []

    try:
        import cognee  # type: ignore
    except Exception:
        return []

    result = _run_cognee_graph_backend(cognee, project_path)
    return normalize_graph(result, project_path)


def normalize_graph(result: Any, project_path: Path) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    local_nodes: dict[str, list[dict[str, Any]]] = {}
    for raw in _walk_graph_items(result):
        node = _normalize_node(raw, project_path, local_nodes)
        if node:
            nodes.append(node)
    return _dedupe(nodes)


def status() -> dict[str, Any]:
    cloud = cloud_status()
    configured_backend = os.getenv("TOKENOPS_AST_BACKEND", "python").lower()
    enabled = configured_backend in {"auto", "cognee"}
    return {
        "available": is_available(),
        "enabled": enabled,
        "mode": "cognee" if enabled and is_available() else "python",
        "cloud": cloud,
        "role": "optional experimental code graph adapter",
        "used_for": [
            "normalizing files, functions, classes, interfaces, and API endpoints into graph nodes",
            "comparing before and after graph snapshots to measure shipped code structure",
            "attributing AI token spend to changed graph nodes for efficiency scoring",
            "preparing a Cognee Cloud dataset for later graph publishing and recall workflows",
        ],
        "demo_line": (
            "Cognee is an optional experimental adapter. TokenOps uses its built-in Python AST "
            "backend by default and does not require Cognee for local scoring."
        ),
    }


def cloud_status() -> dict[str, Any]:
    service_url = os.getenv("COGNEE_SERVICE_URL", "").strip()
    api_key = os.getenv("COGNEE_API_KEY", "").strip()
    api_token = os.getenv("COGNEE_API_TOKEN", "").strip()
    return {
        "configured": bool(service_url and (api_key or api_token)),
        "service_url": service_url,
        "has_api_key": bool(api_key),
        "has_api_token": bool(api_token),
    }


def push_to_cloud(
    dataset: str = "main_dataset",
    *,
    target_dataset: str | None = None,
    mode: str = "preserve",
    background: bool = False,
) -> Any:
    if not is_available():
        raise RuntimeError("Cognee is not installed. Install with `pip install -e \".[cognee]\"`.")
    cloud = cloud_status()
    if not cloud["configured"]:
        raise RuntimeError("Cognee Cloud is not configured. Set COGNEE_SERVICE_URL and COGNEE_API_KEY.")

    import cognee  # type: ignore

    async def run_push() -> Any:
        try:
            from cognee.modules.engine.operations.setup import setup  # type: ignore

            await setup()
        except Exception:
            pass
        return await cognee.push(
            dataset,
            target_dataset=target_dataset,
            mode=mode,
            run_in_background=background,
        )

    try:
        return asyncio.run(run_push())
    except RuntimeError:
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(run_push())
        finally:
            loop.close()


def _run_cognee_graph_backend(cognee: Any, project_path: Path) -> Any:
    codify = getattr(cognee, "codify", None)
    if not callable(codify):
        return _build_cognee_schema_graph(project_path)

    try:
        result = codify(str(project_path))
    except TypeError:
        result = codify(project_path)
    except Exception:
        return None

    if inspect.isawaitable(result):
        try:
            return asyncio.run(result)
        except RuntimeError:
            loop = asyncio.new_event_loop()
            try:
                return loop.run_until_complete(result)
            finally:
                loop.close()
        except Exception:
            return None
    return result


def _build_cognee_schema_graph(project_path: Path) -> list[Any]:
    try:
        from cognee.shared.CodeGraphEntities import CodeFile, FunctionDefinition, ClassDefinition  # type: ignore
        from . import ast_graph
    except Exception:
        return []

    graph: list[Any] = []
    by_file: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for path in sorted(project_path.rglob("*.py")):
        if ast_graph._skip(path):  # type: ignore[attr-defined]
            continue
        for node in ast_graph.parse_python_file(project_path, path):
            by_file.setdefault(node["file_path"], {"function": [], "class": [], "module": []})
            by_file[node["file_path"]].setdefault(node["node_type"], []).append(node)

    for file_path, groups in by_file.items():
        source = ""
        absolute = project_path / file_path
        try:
            source = absolute.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            pass

        functions = [
            FunctionDefinition(
                name=node["name"],
                start_point=(int(node["line"]), 0),
                end_point=(int(node["line"]), 0),
                source_code="",
                file_path=file_path,
            )
            for node in groups.get("function", []) + groups.get("api_endpoint", [])
        ]
        classes = [
            ClassDefinition(
                name=node["name"],
                start_point=(int(node["line"]), 0),
                end_point=(int(node["line"]), 0),
                source_code="",
                file_path=file_path,
            )
            for node in groups.get("class", []) + groups.get("interface", [])
        ]
        graph.append(
            CodeFile(
                name=Path(file_path).name,
                file_path=file_path,
                language="python",
                source_code=source,
                provides_function_definition=functions,
                provides_class_definition=classes,
            )
        )
    return graph


def _walk_graph_items(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list | tuple | set):
        out: list[Any] = []
        for item in value:
            out.extend(_walk_graph_items(item))
        return out
    if isinstance(value, dict):
        items = [value]
        nested: list[Any] = []
        for key in (
            "nodes",
            "entities",
            "items",
            "data",
            "graph",
            "provides_function_definition",
            "provides_class_definition",
            "depends_on",
        ):
            if key in value:
                nested.extend(_walk_graph_items(value[key]))
        return items + nested
    if hasattr(value, "model_dump"):
        try:
            return _walk_graph_items(value.model_dump())
        except Exception:
            pass
    return [value]


def _normalize_node(
    raw: Any, project_path: Path, local_nodes: dict[str, list[dict[str, Any]]]
) -> dict[str, Any] | None:
    data = raw if isinstance(raw, dict) else vars(raw) if hasattr(raw, "__dict__") else {}
    if not data:
        return None

    node_type = _node_type(data)
    if not node_type:
        return None

    file_path = _file_path(data, project_path)
    if not file_path:
        return None

    name = str(data.get("name") or data.get("label") or Path(file_path).stem)
    line = _line(data)
    raw_id = str(data.get("node_id") or f"{file_path}:{node_type}:{name}:{line}")
    identity_key = str(data.get("identity_key") or f"{file_path}:{node_type}:{name}")
    content_hash = data.get("content_hash")
    if not isinstance(content_hash, str) or not content_hash:
        content_hash = _local_content_hash(project_path, local_nodes, identity_key, file_path)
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


def _local_content_hash(
    project_path: Path, local_nodes: dict[str, list[dict[str, Any]]], identity_key: str, file_path: str
) -> str:
    if file_path not in local_nodes:
        absolute = project_path / file_path
        try:
            from . import ast_graph

            local_nodes[file_path] = ast_graph.parse_python_file(project_path, absolute)
        except Exception:
            local_nodes[file_path] = []
    for node in local_nodes[file_path]:
        if node.get("identity_key") == identity_key and isinstance(node.get("content_hash"), str):
            return str(node["content_hash"])
    return ""


def _node_type(data: dict[str, Any]) -> str | None:
    raw = str(data.get("node_type") or data.get("type") or data.get("kind") or "").lower()
    return SUPPORTED_TYPES.get(raw.replace("_", "").replace("-", ""))


def _file_path(data: dict[str, Any], project_path: Path) -> str:
    raw = data.get("file_path") or data.get("path") or data.get("file") or data.get("filename")
    if not isinstance(raw, str) or not raw:
        return ""
    path = Path(raw).expanduser()
    if path.is_absolute():
        try:
            return str(path.relative_to(project_path))
        except ValueError:
            return str(path)
    return raw


def _line(data: dict[str, Any]) -> int:
    for key in ("line", "lineno", "start_line", "line_number"):
        value = data.get(key)
        if isinstance(value, int):
            return value
        if isinstance(value, str) and value.isdigit():
            return int(value)
    start = data.get("start_point")
    if isinstance(start, list | tuple) and start and isinstance(start[0], int):
        return int(start[0])
    return 1


def _dedupe(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for node in nodes:
        if node["node_id"] in seen:
            continue
        seen.add(node["node_id"])
        out.append(node)
    return out
