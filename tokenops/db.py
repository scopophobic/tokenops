from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from pathlib import Path
from typing import Any


SCHEMA = """
create table if not exists sessions (
  id integer primary key autoincrement,
  session_id text not null,
  provider text not null,
  model text not null default '',
  timestamp text not null,
  prompt_text text not null,
  input_tokens integer not null default 0,
  output_tokens integer not null default 0,
  total_tokens integer not null default 0,
  cwd text,
  referenced_files text not null default '[]',
  source_file text,
  source_line integer,
  unique(provider, source_file, source_line)
);

create table if not exists nodes (
  id integer primary key autoincrement,
  snapshot_id text not null,
  node_id text not null,
  identity_key text,
  content_hash text,
  node_type text not null,
  name text not null,
  file_path text not null,
  line integer not null,
  weight integer not null,
  unique(snapshot_id, node_id)
);

create table if not exists snapshots (
  id integer primary key autoincrement,
  snapshot_id text not null unique,
  created_at text not null default current_timestamp,
  project_path text,
  reason text not null default 'manual',
  node_count integer not null default 0
);

create table if not exists scores (
  id integer primary key autoincrement,
  session_row_id integer not null unique,
  before_snapshot_id text,
  after_snapshot_id text,
  new_node_count integer not null default 0,
  weighted_delta integer not null,
  semantic_churn integer not null,
  total_tokens integer not null,
  raw_efficiency real not null,
  score integer not null,
  confidence text not null,
  attribution text not null default 'none',
  evidence_coverage integer not null default 0,
  quality_multiplier real not null default 1,
  relevance_multiplier real not null default 1,
  maintainability_multiplier real not null default 1,
  token_pressure_multiplier real not null default 1,
  created_at text not null default current_timestamp,
  foreign key(session_row_id) references sessions(id)
);

create table if not exists intents (
  id integer primary key autoincrement,
  session_row_id integer not null unique,
  action text not null,
  target text not null,
  scope text not null,
  task_type text not null,
  confidence text not null,
  created_at text not null default current_timestamp,
  foreign key(session_row_id) references sessions(id)
);

create table if not exists quality_checks (
  id integer primary key autoincrement,
  name text not null,
  command text not null,
  status text not null,
  exit_code integer not null,
  duration_ms integer not null,
  output text not null default '',
  created_at text not null default current_timestamp
);

create table if not exists waitlist (
  id integer primary key autoincrement,
  email text not null unique,
  name text not null default '',
  role text not null default '',
  company_size text not null default '',
  pain_point text not null default '',
  source text not null default 'landing',
  created_at text not null default current_timestamp
);
"""


class _ClosingConnection(sqlite3.Connection):
    def __exit__(self, exc_type: object, exc: object, tb: object) -> bool:
        result = super().__exit__(exc_type, exc, tb)
        self.close()
        return bool(result)


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db_path, factory=_ClosingConnection)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    _migrate(con)
    return con


def insert_sessions(con: sqlite3.Connection, sessions: Iterable[dict[str, Any]]) -> int:
    inserted = 0
    for event in sessions:
        before = con.total_changes
        con.execute(
            """
            insert or ignore into sessions
            (session_id, provider, model, timestamp, prompt_text, input_tokens, output_tokens,
             total_tokens, cwd, referenced_files, source_file, source_line)
            values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event["session_id"],
                event["provider"],
                str(event.get("model") or ""),
                event["timestamp"],
                event["prompt_text"],
                int(event.get("input_tokens") or 0),
                int(event.get("output_tokens") or 0),
                int(event.get("total_tokens") or 0),
                event.get("cwd"),
                json.dumps(event.get("referenced_files") or []),
                event.get("source_file"),
                event.get("source_line"),
            ),
        )
        inserted += int(con.total_changes > before)
    con.commit()
    return inserted


def insert_waitlist(con: sqlite3.Connection, entry: dict[str, Any]) -> dict[str, Any]:
    email = str(entry.get("email") or "").strip().lower()
    if "@" not in email or "." not in email:
        raise ValueError("A valid email is required.")
    payload = {
        "email": email,
        "name": str(entry.get("name") or "").strip()[:160],
        "role": str(entry.get("role") or "").strip()[:120],
        "company_size": str(entry.get("company_size") or "").strip()[:80],
        "pain_point": str(entry.get("pain_point") or "").strip()[:1000],
        "source": str(entry.get("source") or "landing").strip()[:80],
    }
    con.execute(
        """
        insert into waitlist (email, name, role, company_size, pain_point, source)
        values (:email, :name, :role, :company_size, :pain_point, :source)
        on conflict(email) do update set
          name = excluded.name,
          role = excluded.role,
          company_size = excluded.company_size,
          pain_point = excluded.pain_point,
          source = excluded.source
        """,
        payload,
    )
    con.commit()
    row = con.execute("select count(*) as count from waitlist").fetchone()
    return {"ok": True, "email": email, "count": int(row["count"])}


def waitlist_summary(con: sqlite3.Connection) -> dict[str, Any]:
    total = con.execute("select count(*) as count from waitlist").fetchone()
    recent = con.execute(
        """
        select email, name, role, company_size, source, created_at
        from waitlist
        order by created_at desc, id desc
        limit 25
        """
    ).fetchall()
    return {"count": int(total["count"]), "recent": [dict(row) for row in recent]}


def latest_sessions(con: sqlite3.Connection, limit: int = 50) -> list[dict[str, Any]]:
    rows = con.execute("select * from sessions order by timestamp desc, id desc limit ?", (limit,)).fetchall()
    return [_decode_row(row) for row in rows]


def unsccored_sessions(con: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        select s.* from sessions s
        left join scores sc on sc.session_row_id = s.id
        where sc.id is null
        order by s.timestamp asc, s.id asc
        """
    ).fetchall()
    return [_decode_row(row) for row in rows]


def sessions_without_intents(con: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        select s.* from sessions s
        left join intents i on i.session_row_id = s.id
        where i.id is null
        order by s.timestamp asc, s.id asc
        """
    ).fetchall()
    return [_decode_row(row) for row in rows]


def insert_nodes(
    con: sqlite3.Connection,
    snapshot_id: str,
    nodes: Iterable[dict[str, Any]],
    *,
    project_path: Path | str | None = None,
    reason: str = "manual",
) -> None:
    node_rows = list(nodes)
    con.execute(
        """
        insert or ignore into snapshots
        (snapshot_id, project_path, reason, node_count)
        values (?, ?, ?, ?)
        """,
        (snapshot_id, str(project_path) if project_path else None, reason, len(node_rows)),
    )
    con.execute(
        "update snapshots set node_count = ? where snapshot_id = ?",
        (len(node_rows), snapshot_id),
    )
    con.executemany(
        """
        insert or ignore into nodes
        (snapshot_id, node_id, identity_key, content_hash, node_type, name, file_path, line, weight)
        values (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                snapshot_id,
                node["node_id"],
                node.get("identity_key"),
                node.get("content_hash"),
                node["node_type"],
                node["name"],
                node["file_path"],
                node["line"],
                node["weight"],
            )
            for node in node_rows
        ],
    )
    con.commit()


def reset_project_state(con: sqlite3.Connection) -> None:
    con.executescript(
        """
        delete from scores;
        delete from intents;
        delete from sessions;
        delete from nodes;
        delete from snapshots;
        """
    )
    con.commit()


def clear_derived_state(con: sqlite3.Connection) -> None:
    con.executescript(
        """
        delete from scores;
        delete from intents;
        delete from nodes;
        delete from snapshots;
        """
    )
    con.commit()


def prune_duplicate_codex_sessions(con: sqlite3.Connection) -> int:
    before = con.total_changes
    con.execute(
        """
        delete from sessions
        where id in (
          select a.id
          from sessions a
          where a.provider = 'codex'
            and coalesce(a.input_tokens, 0) = 0
            and coalesce(a.output_tokens, 0) = 0
            and exists (
              select 1
              from sessions b
              where b.provider = a.provider
                and b.session_id = a.session_id
                and b.timestamp = a.timestamp
                and b.prompt_text = a.prompt_text
                and coalesce(b.source_file, '') = coalesce(a.source_file, '')
                and coalesce(b.cwd, '') = coalesce(a.cwd, '')
                and b.id <> a.id
                and coalesce(b.total_tokens, 0) > coalesce(a.total_tokens, 0)
            )
        )
        """
    )
    con.commit()
    return con.total_changes - before


def latest_snapshot_nodes(con: sqlite3.Connection) -> list[dict[str, Any]]:
    _, nodes = latest_snapshot(con)
    return nodes


def latest_snapshot(con: sqlite3.Connection) -> tuple[str | None, list[dict[str, Any]]]:
    row = con.execute("select snapshot_id from snapshots order by created_at desc, id desc limit 1").fetchone()
    if not row:
        row = con.execute("select snapshot_id from nodes order by id desc limit 1").fetchone()
    if not row:
        return None, []
    rows = con.execute("select * from nodes where snapshot_id = ?", (row["snapshot_id"],)).fetchall()
    return str(row["snapshot_id"]), [dict(node) for node in rows]


def snapshot_history(con: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    _backfill_snapshots(con)
    rows = con.execute(
        """
        select snapshot_id, created_at, project_path, reason, node_count
        from snapshots
        order by created_at desc, id desc
        limit ?
        """,
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def latest_snapshot_record(con: sqlite3.Connection) -> dict[str, Any] | None:
    rows = snapshot_history(con, 1)
    return rows[0] if rows else None


def insert_score(con: sqlite3.Connection, score: dict[str, Any]) -> None:
    con.execute(
        """
        insert or replace into scores
        (session_row_id, before_snapshot_id, after_snapshot_id, new_node_count,
         weighted_delta, semantic_churn, total_tokens, raw_efficiency, score, confidence,
         attribution, evidence_coverage, quality_multiplier, relevance_multiplier,
         maintainability_multiplier, token_pressure_multiplier)
        values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            score["session_row_id"],
            score.get("before_snapshot_id"),
            score.get("after_snapshot_id"),
            int(score.get("new_node_count") or 0),
            score["weighted_delta"],
            score["semantic_churn"],
            score["total_tokens"],
            score["raw_efficiency"],
            score["score"],
            score["confidence"],
            score.get("attribution", "none"),
            int(score.get("evidence_coverage") or 0),
            float(score.get("quality_multiplier") or 1),
            float(score.get("relevance_multiplier") or 1),
            float(score.get("maintainability_multiplier") or 1),
            float(score.get("token_pressure_multiplier") or 1),
        ),
    )
    con.commit()


def insert_intent(con: sqlite3.Connection, intent: dict[str, Any]) -> None:
    con.execute(
        """
        insert or replace into intents
        (session_row_id, action, target, scope, task_type, confidence)
        values (?, ?, ?, ?, ?, ?)
        """,
        (
            intent["session_row_id"],
            intent["action"],
            intent["target"],
            intent["scope"],
            intent["task_type"],
            intent["confidence"],
        ),
    )
    con.commit()


def insert_quality_checks(con: sqlite3.Connection, checks: Iterable[dict[str, Any]]) -> int:
    rows = list(checks)
    con.executemany(
        """
        insert into quality_checks
        (name, command, status, exit_code, duration_ms, output, created_at)
        values (?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                row["name"],
                row["command"],
                row["status"],
                int(row["exit_code"]),
                int(row["duration_ms"]),
                str(row.get("output") or ""),
                row.get("created_at"),
            )
            for row in rows
        ],
    )
    con.commit()
    return len(rows)


def quality_summary(con: sqlite3.Connection, limit: int = 10) -> dict[str, Any]:
    latest = con.execute(
        """
        select name, command, status, exit_code, duration_ms, created_at
        from quality_checks
        order by created_at desc, id desc
        limit ?
        """,
        (limit,),
    ).fetchall()
    total = con.execute(
        """
        select
          count(*) as checks,
          coalesce(sum(case when status = 'passed' then 1 else 0 end), 0) as passed,
          coalesce(sum(case when status = 'failed' then 1 else 0 end), 0) as failed
        from quality_checks
        """
    ).fetchone()
    return {
        "checks": int(total["checks"]),
        "passed": int(total["passed"]),
        "failed": int(total["failed"]),
        "latest": [dict(row) for row in latest],
    }


def summary(con: sqlite3.Connection) -> dict[str, Any]:
    row = con.execute(
        """
        select
          coalesce(avg(score), 0) as avg_score,
          coalesce(sum(total_tokens), 0) as total_tokens,
          coalesce(avg(semantic_churn), 0) as avg_churn,
          coalesce(sum(weighted_delta), 0) as nodes_shipped,
          count(*) as scored_sessions
        from scores
        where weighted_delta > 0
        """
    ).fetchone()
    observed = con.execute(
        """
        select
          coalesce(sum(total_tokens), 0) as total_tokens,
          count(*) as sessions,
          coalesce(sum(case when weighted_delta <= 0 then total_tokens else 0 end), 0) as ignored_tokens,
          coalesce(sum(case when weighted_delta <= 0 then 1 else 0 end), 0) as ignored_sessions
        from scores
        """
    ).fetchone()
    latest = con.execute(
        """
        select score from scores
        where weighted_delta > 0
        order by created_at desc, id desc
        limit 1
        """
    ).fetchone()
    return {
        "score": int(latest["score"]) if latest else 0,
        "average_score": round(float(row["avg_score"]), 2),
        "total_tokens": int(row["total_tokens"]),
        "average_churn": round(float(row["avg_churn"]), 2),
        "nodes_shipped": int(row["nodes_shipped"]),
        "scored_sessions": int(row["scored_sessions"]),
        "observed_total_tokens": int(observed["total_tokens"]),
        "observed_sessions": int(observed["sessions"]),
        "ignored_tokens": int(observed["ignored_tokens"]),
        "ignored_sessions": int(observed["ignored_sessions"]),
    }


def score_series(con: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        select
          s.timestamp,
          s.provider,
          s.model,
          sc.score,
          sc.total_tokens,
          sc.weighted_delta,
          sc.semantic_churn,
          sc.before_snapshot_id,
          sc.after_snapshot_id,
          sc.new_node_count
        from scores sc join sessions s on s.id = sc.session_row_id
        where sc.weighted_delta > 0
        order by s.timestamp asc
        """
    ).fetchall()
    return [dict(row) for row in rows]


def score_details(con: sqlite3.Connection, limit: int = 25, *, changed_only: bool = True) -> list[dict[str, Any]]:
    where = "where sc.weighted_delta > 0" if changed_only else ""
    rows = con.execute(
        f"""
        select
          s.id as session_row_id,
          s.timestamp,
          s.provider,
          coalesce(nullif(s.model, ''), 'unknown') as model,
          sc.score,
          sc.total_tokens,
          sc.weighted_delta,
          sc.new_node_count,
          sc.semantic_churn,
          sc.confidence
          , sc.attribution, sc.evidence_coverage, sc.quality_multiplier,
          sc.relevance_multiplier, sc.maintainability_multiplier, sc.token_pressure_multiplier
        from scores sc join sessions s on s.id = sc.session_row_id
        {where}
        order by s.timestamp desc, s.id desc
        limit ?
        """,
        (limit,),
    ).fetchall()
    details: list[dict[str, Any]] = []
    for row in rows:
        data = dict(row)
        weighted_delta = int(data.get("weighted_delta") or 0)
        changed_count = int(data.get("new_node_count") or 0)
        if weighted_delta <= 0:
            data["new_node_count"] = 0
        elif changed_count > weighted_delta:
            data["new_node_count"] = weighted_delta
        data["explanation"] = _score_explanation(data)
        details.append(data)
    return details


def score_diagnostics(con: sqlite3.Connection, limit: int = 10) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        select
          s.id as session_row_id,
          s.timestamp,
          s.provider,
          coalesce(nullif(s.model, ''), 'unknown') as model,
          sc.score,
          sc.total_tokens,
          sc.weighted_delta,
          sc.new_node_count,
          sc.semantic_churn,
          sc.before_snapshot_id,
          sc.after_snapshot_id
        from scores sc join sessions s on s.id = sc.session_row_id
        where sc.weighted_delta <= 0
        order by s.timestamp desc, s.id desc
        limit ?
        """,
        (limit,),
    ).fetchall()
    diagnostics: list[dict[str, Any]] = []
    for row in rows:
        data = dict(row)
        data["reason"] = zero_score_reason(data)
        diagnostics.append(data)
    return diagnostics


def model_summary(con: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        select
          s.provider,
          coalesce(nullif(s.model, ''), 'unknown') as model,
          count(*) as scored_sessions,
          coalesce(avg(sc.score), 0) as average_score,
          coalesce(sum(sc.total_tokens), 0) as total_tokens,
          coalesce(sum(sc.weighted_delta), 0) as nodes_shipped,
          coalesce(avg(sc.semantic_churn), 0) as average_churn
        from scores sc join sessions s on s.id = sc.session_row_id
        where sc.weighted_delta > 0
        group by s.provider, coalesce(nullif(s.model, ''), 'unknown')
        order by average_score desc, nodes_shipped desc, total_tokens asc
        """
    ).fetchall()
    summaries: list[dict[str, Any]] = []
    for row in rows:
        total_tokens = int(row["total_tokens"])
        nodes_shipped = int(row["nodes_shipped"])
        scored_sessions = int(row["scored_sessions"])
        summaries.append(
            {
                "provider": row["provider"],
                "model": row["model"],
                "scored_sessions": scored_sessions,
                "average_score": round(float(row["average_score"]), 2),
                "total_tokens": total_tokens,
                "nodes_shipped": nodes_shipped,
                "tokens_per_node": round(total_tokens / nodes_shipped, 2) if nodes_shipped else None,
                "average_churn": round(float(row["average_churn"]), 2),
                "confidence": _model_confidence(scored_sessions, nodes_shipped),
            }
        )
    return summaries


def token_usage_summary(con: sqlite3.Connection) -> dict[str, Any]:
    totals = con.execute(
        """
        select
          coalesce(sum(input_tokens), 0) as input_tokens,
          coalesce(sum(output_tokens), 0) as output_tokens,
          coalesce(sum(total_tokens), 0) as total_tokens,
          count(*) as sessions,
          coalesce(sum(case when total_tokens > 0 and input_tokens = 0 and output_tokens = 0 then 1 else 0 end), 0)
            as estimated_sessions
        from sessions
        """
    ).fetchone()
    scored = con.execute(
        """
        select
          coalesce(sum(sc.total_tokens), 0) as total_tokens,
          coalesce(sum(case when sc.weighted_delta > 0 then sc.total_tokens else 0 end), 0) as proven_tokens,
          coalesce(sum(case when sc.weighted_delta <= 0 then sc.total_tokens else 0 end), 0) as ignored_tokens,
          coalesce(sum(case when sc.weighted_delta > 0 then 1 else 0 end), 0) as proven_sessions,
          coalesce(sum(case when sc.weighted_delta <= 0 then 1 else 0 end), 0) as ignored_sessions
        from scores sc
        """
    ).fetchone()
    by_model = con.execute(
        """
        select
          provider,
          coalesce(nullif(model, ''), 'unknown') as model,
          count(*) as sessions,
          coalesce(sum(input_tokens), 0) as input_tokens,
          coalesce(sum(output_tokens), 0) as output_tokens,
          coalesce(sum(total_tokens), 0) as total_tokens,
          coalesce(sum(case when total_tokens > 0 and input_tokens = 0 and output_tokens = 0 then 1 else 0 end), 0)
            as estimated_sessions
        from sessions
        group by provider, coalesce(nullif(model, ''), 'unknown')
        order by total_tokens desc
        """
    ).fetchall()
    return {
        "observed": dict(totals),
        "scored": dict(scored),
        "by_model": [dict(row) for row in by_model],
    }


def project_token_summary(con: sqlite3.Connection, project_path: Path | str | None = None) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        select provider, coalesce(nullif(model, ''), 'unknown') as model, total_tokens, cwd, referenced_files
        from sessions
        where total_tokens > 0
        """
    ).fetchall()
    root = Path(project_path).expanduser().resolve() if project_path else None
    buckets: dict[str, dict[str, Any]] = {}
    for row in rows:
        files = json.loads(row["referenced_files"] or "[]")
        folder = _session_folder(row["cwd"], files, root)
        bucket = buckets.setdefault(
            folder,
            {
                "folder": folder,
                "tokens": 0,
                "sessions": 0,
                "models": {},
                "providers": {},
            },
        )
        tokens = int(row["total_tokens"] or 0)
        bucket["tokens"] += tokens
        bucket["sessions"] += 1
        bucket["models"][row["model"]] = bucket["models"].get(row["model"], 0) + tokens
        bucket["providers"][row["provider"]] = bucket["providers"].get(row["provider"], 0) + tokens

    summaries = []
    for bucket in buckets.values():
        top_model = max(bucket["models"].items(), key=lambda item: item[1])[0] if bucket["models"] else "unknown"
        top_provider = (
            max(bucket["providers"].items(), key=lambda item: item[1])[0] if bucket["providers"] else "unknown"
        )
        summaries.append(
            {
                "folder": bucket["folder"],
                "tokens": bucket["tokens"],
                "sessions": bucket["sessions"],
                "top_model": top_model,
                "top_provider": top_provider,
            }
        )
    return sorted(summaries, key=lambda row: row["tokens"], reverse=True)


def usage_by_day(con: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        select
          substr(timestamp, 1, 10) as date,
          count(*) as sessions,
          coalesce(sum(input_tokens), 0) as input_tokens,
          coalesce(sum(output_tokens), 0) as output_tokens,
          coalesce(sum(total_tokens), 0) as total_tokens
        from sessions
        where total_tokens > 0
        group by substr(timestamp, 1, 10)
        order by date asc
        """
    ).fetchall()
    return [dict(row) for row in rows]


def usage_by_month(con: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        select
          substr(timestamp, 1, 7) as month,
          count(*) as sessions,
          coalesce(sum(input_tokens), 0) as input_tokens,
          coalesce(sum(output_tokens), 0) as output_tokens,
          coalesce(sum(total_tokens), 0) as total_tokens
        from sessions
        where total_tokens > 0
        group by substr(timestamp, 1, 7)
        order by month asc
        """
    ).fetchall()
    return [dict(row) for row in rows]


def behavior_summary(con: sqlite3.Connection) -> dict[str, Any]:
    rows = con.execute(
        """
        select
          s.id,
          s.timestamp,
          s.provider,
          coalesce(nullif(s.model, ''), 'unknown') as model,
          s.total_tokens,
          sc.weighted_delta,
          sc.score,
          sc.semantic_churn,
          coalesce(i.action, 'unknown') as action,
          coalesce(i.task_type, 'unknown') as task_type
        from sessions s
        left join scores sc on sc.session_row_id = s.id
        left join intents i on i.session_row_id = s.id
        order by s.timestamp desc, s.id desc
        """
    ).fetchall()
    sessions = [dict(row) for row in rows]
    total = len(sessions)
    build = [row for row in sessions if int(row.get("weighted_delta") or 0) > 0]
    talk = [row for row in sessions if int(row.get("weighted_delta") or 0) <= 0]
    high_token = sorted(sessions, key=lambda row: int(row.get("total_tokens") or 0), reverse=True)[:10]
    low_output = [
        row
        for row in high_token
        if int(row.get("weighted_delta") or 0) <= 0 and int(row.get("total_tokens") or 0) > 0
    ][:10]
    task_counts: dict[str, int] = {}
    action_counts: dict[str, int] = {}
    for row in sessions:
        task_counts[row["task_type"]] = task_counts.get(row["task_type"], 0) + 1
        action_counts[row["action"]] = action_counts.get(row["action"], 0) + 1
    return {
        "sessions": total,
        "build_sessions": len(build),
        "talk_sessions": len(talk),
        "build_ratio": round((len(build) / total) * 100, 2) if total else 0,
        "avg_churn": round(sum(int(row.get("semantic_churn") or 0) for row in sessions) / total, 2) if total else 0,
        "high_token_sessions": high_token,
        "low_output_sessions": low_output,
        "task_counts": [{"name": key, "count": value} for key, value in sorted(task_counts.items())],
        "action_counts": [{"name": key, "count": value} for key, value in sorted(action_counts.items())],
    }


def graph_visual(con: sqlite3.Connection, limit: int = 180) -> dict[str, Any]:
    snapshot_id, nodes = latest_snapshot(con)
    nodes = nodes[:limit]
    visual_nodes: list[dict[str, Any]] = []
    links: list[dict[str, Any]] = []
    file_ids: dict[str, str] = {}
    for node in nodes:
        file_path = str(node.get("file_path") or "unknown")
        file_id = f"file:{file_path}"
        if file_id not in file_ids:
            file_ids[file_id] = file_id
            visual_nodes.append({"id": file_id, "label": file_path, "type": "file", "weight": 1})
        node_id = str(node.get("node_id") or f"{file_path}:{node.get('name')}")
        visual_nodes.append(
            {
                "id": node_id,
                "label": node.get("name"),
                "type": node.get("node_type"),
                "file_path": file_path,
                "weight": int(node.get("weight") or 1),
            }
        )
        links.append({"source": file_id, "target": node_id, "type": "contains"})
    return {"snapshot_id": snapshot_id, "nodes": visual_nodes, "links": links}


def _session_folder(cwd: str | None, files: list[Any], root: Path | None) -> str:
    for file in files:
        text = str(file).replace("\\", "/").strip()
        if not text or any(char in text for char in (" ", "|", "\n", "\t")):
            continue
        if "/" not in text and "." not in text:
            continue
        path = Path(text)
        if path.is_absolute() and root:
            try:
                text = str(path.resolve().relative_to(root)).replace("\\", "/")
            except ValueError:
                text = path.name
        parts = [part for part in text.split("/") if part and part not in {".", ".."}]
        if len(parts) > 1:
            if parts[0] == "~":
                return "Home"
            return parts[0]
        if parts:
            return "Root files"
    if cwd and root:
        try:
            rel = Path(cwd).expanduser().resolve().relative_to(root)
            parts = rel.parts
            return parts[0] if parts else "Unattributed"
        except ValueError:
            return Path(cwd).name or "external"
    return "Unattributed"


def _model_confidence(scored_sessions: int, nodes_shipped: int) -> str:
    if nodes_shipped <= 0:
        return "none"
    if scored_sessions >= 20 and nodes_shipped >= 25:
        return "high"
    if scored_sessions >= 5 and nodes_shipped >= 5:
        return "medium"
    return "low"


def _score_explanation(score: dict[str, Any]) -> str:
    delta = int(score.get("weighted_delta") or 0)
    tokens = int(score.get("total_tokens") or 0)
    churn = int(score.get("semantic_churn") or 0)
    if delta <= 0:
        return "No added or modified structural nodes were attributed to this session."
    if churn:
        return f"{delta} weighted graph-evidence points over {tokens} tokens, risk-adjusted for churn {churn}."
    return f"{delta} weighted graph-evidence points over {tokens} tokens, capped so larger code is not automatically better."


def zero_score_reason(score: dict[str, Any]) -> str:
    if not score.get("before_snapshot_id"):
        return "No baseline snapshot existed before this score window."
    if not score.get("after_snapshot_id"):
        return "No after snapshot was stored for this score window."
    if int(score.get("total_tokens") or 0) <= 0:
        return "The provider log did not expose token usage for this session."
    if int(score.get("new_node_count") or 0) <= 0:
        return "The before/after graph comparison found no added or modified structural nodes for this session."
    return "Structural changes were detected, but their weighted value was zero."


def intent_summary(con: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        select task_type, action, count(*) as count
        from intents
        group by task_type, action
        order by count desc, task_type asc, action asc
        """
    ).fetchall()
    return [dict(row) for row in rows]


def _decode_row(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["referenced_files"] = json.loads(data.get("referenced_files") or "[]")
    return data


def _migrate(con: sqlite3.Connection) -> None:
    session_columns = {row["name"] for row in con.execute("pragma table_info(sessions)").fetchall()}
    if "model" not in session_columns:
        con.execute("alter table sessions add column model text not null default ''")

    score_columns = {row["name"] for row in con.execute("pragma table_info(scores)").fetchall()}
    migrations = {
        "before_snapshot_id": "alter table scores add column before_snapshot_id text",
        "after_snapshot_id": "alter table scores add column after_snapshot_id text",
        "new_node_count": "alter table scores add column new_node_count integer not null default 0",
        "attribution": "alter table scores add column attribution text not null default 'none'",
        "evidence_coverage": "alter table scores add column evidence_coverage integer not null default 0",
        "quality_multiplier": "alter table scores add column quality_multiplier real not null default 1",
        "relevance_multiplier": "alter table scores add column relevance_multiplier real not null default 1",
        "maintainability_multiplier": "alter table scores add column maintainability_multiplier real not null default 1",
        "token_pressure_multiplier": "alter table scores add column token_pressure_multiplier real not null default 1",
    }
    for column, sql in migrations.items():
        if column not in score_columns:
            con.execute(sql)

    node_columns = {row["name"] for row in con.execute("pragma table_info(nodes)").fetchall()}
    node_migrations = {
        "identity_key": "alter table nodes add column identity_key text",
        "content_hash": "alter table nodes add column content_hash text",
    }
    for column, sql in node_migrations.items():
        if column not in node_columns:
            con.execute(sql)
    _backfill_snapshots(con)
    con.commit()


def _backfill_snapshots(con: sqlite3.Connection) -> None:
    con.execute(
        """
        insert or ignore into snapshots (snapshot_id, reason, node_count)
        select snapshot_id, 'legacy', count(*)
        from nodes
        group by snapshot_id
        """
    )
