from __future__ import annotations

import json
import os
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any


EXACT_USAGE_SOURCES = {"provider_exact", "calculated_from_input_output"}
ESTIMATED_USAGE_SOURCES = {"tokenizer_estimate", "word_estimate"}
COMPLETED_STATES = {"completed", "committed", "merged"}
CONFIDENCE_ORDER = {"none": 0, "low": 1, "medium": 2, "high": 3}


def product_view(
    con: Any,
    *,
    active_project_id: int,
    scope: str | None = None,
    period: str = "7d",
    start: str | None = None,
    end: str | None = None,
) -> dict[str, Any]:
    projects = _projects(con)
    project_ids, selected_scope = _scope(projects, active_project_id, scope)
    period_data = resolve_period(period, start=start, end=end)
    units = work_units(con, project_ids, period_data["start"], period_data["end"])
    comparison_units = work_units(
        con, project_ids, period_data["comparison_start"], period_data["comparison_end"]
    )
    sessions = _sessions(con, project_ids, period_data["start"], period_data["end"])
    health = data_health(con, project_ids, units, sessions)
    attention = needs_attention(con, project_ids, units, health)
    overview = overview_summary(
        units, sessions, health, period_data, attention, comparison_units=comparison_units
    )
    return {
        "meta": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "scope": selected_scope,
            "period": period_data,
            "projects": projects,
            "last_refresh": _last_refresh(con, project_ids),
        },
        "overview": overview,
        "work_units": units,
        "insights": attention,
        "usage": usage_breakdown(con, project_ids, period_data["start"], period_data["end"], units),
        "models": model_comparisons(units),
        "data_health": health,
        "settings": _settings(con, project_ids),
    }


def work_unit_detail(con: Any, work_unit_id: int) -> dict[str, Any] | None:
    row = con.execute(
        """
        select w.*, p.name project_name, p.root_path
        from work_units w join projects p on p.id = w.project_id
        where w.id = ?
        """,
        (work_unit_id,),
    ).fetchone()
    if not row:
        return None
    summary = _enrich_work_unit(con, dict(row), include_detail=True)
    summary["corrections"] = _corrections(con, int(row["project_id"]), work_unit_id)
    return summary


def resolve_period(
    period: str,
    *,
    start: str | None = None,
    end: str | None = None,
    today: date | None = None,
) -> dict[str, str]:
    current = today or datetime.now().astimezone().date()
    if period == "today":
        first = last = current
        label = "Today"
    elif period == "30d":
        first, last, label = current - timedelta(days=29), current, "Last 30 days"
    elif period == "month":
        first, last, label = current.replace(day=1), current, "Current month"
    elif period == "custom":
        first = _parse_date(start, "start")
        last = _parse_date(end, "end")
        if first > last:
            raise ValueError("Custom period start must be on or before end.")
        label = f"{first.isoformat()} to {last.isoformat()}"
    else:
        first, last, label = current - timedelta(days=6), current, "Last 7 days"
        period = "7d"
    duration = (last - first).days + 1
    previous_end = first - timedelta(days=1)
    previous_start = previous_end - timedelta(days=duration - 1)
    return {
        "key": period,
        "label": label,
        "start": first.isoformat(),
        "end": last.isoformat(),
        "comparison_start": previous_start.isoformat(),
        "comparison_end": previous_end.isoformat(),
    }


def work_units(con: Any, project_ids: list[int], start: str, end: str) -> list[dict[str, Any]]:
    if not project_ids:
        return []
    placeholders = _placeholders(project_ids)
    rows = con.execute(
        f"""
        select w.*, p.name project_name, p.root_path
        from work_units w join projects p on p.id = w.project_id
        where w.project_id in ({placeholders})
          and substr(w.started_at, 1, 10) between ? and ?
        order by w.ended_at desc, w.id desc
        """,
        (*project_ids, start, end),
    ).fetchall()
    return [_enrich_work_unit(con, dict(row), include_detail=False) for row in rows]


def overview_summary(
    units: list[dict[str, Any]],
    sessions: list[dict[str, Any]],
    health: dict[str, Any],
    period: dict[str, str],
    attention: list[dict[str, Any]],
    *,
    comparison_units: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    determinable = [unit for unit in units if unit["delivery_state"] != "unknown" or unit["status"] != "unknown"]
    completed = [unit for unit in units if unit["completed"]]
    validated = [unit for unit in completed if unit["validation"]["current_passed"]]
    validated_all = [unit for unit in units if unit["validation"]["current_passed"]]
    delivery_movement = _delivery_movement(units, comparison_units or [])
    connected_sessions = sum(int(unit["usage"]["sessions"]) for unit in units)
    observed_sessions = len(sessions)
    connection_rate = connected_sessions / observed_sessions if observed_sessions else 0

    if not sessions:
        narrative = (
            f"No AI activity was recorded for {period['label'].lower()}. "
            "Run TokenOps during a coding session or review provider setup in Data Health."
        )
        readiness = "collecting"
    elif len(units) < 2 or connection_rate < 0.3:
        narrative = (
            f"TokenOps recorded {observed_sessions} AI session{'s' if observed_sessions != 1 else ''} "
            f"during {period['label'].lower()}, but only {connected_sessions} could be connected to "
            "work units. Add file, Git, or validation evidence before evaluating outcomes."
        )
        readiness = "insufficient"
    else:
        narrative = (
            f"TokenOps connected AI activity to {len(units)} work unit{'s' if len(units) != 1 else ''} "
            f"during {period['label'].lower()}. {len(completed)} had an observed or corrected completed "
            f"outcome, and {len(validated_all)} had current passing validation. "
        )
        if attention:
            narrative += f"{len(attention)} evidence-backed item{'s' if len(attention) != 1 else ''} need review."
        else:
            narrative += "No high-priority workflow issue is supported by the current evidence."
        readiness = "ready" if health["overall"]["level"] == "good" else "partial"

    metrics = [
        _metric(
            "completed",
            "Completed work",
            f"{len(completed)} of {len(determinable)} work units" if determinable else None,
            "Work units with an observed commit/delivery state or a user-confirmed completed outcome.",
            "observed" if all(unit["source"] != "user" for unit in completed) else "user_corrected",
            _sample_confidence(len(determinable)),
            "Open supporting work",
        ),
        _metric(
            "validated",
            "Validated work",
            f"{len(validated)} of {len(completed)} completed units" if completed else None,
            "Completed work units with a current, non-stale, passing validation associated to their evidence.",
            "observed",
            _sample_confidence(len(completed)),
            "Review validation",
        ),
        _metric(
            "delivery_movement",
            "Delivery movement",
            delivery_movement["value"],
            "Change in median observed work-unit duration versus a comparable personal baseline.",
            "estimated",
            delivery_movement["confidence"],
            "Not enough comparable work yet",
        ),
        _metric(
            "tokens_per_validated",
            "AI usage per validated unit",
            _tokens_per_validated(units, validated_all),
            "Attributed AI tokens divided by work units with current passing validation.",
            "observed",
            _sample_confidence(len(validated_all)),
            "Open usage evidence",
        ),
    ]
    return {
        "readiness": readiness,
        "narrative": narrative,
        "metrics": metrics,
        "counts": {
            "work_units": len(units),
            "completed": len(completed),
            "validated": len(validated_all),
            "sessions": observed_sessions,
            "connected_sessions": connected_sessions,
        },
        "setup_checklist": _setup_checklist(units, sessions, health),
    }


def needs_attention(
    con: Any,
    project_ids: list[int],
    units: list[dict[str, Any]],
    health: dict[str, Any],
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    unit_by_id = {int(unit["id"]): unit for unit in units}
    existing_keys: set[tuple[str, int | None]] = set()
    if project_ids:
        placeholders = _placeholders(project_ids)
        stored = con.execute(
            f"""
            select i.*, coalesce(f.state, 'open') feedback_state
            from insights i left join insight_feedback f
              on f.project_id = i.project_id and f.insight_id = i.id
            where i.project_id in ({placeholders})
            order by i.created_at desc, i.id desc
            """,
            project_ids,
        ).fetchall()
        for row in stored:
            if row["feedback_state"] != "open":
                continue
            work_unit_id = int(row["work_unit_id"]) if row["work_unit_id"] is not None else None
            if work_unit_id is not None and work_unit_id not in unit_by_id:
                continue
            affected = []
            if work_unit_id is not None:
                affected = [{"id": work_unit_id, "title": unit_by_id[work_unit_id]["title"]}]
            findings.append({
                "id": int(row["id"]), "type": row["insight_type"], "title": row["title"],
                "observation": row["evidence"], "evidence": row["evidence"],
                "why_it_matters": row["why_it_matters"], "recommendation": row["recommendation"],
                "confidence": row["confidence"], "affected_work_units": affected,
                "created_at": row["created_at"], "state": "open", "evidence_type": "inferred",
                "destination": "work" if affected else "data-health",
            })
            existing_keys.add((str(row["insight_type"]), work_unit_id))
    for unit in units:
        unit_ref = [{"id": unit["id"], "title": unit["title"]}]
        if (
            ("high_tokens_no_change", unit["id"]) not in existing_keys
            and ("high_tokens_no_output", unit["id"]) not in existing_keys
            and unit["usage"]["tokens"] >= 50_000
            and unit["output"]["structural_changes"] <= 0
            and not unit["output"]["files_modified"]
        ):
            findings.append(_finding(
                f"no-output-{unit['id']}", "high_tokens_no_output",
                "High-context activity has no detected implementation output",
                f"{_compact(unit['usage']['tokens'])} tokens were connected to this work unit, but no patch-linked file or structural change was detected.",
                "This may be planning or investigation, but the current evidence cannot connect it to implementation.",
                "Review the work unit, improve provider event capture, or classify it as investigation.",
                "high", unit_ref, "observed",
            ))
        if ("missing_validation", unit["id"]) not in existing_keys and unit["completed"] and not unit["validation"]["recorded"]:
            findings.append(_finding(
                f"missing-validation-{unit['id']}", "missing_validation",
                "Completed work has no recorded validation",
                f"“{unit['title']}” is marked complete, but no test, lint, build, or type-check result is associated.",
                "The delivery outcome is visible, but correctness is not.",
                "Run and record the smallest relevant validation command.",
                "high", unit_ref, "observed",
            ))
        if unit["validation"]["state"] == "stale":
            findings.append(_finding(
                f"stale-validation-{unit['id']}", "stale_validation",
                "Validation may be stale after later changes",
                f"The latest recorded validation for “{unit['title']}” points to older snapshot evidence.",
                "A prior passing check does not establish the current working tree is valid.",
                "Re-run the relevant validation before treating the work as ready.",
                "high", unit_ref, "observed",
            ))
        if ("broad_scope", unit["id"]) not in existing_keys and len(unit["output"]["files_referenced"]) >= 12:
            findings.append(_finding(
                f"broad-scope-{unit['id']}", "broad_scope",
                "A work unit spans a broad file set",
                f"{len(unit['output']['files_referenced'])} files are connected to “{unit['title']}”.",
                "Broad units are harder to attribute and review reliably.",
                "Split the task into coherent outcomes or correct the work-unit boundary.",
                "medium", unit_ref, "inferred",
            ))

    attribution = health["attribution"]
    if attribution["total"] and attribution["unattributed_percent"] >= 30:
        findings.append(_finding(
            "high-unattributed", "high_unattributed_usage",
            "A large share of change evidence is unattributed",
            f"{attribution['unattributed_percent']}% of structural attribution records have no supported session match.",
            "Outcome comparisons are unreliable when changes cannot be connected to activity.",
            "Review unattributed activity and improve file or patch capture.",
            "high", [], "observed", destination="data-health",
        ))
    for provider in health["providers"]:
        if provider["status"] in {"broken", "warning"}:
            findings.append(_finding(
                f"provider-{provider['provider']}", "provider_problem",
                f"{provider['provider']} collection needs attention",
                provider["explanation"],
                "Missing or malformed provider events reduce coverage for every downstream conclusion.",
                provider["action"],
                "high", [], "observed", destination="data-health",
            ))
    priority = {"high": 3, "medium": 2, "low": 1}
    return sorted(findings, key=lambda row: (priority[row["confidence"]], row["type"]), reverse=True)


def data_health(
    con: Any,
    project_ids: list[int],
    units: list[dict[str, Any]],
    sessions: list[dict[str, Any]],
) -> dict[str, Any]:
    if not project_ids:
        return _empty_health()
    placeholders = _placeholders(project_ids)
    exact = sum(int(row["total_tokens"] or 0) for row in sessions if row["usage_source"] in EXACT_USAGE_SOURCES)
    estimated = sum(int(row["total_tokens"] or 0) for row in sessions if row["usage_source"] in ESTIMATED_USAGE_SOURCES)
    total_tokens = sum(int(row["total_tokens"] or 0) for row in sessions)
    unknown = max(0, total_tokens - exact - estimated)
    attribution_rows = con.execute(
        f"""
        select method, confidence_score, corrected_by_user, count(*) count
        from attributions where project_id in ({placeholders})
        group by method, confidence_score, corrected_by_user
        """,
        project_ids,
    ).fetchall()
    direct = likely = corrected = unattributed = 0
    for row in attribution_rows:
        count = int(row["count"])
        if int(row["corrected_by_user"] or 0):
            corrected += count
        elif row["method"] == "unattributed":
            unattributed += count
        elif float(row["confidence_score"] or 0) >= 0.7:
            direct += count
        else:
            likely += count
    attribution_total = direct + likely + corrected + unattributed
    providers = [_provider_health(dict(row)) for row in con.execute(
        f"select * from provider_parsers where project_id in ({placeholders}) order by provider",
        project_ids,
    ).fetchall()]
    validated = sum(1 for unit in units if unit["validation"]["current_passed"])
    readiness_points = [
        _percent(exact, total_tokens) >= 70 if total_tokens else False,
        _percent(direct + corrected, attribution_total) >= 50 if attribution_total else False,
        validated > 0,
        bool(providers) and all(row["status"] not in {"broken"} for row in providers),
    ]
    score = sum(readiness_points)
    level = "good" if score >= 3 else "needs_improvement" if score >= 1 else "collecting"
    return {
        "overall": {
            "level": level,
            "label": {"good": "Good", "needs_improvement": "Needs improvement", "collecting": "Collecting evidence"}[level],
            "explanation": _health_explanation(level, len(sessions), len(units)),
        },
        "usage": {
            "total_tokens": total_tokens,
            "exact_tokens": exact,
            "estimated_tokens": estimated,
            "unknown_tokens": unknown,
            "exact_percent": _percent(exact, total_tokens),
            "estimated_percent": _percent(estimated, total_tokens),
            "unknown_percent": _percent(unknown, total_tokens),
        },
        "attribution": {
            "total": attribution_total,
            "direct": direct,
            "likely": likely,
            "user_corrected": corrected,
            "unattributed": unattributed,
            "direct_percent": _percent(direct, attribution_total),
            "likely_percent": _percent(likely, attribution_total),
            "corrected_percent": _percent(corrected, attribution_total),
            "unattributed_percent": _percent(unattributed, attribution_total),
        },
        "validation": {
            "work_units": len(units),
            "current_validated": validated,
            "coverage_percent": _percent(validated, len(units)),
        },
        "providers": providers,
        "missing_evidence": _missing_evidence(total_tokens, attribution_total, validated, units, providers),
    }


def usage_breakdown(
    con: Any,
    project_ids: list[int],
    start: str,
    end: str,
    units: list[dict[str, Any]],
) -> dict[str, Any]:
    sessions = _sessions(con, project_ids, start, end)
    project_names = {row["id"]: row["name"] for row in _projects(con)}
    by_provider: Counter[str] = Counter()
    by_model: Counter[tuple[str, str]] = Counter()
    by_project: Counter[int] = Counter()
    by_date: Counter[str] = Counter()
    input_tokens = output_tokens = 0
    for row in sessions:
        tokens = int(row["total_tokens"] or 0)
        by_provider[str(row["provider"])] += tokens
        by_model[(str(row["provider"]), str(row["model"] or "unknown"))] += tokens
        by_project[int(row["project_id"])] += tokens
        by_date[str(row["timestamp"])[:10]] += tokens
        input_tokens += int(row["input_tokens"] or 0)
        output_tokens += int(row["output_tokens"] or 0)
    validated_tokens = sum(unit["usage"]["tokens"] for unit in units if unit["validation"]["current_passed"])
    connected_tokens = sum(unit["usage"]["tokens"] for unit in units)
    total = sum(by_provider.values())
    price = float(os.getenv("TOKENOPS_USD_PER_1M_TOKENS") or 0)
    return {
        "totals": {
            "tokens": total,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "connected_tokens": connected_tokens,
            "unconnected_tokens": max(0, total - connected_tokens),
            "validated_tokens": validated_tokens,
            "estimated_cost_usd": round(total / 1_000_000 * price, 4) if price else None,
            "cost_evidence": "estimated" if price else "unavailable",
        },
        "by_provider": [{"provider": key, "tokens": value} for key, value in by_provider.most_common()],
        "by_model": [
            {"provider": key[0], "model": key[1], "tokens": value}
            for key, value in by_model.most_common()
        ],
        "by_project": [
            {"project_id": key, "project": project_names.get(key, "Unknown"), "tokens": value}
            for key, value in by_project.most_common()
        ],
        "by_date": [{"date": key, "tokens": by_date[key]} for key in sorted(by_date)],
        "folder_note": "Folder attribution is approximate because provider file references may be incomplete.",
    }


def model_comparisons(units: list[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for unit in units:
        for provider_model in unit["usage"]["provider_models"]:
            groups[(unit["category"], provider_model["provider"], provider_model["model"])].append(unit)
    rows = []
    for (category, provider, model), samples in groups.items():
        count = len(samples)
        completed = [unit for unit in samples if unit["completed"]]
        validated = [unit for unit in samples if unit["validation"]["current_passed"]]
        token_values = [unit["usage"]["tokens"] for unit in completed]
        validated_token_values = [unit["usage"]["tokens"] for unit in validated]
        durations = [unit["duration_seconds"] for unit in completed if unit["duration_seconds"] is not None]
        first_pass_samples = [unit for unit in validated if unit["validation"]["first_pass"] is not None]
        rows.append({
            "category": category,
            "provider": provider,
            "model": model,
            "sample_size": count,
            "confidence": _model_confidence(count),
            "median_tokens_completed": _median(token_values),
            "median_tokens_validated": _median(validated_token_values),
            "first_pass_rate": _percent(
                sum(1 for unit in first_pass_samples if unit["validation"]["first_pass"]),
                len(first_pass_samples),
            ) if first_pass_samples else None,
            "completion_rate": _percent(len(completed), count) if count else None,
            "median_duration_seconds": _median(durations),
            "rework_cycles": None,
            "warning": "Observational only; task difficulty and developer context are not controlled.",
        })
    rows.sort(key=lambda row: (row["category"], -row["sample_size"], row["model"]))
    comparable = [row for row in rows if row["sample_size"] >= 5]
    return {
        "rows": rows,
        "comparable_categories": len({row["category"] for row in comparable}),
        "summary": (
            "Comparable model evidence is available. Interpret differences within each work category."
            if comparable
            else "Complete at least five comparable work units before comparing models."
        ),
    }


def _enrich_work_unit(con: Any, unit: dict[str, Any], *, include_detail: bool) -> dict[str, Any]:
    work_unit_id = int(unit["id"])
    sessions = [
        _decode_session(row)
        for row in con.execute(
            """
            select s.*, coalesce(i.task_type, w.task_type, 'other') inferred_task_type,
                   coalesce(sc.weighted_delta, 0) weighted_delta,
                   coalesce(sc.semantic_churn, 0) semantic_churn,
                   sc.after_snapshot_id
            from work_unit_sessions wus
            join sessions s on s.id = wus.session_id
            join work_units w on w.id = wus.work_unit_id
            left join intents i on i.session_row_id = s.id
            left join scores sc on sc.session_row_id = s.id
            where wus.work_unit_id = ? order by s.timestamp, s.id
            """,
            (work_unit_id,),
        ).fetchall()
    ]
    session_ids = [int(row["id"]) for row in sessions]
    provider_session_ids = sorted({str(row["session_id"]) for row in sessions if row["session_id"]})
    files_referenced = sorted({str(path) for row in sessions for path in row["referenced_files"]})
    attributions = _attributions(con, session_ids)
    files_modified = sorted({row["file_path"] for row in attributions if row["method"] != "unattributed" and row["file_path"]})
    validations = _validations(con, int(unit["project_id"]), work_unit_id, session_ids)
    snapshots = {str(row["after_snapshot_id"]) for row in sessions if row.get("after_snapshot_id")}
    validation = _validation_state(validations, snapshots)
    usage = _unit_usage(sessions)
    commit = str(unit.get("commit_sha") or "")
    completed = str(unit.get("status") or "").lower() == "completed" or str(unit.get("outcome") or "").lower() in COMPLETED_STATES or bool(commit)
    delivery_state, delivery_evidence = _delivery_state(unit, files_modified)
    attribution_state = (
        "user_corrected" if int(unit.get("user_corrected") or 0)
        else "direct" if float(unit.get("grouping_confidence") or 0) >= 0.9
        else "likely" if sessions else "unattributed"
    )
    started_at, ended_at = str(unit["started_at"]), str(unit["ended_at"])
    duration_seconds = _duration(started_at, ended_at)
    result = {
        "id": work_unit_id,
        "project_id": int(unit["project_id"]),
        "project": unit.get("project_name") or "Project",
        "root_path": unit.get("root_path") or "",
        "title": unit["generated_title"],
        "status": unit.get("status") or "unknown",
        "started_at": started_at,
        "ended_at": ended_at,
        "duration_seconds": duration_seconds,
        "branch": unit.get("branch_name") or "",
        "commit": commit,
        "pull_request": None,
        "outcome": unit.get("outcome") or "unknown",
        "completed": completed,
        "delivery_state": delivery_state,
        "delivery_evidence": delivery_evidence,
        "category": unit.get("task_type") or "other",
        "grouping_confidence": round(float(unit.get("grouping_confidence") or 0), 2),
        "confidence": _unit_confidence(float(unit.get("grouping_confidence") or 0), validation, delivery_state),
        "attribution_state": attribution_state,
        "attribution_explanation": _attribution_explanation(attribution_state, sessions, files_referenced),
        "source": unit.get("source") or "automatic",
        "usage": usage,
        "output": {
            "files_referenced": files_referenced,
            "files_modified": files_modified,
            "structural_changes": sum(int(row.get("weighted_delta") or 0) for row in sessions),
            "tests_referenced": [path for path in files_referenced if _file_kind(path) == "test"],
            "documentation_referenced": [path for path in files_referenced if _file_kind(path) == "documentation"],
            "configuration_referenced": [path for path in files_referenced if _file_kind(path) == "configuration"],
            "evidence_type": "observed" if files_modified else "inferred" if files_referenced else "unavailable",
        },
        "validation": validation,
        "rework": {
            "cycles": _rework_cycles(con, provider_session_ids, validations),
            "repeat_scope_count": sum(int(row.get("semantic_churn") or 0) for row in sessions),
            "confidence": "low" if validations else "insufficient",
        },
    }
    if include_detail:
        raw_events = _raw_events(con, int(unit["project_id"]), provider_session_ids)
        result["activity"] = _activity_summary(raw_events, sessions)
        result["sessions"] = [
            {
                "id": row["id"], "provider": row["provider"], "model": row["model"] or "unknown",
                "timestamp": row["timestamp"], "tokens": row["total_tokens"],
                "usage_source": row["usage_source"], "prompt": row["prompt_text"],
                "files": row["referenced_files"], "evidence_type": "observed",
            }
            for row in sessions
        ]
        result["changes"] = attributions
        result["timeline"] = _timeline(unit, sessions, raw_events, validations, attributions)
    return result


def _sessions(con: Any, project_ids: list[int], start: str, end: str) -> list[dict[str, Any]]:
    if not project_ids:
        return []
    placeholders = _placeholders(project_ids)
    return [
        _decode_session(row)
        for row in con.execute(
            f"""
            select * from sessions where project_id in ({placeholders})
              and substr(timestamp, 1, 10) between ? and ?
            order by timestamp
            """,
            (*project_ids, start, end),
        ).fetchall()
    ]


def _unit_usage(sessions: list[dict[str, Any]]) -> dict[str, Any]:
    total = sum(int(row["total_tokens"] or 0) for row in sessions)
    exact = sum(int(row["total_tokens"] or 0) for row in sessions if row["usage_source"] in EXACT_USAGE_SOURCES)
    estimated = sum(int(row["total_tokens"] or 0) for row in sessions if row["usage_source"] in ESTIMATED_USAGE_SOURCES)
    provider_models: Counter[tuple[str, str]] = Counter()
    for row in sessions:
        provider_models[(str(row["provider"]), str(row["model"] or "unknown"))] += int(row["total_tokens"] or 0)
    return {
        "tokens": total,
        "sessions": len(sessions),
        "exact_tokens": exact,
        "estimated_tokens": estimated,
        "unknown_tokens": max(0, total - exact - estimated),
        "exact_percent": _percent(exact, total),
        "provider_models": [
            {"provider": key[0], "model": key[1], "tokens": value}
            for key, value in provider_models.most_common()
        ],
        "evidence_type": "observed",
    }


def _validations(con: Any, project_id: int, work_unit_id: int, session_ids: list[int]) -> list[dict[str, Any]]:
    clauses = ["work_unit_id = ?"]
    params: list[Any] = [work_unit_id]
    if session_ids:
        clauses.append(f"session_id in ({_placeholders(session_ids)})")
        params.extend(session_ids)
    rows = con.execute(
        f"""
        select * from quality_checks
        where project_id = ? and ({' or '.join(clauses)})
        order by created_at, id
        """,
        (project_id, *params),
    ).fetchall()
    return [dict(row) for row in rows]


def _validation_state(validations: list[dict[str, Any]], snapshots: set[str]) -> dict[str, Any]:
    if not validations:
        return {
            "state": "not_recorded", "recorded": False, "current_passed": False,
            "first_pass": None, "checks": [], "evidence_type": "unavailable",
        }
    checks = []
    for row in validations:
        stale = bool(row.get("snapshot_id") and snapshots and row["snapshot_id"] not in snapshots)
        checks.append({
            "id": row["id"], "name": row["name"], "type": row["validation_type"],
            "status": row["status"], "command": row["command"], "created_at": row["created_at"],
            "duration_ms": row["duration_ms"], "snapshot_id": row.get("snapshot_id"),
            "commit": row.get("commit_sha"), "stale": stale, "evidence_type": "observed",
        })
    latest = checks[-1]
    state = "stale" if latest["stale"] else latest["status"]
    return {
        "state": state,
        "recorded": True,
        "current_passed": state == "passed",
        "first_pass": checks[0]["status"] == "passed" and not checks[0]["stale"],
        "checks": checks,
        "evidence_type": "observed",
    }


def _attributions(con: Any, session_ids: list[int]) -> list[dict[str, Any]]:
    if not session_ids:
        return []
    rows = con.execute(
        f"""
        select * from attributions where session_id in ({_placeholders(session_ids)})
        order by created_at, id
        """,
        session_ids,
    ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["evidence"] = json.loads(item.pop("evidence_json") or "{}")
        item["attribution_state"] = (
            "user_corrected" if item["corrected_by_user"]
            else "direct" if float(item["confidence_score"] or 0) >= 0.7
            else "likely" if item["method"] != "unattributed"
            else "unattributed"
        )
        result.append(item)
    return result


def _raw_events(con: Any, project_id: int, provider_session_ids: list[str]) -> list[dict[str, Any]]:
    if not provider_session_ids:
        return []
    rows = con.execute(
        f"""
        select id, provider, provider_session_id, event_type, event_timestamp,
               imported_at, raw_payload
        from raw_events where project_id = ?
          and provider_session_id in ({_placeholders(provider_session_ids)})
        order by coalesce(nullif(event_timestamp, ''), imported_at), id
        """,
        (project_id, *provider_session_ids),
    ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        payload = json.loads(item.pop("raw_payload") or "{}")
        item["command"] = _find_value(payload, {"command", "cmd"})
        item["path"] = _find_value(payload, {"path", "file_path", "file"})
        result.append(item)
    return result


def _activity_summary(raw_events: list[dict[str, Any]], sessions: list[dict[str, Any]]) -> dict[str, Any]:
    counts = Counter(str(row["event_type"]) for row in raw_events)
    return {
        "prompts": len(sessions),
        "tool_calls": sum(counts[key] for key in counts if "tool" in key),
        "commands": counts.get("command", 0),
        "patch_events": counts.get("patch", 0),
        "file_events": sum(counts[key] for key in counts if "file" in key),
        "event_counts": dict(counts),
        "evidence_type": "observed",
    }


def _timeline(
    unit: dict[str, Any],
    sessions: list[dict[str, Any]],
    raw_events: list[dict[str, Any]],
    validations: list[dict[str, Any]],
    attributions: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = [{
        "timestamp": unit["started_at"], "type": "work_unit_started",
        "title": "Work unit boundary inferred", "detail": "Sessions were grouped using provider, file, or directory evidence.",
        "evidence_type": "user_corrected" if unit.get("user_corrected") else "inferred",
    }]
    for session in sessions:
        rows.append({
            "timestamp": session["timestamp"], "type": "session",
            "title": f"{session['provider']} session observed",
            "detail": f"{session['model'] or 'unknown model'} · {_compact(session['total_tokens'])} tokens",
            "evidence_type": "observed",
        })
    for event in raw_events:
        detail = event.get("command") or event.get("path") or event["provider"]
        rows.append({
            "timestamp": event["event_timestamp"] or event["imported_at"],
            "type": event["event_type"], "title": _event_title(event["event_type"]),
            "detail": str(detail), "evidence_type": "observed",
        })
    for check in validations:
        rows.append({
            "timestamp": check["created_at"], "type": "validation",
            "title": f"{check['validation_type']} {check['status']}",
            "detail": check["command"], "evidence_type": "observed",
        })
    for attribution in attributions:
        rows.append({
            "timestamp": attribution["created_at"], "type": "change_attributed",
            "title": f"{attribution['change_type'].title()} change connected",
            "detail": attribution["file_path"] or attribution["node_identity"],
            "evidence_type": attribution["attribution_state"],
        })
    if unit.get("commit_sha"):
        rows.append({
            "timestamp": unit["ended_at"], "type": "commit",
            "title": "Commit associated", "detail": str(unit["commit_sha"])[:12],
            "evidence_type": "observed",
        })
    return sorted(rows, key=lambda row: (str(row["timestamp"]), row["type"]))


def _rework_cycles(con: Any, provider_session_ids: list[str], validations: list[dict[str, Any]]) -> int | None:
    if len(validations) < 2 or not provider_session_ids:
        return None
    failures = sum(1 for row in validations[:-1] if row["status"] == "failed")
    return failures if validations[-1]["status"] == "passed" else None


def _delivery_state(unit: dict[str, Any], files_modified: list[str]) -> tuple[str, str]:
    outcome = str(unit.get("outcome") or "unknown").lower()
    if outcome in {"merged", "reverted", "abandoned", "committed"}:
        return outcome, "user_corrected" if unit.get("user_corrected") else "observed"
    if unit.get("commit_sha"):
        return "committed", "observed"
    if str(unit.get("status") or "").lower() == "completed":
        return "completed", "user_corrected" if unit.get("user_corrected") else "inferred"
    if files_modified:
        return "working_tree_only", "inferred"
    return "unknown", "unavailable"


def _provider_health(row: dict[str, Any]) -> dict[str, Any]:
    last_event = row.get("last_successful_event")
    age_hours = None
    if last_event:
        try:
            parsed = datetime.fromisoformat(str(last_event).replace("Z", "+00:00"))
            age_hours = round((datetime.now(timezone.utc) - parsed.astimezone(timezone.utc)).total_seconds() / 3600, 1)
        except ValueError:
            pass
    if row.get("last_error"):
        status = "broken"
        explanation = str(row["last_error"])
        action = "Inspect the parser error and provider log format."
    elif int(row.get("unknown_events") or 0) > 0 or int(row.get("events_skipped") or 0) > 0:
        status = "warning"
        explanation = f"{row.get('unknown_events', 0)} unknown and {row.get('events_skipped', 0)} skipped events."
        action = "Review skipped and unknown provider events."
    elif int(row.get("events_processed") or 0) <= 0:
        status = "no_recent_data"
        explanation = "No supported events have been processed."
        action = "Use the provider in the monitored project or verify its log path."
    elif age_hours is not None and age_hours > 48:
        status = "delayed"
        explanation = f"The last supported event was observed {age_hours:g} hours ago."
        action = "Check whether the provider is still writing to the configured log path."
    else:
        status = "healthy"
        explanation = "Supported events are being parsed without a recorded error."
        action = "No action required."
    return {
        "provider": row["provider"], "status": status, "last_event": last_event,
        "parser_version": row["parser_version"], "processed": row["events_processed"],
        "skipped": row["events_skipped"], "unknown": row["unknown_events"],
        "last_error": row["last_error"], "explanation": explanation, "action": action,
    }


def _projects(con: Any) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        select id, name, root_path, repository_remote, default_branch,
               created_at, last_activity_at, settings_json
        from projects order by coalesce(last_activity_at, created_at) desc, id desc
        """
    ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["settings"] = json.loads(item.pop("settings_json") or "{}")
        result.append(item)
    return result


def _scope(projects: list[dict[str, Any]], active_project_id: int, scope: str | None) -> tuple[list[int], dict[str, Any]]:
    if scope == "all":
        return [int(row["id"]) for row in projects], {"type": "all", "id": "all", "label": "All projects"}
    try:
        requested = int(scope) if scope else active_project_id
    except ValueError:
        requested = active_project_id
    project = next((row for row in projects if int(row["id"]) == requested), None)
    if project is None:
        project = next((row for row in projects if int(row["id"]) == active_project_id), projects[0] if projects else None)
    if project is None:
        return [], {"type": "project", "id": None, "label": "No project"}
    return [int(project["id"])], {"type": "project", "id": int(project["id"]), "label": project["name"]}


def _settings(con: Any, project_ids: list[int]) -> dict[str, Any]:
    if len(project_ids) != 1:
        return {
            "scope": "all", "privacy_mode": "mixed", "retention_days": None,
            "prompt_storage": "Varies by project", "source_storage": "Hashes and structural metadata; not full source",
            "network": "Core collection is local; optional integrations may use the network.",
        }
    row = con.execute("select settings_json from projects where id = ?", (project_ids[0],)).fetchone()
    settings = json.loads(row["settings_json"] or "{}") if row else {}
    mode = settings.get("mode", "local_full")
    return {
        "scope": "project", "privacy_mode": mode, "retention_days": settings.get("retention_days"),
        "prompt_storage": "Redacted" if mode == "strict_metadata" else "Stored locally",
        "source_storage": "File paths, hashes, and structural metadata; not full source uploads",
        "network": "Core collection is local. GitHub, Gemini, and cloud publishing are optional.",
        "validation_commands": settings.get("validation_commands", []),
        "exclusions": settings.get("exclusions", []),
    }


def _last_refresh(con: Any, project_ids: list[int]) -> str | None:
    if not project_ids:
        return None
    placeholders = _placeholders(project_ids)
    row = con.execute(
        f"""
        select max(value) latest from (
          select max(imported_at) value from raw_events where project_id in ({placeholders})
          union all
          select max(updated_at) value from provider_parsers where project_id in ({placeholders})
          union all
          select max(created_at) value from snapshots where project_id in ({placeholders})
        )
        """,
        (*project_ids, *project_ids, *project_ids),
    ).fetchone()
    return row["latest"] if row else None


def _corrections(con: Any, project_id: int, work_unit_id: int) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        select id, correction_type, changes_json, reason, created_at
        from work_unit_corrections where project_id = ? and work_unit_id = ?
        order by created_at, id
        """,
        (project_id, work_unit_id),
    ).fetchall()
    return [
        {**dict(row), "changes": json.loads(row["changes_json"] or "{}")}
        for row in rows
    ]


def _decode_session(row: Any) -> dict[str, Any]:
    item = dict(row)
    item["referenced_files"] = json.loads(item.get("referenced_files") or "[]")
    return item


def _setup_checklist(units: list[dict[str, Any]], sessions: list[dict[str, Any]], health: dict[str, Any]) -> list[dict[str, Any]]:
    checks = [
        ("provider", "AI provider detected", bool(health["providers"])),
        ("repository", "Repository activity available", bool(units) or bool(sessions)),
        ("work_unit", "First work unit detected", bool(units)),
        ("validation", "First validation recorded", any(unit["validation"]["recorded"] for unit in units)),
        ("delivery", "First delivery outcome associated", any(unit["delivery_state"] not in {"unknown", "working_tree_only"} for unit in units)),
    ]
    return [{"key": key, "label": label, "complete": complete} for key, label, complete in checks]


def _metric(
    key: str,
    label: str,
    value: str | None,
    definition: str,
    evidence_type: str,
    confidence: str,
    empty_message: str,
) -> dict[str, Any]:
    return {
        "key": key, "label": label, "value": value, "available": value is not None,
        "definition": definition, "evidence_type": evidence_type,
        "confidence": confidence, "empty_message": empty_message,
    }


def _finding(
    finding_id: str,
    finding_type: str,
    title: str,
    observation: str,
    why: str,
    recommendation: str,
    confidence: str,
    work_units: list[dict[str, Any]],
    evidence_type: str,
    *,
    destination: str = "work",
) -> dict[str, Any]:
    return {
        "id": finding_id, "type": finding_type, "title": title,
        "observation": observation, "evidence": observation, "why_it_matters": why,
        "recommendation": recommendation, "confidence": confidence,
        "affected_work_units": work_units, "created_at": datetime.now(timezone.utc).isoformat(),
        "state": "open", "evidence_type": evidence_type, "destination": destination,
    }


def _tokens_per_validated(units: list[dict[str, Any]], validated: list[dict[str, Any]]) -> str | None:
    if not validated:
        return None
    validated_ids = {unit["id"] for unit in validated}
    tokens = sum(unit["usage"]["tokens"] for unit in units if unit["id"] in validated_ids)
    return f"{_compact(round(tokens / len(validated)))} tokens"


def _delivery_movement(
    current_units: list[dict[str, Any]], comparison_units: list[dict[str, Any]]
) -> dict[str, Any]:
    current_completed = [
        unit for unit in current_units
        if unit["completed"] and unit["duration_seconds"] is not None
    ]
    categories = {unit["category"] for unit in current_completed}
    baseline = [
        unit for unit in comparison_units
        if unit["completed"]
        and unit["duration_seconds"] is not None
        and unit["category"] in categories
    ]
    if len(current_completed) < 5 or len(baseline) < 5:
        return {"value": None, "confidence": "insufficient"}
    current_median = statistics.median(
        int(unit["duration_seconds"]) for unit in current_completed
    )
    baseline_median = statistics.median(
        int(unit["duration_seconds"]) for unit in baseline
    )
    if baseline_median <= 0:
        return {"value": None, "confidence": "insufficient"}
    change = round((current_median - baseline_median) / baseline_median * 100)
    if change == 0:
        value = "No material change"
    elif change < 0:
        value = f"{abs(change)}% shorter"
    else:
        value = f"{change}% longer"
    samples = min(len(current_completed), len(baseline))
    return {"value": value, "confidence": _sample_confidence(samples)}


def _sample_confidence(samples: int) -> str:
    if samples >= 25:
        return "high"
    if samples >= 10:
        return "medium"
    if samples >= 5:
        return "low"
    return "insufficient"


def _model_confidence(samples: int) -> str:
    return _sample_confidence(samples)


def _unit_confidence(grouping: float, validation: dict[str, Any], delivery_state: str) -> str:
    score = grouping
    if validation["recorded"]:
        score += 0.05
    if delivery_state not in {"unknown", "working_tree_only"}:
        score += 0.05
    if score >= 0.9:
        return "high"
    if score >= 0.7:
        return "medium"
    return "low"


def _attribution_explanation(state: str, sessions: list[dict[str, Any]], files: list[str]) -> str:
    if state == "user_corrected":
        return "A user corrected this automatic work-unit inference; original sessions remain unchanged."
    if state == "direct":
        return "Sessions share a strong provider-session identity; file references are shown separately."
    if state == "likely":
        return f"Sessions were grouped from overlapping files or nearby project context ({len(files)} referenced files)."
    return "TokenOps does not have enough evidence to explain this grouping."


def _health_explanation(level: str, sessions: int, units: int) -> str:
    if not sessions:
        return "No sessions are available in the selected period."
    if level == "good":
        return "Usage provenance, attribution, validation, and provider evidence are sufficient for bounded outcome summaries."
    if units:
        return "Some outcome evidence is available, but missing attribution or validation limits comparisons."
    return "Activity is being collected, but it is not yet connected to engineering outcomes."


def _missing_evidence(
    tokens: int,
    attribution_total: int,
    validated: int,
    units: list[dict[str, Any]],
    providers: list[dict[str, Any]],
) -> list[dict[str, str]]:
    rows = []
    if tokens == 0:
        rows.append({"title": "No usage in this period", "action": "Use a supported coding agent in a monitored project."})
    if attribution_total == 0:
        rows.append({"title": "No structural attribution evidence", "action": "Collect patch/file references and score after a focused session."})
    if units and validated == 0:
        rows.append({"title": "No current validation", "action": "Configure and run a test, lint, build, or type-check command."})
    if not providers:
        rows.append({"title": "No parser-health records", "action": "Run tokenops collect after using a supported provider."})
    return rows


def _empty_health() -> dict[str, Any]:
    return {
        "overall": {"level": "collecting", "label": "Collecting evidence", "explanation": "No project is selected."},
        "usage": {"total_tokens": 0, "exact_tokens": 0, "estimated_tokens": 0, "unknown_tokens": 0,
                  "exact_percent": 0, "estimated_percent": 0, "unknown_percent": 0},
        "attribution": {"total": 0, "direct": 0, "likely": 0, "user_corrected": 0, "unattributed": 0,
                        "direct_percent": 0, "likely_percent": 0, "corrected_percent": 0, "unattributed_percent": 0},
        "validation": {"work_units": 0, "current_validated": 0, "coverage_percent": 0},
        "providers": [], "missing_evidence": [],
    }


def _file_kind(path: str) -> str:
    lowered = path.lower().replace("\\", "/")
    name = Path(lowered).name
    if "test" in name or "/tests/" in lowered:
        return "test"
    if Path(name).suffix in {".md", ".mdx", ".rst"}:
        return "documentation"
    if name in {"pyproject.toml", "package.json", "tsconfig.json", "dockerfile"} or Path(name).suffix in {".yml", ".yaml", ".toml", ".json"}:
        return "configuration"
    return "source"


def _find_value(value: Any, keys: set[str]) -> str:
    if isinstance(value, dict):
        for key, child in value.items():
            if key.lower() in keys and isinstance(child, (str, int, float)):
                return str(child)[:300]
        for child in value.values():
            found = _find_value(child, keys)
            if found:
                return found
    elif isinstance(value, list):
        for child in value:
            found = _find_value(child, keys)
            if found:
                return found
    return ""


def _event_title(event_type: str) -> str:
    labels = {
        "command": "Command observed", "patch": "Patch observed",
        "file_read": "File read", "file_write": "File write",
        "token_update": "Usage update observed", "user_prompt": "Prompt observed",
    }
    return labels.get(event_type, event_type.replace("_", " ").title())


def _parse_date(value: str | None, label: str) -> date:
    if not value:
        raise ValueError(f"Custom period {label} is required.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"Custom period {label} must use YYYY-MM-DD.") from exc


def _duration(start: str, end: str) -> int | None:
    try:
        left = datetime.fromisoformat(start.replace("Z", "+00:00"))
        right = datetime.fromisoformat(end.replace("Z", "+00:00"))
        return max(0, round((right - left).total_seconds()))
    except (ValueError, AttributeError):
        return None


def _median(values: list[int]) -> int | None:
    return round(statistics.median(values)) if values else None


def _percent(numerator: int, denominator: int) -> int:
    return round(numerator / denominator * 100) if denominator else 0


def _compact(value: int) -> str:
    number = float(value or 0)
    for suffix, threshold in (("B", 1_000_000_000), ("M", 1_000_000), ("K", 1_000)):
        if abs(number) >= threshold:
            return f"{number / threshold:.1f}".rstrip("0").rstrip(".") + suffix
    return str(round(number))


def _placeholders(values: list[Any]) -> str:
    return ",".join("?" for _ in values)
