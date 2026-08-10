from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


SCHEMA = """
create table if not exists projects (
  id integer primary key autoincrement,
  name text not null,
  root_path text not null unique,
  repository_remote text not null default '',
  default_branch text not null default '',
  created_at text not null default current_timestamp,
  last_activity_at text,
  settings_json text not null default '{}'
);

create table if not exists sessions (
  id integer primary key autoincrement,
  project_id integer,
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
  usage_source text not null default 'unknown',
  unique(provider, source_file, source_line),
  foreign key(project_id) references projects(id)
);

create table if not exists raw_events (
  id integer primary key autoincrement,
  project_id integer not null,
  provider text not null,
  provider_session_id text not null default '',
  provider_event_id text not null default '',
  event_type text not null default 'unknown',
  event_timestamp text not null default '',
  source_file text not null default '',
  source_position integer not null default 0,
  parser_version text not null,
  raw_payload text not null,
  imported_at text not null default current_timestamp,
  unique(project_id, provider, source_file, source_position, event_type),
  foreign key(project_id) references projects(id)
);

create table if not exists provider_parsers (
  id integer primary key autoincrement,
  project_id integer not null,
  provider text not null,
  parser_version text not null,
  supported_schema_version text not null default 'local-log',
  last_successful_event text,
  events_processed integer not null default 0,
  events_skipped integer not null default 0,
  unknown_events integer not null default 0,
  last_error text not null default '',
  updated_at text not null default current_timestamp,
  unique(project_id, provider),
  foreign key(project_id) references projects(id)
);

create table if not exists attributions (
  id integer primary key autoincrement,
  project_id integer not null,
  work_unit_id integer,
  session_id integer,
  file_path text not null default '',
  node_identity text not null default '',
  change_type text not null default 'unknown',
  method text not null,
  confidence_score real not null default 0,
  evidence_json text not null default '{}',
  corrected_by_user integer not null default 0,
  created_at text not null default current_timestamp,
  unique(project_id, session_id, node_identity, change_type, method),
  foreign key(project_id) references projects(id)
);

create table if not exists git_events (
  id integer primary key autoincrement, project_id integer not null,
  event_type text not null, event_timestamp text not null,
  branch_name text not null default '', commit_sha text not null default '',
  metadata_json text not null default '{}',
  unique(project_id, event_type, event_timestamp, commit_sha),
  foreign key(project_id) references projects(id)
);

create table if not exists file_changes (
  id integer primary key autoincrement, project_id integer not null,
  snapshot_id text, file_path text not null, change_type text not null,
  before_hash text not null default '', after_hash text not null default '',
  status text not null default 'working_tree', detected_at text not null default current_timestamp,
  unique(project_id, snapshot_id, file_path, change_type),
  foreign key(project_id) references projects(id)
);

create table if not exists work_units (
  id integer primary key autoincrement, project_id integer not null,
  generated_title text not null, started_at text not null, ended_at text not null,
  status text not null default 'in_progress', grouping_confidence real not null default 0,
  branch_name text not null default '', commit_sha text not null default '',
  task_type text not null default 'other', outcome text not null default 'unknown',
  source text not null default 'automatic', user_corrected integer not null default 0,
  created_at text not null default current_timestamp,
  foreign key(project_id) references projects(id)
);

create table if not exists work_unit_sessions (
  work_unit_id integer not null, session_id integer not null unique,
  primary key(work_unit_id, session_id)
);

create table if not exists work_unit_corrections (
  id integer primary key autoincrement,
  project_id integer not null,
  work_unit_id integer not null,
  correction_type text not null default 'field_update',
  changes_json text not null default '{}',
  reason text not null default '',
  created_at text not null default current_timestamp,
  foreign key(project_id) references projects(id),
  foreign key(work_unit_id) references work_units(id)
);

create table if not exists insights (
  id integer primary key autoincrement, project_id integer not null,
  work_unit_id integer, insight_type text not null, title text not null,
  evidence text not null, why_it_matters text not null, recommendation text not null,
  confidence text not null, created_at text not null default current_timestamp,
  unique(project_id, work_unit_id, insight_type),
  foreign key(project_id) references projects(id)
);

create table if not exists insight_feedback (
  id integer primary key autoincrement,
  project_id integer not null,
  insight_id integer not null,
  state text not null,
  reason text not null default '',
  created_at text not null default current_timestamp,
  unique(project_id, insight_id),
  foreign key(project_id) references projects(id),
  foreign key(insight_id) references insights(id)
);

create table if not exists nodes (
  id integer primary key autoincrement,
  project_id integer,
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
  project_id integer,
  snapshot_id text not null unique,
  created_at text not null default current_timestamp,
  project_path text,
  reason text not null default 'manual',
  node_count integer not null default 0
);

create table if not exists scores (
  id integer primary key autoincrement,
  project_id integer,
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
  project_id integer,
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
  project_id integer,
  work_unit_id integer,
  session_id integer,
  snapshot_id text,
  commit_sha text,
  name text not null,
  command text not null,
  validation_type text not null default 'custom',
  status text not null,
  exit_code integer not null,
  duration_ms integer not null,
  tests_total integer,
  tests_failed integer,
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


def ensure_project(
    con: sqlite3.Connection,
    root_path: Path | str,
    *,
    name: str | None = None,
    repository_remote: str = "",
    default_branch: str = "",
) -> int:
    root = str(Path(root_path).expanduser().resolve())
    con.execute(
        """
        insert into projects (name, root_path, repository_remote, default_branch, last_activity_at)
        values (?, ?, ?, ?, current_timestamp)
        on conflict(root_path) do update set
          name = excluded.name,
          repository_remote = case when excluded.repository_remote <> '' then excluded.repository_remote else projects.repository_remote end,
          default_branch = case when excluded.default_branch <> '' then excluded.default_branch else projects.default_branch end,
          last_activity_at = current_timestamp
        """,
        (name or Path(root).name or "project", root, repository_remote, default_branch),
    )
    row = con.execute("select id from projects where root_path = ?", (root,)).fetchone()
    project_id = int(row["id"])
    # Databases created before project isolation belong to the first registered
    # project. New writes always carry an explicit project id.
    for table in ("sessions", "nodes", "snapshots", "scores", "intents", "quality_checks"):
        con.execute(f"update {table} set project_id = ? where project_id is null", (project_id,))
    con.commit()
    return project_id


def list_projects(con: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        select id, name, root_path, repository_remote, default_branch,
               created_at, last_activity_at, settings_json
        from projects order by coalesce(last_activity_at, created_at) desc, id desc
        """
    ).fetchall()
    return [dict(row) for row in rows]


def find_project(con: sqlite3.Connection, identifier: str | Path) -> dict[str, Any] | None:
    text = str(identifier)
    candidates = [text]
    try:
        candidates.append(str(Path(text).expanduser().resolve()))
    except OSError:
        pass
    row = con.execute(
        """
        select * from projects
        where cast(id as text) = ? or name = ? or root_path in (?, ?)
        order by id desc limit 1
        """,
        (text, text, candidates[0], candidates[-1]),
    ).fetchone()
    return dict(row) if row else None


def remove_project(con: sqlite3.Connection, project_id: int) -> bool:
    before = con.total_changes
    con.execute("delete from work_unit_sessions where work_unit_id in (select id from work_units where project_id = ?)", (project_id,))
    for table in ("insight_feedback", "work_unit_corrections", "insights", "work_units", "file_changes", "git_events", "raw_events", "provider_parsers", "attributions", "quality_checks", "intents", "scores", "nodes", "snapshots", "sessions"):
        con.execute(f"delete from {table} where project_id = ?", (project_id,))
    con.execute("delete from projects where id = ?", (project_id,))
    con.commit()
    return con.total_changes > before


def insert_raw_events(
    con: sqlite3.Connection,
    project_id: int,
    events: Iterable[dict[str, Any]],
    *,
    parser_version: str,
) -> int:
    inserted = 0
    for event in events:
        before = con.total_changes
        con.execute(
            """
            insert or ignore into raw_events
            (project_id, provider, provider_session_id, provider_event_id, event_type,
             event_timestamp, source_file, source_position, parser_version, raw_payload)
            values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                project_id,
                str(event.get("provider") or "unknown"),
                str(event.get("session_id") or ""),
                str(event.get("provider_event_id") or ""),
                str(event.get("event_type") or "user_prompt"),
                str(event.get("timestamp") or ""),
                str(event.get("source_file") or ""),
                int(event.get("source_line") or 0),
                parser_version,
                json.dumps(event.get("raw_payload", event), separators=(",", ":"), default=str),
            ),
        )
        inserted += int(con.total_changes > before)
    con.commit()
    return inserted


def update_parser_health(
    con: sqlite3.Connection,
    project_id: int,
    provider: str,
    *,
    parser_version: str,
    processed: int,
    skipped: int = 0,
    unknown: int = 0,
    last_event: str | None = None,
    error: str = "",
) -> None:
    con.execute(
        """
        insert into provider_parsers
        (project_id, provider, parser_version, last_successful_event, events_processed,
         events_skipped, unknown_events, last_error, updated_at)
        values (?, ?, ?, ?, ?, ?, ?, ?, current_timestamp)
        on conflict(project_id, provider) do update set
          parser_version = excluded.parser_version,
          last_successful_event = excluded.last_successful_event,
          events_processed = excluded.events_processed,
          events_skipped = excluded.events_skipped,
          unknown_events = excluded.unknown_events,
          last_error = excluded.last_error,
          updated_at = current_timestamp
        """,
        (project_id, provider, parser_version, last_event, processed, skipped, unknown, error),
    )
    con.commit()


def parser_health(con: sqlite3.Connection, project_id: int) -> list[dict[str, Any]]:
    rows = con.execute(
        "select * from provider_parsers where project_id = ? order by provider", (project_id,)
    ).fetchall()
    health = []
    for row in rows:
        item = dict(row)
        if item.get("last_error"):
            state = "broken"
        elif int(item.get("unknown_events") or 0) > 0 or int(item.get("events_skipped") or 0) > 0:
            state = "parser_warning"
        elif int(item.get("events_processed") or 0) <= 0:
            state = "no_recent_data"
        else:
            state = "healthy"
        item["status"] = state
        health.append(item)
    return health


def activity_timeline(con: sqlite3.Connection, project_id: int, limit: int = 100) -> list[dict[str, Any]]:
    events = [
        {
            "timestamp": row["event_timestamp"] or row["imported_at"],
            "category": "agent_event",
            "event_type": row["event_type"],
            "provider": row["provider"],
            "session_id": row["provider_session_id"],
            "source": f"{row['source_file']}:{row['source_position']}",
        }
        for row in con.execute(
            """
            select event_timestamp, imported_at, event_type, provider,
                   provider_session_id, source_file, source_position
            from raw_events where project_id = ?
            order by coalesce(nullif(event_timestamp, ''), imported_at) desc, id desc limit ?
            """,
            (project_id, limit),
        ).fetchall()
    ]
    validations = [
        {
            "timestamp": row["created_at"], "category": "validation",
            "event_type": row["validation_type"], "status": row["status"],
            "command": row["command"], "snapshot_id": row["snapshot_id"],
            "commit_sha": row["commit_sha"],
        }
        for row in con.execute(
            """
            select created_at, validation_type, status, command, snapshot_id, commit_sha
            from quality_checks where project_id = ? order by created_at desc, id desc limit ?
            """,
            (project_id, limit),
        ).fetchall()
    ]
    git = [
        {
            "timestamp": row["event_timestamp"], "category": "git",
            "event_type": row["event_type"], "branch_name": row["branch_name"],
            "commit_sha": row["commit_sha"], "metadata": json.loads(row["metadata_json"] or "{}"),
        }
        for row in con.execute(
            "select * from git_events where project_id = ? order by event_timestamp desc, id desc limit ?",
            (project_id, limit),
        ).fetchall()
    ]
    return sorted([*events, *validations, *git], key=lambda row: str(row.get("timestamp") or ""), reverse=True)[:limit]


def insert_repository_evidence(
    con: sqlite3.Connection, project_id: int, snapshot_id: str, evidence: dict[str, Any]
) -> None:
    con.execute(
        """
        insert or ignore into git_events
        (project_id, event_type, event_timestamp, branch_name, commit_sha, metadata_json)
        values (?, ?, ?, ?, ?, ?)
        """,
        (project_id, evidence["event_type"], evidence["event_timestamp"], evidence.get("branch_name", ""),
         evidence.get("commit_sha", ""), json.dumps(evidence.get("metadata") or {})),
    )
    con.executemany(
        """
        insert or replace into file_changes
        (project_id, snapshot_id, file_path, change_type, before_hash, after_hash, status, detected_at)
        values (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (project_id, snapshot_id, row["file_path"], row["change_type"], row.get("before_hash", ""),
             row.get("after_hash", ""), row.get("status", "working_tree"), evidence["event_timestamp"])
            for row in evidence.get("changes") or []
        ],
    )
    con.commit()


def repository_evidence(con: sqlite3.Connection, project_id: int, limit: int = 100) -> dict[str, Any]:
    git = con.execute(
        "select * from git_events where project_id = ? order by event_timestamp desc, id desc limit ?",
        (project_id, limit),
    ).fetchall()
    changes = con.execute(
        "select * from file_changes where project_id = ? order by detected_at desc, id desc limit ?",
        (project_id, limit),
    ).fetchall()
    return {"git_events": [_json_column(row, "metadata_json", "metadata") for row in git], "file_changes": [dict(row) for row in changes]}


def rebuild_work_units(
    con: sqlite3.Connection, project_id: int, units: list[dict[str, Any]]
) -> int:
    existing = {
        (row["started_at"], row["ended_at"], row["generated_title"]): int(row["id"])
        for row in con.execute(
            """
            select id, started_at, ended_at, generated_title
            from work_units where project_id = ? and user_corrected = 0
            """,
            (project_id,),
        ).fetchall()
    }
    retained_ids: set[int] = set()
    for unit in units:
        signature = (unit["started_at"], unit["ended_at"], unit["generated_title"])
        work_unit_id = existing.get(signature)
        if work_unit_id is None:
            cursor = con.execute(
                """
                insert into work_units
                (project_id, generated_title, started_at, ended_at, status, grouping_confidence,
                 branch_name, commit_sha, task_type, outcome, source)
                values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'automatic')
                """,
                (project_id, unit["generated_title"], unit["started_at"], unit["ended_at"], unit["status"],
                 unit["grouping_confidence"], unit.get("branch_name", ""), unit.get("commit_sha", ""),
                 unit.get("task_type", "other"), unit.get("outcome", "unknown")),
            )
            work_unit_id = int(cursor.lastrowid)
        else:
            con.execute(
                """
                update work_units set status = ?, grouping_confidence = ?, branch_name = ?,
                  commit_sha = ?, task_type = ?, outcome = ?
                where id = ? and project_id = ?
                """,
                (unit["status"], unit["grouping_confidence"], unit.get("branch_name", ""),
                 unit.get("commit_sha", ""), unit.get("task_type", "other"),
                 unit.get("outcome", "unknown"), work_unit_id, project_id),
            )
            con.execute("delete from work_unit_sessions where work_unit_id = ?", (work_unit_id,))
        retained_ids.add(work_unit_id)
        con.executemany(
            "insert or ignore into work_unit_sessions (work_unit_id, session_id) values (?, ?)",
            [(work_unit_id, session_id) for session_id in unit["session_ids"]],
        )
    obsolete = [work_unit_id for work_unit_id in existing.values() if work_unit_id not in retained_ids]
    if obsolete:
        placeholders = ",".join("?" for _ in obsolete)
        con.execute(f"delete from insight_feedback where insight_id in (select id from insights where work_unit_id in ({placeholders}))", obsolete)
        con.execute(f"delete from insights where work_unit_id in ({placeholders})", obsolete)
        con.execute(f"delete from work_unit_sessions where work_unit_id in ({placeholders})", obsolete)
        con.execute(f"delete from work_units where id in ({placeholders})", obsolete)
    con.commit()
    return len(units)


def work_unit_source_sessions(con: sqlite3.Connection, project_id: int) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        select s.*, coalesce(i.task_type, 'other') task_type,
               coalesce(sc.weighted_delta, 0) weighted_delta
        from sessions s
        left join intents i on i.session_row_id = s.id
        left join scores sc on sc.session_row_id = s.id
        where s.project_id = ?
          and not exists (
            select 1 from work_unit_sessions wus
            join work_units w on w.id = wus.work_unit_id
            where wus.session_id = s.id and w.user_corrected = 1
          )
        order by s.timestamp, s.id
        """, (project_id,),
    ).fetchall()
    return [_decode_row(row) for row in rows]


def list_work_units(con: sqlite3.Connection, project_id: int) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        select w.*, count(wus.session_id) session_count,
               coalesce(sum(s.total_tokens), 0) total_tokens
        from work_units w
        left join work_unit_sessions wus on wus.work_unit_id = w.id
        left join sessions s on s.id = wus.session_id
        where w.project_id = ? group by w.id order by w.ended_at desc, w.id desc
        """, (project_id,),
    ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        files = con.execute(
            "select distinct value from work_unit_sessions wus join sessions s on s.id = wus.session_id, json_each(s.referenced_files) where wus.work_unit_id = ?",
            (item["id"],),
        ).fetchall()
        item["files"] = [entry["value"] for entry in files]
        result.append(item)
    return result


def update_work_unit(con: sqlite3.Connection, project_id: int, work_unit_id: int, changes: dict[str, Any]) -> dict[str, Any] | None:
    allowed = {"generated_title", "status", "task_type", "outcome", "started_at", "ended_at"}
    selected = {key: str(value) for key, value in changes.items() if key in allowed and value is not None}
    if selected:
        con.execute(
            """
            insert into work_unit_corrections
            (project_id, work_unit_id, correction_type, changes_json, reason)
            values (?, ?, 'field_update', ?, ?)
            """,
            (project_id, work_unit_id, json.dumps(selected, separators=(",", ":")), str(changes.get("reason") or "")),
        )
        assignments = ", ".join(f"{key} = ?" for key in selected)
        con.execute(
            f"update work_units set {assignments}, user_corrected = 1, source = 'user' where id = ? and project_id = ?",
            (*selected.values(), work_unit_id, project_id),
        )
        con.commit()
    row = con.execute("select * from work_units where id = ? and project_id = ?", (work_unit_id, project_id)).fetchone()
    return dict(row) if row else None


def work_unit_corrections(con: sqlite3.Connection, project_id: int, work_unit_id: int) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        select id, correction_type, changes_json, reason, created_at
        from work_unit_corrections
        where project_id = ? and work_unit_id = ?
        order by created_at, id
        """,
        (project_id, work_unit_id),
    ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["changes"] = json.loads(item.pop("changes_json") or "{}")
        result.append(item)
    return result


def replace_insights(con: sqlite3.Connection, project_id: int, rows: list[dict[str, Any]]) -> int:
    feedback = {
        (row["work_unit_id"], row["insight_type"]): (row["state"], row["reason"])
        for row in con.execute(
            """
            select i.work_unit_id, i.insight_type, f.state, f.reason
            from insight_feedback f join insights i on i.id = f.insight_id
            where i.project_id = ?
            """,
            (project_id,),
        ).fetchall()
    }
    con.execute("delete from insight_feedback where project_id = ?", (project_id,))
    con.execute("delete from insights where project_id = ?", (project_id,))
    for row in rows:
        cursor = con.execute(
            """
            insert into insights
            (project_id, work_unit_id, insight_type, title, evidence, why_it_matters, recommendation, confidence)
            values (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (project_id, row.get("work_unit_id"), row["insight_type"], row["title"], row["evidence"],
             row["why_it_matters"], row["recommendation"], row["confidence"]),
        )
        prior = feedback.get((row.get("work_unit_id"), row["insight_type"]))
        if prior:
            con.execute(
                "insert into insight_feedback (project_id, insight_id, state, reason) values (?, ?, ?, ?)",
                (project_id, int(cursor.lastrowid), prior[0], prior[1]),
            )
    con.commit()
    return len(rows)


def list_insights(con: sqlite3.Connection, project_id: int) -> list[dict[str, Any]]:
    return [dict(row) for row in con.execute(
        """
        select i.*, coalesce(f.state, 'open') feedback_state, coalesce(f.reason, '') feedback_reason
        from insights i left join insight_feedback f
          on f.project_id = i.project_id and f.insight_id = i.id
        where i.project_id = ? order by i.created_at desc, i.id desc
        """, (project_id,)
    ).fetchall()]


def set_insight_feedback(
    con: sqlite3.Connection, project_id: int, insight_id: int, state: str, reason: str = ""
) -> dict[str, Any] | None:
    if state not in {"open", "resolved", "dismissed"}:
        raise ValueError("Insight state must be open, resolved, or dismissed.")
    exists = con.execute(
        "select id from insights where id = ? and project_id = ?", (insight_id, project_id)
    ).fetchone()
    if not exists:
        return None
    con.execute(
        """
        insert into insight_feedback (project_id, insight_id, state, reason)
        values (?, ?, ?, ?)
        on conflict(project_id, insight_id) do update set
          state = excluded.state, reason = excluded.reason, created_at = current_timestamp
        """,
        (project_id, insight_id, state, reason),
    )
    con.commit()
    return dict(con.execute(
        "select * from insight_feedback where project_id = ? and insight_id = ?",
        (project_id, insight_id),
    ).fetchone())


def model_outcomes(con: sqlite3.Connection, project_id: int) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        select s.provider, coalesce(nullif(s.model, ''), 'unknown') model,
               count(*) sessions, sum(s.total_tokens) total_tokens,
               coalesce(sum(sc.weighted_delta), 0) weighted_delta,
               coalesce(avg(sc.score), 0) average_score,
               coalesce(avg(sc.evidence_coverage), 0) evidence_coverage
        from sessions s left join scores sc on sc.session_row_id = s.id
        where s.project_id = ? group by s.provider, coalesce(nullif(s.model, ''), 'unknown')
        order by total_tokens desc
        """, (project_id,),
    ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        tokens = int(item["total_tokens"] or 0)
        delta = int(item["weighted_delta"] or 0)
        item["weighted_delta_per_10k_tokens"] = round(delta / tokens * 10_000, 2) if tokens else 0
        item["comparison_warning"] = "observational; task difficulty and validation are not controlled"
        result.append(item)
    return result


def project_settings(con: sqlite3.Connection, project_id: int) -> dict[str, Any]:
    row = con.execute("select settings_json from projects where id = ?", (project_id,)).fetchone()
    return json.loads(row["settings_json"] or "{}") if row else {}


def update_project_settings(con: sqlite3.Connection, project_id: int, settings: dict[str, Any]) -> dict[str, Any]:
    merged = project_settings(con, project_id)
    merged.update(settings)
    con.execute("update projects set settings_json = ? where id = ?", (json.dumps(merged), project_id))
    con.commit()
    return merged


def apply_privacy_policy(con: sqlite3.Connection, project_id: int, settings: dict[str, Any]) -> dict[str, int]:
    before_raw = con.total_changes
    retention = settings.get("retention_days")
    if retention is not None:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=int(retention))).isoformat()
        con.execute(
            "delete from raw_events where project_id = ? and coalesce(nullif(event_timestamp, ''), imported_at) < ?",
            (project_id, cutoff),
        )
    raw_deleted = con.total_changes - before_raw
    before_prompts = con.total_changes
    prompts_redacted = 0
    raw_payloads_redacted = 0
    if settings.get("mode") == "strict_metadata":
        con.execute("update sessions set prompt_text = '[redacted]' where project_id = ? and prompt_text <> '[redacted]'", (project_id,))
        prompts_redacted = con.total_changes - before_prompts
        before_payloads = con.total_changes
        con.execute("update raw_events set raw_payload = '{}' where project_id = ? and raw_payload <> '{}'", (project_id,))
        raw_payloads_redacted = con.total_changes - before_payloads
    con.commit()
    return {"raw_events_deleted": raw_deleted, "prompts_redacted": prompts_redacted,
            "raw_payloads_redacted": raw_payloads_redacted}


def export_project_data(con: sqlite3.Connection, project_id: int) -> dict[str, Any]:
    project = con.execute("select * from projects where id = ?", (project_id,)).fetchone()
    tables = ("sessions", "raw_events", "provider_parsers", "git_events", "file_changes", "snapshots",
              "scores", "intents", "attributions", "quality_checks", "work_units",
              "work_unit_corrections", "insights", "insight_feedback")
    payload: dict[str, Any] = {"schema_version": 2, "exported_at": datetime.now(timezone.utc).isoformat(),
                               "project": dict(project) if project else None}
    for table in tables:
        payload[table] = [dict(row) for row in con.execute(f"select * from {table} where project_id = ?", (project_id,)).fetchall()]
    payload["work_unit_sessions"] = [dict(row) for row in con.execute(
        "select wus.* from work_unit_sessions wus join work_units w on w.id = wus.work_unit_id where w.project_id = ?",
        (project_id,),
    ).fetchall()]
    return payload


def _json_column(row: sqlite3.Row, column: str, target: str) -> dict[str, Any]:
    item = dict(row)
    item[target] = json.loads(item.pop(column) or "{}")
    return item


def replace_attributions(
    con: sqlite3.Connection,
    project_id: int,
    changed_nodes: Iterable[dict[str, Any]],
    sessions: list[dict[str, Any]],
    assigned: dict[int, dict[str, int]],
) -> None:
    session_by_id = {int(row["id"]): row for row in sessions}
    con.execute("delete from attributions where project_id = ? and corrected_by_user = 0", (project_id,))
    for node in changed_nodes:
        best_session_id = None
        best_score = 0
        # Keep this evidence calculation parallel with scoring's public match
        # behavior while persisting the reason for inspection.
        node_path = str(node.get("file_path") or "")
        node_name = str(node.get("name") or "").lower()
        evidence: dict[str, Any] = {"file_path": node_path, "symbol": node.get("name")}
        for session_id, session in session_by_id.items():
            score = 0
            files = [str(path).replace("\\", "/").lower() for path in session.get("referenced_files") or []]
            if node_path and any(Path(path).name == Path(node_path.lower()).name for path in files):
                score += 4
            prompt = str(session.get("prompt_text") or "").lower()
            if node_path and (node_path.lower() in prompt or Path(node_path).name.lower() in prompt):
                score += 2
            if node_name and node_name in prompt:
                score += 1
            if score > best_score:
                best_score, best_session_id = score, session_id
        method = "referenced-file/prompt match" if best_session_id is not None else "unattributed"
        con.execute(
            """
            insert or ignore into attributions
            (project_id, session_id, file_path, node_identity, change_type, method,
             confidence_score, evidence_json)
            values (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                project_id,
                best_session_id,
                node_path,
                str(node.get("identity_key") or node.get("node_id") or ""),
                str(node.get("change_type") or "unknown"),
                method,
                min(1.0, best_score / 7) if best_session_id is not None else 0.0,
                json.dumps(evidence, separators=(",", ":")),
            ),
        )
    con.commit()


def attribution_summary(con: sqlite3.Connection, project_id: int) -> dict[str, Any]:
    row = con.execute(
        """
        select count(*) as total,
          sum(case when method <> 'unattributed' then 1 else 0 end) as attributed,
          sum(case when method = 'unattributed' then 1 else 0 end) as unattributed
        from attributions where project_id = ?
        """,
        (project_id,),
    ).fetchone()
    total = int(row["total"] or 0)
    attributed = int(row["attributed"] or 0)
    return {
        "total_changes": total,
        "attributed_changes": attributed,
        "unattributed_changes": int(row["unattributed"] or 0),
        "coverage_percent": round(attributed / total * 100) if total else 0,
    }


def insert_sessions(
    con: sqlite3.Connection, sessions: Iterable[dict[str, Any]], *, project_id: int | None = None
) -> int:
    inserted = 0
    for event in sessions:
        before = con.total_changes
        con.execute(
            """
            insert or ignore into sessions
            (project_id, session_id, provider, model, timestamp, prompt_text, input_tokens, output_tokens,
             total_tokens, cwd, referenced_files, source_file, source_line, usage_source)
            values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                project_id,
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
                str(event.get("usage_source") or "unknown"),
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


def latest_sessions(
    con: sqlite3.Connection, limit: int = 50, *, project_id: int | None = None
) -> list[dict[str, Any]]:
    where, params = _project_where(project_id)
    rows = con.execute(f"select * from sessions {where} order by timestamp desc, id desc limit ?", (*params, limit)).fetchall()
    return [_decode_row(row) for row in rows]


def unsccored_sessions(con: sqlite3.Connection, *, project_id: int | None = None) -> list[dict[str, Any]]:
    project_clause = "and s.project_id = ?" if project_id is not None else ""
    params = (project_id,) if project_id is not None else ()
    rows = con.execute(
        f"""
        select s.* from sessions s
        left join scores sc on sc.session_row_id = s.id
        where sc.id is null {project_clause}
        order by s.timestamp asc, s.id asc
        """,
        params,
    ).fetchall()
    return [_decode_row(row) for row in rows]


def sessions_without_intents(con: sqlite3.Connection, *, project_id: int | None = None) -> list[dict[str, Any]]:
    project_clause = "and s.project_id = ?" if project_id is not None else ""
    params = (project_id,) if project_id is not None else ()
    rows = con.execute(
        f"""
        select s.* from sessions s
        left join intents i on i.session_row_id = s.id
        where i.id is null {project_clause}
        order by s.timestamp asc, s.id asc
        """,
        params,
    ).fetchall()
    return [_decode_row(row) for row in rows]


def insert_nodes(
    con: sqlite3.Connection,
    snapshot_id: str,
    nodes: Iterable[dict[str, Any]],
    *,
    project_path: Path | str | None = None,
    project_id: int | None = None,
    reason: str = "manual",
) -> None:
    node_rows = list(nodes)
    con.execute(
        """
        insert or ignore into snapshots
        (snapshot_id, project_id, project_path, reason, node_count)
        values (?, ?, ?, ?, ?)
        """,
        (snapshot_id, project_id, str(project_path) if project_path else None, reason, len(node_rows)),
    )
    con.execute(
        "update snapshots set node_count = ? where snapshot_id = ?",
        (len(node_rows), snapshot_id),
    )
    con.executemany(
        """
        insert or ignore into nodes
        (snapshot_id, project_id, node_id, identity_key, content_hash, node_type, name, file_path, line, weight)
        values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                snapshot_id,
                project_id,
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


def clear_derived_state(con: sqlite3.Connection, *, project_id: int | None = None) -> None:
    if project_id is None:
        con.executescript("delete from insight_feedback; delete from work_unit_corrections; delete from insights; delete from work_unit_sessions; delete from work_units; delete from file_changes; delete from scores; delete from intents; delete from nodes; delete from snapshots;")
    else:
        con.execute("delete from work_unit_sessions where work_unit_id in (select id from work_units where project_id = ?)", (project_id,))
        for table in ("insight_feedback", "work_unit_corrections", "insights", "work_units", "file_changes", "scores", "intents", "nodes", "snapshots", "attributions"):
            con.execute(f"delete from {table} where project_id = ?", (project_id,))
    con.commit()


def prune_duplicate_codex_sessions(con: sqlite3.Connection, *, project_id: int | None = None) -> int:
    project_and = "and a.project_id = ?" if project_id is not None else ""
    params = (project_id,) if project_id is not None else ()
    before = con.total_changes
    con.execute(
        f"""
        delete from sessions
        where id in (
          select a.id
          from sessions a
          where a.provider = 'codex'
            {project_and}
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
        """,
        params,
    )
    con.commit()
    return con.total_changes - before


def latest_snapshot_nodes(con: sqlite3.Connection, *, project_id: int | None = None) -> list[dict[str, Any]]:
    _, nodes = latest_snapshot(con, project_id=project_id)
    return nodes


def latest_snapshot(
    con: sqlite3.Connection, *, project_id: int | None = None
) -> tuple[str | None, list[dict[str, Any]]]:
    where, params = _project_where(project_id)
    row = con.execute(f"select snapshot_id from snapshots {where} order by created_at desc, id desc limit 1", params).fetchone()
    if not row:
        row = con.execute(f"select snapshot_id from nodes {where} order by id desc limit 1", params).fetchone()
    if not row:
        return None, []
    rows = con.execute("select * from nodes where snapshot_id = ?", (row["snapshot_id"],)).fetchall()
    return str(row["snapshot_id"]), [dict(node) for node in rows]


def snapshot_history(
    con: sqlite3.Connection, limit: int = 20, *, project_id: int | None = None
) -> list[dict[str, Any]]:
    _backfill_snapshots(con)
    where, params = _project_where(project_id)
    rows = con.execute(
        f"""
        select snapshot_id, created_at, project_path, reason, node_count
        from snapshots {where}
        order by created_at desc, id desc
        limit ?
        """,
        (*params, limit),
    ).fetchall()
    return [dict(row) for row in rows]


def latest_snapshot_record(con: sqlite3.Connection, *, project_id: int | None = None) -> dict[str, Any] | None:
    rows = snapshot_history(con, 1, project_id=project_id)
    return rows[0] if rows else None


def insert_score(con: sqlite3.Connection, score: dict[str, Any], *, project_id: int | None = None) -> None:
    con.execute(
        """
        insert or replace into scores
        (project_id, session_row_id, before_snapshot_id, after_snapshot_id, new_node_count,
         weighted_delta, semantic_churn, total_tokens, raw_efficiency, score, confidence,
         attribution, evidence_coverage, quality_multiplier, relevance_multiplier,
         maintainability_multiplier, token_pressure_multiplier)
        values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            project_id,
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


def insert_intent(con: sqlite3.Connection, intent: dict[str, Any], *, project_id: int | None = None) -> None:
    con.execute(
        """
        insert or replace into intents
        (project_id, session_row_id, action, target, scope, task_type, confidence)
        values (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            project_id,
            intent["session_row_id"],
            intent["action"],
            intent["target"],
            intent["scope"],
            intent["task_type"],
            intent["confidence"],
        ),
    )
    con.commit()


def insert_quality_checks(
    con: sqlite3.Connection,
    checks: Iterable[dict[str, Any]],
    *,
    project_id: int | None = None,
    snapshot_id: str | None = None,
    commit_sha: str | None = None,
    session_id: int | None = None,
) -> int:
    rows = list(checks)
    con.executemany(
        """
        insert into quality_checks
        (project_id, session_id, snapshot_id, commit_sha, name, command, validation_type,
         status, exit_code, duration_ms, tests_total, tests_failed, output, created_at)
        values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                project_id,
                session_id,
                snapshot_id,
                commit_sha,
                row["name"],
                row["command"],
                str(row.get("validation_type") or "custom"),
                row["status"],
                int(row["exit_code"]),
                int(row["duration_ms"]),
                row.get("tests_total"),
                row.get("tests_failed"),
                str(row.get("output") or ""),
                row.get("created_at"),
            )
            for row in rows
        ],
    )
    con.commit()
    return len(rows)


def quality_summary(
    con: sqlite3.Connection, limit: int = 10, *, project_id: int | None = None
) -> dict[str, Any]:
    where, params = _project_where(project_id)
    latest = con.execute(
        f"""
        select name, command, validation_type, status, exit_code, duration_ms,
               snapshot_id, commit_sha, tests_total, tests_failed, created_at
        from quality_checks {where}
        order by created_at desc, id desc
        limit ?
        """,
        (*params, limit),
    ).fetchall()
    total = con.execute(
        """
        select
          count(*) as checks,
          coalesce(sum(case when status = 'passed' then 1 else 0 end), 0) as passed,
          coalesce(sum(case when status = 'failed' then 1 else 0 end), 0) as failed
        from quality_checks {where}
        """.format(where=where),
        params,
    ).fetchone()
    latest_snapshot_id, _ = latest_snapshot(con, project_id=project_id)
    latest_rows = []
    for check in latest:
        item = dict(check)
        stale = bool(item.get("snapshot_id") and latest_snapshot_id and item["snapshot_id"] != latest_snapshot_id)
        item["stale"] = stale
        item["validation_state"] = "stale" if stale else item.get("status", "not_recorded")
        latest_rows.append(item)
    return {
        "checks": int(total["checks"]),
        "passed": int(total["passed"]),
        "failed": int(total["failed"]),
        "latest": latest_rows,
    }


def summary(con: sqlite3.Connection, *, project_id: int | None = None) -> dict[str, Any]:
    project_and = "and project_id = ?" if project_id is not None else ""
    session_project_and = "and s.project_id = ?" if project_id is not None else ""
    params = (project_id,) if project_id is not None else ()
    row = con.execute(
        f"""
        select
          coalesce(avg(score), 0) as avg_score,
          coalesce(sum(total_tokens), 0) as total_tokens,
          coalesce(avg(semantic_churn), 0) as avg_churn,
          coalesce(sum(weighted_delta), 0) as nodes_shipped,
          count(*) as scored_sessions
        from scores
        where weighted_delta > 0 {project_and}
        """,
        params,
    ).fetchone()
    observed = con.execute(
        f"""
        select
          coalesce(sum(s.total_tokens), 0) as total_tokens,
          count(*) as sessions,
          coalesce(sum(case when sc.id is null or sc.weighted_delta <= 0 then s.total_tokens else 0 end), 0) as ignored_tokens,
          coalesce(sum(case when sc.id is null or sc.weighted_delta <= 0 then 1 else 0 end), 0) as ignored_sessions
        from sessions s left join scores sc on sc.session_row_id = s.id
        where 1 = 1 {session_project_and}
        """,
        params,
    ).fetchone()
    latest = con.execute(
        f"""
        select score from scores
        where weighted_delta > 0 {project_and}
        order by created_at desc, id desc
        limit 1
        """,
        params,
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
        "tokens_without_structural_evidence": int(observed["ignored_tokens"]),
        "sessions_without_structural_evidence": int(observed["ignored_sessions"]),
    }


def score_series(con: sqlite3.Connection, *, project_id: int | None = None) -> list[dict[str, Any]]:
    project_and = "and sc.project_id = ?" if project_id is not None else ""
    params = (project_id,) if project_id is not None else ()
    rows = con.execute(
        f"""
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
        where sc.weighted_delta > 0 {project_and}
        order by s.timestamp asc
        """,
        params,
    ).fetchall()
    return [dict(row) for row in rows]


def score_details(
    con: sqlite3.Connection, limit: int = 25, *, changed_only: bool = True,
    project_id: int | None = None,
) -> list[dict[str, Any]]:
    conditions = ["sc.weighted_delta > 0"] if changed_only else []
    if project_id is not None:
        conditions.append("sc.project_id = ?")
    where = f"where {' and '.join(conditions)}" if conditions else ""
    params = (project_id, limit) if project_id is not None else (limit,)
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
        params,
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


def score_diagnostics(
    con: sqlite3.Connection, limit: int = 10, *, project_id: int | None = None
) -> list[dict[str, Any]]:
    project_and = "and sc.project_id = ?" if project_id is not None else ""
    params = (project_id, limit) if project_id is not None else (limit,)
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
          sc.before_snapshot_id,
          sc.after_snapshot_id
        from scores sc join sessions s on s.id = sc.session_row_id
        where sc.weighted_delta <= 0 {project_and}
        order by s.timestamp desc, s.id desc
        limit ?
        """,
        params,
    ).fetchall()
    diagnostics: list[dict[str, Any]] = []
    for row in rows:
        data = dict(row)
        data["reason"] = zero_score_reason(data)
        diagnostics.append(data)
    return diagnostics


def model_summary(con: sqlite3.Connection, *, project_id: int | None = None) -> list[dict[str, Any]]:
    project_and = "and sc.project_id = ?" if project_id is not None else ""
    params = (project_id,) if project_id is not None else ()
    rows = con.execute(
        f"""
        select
          s.provider,
          coalesce(nullif(s.model, ''), 'unknown') as model,
          count(*) as scored_sessions,
          coalesce(avg(sc.score), 0) as average_score,
          coalesce(sum(sc.total_tokens), 0) as total_tokens,
          coalesce(sum(sc.weighted_delta), 0) as nodes_shipped,
          coalesce(avg(sc.semantic_churn), 0) as average_churn
        from scores sc join sessions s on s.id = sc.session_row_id
        where sc.weighted_delta > 0 {project_and}
        group by s.provider, coalesce(nullif(s.model, ''), 'unknown')
        order by average_score desc, nodes_shipped desc, total_tokens asc
        """,
        params,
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


def token_usage_summary(con: sqlite3.Connection, *, project_id: int | None = None) -> dict[str, Any]:
    session_where, session_params = _project_where(project_id)
    score_where, score_params = _project_where(project_id, alias="sc")
    totals = con.execute(
        f"""
        select
          coalesce(sum(input_tokens), 0) as input_tokens,
          coalesce(sum(output_tokens), 0) as output_tokens,
          coalesce(sum(total_tokens), 0) as total_tokens,
          count(*) as sessions,
          coalesce(sum(case when total_tokens > 0 and input_tokens = 0 and output_tokens = 0 then 1 else 0 end), 0)
            as estimated_sessions
        from sessions {session_where}
        """,
        session_params,
    ).fetchone()
    scored = con.execute(
        f"""
        select
          coalesce(sum(sc.total_tokens), 0) as total_tokens,
          coalesce(sum(case when sc.weighted_delta > 0 then sc.total_tokens else 0 end), 0) as proven_tokens,
          coalesce(sum(case when sc.weighted_delta <= 0 then sc.total_tokens else 0 end), 0) as ignored_tokens,
          coalesce(sum(case when sc.weighted_delta > 0 then 1 else 0 end), 0) as proven_sessions,
          coalesce(sum(case when sc.weighted_delta <= 0 then 1 else 0 end), 0) as ignored_sessions
        from scores sc {score_where}
        """,
        score_params,
    ).fetchone()
    by_model = con.execute(
        f"""
        select
          provider,
          coalesce(nullif(model, ''), 'unknown') as model,
          count(*) as sessions,
          coalesce(sum(input_tokens), 0) as input_tokens,
          coalesce(sum(output_tokens), 0) as output_tokens,
          coalesce(sum(total_tokens), 0) as total_tokens,
          coalesce(sum(case when total_tokens > 0 and input_tokens = 0 and output_tokens = 0 then 1 else 0 end), 0)
            as estimated_sessions
        from sessions {session_where}
        group by provider, coalesce(nullif(model, ''), 'unknown')
        order by total_tokens desc
        """,
        session_params,
    ).fetchall()
    by_source = con.execute(
        f"""
        select usage_source, count(*) as sessions, coalesce(sum(total_tokens), 0) as total_tokens
        from sessions {session_where}
        group by usage_source order by total_tokens desc
        """,
        session_params,
    ).fetchall()
    exact_sources = {"provider_exact", "calculated_from_input_output"}
    exact_tokens = sum(int(row["total_tokens"]) for row in by_source if row["usage_source"] in exact_sources)
    estimated_tokens = sum(
        int(row["total_tokens"]) for row in by_source if row["usage_source"] in {"tokenizer_estimate", "word_estimate"}
    )
    unknown_tokens = max(0, int(totals["total_tokens"]) - exact_tokens - estimated_tokens)
    scored_data = dict(scored)
    scored_data.update(
        {
            "structurally_evidenced_tokens": int(scored["proven_tokens"]),
            "tokens_without_structural_evidence": int(scored["ignored_tokens"]),
            "structurally_evidenced_sessions": int(scored["proven_sessions"]),
            "sessions_without_structural_evidence": int(scored["ignored_sessions"]),
        }
    )
    return {
        "observed": dict(totals),
        "scored": scored_data,
        "by_model": [dict(row) for row in by_model],
        "by_source": [dict(row) for row in by_source],
        "data_quality": {
            "exact_tokens": exact_tokens,
            "estimated_tokens": estimated_tokens,
            "unknown_tokens": unknown_tokens,
            "exact_percent": round(exact_tokens / int(totals["total_tokens"]) * 100, 2) if totals["total_tokens"] else 0,
            "estimated_percent": round(estimated_tokens / int(totals["total_tokens"]) * 100, 2) if totals["total_tokens"] else 0,
        },
    }


def project_token_summary(
    con: sqlite3.Connection, project_path: Path | str | None = None, *, project_id: int | None = None
) -> list[dict[str, Any]]:
    project_and = "and project_id = ?" if project_id is not None else ""
    params = (project_id,) if project_id is not None else ()
    rows = con.execute(
        f"""
        select provider, coalesce(nullif(model, ''), 'unknown') as model, total_tokens, cwd, referenced_files
        from sessions
        where total_tokens > 0 {project_and}
        """,
        params,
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


def usage_by_day(con: sqlite3.Connection, *, project_id: int | None = None) -> list[dict[str, Any]]:
    project_and = "and project_id = ?" if project_id is not None else ""
    params = (project_id,) if project_id is not None else ()
    rows = con.execute(
        f"""
        select
          substr(timestamp, 1, 10) as date,
          count(*) as sessions,
          coalesce(sum(input_tokens), 0) as input_tokens,
          coalesce(sum(output_tokens), 0) as output_tokens,
          coalesce(sum(total_tokens), 0) as total_tokens
        from sessions
        where total_tokens > 0 {project_and}
        group by substr(timestamp, 1, 10)
        order by date asc
        """,
        params,
    ).fetchall()
    return [dict(row) for row in rows]


def usage_by_month(con: sqlite3.Connection, *, project_id: int | None = None) -> list[dict[str, Any]]:
    project_and = "and project_id = ?" if project_id is not None else ""
    params = (project_id,) if project_id is not None else ()
    rows = con.execute(
        f"""
        select
          substr(timestamp, 1, 7) as month,
          count(*) as sessions,
          coalesce(sum(input_tokens), 0) as input_tokens,
          coalesce(sum(output_tokens), 0) as output_tokens,
          coalesce(sum(total_tokens), 0) as total_tokens
        from sessions
        where total_tokens > 0 {project_and}
        group by substr(timestamp, 1, 7)
        order by month asc
        """,
        params,
    ).fetchall()
    return [dict(row) for row in rows]


def behavior_summary(con: sqlite3.Connection, *, project_id: int | None = None) -> dict[str, Any]:
    where = "where s.project_id = ?" if project_id is not None else ""
    params = (project_id,) if project_id is not None else ()
    rows = con.execute(
        f"""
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
        {where}
        order by s.timestamp desc, s.id desc
        """,
        params,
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


def graph_visual(
    con: sqlite3.Connection, limit: int = 180, *, project_id: int | None = None
) -> dict[str, Any]:
    snapshot_id, nodes = latest_snapshot(con, project_id=project_id)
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


def intent_summary(con: sqlite3.Connection, *, project_id: int | None = None) -> list[dict[str, Any]]:
    where, params = _project_where(project_id)
    rows = con.execute(
        f"""
        select task_type, action, count(*) as count
        from intents {where}
        group by task_type, action
        order by count desc, task_type asc, action asc
        """,
        params,
    ).fetchall()
    return [dict(row) for row in rows]


def _decode_row(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["referenced_files"] = json.loads(data.get("referenced_files") or "[]")
    return data


def _project_where(project_id: int | None, *, alias: str = "") -> tuple[str, tuple[int, ...]]:
    if project_id is None:
        return "", ()
    prefix = f"{alias}." if alias else ""
    return f"where {prefix}project_id = ?", (project_id,)


def _migrate(con: sqlite3.Connection) -> None:
    session_columns = {row["name"] for row in con.execute("pragma table_info(sessions)").fetchall()}
    session_migrations = {
        "model": "alter table sessions add column model text not null default ''",
        "project_id": "alter table sessions add column project_id integer",
        "usage_source": "alter table sessions add column usage_source text not null default 'unknown'",
    }
    for column, sql in session_migrations.items():
        if column not in session_columns:
            con.execute(sql)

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
        "project_id": "alter table scores add column project_id integer",
    }
    for column, sql in migrations.items():
        if column not in score_columns:
            con.execute(sql)

    node_columns = {row["name"] for row in con.execute("pragma table_info(nodes)").fetchall()}
    node_migrations = {
        "identity_key": "alter table nodes add column identity_key text",
        "content_hash": "alter table nodes add column content_hash text",
        "project_id": "alter table nodes add column project_id integer",
    }
    for column, sql in node_migrations.items():
        if column not in node_columns:
            con.execute(sql)

    table_migrations = {
        "snapshots": {"project_id": "alter table snapshots add column project_id integer"},
        "intents": {"project_id": "alter table intents add column project_id integer"},
        "quality_checks": {
            "project_id": "alter table quality_checks add column project_id integer",
            "work_unit_id": "alter table quality_checks add column work_unit_id integer",
            "session_id": "alter table quality_checks add column session_id integer",
            "snapshot_id": "alter table quality_checks add column snapshot_id text",
            "commit_sha": "alter table quality_checks add column commit_sha text",
            "validation_type": "alter table quality_checks add column validation_type text not null default 'custom'",
            "tests_total": "alter table quality_checks add column tests_total integer",
            "tests_failed": "alter table quality_checks add column tests_failed integer",
        },
    }
    for table, migrations in table_migrations.items():
        columns = {row["name"] for row in con.execute(f"pragma table_info({table})").fetchall()}
        for column, sql in migrations.items():
            if column not in columns:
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
