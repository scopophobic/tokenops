from __future__ import annotations

import argparse
import subprocess
import sys
import time
import webbrowser
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, ast_graph, db, logs
from .evidence import capture_repository
from .insights import generate as generate_insights
from .work_units import group_sessions
from .config import read_config, write_config
from .cognee_adapter import push_to_cloud, status as cognee_status
from .env import load_dotenv
from .identity import (
    IdentityError,
    current_identity,
    default_github_client_id,
    default_github_token,
    login_with_device,
    login_with_token,
    login_with_username,
    save_github_client_id,
    clear_identity,
)
from .intent import extract_intent
from .llm import gemini_intent
from .onboarding import inspect_project
from .plan_status import codex_plan_status
from .productivity import productivity_estimate
from .profile_export import export_profile
from .providers import inspect_providers
from .quality import run_quality_checks
from .scoring import assign_change_stats, score_session


def main(argv: list[str] | None = None) -> int:
    load_dotenv(Path.cwd())
    parser = argparse.ArgumentParser(prog="tokenops")
    parser.add_argument("--version", action="version", version=f"tokenops {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="Initialize TokenOps for a project.")
    init.add_argument("project_path", nargs="?", default=".")
    init.add_argument("--log-path", action="append", default=[])

    setup = sub.add_parser("setup", help="Detect a project, providers, and useful validation commands.")
    setup.add_argument("project_path", nargs="?", default=".")

    ingest = sub.add_parser("ingest", help="Ingest JSONL agent logs once.")
    ingest.add_argument("--log-path", action="append", default=[])
    ingest.add_argument("--strict-project", action="store_true", help="Skip events without a project signal.")
    ingest.add_argument("--include-unknown-project", action="store_true", help="Keep events without a project signal.")

    sub.add_parser("resync", help="Refresh derived data from configured logs without dropping sessions.")
    sub.add_parser("collect", help="Ingest and score every registered project once.")

    watch = sub.add_parser("watch", help="Continuously ingest and score logs.")
    watch.add_argument("--interval", type=int, default=5)
    watch.add_argument("--active-only", action="store_true", help="Monitor only the active project.")

    snapshot = sub.add_parser("snapshot", help="Store a current code graph snapshot without scoring.")
    snapshot.add_argument("--reason", default="manual")

    sub.add_parser("score", help="Score unscored sessions once.")
    sub.add_parser("summary", help="Print local score summary.")
    terminal = sub.add_parser("terminal", aliases=["tui"], help="Show the visual terminal dashboard.")
    terminal.add_argument("--watch", action="store_true", help="Refresh until Ctrl-C.")
    terminal.add_argument("--interval", type=float, default=3.0)
    terminal.add_argument("--no-color", action="store_true")
    quality = sub.add_parser("quality", help="Run and record local quality checks.")
    quality.add_argument("--cmd", action="append", default=[], help="Quality command to run. Can be repeated.")
    sub.add_parser("providers", help="Show detected coding-agent log providers.")
    sub.add_parser("status", help="Show local usage, Codex plan status, and available models.")
    sub.add_parser("doctor", help="Check provider logs and project matching.")
    sub.add_parser("whoami", help="Show the local TokenOps account identity.")
    sub.add_parser("logout", help="Clear the local TokenOps account identity.")
    sub.add_parser("cognee", help="Show Cognee graph backend status.")

    project = sub.add_parser("project", help="Manage isolated monitored projects.")
    project_sub = project.add_subparsers(dest="project_command", required=True)
    project_add = project_sub.add_parser("add", help="Register a project and make it active.")
    project_add.add_argument("path", nargs="?", default=".")
    project_sub.add_parser("list", help="List registered projects.")
    project_switch = project_sub.add_parser("switch", help="Switch the active project.")
    project_switch.add_argument("project")
    project_remove = project_sub.add_parser("remove", help="Remove a project and its local data.")
    project_remove.add_argument("project")

    privacy = sub.add_parser("privacy", help="Inspect or change local project data controls.")
    privacy_sub = privacy.add_subparsers(dest="privacy_command", required=True)
    privacy_sub.add_parser("show", help="Show current privacy settings.")
    privacy_set = privacy_sub.add_parser("set", help="Set collection and retention preferences.")
    privacy_set.add_argument("--mode", choices=("local_full", "strict_metadata"))
    privacy_set.add_argument("--retention-days", type=int)
    privacy_sub.add_parser("purge", help="Apply retention and prompt-redaction settings now.")

    data = sub.add_parser("data", help="Export or delete local TokenOps project data.")
    data_sub = data.add_subparsers(dest="data_command", required=True)
    data_export = data_sub.add_parser("export", help="Export the active project's inspectable data as JSON.")
    data_export.add_argument("--output", default="tokenops-data.json")
    data_delete = data_sub.add_parser("delete", help="Delete a registered project's local TokenOps data.")
    data_delete.add_argument("project")

    cognee_push = sub.add_parser("cognee-push", help="Push a Cognee dataset to Cognee Cloud.")
    cognee_push.add_argument("--dataset", default="main_dataset")
    cognee_push.add_argument("--target-dataset")
    cognee_push.add_argument("--mode", choices=("preserve", "hybrid", "re-derive"), default="preserve")
    cognee_push.add_argument("--background", action="store_true")

    login = sub.add_parser("login", help="Connect an optional local account identity.")
    login_sub = login.add_subparsers(dest="provider", required=True)
    github = login_sub.add_parser("github", help="Connect a GitHub identity.")
    github.add_argument("--token", help="GitHub token used once to verify the account.")
    github.add_argument("--username", help="Store a GitHub username without token verification.")
    github.add_argument("--client-id", help="Save and use a GitHub OAuth app client id for browser login.")
    github.add_argument("--no-browser", action="store_true", help="Print the GitHub login URL without opening a browser.")
    github.add_argument("--no-public-verify", action="store_true", help="Do not fetch public GitHub user metadata.")

    dashboard = sub.add_parser("dashboard", help="Run the local dashboard.")
    dashboard.add_argument("--host", default="127.0.0.1")
    dashboard.add_argument("--port", type=int, default=3000)

    export = sub.add_parser("export-profile", help="Export a redacted static public profile.")
    export.add_argument("--username", default="developer")
    export.add_argument("--output", default="tokenops-profile")

    profile = sub.add_parser("profile", help="Print the local platform profile URL.")
    profile.add_argument("--username", default="developer")

    args = parser.parse_args(argv)
    return COMMANDS[args.command](args)


def cmd_init(args: argparse.Namespace) -> int:
    paths = tuple(Path(path) for path in args.log_path) if args.log_path else None
    cfg = write_config(Path(args.project_path), paths)
    with db.connect(cfg.db_path) as con:
        project_id = db.ensure_project(con, cfg.project_path, **_git_project_metadata(cfg.project_path))
        write_baseline_snapshot(con, cfg.project_path, project_id=project_id)
    print(f"Initialized TokenOps for {cfg.project_path}")
    print(f"Config: {cfg.db_path.parent / 'config.toml'}")
    return 0


def cmd_setup(args: argparse.Namespace) -> int:
    project_path = Path(args.project_path).expanduser().resolve()
    report = inspect_project(project_path)
    cfg = write_config(project_path)
    with db.connect(cfg.db_path) as con:
        project_id = db.ensure_project(con, project_path, **_git_project_metadata(project_path))
        if db.latest_snapshot(con, project_id=project_id)[0] is None:
            write_baseline_snapshot(con, project_path, project_id=project_id)
    print(f"Project: {project_path} (id {project_id})")
    print(f"Git repository: {'yes' if report['is_git_repository'] else 'no'}")
    print(f"Languages: {', '.join(report['languages']) or 'none detected'}")
    print("Providers:")
    for provider in inspect_providers(project_path):
        print(f"  {provider.name}: {'found' if provider.available else 'not configured'}")
    print("Suggested validation commands:")
    suggestions = report["validation_suggestions"]
    for row in suggestions:
        print(f"  [{row['type']}] tokenops quality --cmd \"{row['command']}\"")
    if not suggestions:
        print("  none detected; use tokenops quality --cmd \"<command>\"")
    print("Privacy: core data stays in ~/.tokenops; GitHub, Gemini, and cloud features are optional.")
    print("Next: tokenops ingest && tokenops dashboard")
    return 0


def cmd_project(args: argparse.Namespace) -> int:
    from .config import DB_PATH

    with db.connect(DB_PATH) as con:
        if args.project_command == "add":
            path = Path(args.path).expanduser().resolve()
            try:
                existing_log_paths = read_config().log_paths
            except FileNotFoundError:
                existing_log_paths = None
            cfg = write_config(path, existing_log_paths)
            project_id = db.ensure_project(con, path, **_git_project_metadata(path))
            if db.latest_snapshot(con, project_id=project_id)[0] is None:
                write_baseline_snapshot(con, path, project_id=project_id)
            print(f"Active project: {path} (id {project_id})")
            return 0

        if args.project_command == "list":
            try:
                active = read_config().project_path.resolve()
            except FileNotFoundError:
                active = None
            rows = db.list_projects(con)
            if not rows:
                print("No projects registered. Run `tokenops project add .`.")
            for row in rows:
                marker = "*" if active and Path(row["root_path"]).resolve() == active else " "
                print(f"{marker} {row['id']}: {row['name']} — {row['root_path']}")
            return 0

        row = db.find_project(con, args.project)
        if not row:
            print(f"Project not found: {args.project}")
            return 1
        if args.project_command == "switch":
            current = read_config()
            write_config(Path(row["root_path"]), current.log_paths)
            print(f"Active project: {row['root_path']}")
            return 0
        if args.project_command == "remove":
            try:
                active_path = read_config().project_path.resolve()
            except FileNotFoundError:
                active_path = None
            if active_path and Path(row["root_path"]).resolve() == active_path:
                print("Cannot remove the active project. Switch to another project first.")
                return 1
            removed = db.remove_project(con, int(row["id"]))
            print(f"Removed project: {row['root_path']}" if removed else "Project was already removed.")
            return 0
    return 1


def cmd_ingest(args: argparse.Namespace) -> int:
    cfg = read_config()
    log_paths = tuple(Path(path).expanduser() for path in args.log_path) if args.log_path else cfg.log_paths
    # Project isolation is the safe default. Unknown-project records require an
    # explicit opt-in instead of silently entering the active project.
    include_unknown = bool(args.include_unknown_project)
    events, skipped = parse_project_events(log_paths, cfg.project_path, include_unknown=include_unknown)
    raw_events, raw_skipped = logs.filter_project_events(
        logs.parse_raw_events(log_paths), cfg.project_path, include_unknown=include_unknown
    )
    with db.connect(cfg.db_path) as con:
        project_id = db.ensure_project(con, cfg.project_path, **_git_project_metadata(cfg.project_path))
        raw_inserted = db.insert_raw_events(con, project_id, raw_events, parser_version=logs.PARSER_VERSION)
        inserted = db.insert_sessions(con, events, project_id=project_id)
        intents = extract_missing_intents(con, project_id=project_id)
        _record_parser_health(con, project_id, raw_events, raw_skipped)
        db.apply_privacy_policy(con, project_id, db.project_settings(con, project_id))
    print(f"Ingested {inserted} new session event(s).")
    print(f"Preserved {raw_inserted} append-only event(s).")
    if intents:
        print(f"Extracted {intents} intent record(s).")
    if skipped:
        print(f"Skipped {skipped} event(s) from other projects.")
    return 0


def cmd_resync(args: argparse.Namespace) -> int:
    cfg = read_config()
    with db.connect(cfg.db_path) as con:
        project_id = db.ensure_project(con, cfg.project_path, **_git_project_metadata(cfg.project_path))
        db.clear_derived_state(con, project_id=project_id)
        removed = db.prune_duplicate_codex_sessions(con, project_id=project_id)
        write_baseline_snapshot(con, cfg.project_path, project_id=project_id)

    events, skipped = parse_project_events(cfg.log_paths, cfg.project_path, include_unknown=False)
    raw_events, raw_skipped = logs.filter_project_events(
        logs.parse_raw_events(cfg.log_paths), cfg.project_path, include_unknown=False
    )
    with db.connect(cfg.db_path) as con:
        db.insert_raw_events(con, project_id, raw_events, parser_version=logs.PARSER_VERSION)
        inserted = db.insert_sessions(con, events, project_id=project_id)
        intents = extract_missing_intents(con, project_id=project_id)
        _record_parser_health(con, project_id, raw_events, raw_skipped)
        db.apply_privacy_policy(con, project_id, db.project_settings(con, project_id))
    scored = score_unscored(cfg.project_path, cfg.db_path, project_id=project_id)
    print(f"Resynced {inserted} session event(s).")
    if intents:
        print(f"Extracted {intents} intent record(s).")
    if scored:
        print(f"Scored {scored} session(s).")
    if skipped:
        print(f"Skipped {skipped} event(s) from other projects.")
    if removed:
        print(f"Removed {removed} duplicate Codex session row(s).")
    return 0


def cmd_collect(args: argparse.Namespace) -> int:
    cfg = read_config()
    normalized = logs.parse_logs(cfg.log_paths)
    raw = logs.parse_raw_events(cfg.log_paths)
    results = []
    with db.connect(cfg.db_path) as con:
        projects = db.list_projects(con)
    for project in projects:
        root = Path(project["root_path"])
        events, skipped = logs.filter_project_events(normalized, root, include_unknown=False)
        raw_events, raw_skipped = logs.filter_project_events(raw, root, include_unknown=False)
        project_id = int(project["id"])
        with db.connect(cfg.db_path) as con:
            raw_count = db.insert_raw_events(con, project_id, raw_events, parser_version=logs.PARSER_VERSION)
            session_count = db.insert_sessions(con, events, project_id=project_id)
            intent_count = extract_missing_intents(con, project_id=project_id)
            _record_parser_health(con, project_id, raw_events, raw_skipped)
            db.apply_privacy_policy(con, project_id, db.project_settings(con, project_id))
        score_count = score_unscored(root, cfg.db_path, project_id=project_id)
        results.append((project["name"], session_count, raw_count, score_count, intent_count, skipped))
    if not results:
        print("No projects registered. Run `tokenops setup .`.")
        return 1
    for name, sessions, raw_count, scores, intents, skipped in results:
        print(f"{name}: {sessions} sessions, {raw_count} events, {scores} scores, {intents} intents, {skipped} skipped")
    return 0


def cmd_score(args: argparse.Namespace) -> int:
    cfg = read_config()
    with db.connect(cfg.db_path) as con:
        project_id = db.ensure_project(con, cfg.project_path, **_git_project_metadata(cfg.project_path))
    scored = score_unscored(cfg.project_path, cfg.db_path, project_id=project_id)
    print(f"Scored {scored} session(s).")
    return 0


def cmd_snapshot(args: argparse.Namespace) -> int:
    cfg = read_config()
    with db.connect(cfg.db_path) as con:
        project_id = db.ensure_project(con, cfg.project_path, **_git_project_metadata(cfg.project_path))
        snapshot_id, node_count = write_snapshot(con, cfg.project_path, reason=args.reason, project_id=project_id)
    print(f"Snapshot: {snapshot_id}")
    print(f"Nodes: {node_count}")
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    print("Watching logs. Press Ctrl-C to stop.")
    try:
        while True:
            if args.active_only:
                cmd_ingest(argparse.Namespace(log_path=[], strict_project=True, include_unknown_project=False))
                cmd_score(argparse.Namespace())
            else:
                cmd_collect(argparse.Namespace())
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0


def cmd_summary(args: argparse.Namespace) -> int:
    cfg = read_config()
    with db.connect(cfg.db_path) as con:
        project_id = db.ensure_project(con, cfg.project_path, **_git_project_metadata(cfg.project_path))
        data = db.summary(con, project_id=project_id)
        usage = db.token_usage_summary(con, project_id=project_id)
        productivity = productivity_estimate(
            data,
            usage,
            db.intent_summary(con, project_id=project_id),
            project_path=cfg.project_path,
            quality=db.quality_summary(con, project_id=project_id),
        )
        models = db.model_summary(con, project_id=project_id)
    print(f"Experimental Efficiency Signal: {data['score']}")
    print(f"Experimental Workflow Estimate: {productivity['score']} ({productivity['confidence']} confidence)")
    print(f"Average Score: {data['average_score']}")
    print(f"Scored Tokens: {_compact_number(data['total_tokens'])} ({data['total_tokens']:,})")
    print(f"Observed Tokens: {_compact_number(data['observed_total_tokens'])} ({data['observed_total_tokens']:,})")
    if data["ignored_tokens"]:
        print(f"Tokens Without Structural Evidence: {_compact_number(data['ignored_tokens'])} ({data['ignored_sessions']} session(s))")
    print(f"Avg Churn: {data['average_churn']}")
    print(f"Weighted Structural Changes: {data['nodes_shipped']}")
    print(f"Structurally Evidenced Sessions: {data['scored_sessions']}")
    model_candidates = [model for model in models if int(model["nodes_shipped"]) > 0]
    if model_candidates:
        best = model_candidates[0]
        print(f"Best Model: {best['model']} ({best['provider']}, avg score {best['average_score']})")
    elif models or data["observed_sessions"]:
        print("Best Model: not enough shipped-node data yet")
    return 0


def cmd_terminal(args: argparse.Namespace) -> int:
    from .terminal_dashboard import render

    cfg = read_config()
    try:
        while True:
            with db.connect(cfg.db_path) as con:
                project_id = db.ensure_project(con, cfg.project_path, **_git_project_metadata(cfg.project_path))
                summary = db.summary(con, project_id=project_id)
                usage = db.token_usage_summary(con, project_id=project_id)
                quality = db.quality_summary(con, project_id=project_id)
                payload = {
                    "project": cfg.project_path,
                    "summary": summary,
                    "usage": usage,
                    "quality": quality,
                    "models": db.model_summary(con, project_id=project_id),
                    "scores": db.score_series(con, project_id=project_id),
                    "productivity": productivity_estimate(
                        summary,
                        usage,
                        db.intent_summary(con, project_id=project_id),
                        project_path=cfg.project_path,
                        quality=quality,
                    ),
                }
            if args.watch:
                print("\033[2J\033[H", end="")
            print(render(payload, color=False if args.no_color else None))
            if not args.watch:
                return 0
            time.sleep(max(0.5, args.interval))
    except KeyboardInterrupt:
        return 0


def cmd_quality(args: argparse.Namespace) -> int:
    cfg = read_config()
    checks = run_quality_checks(cfg.project_path, args.cmd)
    with db.connect(cfg.db_path) as con:
        project_id = db.ensure_project(con, cfg.project_path, **_git_project_metadata(cfg.project_path))
        snapshot_id, _ = db.latest_snapshot(con, project_id=project_id)
        recent = db.latest_sessions(con, 1, project_id=project_id)
        db.insert_quality_checks(
            con, checks, project_id=project_id, snapshot_id=snapshot_id,
            commit_sha=_git_head(cfg.project_path), session_id=int(recent[0]["id"]) if recent else None,
        )
    for check in checks:
        print(f"{check['name']}: {check['status']} ({check['duration_ms']} ms) {check['command']}")
    return 0 if all(check["status"] == "passed" for check in checks) else 1


def cmd_login(args: argparse.Namespace) -> int:
    if args.provider != "github":
        print(f"Unsupported login provider: {args.provider}")
        return 1
    try:
        if args.username:
            identity = login_with_username(args.username, verify_public=not args.no_public_verify)
            print(f"GitHub identity saved: @{identity['username']} (unverified)")
            return 0

        token = args.token or default_github_token()
        if token:
            identity = login_with_token(token)
            print(f"GitHub identity verified: @{identity['username']}")
            return 0

        if args.client_id:
            save_github_client_id(args.client_id)
        client_id = default_github_client_id()
        if not client_id:
            print("GitHub browser login needs a GitHub OAuth app client id once.")
            print("Run `tokenops login github --client-id <client-id>` or set TOKENOPS_GITHUB_CLIENT_ID.")
            return 1
        code, identity = login_with_device(
            client_id,
            announce=lambda device_code: _announce_github_device_login(device_code, open_browser=not args.no_browser),
        )
        print(f"GitHub identity verified: @{identity['username']}")
        return 0
    except IdentityError as exc:
        print(f"GitHub login failed: {exc}")
        return 1


def cmd_whoami(args: argparse.Namespace) -> int:
    identity = current_identity()
    if not identity:
        print("Not logged in.")
        return 0
    state = "verified" if identity.get("verified") else "unverified"
    print(f"GitHub: @{identity['username']} ({state})")
    if identity.get("html_url"):
        print(f"Profile: {identity['html_url']}")
    return 0


def cmd_logout(args: argparse.Namespace) -> int:
    removed = clear_identity()
    print("Logged out." if removed else "No local identity was stored.")
    return 0


def _announce_github_device_login(device_code: object, *, open_browser: bool) -> None:
    verification_uri = getattr(device_code, "verification_uri")
    user_code = getattr(device_code, "user_code")
    if open_browser:
        webbrowser.open(str(verification_uri))
    print(f"GitHub login: {verification_uri}", flush=True)
    print(f"Code: {user_code}", flush=True)


def _compact_number(value: object) -> str:
    number = float(value or 0)
    absolute = abs(number)
    for suffix, threshold in (("B", 1_000_000_000), ("M", 1_000_000), ("K", 1_000)):
        if absolute >= threshold:
            compact = number / threshold
            text = f"{compact:.1f}".rstrip("0").rstrip(".")
            return f"{text}{suffix}"
    return str(int(number))


def cmd_providers(args: argparse.Namespace) -> int:
    for status in inspect_providers():
        roots = ", ".join(str(path) for path in status.roots)
        state = "found" if status.available else "missing"
        print(f"{status.name}: {state}; files={status.files}; parseable_events={status.events}; roots={roots}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    cfg = read_config()
    with db.connect(cfg.db_path) as con:
        project_id = db.ensure_project(con, cfg.project_path, **_git_project_metadata(cfg.project_path))
        usage = db.token_usage_summary(con, project_id=project_id)
    codex = codex_plan_status()
    observed = usage.get("observed") or {}
    scored = usage.get("scored") or {}
    print("TokenOps Status")
    print(f"Observed tokens: {_compact_number(observed.get('total_tokens'))} ({int(observed.get('sessions') or 0)} session(s))")
    print(f"Structurally evidenced tokens: {_compact_number(scored.get('proven_tokens'))} ({int(scored.get('proven_sessions') or 0)} session(s))")
    print(f"Tokens without structural evidence: {_compact_number(scored.get('ignored_tokens'))} ({int(scored.get('ignored_sessions') or 0)} session(s))")
    print("")
    print("Codex")
    print(f"Available: {'yes' if codex['available'] else 'no'}")
    usage_status = codex.get("usage")
    if usage_status:
        print(f"Plan: {usage_status.get('plan_type') or 'unknown'}")
        last = usage_status.get("last_token_usage") or {}
        total = usage_status.get("total_token_usage") or {}
        print(f"Last request: {_compact_number(last.get('total_tokens'))} tokens")
        print(f"Codex session total: {_compact_number(total.get('total_tokens'))} tokens")
        for label in ("primary", "secondary"):
            window = (usage_status.get("rate_limits") or {}).get(label)
            if not window:
                continue
            print(
                f"{label.title()} limit: {window.get('used_percent')}% used, "
                f"{window.get('remaining_percent')}% remaining, resets {window.get('resets_at_iso') or 'unknown'}"
            )
    else:
        print("Plan: not found in local Codex token_count logs")
    models = codex.get("models") or []
    visible = ", ".join(str(model["slug"]) for model in models[:6])
    print(f"Models: {visible or 'not found'}")
    print("Quota note: exact subscription token allowance is not exposed locally; TokenOps uses rate-limit status when Codex logs it.")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    try:
        cfg = read_config()
    except FileNotFoundError:
        cfg = None
        print("Project: not initialized")
        print("Run `tokenops init /path/to/project` to enable project matching.")
    else:
        print(f"Project: {cfg.project_path}")
        print(f"Database: {cfg.db_path}")

    graph_status = cognee_status()
    print(f"AST backend: {graph_status['mode']}; cognee_available={graph_status['available']}")

    project_path = cfg.project_path if cfg else None
    for status in inspect_providers(project_path):
        roots = ", ".join(str(path) for path in status.roots)
        state = "found" if status.available else "missing"
        print(
            f"{status.name}: {state}; files={status.files}; parseable_events={status.events}; "
            f"matched_project={status.matched_events}; skipped_other_projects={status.skipped_events}; roots={roots}"
        )
    return 0


def cmd_cognee(args: argparse.Namespace) -> int:
    status = cognee_status()
    cfg = read_config()
    nodes = ast_graph.snapshot_codebase(cfg.project_path)
    print(f"Cognee available: {status['available']}")
    print(f"Graph mode: {status['mode']}")
    print(f"Cloud configured: {status['cloud']['configured']}")
    if status["cloud"]["service_url"]:
        print(f"Cloud URL: {status['cloud']['service_url']}")
    print(f"Current graph nodes: {len(nodes)}")
    return 0


def cmd_cognee_push(args: argparse.Namespace) -> int:
    try:
        result = push_to_cloud(
            args.dataset,
            target_dataset=args.target_dataset,
            mode=args.mode,
            background=args.background,
        )
    except RuntimeError as exc:
        print(f"Cognee Cloud push skipped: {exc}")
        print("Expected env: COGNEE_SERVICE_URL and COGNEE_API_KEY")
        return 2

    status = getattr(result, "status", "ok")
    nodes = getattr(result, "num_nodes", None)
    edges = getattr(result, "num_edges", None)
    target = getattr(result, "target_dataset", args.target_dataset or args.dataset)
    print(f"Cognee Cloud push: {status}")
    print(f"Dataset: {args.dataset} -> {target}")
    if nodes is not None:
        print(f"Nodes uploaded: {nodes}")
    if edges is not None:
        print(f"Edges uploaded: {edges}")
    return 0


def cmd_profile(args: argparse.Namespace) -> int:
    identity = current_identity()
    username = args.username
    if username == "developer" and identity:
        username = str(identity["username"])
    print(f"Local profile: http://127.0.0.1:3000/u/{username}")
    print("Run `tokenops dashboard` if the server is not running.")
    return 0


def cmd_dashboard(args: argparse.Namespace) -> int:
    import uvicorn

    print(f"Landing page: http://{args.host}:{args.port}")
    print(f"Dashboard: http://{args.host}:{args.port}/dashboard")
    uvicorn.run("tokenops.api:create_app", factory=True, host=args.host, port=args.port)
    return 0


def cmd_export_profile(args: argparse.Namespace) -> int:
    cfg = read_config()
    identity = current_identity()
    username = args.username
    if username == "developer" and identity:
        username = str(identity["username"])
    with db.connect(cfg.db_path) as con:
        project_id = db.ensure_project(con, cfg.project_path, **_git_project_metadata(cfg.project_path))
        json_path, html_path = export_profile(
            Path(args.output),
            username,
            db.summary(con, project_id=project_id),
            db.score_series(con, project_id=project_id),
            identity=identity,
            graph_backend=cognee_status(),
        )
    print(f"Profile JSON: {json_path}")
    print(f"Profile HTML: {html_path}")
    return 0


def cmd_privacy(args: argparse.Namespace) -> int:
    cfg = read_config()
    with db.connect(cfg.db_path) as con:
        project_id = db.ensure_project(con, cfg.project_path, **_git_project_metadata(cfg.project_path))
        if args.privacy_command == "set":
            changes = {}
            if args.mode:
                changes["mode"] = args.mode
            if args.retention_days is not None:
                if args.retention_days < 0:
                    print("Retention days must be zero or greater.")
                    return 1
                changes["retention_days"] = args.retention_days
            settings = db.update_project_settings(con, project_id, changes)
        elif args.privacy_command == "purge":
            settings = db.project_settings(con, project_id)
            result = db.apply_privacy_policy(con, project_id, settings)
            print(f"Purged raw events: {result['raw_events_deleted']}; prompts redacted: {result['prompts_redacted']}; raw payloads redacted: {result['raw_payloads_redacted']}")
            return 0
        else:
            settings = db.project_settings(con, project_id)
    print(f"Mode: {settings.get('mode', 'local_full')}")
    print(f"Retention days: {settings.get('retention_days', 'unlimited')}")
    print("Storage: local SQLite; network enrichment remains opt-in.")
    return 0


def cmd_data(args: argparse.Namespace) -> int:
    import json
    from .config import DB_PATH

    cfg = read_config()
    with db.connect(DB_PATH) as con:
        if args.data_command == "delete":
            row = db.find_project(con, args.project)
            if not row:
                print(f"Project not found: {args.project}")
                return 1
            db.remove_project(con, int(row["id"]))
            print(f"Deleted local TokenOps data for {row['root_path']}")
            return 0
        project_id = db.ensure_project(con, cfg.project_path, **_git_project_metadata(cfg.project_path))
        payload = db.export_project_data(con, project_id)
    output = Path(args.output).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    print(f"Exported local project data: {output}")
    return 0


def score_unscored(project_path: Path, db_path: Path, *, project_id: int | None = None) -> int:
    with db.connect(db_path) as con:
        if project_id is None:
            project_id = db.ensure_project(con, project_path, **_git_project_metadata(project_path))
        sessions = db.unsccored_sessions(con, project_id=project_id)
        if not sessions:
            _refresh_product_objects(con, project_path, project_id)
            return 0
        before_snapshot_id, before = db.latest_snapshot(con, project_id=project_id)
        if before_snapshot_id is None:
            before_snapshot_id, _ = write_snapshot(con, project_path, reason="auto-baseline", project_id=project_id)
            before_snapshot_id, before = db.latest_snapshot(con, project_id=project_id)
        after = ast_graph.snapshot_codebase(project_path)
        _, changed_nodes = ast_graph.weighted_delta(before, after)
        if not changed_nodes:
            git_head = ast_graph.snapshot_git_head(project_path)
            if git_head:
                python_after = ast_graph.snapshot_python_codebase(project_path)
                _, changed_nodes = ast_graph.weighted_delta(git_head, python_after)
        snapshot_id = _snapshot_id("score")
        db.insert_nodes(con, snapshot_id, after, project_path=project_path, project_id=project_id, reason="score")

        recent = db.latest_sessions(con, 50, project_id=project_id)
        assigned_changes = assign_change_stats(sessions, changed_nodes)
        db.replace_attributions(con, project_id, changed_nodes, sessions, assigned_changes)
        for session in sessions:
            change = assigned_changes.get(int(session["id"]), {"weight": 0, "count": 0})
            delta = change["weight"]
            attribution = "matched" if int(change.get("matched") or 0) else "fallback" if int(change.get("fallback") or 0) else None
            score = score_session(session, delta, recent, changed_node_count=change.get("count"), attribution=attribution)
            score["before_snapshot_id"] = before_snapshot_id
            score["after_snapshot_id"] = snapshot_id
            score["new_node_count"] = change["count"]
            db.insert_score(con, score, project_id=project_id)
        _refresh_product_objects(con, project_path, project_id)
        return len(sessions)


def _refresh_product_objects(con: object, project_path: Path, project_id: int) -> None:
    evidence = capture_repository(project_path)
    latest_snapshot_id, _ = db.latest_snapshot(con, project_id=project_id)
    if latest_snapshot_id:
        db.insert_repository_evidence(con, project_id, latest_snapshot_id, evidence)
    units = group_sessions(
        db.work_unit_source_sessions(con, project_id),
        branch=str(evidence.get("branch_name") or ""), commit="",
    )
    db.rebuild_work_units(con, project_id, units)
    work_units = db.list_work_units(con, project_id)
    db.replace_insights(con, project_id, generate_insights(work_units, db.quality_summary(con, project_id=project_id)))


def extract_missing_intents(con, *, project_id: int | None = None) -> int:
    sessions = db.sessions_without_intents(con, project_id=project_id)
    for session in sessions:
        db.insert_intent(con, gemini_intent(session) or extract_intent(session), project_id=project_id)
    return len(sessions)


def parse_project_events(
    log_paths: tuple[Path, ...], project_path: Path, *, include_unknown: bool
) -> tuple[list[dict[str, object]], int]:
    return logs.filter_project_events(logs.parse_logs(log_paths), project_path, include_unknown=include_unknown)


def write_baseline_snapshot(con: object, project_path: Path, *, project_id: int | None = None) -> None:
    write_snapshot(con, project_path, reason="baseline", project_id=project_id)


def write_snapshot(
    con: object, project_path: Path, *, reason: str, project_id: int | None = None
) -> tuple[str, int]:
    nodes = ast_graph.snapshot_codebase(project_path)
    snapshot_id = _snapshot_id(reason)
    db.insert_nodes(con, snapshot_id, nodes, project_path=project_path, project_id=project_id, reason=reason)
    return snapshot_id, len(nodes)


def _snapshot_id(reason: str) -> str:
    return f"{reason}:{datetime.now(timezone.utc).isoformat()}"


def _git_project_metadata(project_path: Path) -> dict[str, str]:
    def run(*args: str) -> str:
        try:
            result = subprocess.run(
                ["git", *args], cwd=project_path, text=True, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, timeout=2, check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return ""
        return result.stdout.strip() if result.returncode == 0 else ""

    return {
        "repository_remote": run("config", "--get", "remote.origin.url"),
        "default_branch": run("branch", "--show-current"),
    }


def _git_head(project_path: Path) -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=project_path, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=2, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def _record_parser_health(con: object, project_id: int, events: list[dict[str, object]], skipped: int) -> None:
    by_provider: dict[str, list[dict[str, object]]] = {}
    for event in events:
        by_provider.setdefault(str(event.get("provider") or "unknown"), []).append(event)
    for provider in ("claude-code", "codex", "opencode"):
        rows = by_provider.get(provider, [])
        latest = max((str(row.get("timestamp") or "") for row in rows), default="")
        unknown = sum(str(row.get("event_type") or "unknown") == "unknown" for row in rows)
        db.update_parser_health(
            con, project_id, provider, parser_version=logs.PARSER_VERSION,
            processed=len(rows), skipped=skipped, unknown=unknown, last_event=latest or None,
        )


COMMANDS = {
    "init": cmd_init,
    "setup": cmd_setup,
    "ingest": cmd_ingest,
    "resync": cmd_resync,
    "collect": cmd_collect,
    "watch": cmd_watch,
    "snapshot": cmd_snapshot,
    "project": cmd_project,
    "privacy": cmd_privacy,
    "data": cmd_data,
    "score": cmd_score,
    "summary": cmd_summary,
    "terminal": cmd_terminal,
    "tui": cmd_terminal,
    "quality": cmd_quality,
    "login": cmd_login,
    "whoami": cmd_whoami,
    "logout": cmd_logout,
    "providers": cmd_providers,
    "status": cmd_status,
    "doctor": cmd_doctor,
    "cognee": cmd_cognee,
    "cognee-push": cmd_cognee_push,
    "dashboard": cmd_dashboard,
    "profile": cmd_profile,
    "export-profile": cmd_export_profile,
}


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
