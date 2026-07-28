from __future__ import annotations

import json
import re
import shlex
import sqlite3
from collections.abc import Iterable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PARSER_VERSION = "2.0.0"


def discover_jsonl_files(paths: Iterable[Path]) -> list[Path]:
    return [path for path in discover_log_files(paths) if path.suffix == ".jsonl"]


def discover_log_files(paths: Iterable[Path]) -> list[Path]:
    files: list[Path] = []
    for root in paths:
        if root.is_file() and _is_supported_log_file(root):
            files.append(root)
        elif root.exists():
            files.extend(sorted(path for path in root.rglob("*") if path.is_file() and _is_supported_log_file(path)))
    return files


def parse_jsonl_file(path: Path) -> list[dict[str, Any]]:
    records: list[tuple[int, dict[str, Any]]] = []
    for index, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        records.append((index, record))

    if any(_is_codex_record(record) for _, record in records):
        return _parse_codex_records(path, records)

    if any(_is_opencode_history_record(record) for _, record in records):
        return _parse_opencode_history_records(path, records)

    events: list[dict[str, Any]] = []
    for index, record in records:
        event = normalize_record(record, path, index)
        if event:
            events.append(event)
    return events


def normalize_record(record: dict[str, Any], source_file: Path, source_line: int) -> dict[str, Any] | None:
    text = _prompt_text(record)
    if not text:
        return None

    usage = record.get("usage") or record.get("tokenUsage") or {}
    input_tokens = _int_first(record, usage, ("input_tokens", "inputTokens", "prompt_tokens", "promptTokens"))
    output_tokens = _int_first(record, usage, ("output_tokens", "outputTokens", "completion_tokens", "completionTokens"))
    total_tokens = _int_first(record, usage, ("total_tokens", "totalTokens", "tokens"))
    usage_source = "provider_exact" if total_tokens else "unknown"
    if not total_tokens:
        total_tokens = input_tokens + output_tokens
        if total_tokens:
            usage_source = "calculated_from_input_output"
    if not total_tokens:
        total_tokens, usage_source = estimate_tokens_with_source(text)

    return {
        "session_id": str(record.get("sessionId") or record.get("session_id") or record.get("conversationId") or "unknown"),
        "provider": "claude-code",
        "model": _model_name(record),
        "timestamp": str(record.get("timestamp") or record.get("created_at") or record.get("time") or ""),
        "prompt_text": text,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "usage_source": usage_source,
        "event_type": "user_prompt",
        "cwd": record.get("cwd") or record.get("workspace") or record.get("projectPath"),
        "referenced_files": _referenced_files(record),
        "source_file": str(source_file),
        "source_line": source_line,
    }


def _parse_codex_records(path: Path, records: list[tuple[int, dict[str, Any]]]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    session_id = "unknown"
    cwd: str | None = None
    model = ""
    for index, record in records:
        payload = record.get("payload") if isinstance(record.get("payload"), dict) else {}
        session_id = str(
            payload.get("session_id")
            or payload.get("id")
            or record.get("session_id")
            or session_id
        )
        cwd = str(payload.get("cwd") or cwd) if payload.get("cwd") else cwd
        model = _normalize_model(payload.get("model")) or model if payload.get("model") else model

        text = _codex_prompt_text(record, payload)
        if text:
            estimated_tokens, estimate_source = estimate_tokens_with_source(text)
            events.append(
                {
                    "session_id": session_id,
                    "provider": "codex",
                    "model": model,
                    "timestamp": _codex_timestamp(record, payload),
                    "prompt_text": text,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "total_tokens": estimated_tokens,
                    "usage_source": estimate_source,
                    "event_type": "user_prompt",
                    "cwd": cwd,
                    "referenced_files": _referenced_files(payload),
                    "source_file": str(path),
                    "source_line": index,
                }
            )
            continue

        references = _codex_referenced_files(record, payload, cwd)
        if references and events:
            _merge_referenced_files(events[-1], references)
            continue

        usage = _codex_token_usage(payload)
        if usage and events:
            events[-1]["input_tokens"] = usage["input_tokens"]
            events[-1]["output_tokens"] = usage["output_tokens"]
            events[-1]["total_tokens"] = usage["total_tokens"]
            events[-1]["usage_source"] = "provider_exact"
    return _dedupe_codex_events(events)


def parse_logs(paths: Iterable[Path]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for path in discover_log_files(paths):
        if path.name == "opencode.db":
            events.extend(parse_opencode_db(path))
        elif path.suffix == ".jsonl":
            events.extend(parse_jsonl_file(path))
    return events


def parse_raw_events(paths: Iterable[Path]) -> list[dict[str, Any]]:
    """Preserve provider records before normalization for future parser replay."""
    raw_events: list[dict[str, Any]] = []
    for path in discover_log_files(paths):
        if path.name == "opencode.db":
            # SQLite rows are already structured; retain the normalized record
            # until table-level OpenCode replay support is added.
            for event in parse_opencode_db(path):
                raw_events.append({**event, "raw_payload": event})
            continue
        if path.suffix != ".jsonl":
            continue
        current_cwd: str | None = None
        current_session_id = ""
        for line_number, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                raw_events.append(
                    {
                        "provider": "unknown", "session_id": "", "event_type": "unknown",
                        "timestamp": "", "cwd": None, "source_file": str(path),
                        "source_line": line_number, "raw_payload": {"unparsed": line[:10000]},
                    }
                )
                continue
            if not isinstance(record, dict):
                continue
            payload = record.get("payload") if isinstance(record.get("payload"), dict) else {}
            if payload.get("cwd") or record.get("cwd"):
                current_cwd = str(payload.get("cwd") or record.get("cwd"))
            session_candidate = payload.get("session_id") or record.get("session_id") or record.get("sessionId")
            if not session_candidate and record.get("type") == "session_meta":
                session_candidate = payload.get("id")
            if session_candidate:
                current_session_id = str(session_candidate)
            provider = "codex" if _is_codex_record(record) else "opencode" if _is_opencode_history_record(record) else "claude-code"
            raw_events.append(
                {
                    "provider": provider,
                    "session_id": current_session_id,
                    "provider_event_id": str(payload.get("id") or record.get("id") or ""),
                    "event_type": _raw_event_type(record, payload),
                    "timestamp": str(record.get("timestamp") or payload.get("timestamp") or record.get("created_at") or ""),
                    "cwd": current_cwd,
                    "source_file": str(path),
                    "source_line": line_number,
                    "raw_payload": record,
                }
            )
    return raw_events


def _raw_event_type(record: dict[str, Any], payload: dict[str, Any]) -> str:
    kind = str(payload.get("type") or record.get("type") or "").lower()
    message = record.get("message") if isinstance(record.get("message"), dict) else {}
    role = str(payload.get("role") or message.get("role") or "").lower()
    name = str(payload.get("name") or "").lower()
    if kind == "token_count" or "token" in kind and "count" in kind:
        return "token_update"
    if kind in {"session_meta", "session_start"}:
        return "session_start"
    if kind == "session_end":
        return "session_end"
    if kind in {"patch_apply_end", "patch"} or "patch" in name or name == "apply_patch":
        return "patch"
    if kind in {"function_call", "custom_tool_call", "tool_call"}:
        return "command" if name in {"exec_command", "shell", "bash"} else "tool_call"
    if kind in {"function_call_output", "custom_tool_call_output", "tool_result"}:
        return "tool_result"
    if kind in {"user", "user_message"} or role == "user":
        return "user_prompt"
    if kind in {"assistant", "assistant_response"} or role == "assistant":
        return "assistant_response"
    if kind == "model_change":
        return "model_change"
    if "rate_limit" in kind:
        return "rate_limit"
    return "unknown"


def parse_opencode_db(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []

    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        rows = con.execute(
            """
            select
              m.rowid as source_line,
              m.id as message_id,
              m.session_id,
              m.time_created,
              s.directory,
              s.tokens_input,
              s.tokens_output,
              s.tokens_reasoning,
              s.tokens_cache_read,
              s.tokens_cache_write,
              s.model,
              s.title,
              (
                select group_concat(json_extract(p.data, '$.text'), char(10))
                from part p
                where p.message_id = m.id and json_extract(p.data, '$.type') = 'text'
              ) as prompt_text,
              (
                select group_concat(p.data, char(10))
                from part p
                where p.session_id = m.session_id
                  and json_extract(p.data, '$.type') in ('file', 'patch', 'tool')
              ) as reference_parts,
              row_number() over (partition by m.session_id order by m.time_created desc, m.id desc) as reverse_index
            from message m
            join session s on s.id = m.session_id
            where json_extract(m.data, '$.role') = 'user'
            order by m.time_created asc, m.id asc
            """
        ).fetchall()
    except sqlite3.Error:
        return []
    finally:
        try:
            con.close()
        except UnboundLocalError:
            pass

    events: list[dict[str, Any]] = []
    for row in rows:
        prompt = str(row["prompt_text"] or row["title"] or "").strip()
        if not prompt:
            continue
        input_tokens = int(row["tokens_input"] or 0) + int(row["tokens_cache_read"] or 0) + int(row["tokens_cache_write"] or 0)
        output_tokens = int(row["tokens_output"] or 0) + int(row["tokens_reasoning"] or 0)
        total_tokens = input_tokens + output_tokens
        usage_source = "calculated_from_input_output" if total_tokens else "unknown"
        if int(row["reverse_index"]) != 1:
            input_tokens = 0
            output_tokens = 0
            total_tokens, usage_source = estimate_tokens_with_source(prompt)

        if not total_tokens:
            total_tokens, usage_source = estimate_tokens_with_source(prompt)

        events.append(
            {
                "session_id": str(row["session_id"]),
                "provider": "opencode",
                "model": _normalize_model(row["model"]),
                "timestamp": _timestamp_from_millis(row["time_created"]),
                "prompt_text": prompt,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "total_tokens": total_tokens,
                "usage_source": usage_source,
                "event_type": "user_prompt",
                "cwd": row["directory"],
                "referenced_files": _opencode_referenced_files(row["reference_parts"], row["directory"]),
                "source_file": str(path),
                "source_line": int(row["source_line"]),
            }
        )
    return events


def filter_project_events(
    events: Iterable[dict[str, Any]], project_path: Path, *, include_unknown: bool = True
) -> tuple[list[dict[str, Any]], int]:
    matched: list[dict[str, Any]] = []
    skipped = 0
    project = _normalize_path(project_path)
    for event in events:
        cwd = event.get("cwd")
        if isinstance(cwd, str) and cwd.strip():
            if _path_matches_project(Path(cwd).expanduser(), project):
                matched.append(event)
            else:
                skipped += 1
            continue

        source_project = _project_from_source_file(event.get("source_file"))
        if source_project and source_project != project.name:
            skipped += 1
            continue

        if include_unknown:
            matched.append(event)
        else:
            skipped += 1
    return matched, skipped


def estimate_tokens(text: str) -> int:
    return estimate_tokens_with_source(text)[0]


def estimate_tokens_with_source(text: str) -> tuple[int, str]:
    try:
        import tiktoken  # type: ignore

        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text)), "tokenizer_estimate"
    except Exception:
        return max(1, len(text.split()) * 4 // 3), "word_estimate"


def _prompt_text(record: dict[str, Any]) -> str:
    if isinstance(record.get("prompt"), str):
        return record["prompt"]
    if isinstance(record.get("message"), dict):
        message = record["message"]
        if message.get("role") == "user":
            return _content_to_text(message.get("content"))
    if record.get("type") in {"user", "user_message", "human"}:
        return _content_to_text(record.get("content") or record.get("text"))
    return ""


def _model_name(record: dict[str, Any]) -> str:
    for key in ("model", "modelName", "model_name", "modelId", "model_id"):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return _normalize_model(value)
    message = record.get("message")
    if isinstance(message, dict):
        value = message.get("model")
        if isinstance(value, str) and value.strip():
            return _normalize_model(value)
    return ""


def _normalize_model(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if not text:
        return ""
    if text.startswith("{"):
        try:
            decoded = json.loads(text)
        except json.JSONDecodeError:
            return text
        if isinstance(decoded, dict):
            model_id = decoded.get("id") or decoded.get("model") or decoded.get("name")
            variant = decoded.get("variant")
            if isinstance(model_id, str) and model_id.strip():
                if isinstance(variant, str) and variant.strip() and variant not in {"default", "high"}:
                    return f"{model_id.strip()}:{variant.strip()}"
                return model_id.strip()
    return text


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "\n".join(parts)
    return ""


def _is_codex_record(record: dict[str, Any]) -> bool:
    payload = record.get("payload")
    if isinstance(record.get("session_id"), str) and isinstance(record.get("text"), str):
        return True
    if not isinstance(payload, dict):
        return False
    if record.get("type") in {"session_meta", "turn_context"}:
        return True
    return payload.get("type") in {
        "custom_tool_call",
        "function_call",
        "message",
        "patch_apply_end",
        "token_count",
        "user_message",
    }


def _codex_prompt_text(record: dict[str, Any], payload: dict[str, Any]) -> str:
    if isinstance(record.get("text"), str):
        text = record["text"]
        return "" if _is_codex_context_text(text) else text
    if payload.get("type") == "user_message":
        text = str(payload.get("message") or "")
        return "" if _is_codex_context_text(text) else text
    if payload.get("type") == "message" and payload.get("role") == "user":
        text = _content_to_text(payload.get("content"))
        return "" if _is_codex_context_text(text) else text
    return ""


def _codex_token_usage(payload: dict[str, Any]) -> dict[str, int] | None:
    if payload.get("type") != "token_count":
        return None
    info = payload.get("info")
    if not isinstance(info, dict):
        return None
    usage = info.get("last_token_usage") or info.get("total_token_usage")
    if not isinstance(usage, dict):
        return None
    input_tokens = int(usage.get("input_tokens") or 0)
    output_tokens = int(usage.get("output_tokens") or 0)
    total_tokens = int(usage.get("total_tokens") or input_tokens + output_tokens)
    if not total_tokens:
        return None
    return {"input_tokens": input_tokens, "output_tokens": output_tokens, "total_tokens": total_tokens}


def _codex_timestamp(record: dict[str, Any], payload: dict[str, Any]) -> str:
    value = record.get("timestamp") or payload.get("timestamp") or record.get("ts") or ""
    if isinstance(value, int | float):
        return datetime.fromtimestamp(value, timezone.utc).isoformat()
    return str(value)


def _is_codex_context_text(text: str) -> bool:
    stripped = text.strip()
    return stripped.startswith("<environment_context>") or stripped.startswith("<system_context>")


def _dedupe_codex_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduped: list[dict[str, Any]] = []
    indexes: dict[tuple[Any, ...], int] = {}
    for event in events:
        key = (
            event.get("session_id"),
            event.get("timestamp"),
            str(event.get("prompt_text") or "").strip(),
            event.get("source_file"),
            event.get("cwd"),
        )
        current_index = indexes.get(key)
        if current_index is None:
            indexes[key] = len(deduped)
            deduped.append(event)
            continue

        if _codex_event_precedence(event) > _codex_event_precedence(deduped[current_index]):
            deduped[current_index] = event
    return deduped


def _codex_event_precedence(event: dict[str, Any]) -> tuple[int, int, int, int]:
    input_tokens = int(event.get("input_tokens") or 0)
    output_tokens = int(event.get("output_tokens") or 0)
    total_tokens = int(event.get("total_tokens") or 0)
    source_line = int(event.get("source_line") or 0)
    return (1 if input_tokens or output_tokens else 0, total_tokens, input_tokens + output_tokens, source_line)


def _codex_referenced_files(record: dict[str, Any], payload: dict[str, Any], cwd: str | None) -> list[str]:
    files: list[str] = []
    root = cwd or ""

    if payload.get("type") == "patch_apply_end":
        changes = payload.get("changes")
        if isinstance(changes, dict):
            files.extend(str(path) for path in changes if isinstance(path, str))

    if payload.get("type") in {"function_call", "custom_tool_call"}:
        files.extend(_codex_paths_from_tool_payload(payload, root))

    if not files:
        files.extend(_referenced_files(record))
        files.extend(_referenced_files(payload))

    return _unique_referenced_files(files, root)


def _codex_paths_from_tool_payload(payload: dict[str, Any], root: str) -> list[str]:
    paths: list[str] = []
    tool_name = str(payload.get("name") or "")
    arguments = payload.get("arguments")
    input_data = payload.get("input")

    if isinstance(arguments, str):
        decoded = _json_object(arguments)
        if isinstance(decoded, dict):
            paths.extend(_codex_paths_from_tool_args(decoded, root))
        else:
            paths.extend(_paths_from_patch_text(arguments))
            paths.extend(_paths_from_command(arguments, root))

    if isinstance(input_data, str):
        paths.extend(_paths_from_patch_text(input_data))
        if tool_name != "apply_patch":
            paths.extend(_paths_from_command(input_data, root))
    elif isinstance(input_data, dict):
        paths.extend(_codex_paths_from_tool_args(input_data, root))

    return paths


def _codex_paths_from_tool_args(args: dict[str, Any], root: str) -> list[str]:
    paths: list[str] = []
    command = args.get("cmd")
    if isinstance(command, str):
        paths.extend(_paths_from_command(command, root))

    patch = args.get("patch") or args.get("input")
    if isinstance(patch, str):
        paths.extend(_paths_from_patch_text(patch))

    for key, value in args.items():
        if key in {"cmd", "command", "output", "stdout", "stderr", "workdir", "cwd"}:
            continue
        if _is_path_key(key):
            paths.extend(_paths_from_value(value))
    return paths


def _json_object(value: str) -> dict[str, Any] | None:
    try:
        decoded = json.loads(value)
    except json.JSONDecodeError:
        return None
    return decoded if isinstance(decoded, dict) else None


def _is_path_key(key: str) -> bool:
    lowered = key.lower()
    return lowered in {"file", "filename", "filepath", "files", "path", "paths"} or lowered.endswith(
        ("_file", "_files", "_path", "_paths")
    )


def _paths_from_value(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(item) for item in value if isinstance(item, str)]
    if isinstance(value, dict):
        paths: list[str] = []
        for key, nested in value.items():
            if _is_path_key(str(key)):
                paths.extend(_paths_from_value(nested))
        return paths
    return []


def _paths_from_patch_text(value: str) -> list[str]:
    paths: list[str] = []
    for line in value.splitlines():
        match = re.match(r"\*\*\* (?:Add|Delete|Update) File: (.+)$", line.strip())
        if match:
            paths.append(match.group(1).strip())
    return paths


def _paths_from_command(command: str, root: str) -> list[str]:
    paths: list[str] = []
    try:
        tokens = shlex.split(command)
    except ValueError:
        tokens = command.split()
    for token in tokens:
        cleaned = token.strip("'\"`:,;()[]{}")
        if cleaned.startswith("-") or cleaned in {".", ".."}:
            continue
        if "=" in cleaned and not cleaned.startswith(("/", "./", "../", "~")):
            cleaned = cleaned.rsplit("=", 1)[-1]
        if _looks_like_referenced_file(cleaned, root):
            paths.append(cleaned)
    return paths


def _merge_referenced_files(event: dict[str, Any], references: list[str]) -> None:
    root = str(event.get("cwd") or "")
    existing = event.get("referenced_files")
    merged = existing if isinstance(existing, list) else []
    event["referenced_files"] = _unique_referenced_files([*merged, *references], root)


def _unique_referenced_files(paths: list[str], root: str) -> list[str]:
    files: list[str] = []
    seen: set[str] = set()
    for path in paths:
        if _looks_like_referenced_file(path, root) and path not in seen:
            files.append(path)
            seen.add(path)
    return files


def _parse_opencode_history_records(path: Path, records: list[tuple[int, dict[str, Any]]]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for index, record in records:
        text = str(record.get("input") or "").strip()
        if not text:
            continue
        total_tokens, usage_source = estimate_tokens_with_source(text)
        events.append(
            {
                "session_id": "history",
                "provider": "opencode",
                "model": "",
                "timestamp": "",
                "prompt_text": text,
                "input_tokens": 0,
                "output_tokens": 0,
                "total_tokens": total_tokens,
                "usage_source": usage_source,
                "event_type": "user_prompt",
                "cwd": None,
                "referenced_files": [],
                "source_file": str(path),
                "source_line": index,
            }
        )
    return events


def _is_opencode_history_record(record: dict[str, Any]) -> bool:
    return isinstance(record.get("input"), str) and isinstance(record.get("parts"), list)


def _timestamp_from_millis(value: Any) -> str:
    if isinstance(value, int | float):
        return datetime.fromtimestamp(float(value) / 1000, timezone.utc).isoformat()
    return str(value or "")


def _opencode_referenced_files(reference_parts: Any, cwd: Any) -> list[str]:
    if not isinstance(reference_parts, str) or not reference_parts.strip():
        return []

    root = str(cwd or "")
    files: list[str] = []
    seen: set[str] = set()
    for line in reference_parts.splitlines():
        try:
            part = json.loads(line)
        except json.JSONDecodeError:
            continue
        for path in _opencode_paths_from_part(part):
            if _looks_like_referenced_file(path, root) and path not in seen:
                files.append(path)
                seen.add(path)
    return files


def _opencode_paths_from_part(part: dict[str, Any]) -> list[str]:
    paths: list[str] = []
    part_type = part.get("type")
    if part_type == "patch" and isinstance(part.get("files"), list):
        paths.extend(str(path) for path in part["files"] if isinstance(path, str))
    if part_type == "file":
        source = part.get("source")
        if isinstance(source, dict) and isinstance(source.get("path"), str):
            paths.append(source["path"])
        elif isinstance(part.get("filename"), str):
            paths.append(part["filename"])
    if part_type == "tool":
        state = part.get("state")
        input_data = state.get("input") if isinstance(state, dict) else None
        if isinstance(input_data, dict):
            for key in ("filePath", "path"):
                if isinstance(input_data.get(key), str):
                    paths.append(input_data[key])
            files = input_data.get("files")
            if isinstance(files, list):
                paths.extend(str(path) for path in files if isinstance(path, str))
    return paths


def _looks_like_referenced_file(path: str, root: str) -> bool:
    value = path.strip()
    if not value or value.startswith(("data:", "http://", "https://")):
        return False
    if root and _normalize_path(Path(value)) == _normalize_path(Path(root)):
        return False
    name = Path(value).name
    if not name or name in {".", ".."}:
        return False
    if name in {"Dockerfile", "Makefile", "Rakefile", "Gemfile", "Procfile"}:
        return True
    return "." in name


def _is_supported_log_file(path: Path) -> bool:
    return path.suffix == ".jsonl" or path.name == "opencode.db"


def _int_first(record: dict[str, Any], usage: dict[str, Any], keys: tuple[str, ...]) -> int:
    for key in keys:
        value = usage.get(key, record.get(key))
        if isinstance(value, int):
            return value
        if isinstance(value, str) and value.isdigit():
            return int(value)
    return 0


def _referenced_files(record: dict[str, Any]) -> list[str]:
    files = record.get("referencedFiles") or record.get("referenced_files") or record.get("files") or []
    if isinstance(files, list):
        return [str(file) for file in files if isinstance(file, str)]
    return []


def _path_matches_project(path: Path, project: Path) -> bool:
    candidate = _normalize_path(path)
    return candidate == project or project in candidate.parents


def _normalize_path(path: Path) -> Path:
    return path.expanduser().resolve(strict=False)


def _project_from_source_file(source_file: Any) -> str | None:
    if not isinstance(source_file, str):
        return None
    parts = Path(source_file).parts
    if ".claude" in parts and "projects" in parts:
        index = parts.index("projects")
        if len(parts) > index + 1:
            return parts[index + 1]
    return None
