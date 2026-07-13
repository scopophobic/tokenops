from __future__ import annotations

import argparse
import sys
import time
import webbrowser
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, ast_graph, db, logs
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

    ingest = sub.add_parser("ingest", help="Ingest JSONL agent logs once.")
    ingest.add_argument("--log-path", action="append", default=[])
    ingest.add_argument("--strict-project", action="store_true", help="Skip events without a project signal.")
    ingest.add_argument("--include-unknown-project", action="store_true", help="Keep events without a project signal.")

    sub.add_parser("resync", help="Refresh derived data from configured logs without dropping sessions.")

    watch = sub.add_parser("watch", help="Continuously ingest and score logs.")
    watch.add_argument("--interval", type=int, default=5)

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
        write_baseline_snapshot(con, cfg.project_path)
    print(f"Initialized TokenOps for {cfg.project_path}")
    print(f"Config: {cfg.db_path.parent / 'config.toml'}")
    return 0


def cmd_ingest(args: argparse.Namespace) -> int:
    cfg = read_config()
    log_paths = tuple(Path(path).expanduser() for path in args.log_path) if args.log_path else cfg.log_paths
    include_unknown = bool(args.include_unknown_project or not args.strict_project)
    events, skipped = parse_project_events(log_paths, cfg.project_path, include_unknown=include_unknown)
    with db.connect(cfg.db_path) as con:
        inserted = db.insert_sessions(con, events)
        intents = extract_missing_intents(con)
    print(f"Ingested {inserted} new session event(s).")
    if intents:
        print(f"Extracted {intents} intent record(s).")
    if skipped:
        print(f"Skipped {skipped} event(s) from other projects.")
    return 0


def cmd_resync(args: argparse.Namespace) -> int:
    cfg = read_config()
    with db.connect(cfg.db_path) as con:
        db.clear_derived_state(con)
        removed = db.prune_duplicate_codex_sessions(con)
        write_baseline_snapshot(con, cfg.project_path)

    events, skipped = parse_project_events(cfg.log_paths, cfg.project_path, include_unknown=False)
    with db.connect(cfg.db_path) as con:
        inserted = db.insert_sessions(con, events)
        intents = extract_missing_intents(con)
    scored = score_unscored(cfg.project_path, cfg.db_path)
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


def cmd_score(args: argparse.Namespace) -> int:
    cfg = read_config()
    scored = score_unscored(cfg.project_path, cfg.db_path)
    print(f"Scored {scored} session(s).")
    return 0


def cmd_snapshot(args: argparse.Namespace) -> int:
    cfg = read_config()
    with db.connect(cfg.db_path) as con:
        snapshot_id, node_count = write_snapshot(con, cfg.project_path, reason=args.reason)
    print(f"Snapshot: {snapshot_id}")
    print(f"Nodes: {node_count}")
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    print("Watching logs. Press Ctrl-C to stop.")
    try:
        while True:
            cmd_ingest(argparse.Namespace(log_path=[], strict_project=False, include_unknown_project=True))
            cmd_score(argparse.Namespace())
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0


def cmd_summary(args: argparse.Namespace) -> int:
    cfg = read_config()
    with db.connect(cfg.db_path) as con:
        data = db.summary(con)
        productivity = productivity_estimate(
            data,
            db.token_usage_summary(con),
            db.intent_summary(con),
            project_path=cfg.project_path,
            quality=db.quality_summary(con),
        )
        models = db.model_summary(con)
    print(f"Efficiency Score: {data['score']}")
    print(f"Productivity Estimate: {productivity['score']} ({productivity['confidence']} confidence)")
    print(f"Average Score: {data['average_score']}")
    print(f"Scored Tokens: {_compact_number(data['total_tokens'])} ({data['total_tokens']:,})")
    print(f"Observed Tokens: {_compact_number(data['observed_total_tokens'])} ({data['observed_total_tokens']:,})")
    if data["ignored_tokens"]:
        print(f"Ignored Tokens: {_compact_number(data['ignored_tokens'])} ({data['ignored_sessions']} zero-node session(s))")
    print(f"Avg Churn: {data['average_churn']}")
    print(f"Nodes Shipped: {data['nodes_shipped']}")
    print(f"Scored Sessions: {data['scored_sessions']}")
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
                summary = db.summary(con)
                usage = db.token_usage_summary(con)
                quality = db.quality_summary(con)
                payload = {
                    "project": cfg.project_path,
                    "summary": summary,
                    "usage": usage,
                    "quality": quality,
                    "models": db.model_summary(con),
                    "scores": db.score_series(con),
                    "productivity": productivity_estimate(
                        summary,
                        usage,
                        db.intent_summary(con),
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
        db.insert_quality_checks(con, checks)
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
        usage = db.token_usage_summary(con)
    codex = codex_plan_status()
    observed = usage.get("observed") or {}
    scored = usage.get("scored") or {}
    print("TokenOps Status")
    print(f"Observed tokens: {_compact_number(observed.get('total_tokens'))} ({int(observed.get('sessions') or 0)} session(s))")
    print(f"Scored tokens: {_compact_number(scored.get('proven_tokens'))} ({int(scored.get('proven_sessions') or 0)} proven session(s))")
    print(f"Ignored tokens: {_compact_number(scored.get('ignored_tokens'))} ({int(scored.get('ignored_sessions') or 0)} zero-node session(s))")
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

    print(f"Dashboard: http://{args.host}:{args.port}")
    uvicorn.run("tokenops.api:create_app", factory=True, host=args.host, port=args.port)
    return 0


def cmd_export_profile(args: argparse.Namespace) -> int:
    cfg = read_config()
    identity = current_identity()
    username = args.username
    if username == "developer" and identity:
        username = str(identity["username"])
    with db.connect(cfg.db_path) as con:
        json_path, html_path = export_profile(
            Path(args.output),
            username,
            db.summary(con),
            db.score_series(con),
            identity=identity,
            graph_backend=cognee_status(),
        )
    print(f"Profile JSON: {json_path}")
    print(f"Profile HTML: {html_path}")
    return 0


def score_unscored(project_path: Path, db_path: Path) -> int:
    with db.connect(db_path) as con:
        sessions = db.unsccored_sessions(con)
        if not sessions:
            return 0
        before_snapshot_id, before = db.latest_snapshot(con)
        if before_snapshot_id is None:
            before_snapshot_id, _ = write_snapshot(con, project_path, reason="auto-baseline")
            before_snapshot_id, before = db.latest_snapshot(con)
        after = ast_graph.snapshot_codebase(project_path)
        _, changed_nodes = ast_graph.weighted_delta(before, after)
        if not changed_nodes:
            git_head = ast_graph.snapshot_git_head(project_path)
            if git_head:
                python_after = ast_graph.snapshot_python_codebase(project_path)
                _, changed_nodes = ast_graph.weighted_delta(git_head, python_after)
        snapshot_id = _snapshot_id("score")
        db.insert_nodes(con, snapshot_id, after, project_path=project_path, reason="score")

        recent = db.latest_sessions(con, 50)
        assigned_changes = assign_change_stats(sessions, changed_nodes)
        for session in sessions:
            change = assigned_changes.get(int(session["id"]), {"weight": 0, "count": 0})
            delta = change["weight"]
            attribution = "matched" if int(change.get("matched") or 0) else "fallback" if int(change.get("fallback") or 0) else None
            score = score_session(session, delta, recent, changed_node_count=change.get("count"), attribution=attribution)
            score["before_snapshot_id"] = before_snapshot_id
            score["after_snapshot_id"] = snapshot_id
            score["new_node_count"] = change["count"]
            db.insert_score(con, score)
        return len(sessions)


def extract_missing_intents(con) -> int:
    sessions = db.sessions_without_intents(con)
    for session in sessions:
        db.insert_intent(con, gemini_intent(session) or extract_intent(session))
    return len(sessions)


def parse_project_events(
    log_paths: tuple[Path, ...], project_path: Path, *, include_unknown: bool
) -> tuple[list[dict[str, object]], int]:
    return logs.filter_project_events(logs.parse_logs(log_paths), project_path, include_unknown=include_unknown)


def write_baseline_snapshot(con: object, project_path: Path) -> None:
    write_snapshot(con, project_path, reason="baseline")


def write_snapshot(con: object, project_path: Path, *, reason: str) -> tuple[str, int]:
    nodes = ast_graph.snapshot_codebase(project_path)
    snapshot_id = _snapshot_id(reason)
    db.insert_nodes(con, snapshot_id, nodes, project_path=project_path, reason=reason)
    return snapshot_id, len(nodes)


def _snapshot_id(reason: str) -> str:
    return f"{reason}:{datetime.now(timezone.utc).isoformat()}"


COMMANDS = {
    "init": cmd_init,
    "ingest": cmd_ingest,
    "resync": cmd_resync,
    "watch": cmd_watch,
    "snapshot": cmd_snapshot,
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
