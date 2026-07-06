from __future__ import annotations

import os
import html
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import Body, FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from . import ast_graph, db
from .config import read_config
from .cognee_adapter import status as cognee_status
from .identity import current_identity
from .llm import gemini_suggestions
from .plan_status import codex_plan_status
from .profile_export import build_profile_payload, export_profile, render_profile
from .productivity import git_signals, productivity_estimate, workflow_analysis
from .providers import inspect_providers
from .suggestions import build_suggestions, compute_badges


def create_app() -> FastAPI:
    cfg = read_config()
    app = FastAPI(title="TokenOps")
    static_dir = Path(__file__).with_name("static_dashboard")
    index_file = static_dir / "index.html"
    if (static_dir / "assets").exists():
        app.mount("/assets", StaticFiles(directory=static_dir / "assets"), name="assets")

    def con():
        return db.connect(cfg.db_path)

    @app.get("/", response_class=HTMLResponse)
    def index():
        if index_file.exists():
            return FileResponse(index_file, headers={"Cache-Control": "no-store"})
        return DASHBOARD_HTML

    @app.get("/landing", response_class=HTMLResponse)
    def landing() -> str:
        return LANDING_HTML

    @app.get("/waitlist", response_class=HTMLResponse)
    def waitlist_page() -> str:
        return LANDING_HTML

    @app.post("/api/waitlist")
    def waitlist_signup(payload: dict = Body(...)) -> dict:
        with con() as connection:
            try:
                return db.insert_waitlist(connection, payload)
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}

    @app.get("/api/waitlist")
    def waitlist_summary() -> dict:
        with con() as connection:
            return db.waitlist_summary(connection)

    @app.get("/manual", response_class=HTMLResponse)
    def manual() -> str:
        return _render_markdown_page("TokenOps Manual", Path.cwd() / "USER_MANUAL.md")

    @app.get("/demo-script", response_class=HTMLResponse)
    def demo_script() -> str:
        return _render_markdown_page("TokenOps Demo Script", Path.cwd() / "DEMO_SCRIPT.md")

    @app.get("/u/{username}", response_class=HTMLResponse)
    def public_profile(username: str) -> str:
        with con() as connection:
            payload = build_profile_payload(
                username,
                db.summary(connection),
                db.score_series(connection),
                identity=current_identity(),
                graph_backend=cognee_status(),
                models=db.model_summary(connection),
                token_usage=db.token_usage_summary(connection),
                productivity=productivity_estimate(
                    db.summary(connection),
                    db.token_usage_summary(connection),
                    db.intent_summary(connection),
                    project_path=cfg.project_path,
                    quality=db.quality_summary(connection),
                ),
                folders=db.project_token_summary(connection, cfg.project_path),
            )
        return render_profile(payload)

    @app.get("/api/summary")
    def summary() -> dict:
        with con() as connection:
            return db.summary(connection)

    @app.get("/api/token-usage")
    def token_usage() -> dict:
        with con() as connection:
            return db.token_usage_summary(connection)

    @app.get("/api/productivity")
    def productivity() -> dict:
        with con() as connection:
            return productivity_estimate(
                db.summary(connection),
                db.token_usage_summary(connection),
                db.intent_summary(connection),
                project_path=cfg.project_path,
                quality=db.quality_summary(connection),
            )

    @app.get("/api/workflow")
    def workflow() -> dict:
        with con() as connection:
            summary_data = db.summary(connection)
            token_usage_data = db.token_usage_summary(connection)
            behavior_data = db.behavior_summary(connection)
            quality_data = db.quality_summary(connection)
        return workflow_analysis(
            summary_data,
            token_usage_data,
            behavior_data,
            quality_data,
            git_signals(cfg.project_path),
        )

    @app.get("/api/quality")
    def quality() -> dict:
        with con() as connection:
            return db.quality_summary(connection)

    @app.get("/api/profile")
    def profile(username: str = "developer") -> dict:
        identity = current_identity()
        if username == "developer" and identity:
            username = str(identity["username"])
        with con() as connection:
            return build_profile_payload(
                username,
                db.summary(connection),
                db.score_series(connection),
                identity=identity,
                graph_backend=cognee_status(),
                models=db.model_summary(connection),
                token_usage=db.token_usage_summary(connection),
                productivity=productivity_estimate(
                    db.summary(connection),
                    db.token_usage_summary(connection),
                    db.intent_summary(connection),
                    project_path=cfg.project_path,
                    quality=db.quality_summary(connection),
                ),
                folders=db.project_token_summary(connection, cfg.project_path),
            )

    @app.get("/api/identity")
    def identity() -> dict:
        return current_identity() or {"provider": None, "username": None, "verified": False}

    @app.get("/api/project")
    def project() -> dict:
        return {"name": cfg.project_path.name, "path": str(cfg.project_path)}

    @app.get("/api/cognee")
    def cognee() -> dict:
        return cognee_status()

    @app.get("/api/sessions")
    def sessions() -> list[dict]:
        with con() as connection:
            return db.latest_sessions(connection, 100)

    @app.get("/api/providers")
    def providers() -> list[dict]:
        return [
            {
                "name": status.name,
                "available": status.available,
                "files": status.files,
                "events": status.events,
                "matched_events": status.matched_events,
                "skipped_events": status.skipped_events,
                "roots": [str(path) for path in status.roots],
            }
            for status in inspect_providers(cfg.project_path)
        ]

    @app.get("/api/scores")
    def scores() -> list[dict]:
        with con() as connection:
            return db.score_series(connection)

    @app.get("/api/score-details")
    def score_details() -> list[dict]:
        with con() as connection:
            return db.score_details(connection, 25)

    @app.get("/api/models")
    def models() -> list[dict]:
        with con() as connection:
            return db.model_summary(connection)

    @app.get("/api/folders")
    def folders() -> list[dict]:
        with con() as connection:
            return db.project_token_summary(connection, cfg.project_path)

    @app.get("/api/usage/daily")
    def usage_daily() -> list[dict]:
        with con() as connection:
            return db.usage_by_day(connection)

    @app.get("/api/usage/monthly")
    def usage_monthly() -> list[dict]:
        with con() as connection:
            return db.usage_by_month(connection)

    @app.get("/api/usage/budget")
    def usage_budget() -> dict:
        with con() as connection:
            return _budget_summary(db.token_usage_summary(connection), db.usage_by_day(connection))

    @app.get("/api/usage/plan")
    def usage_plan() -> dict:
        with con() as connection:
            return _plan_usage_summary(db.token_usage_summary(connection), db.usage_by_day(connection))

    @app.get("/api/activity")
    def activity() -> list[dict]:
        with con() as connection:
            rows = db.score_series(connection)
        counts: dict[str, int] = {}
        for row in rows:
            day = str(row["timestamp"])[:10] or "unknown"
            counts[day] = counts.get(day, 0) + 1
        return [{"date": date, "sessions": count} for date, count in sorted(counts.items())]

    @app.get("/api/heatmap")
    def heatmap() -> list[dict]:
        with con() as connection:
            return _score_heatmap(db.score_series(connection))

    @app.get("/api/behavior")
    def behavior() -> dict:
        with con() as connection:
            return db.behavior_summary(connection)

    @app.get("/api/domains")
    def domains() -> list[dict]:
        with con() as connection:
            nodes = db.latest_snapshot_nodes(connection)
        counts: dict[str, int] = {}
        for node in nodes:
            counts[node["node_type"]] = counts.get(node["node_type"], 0) + 1
        return [{"domain": name, "count": count} for name, count in sorted(counts.items())]

    @app.get("/api/intents")
    def intents() -> list[dict]:
        with con() as connection:
            return db.intent_summary(connection)

    @app.get("/api/graph-status")
    def graph_status() -> dict:
        with con() as connection:
            latest = db.latest_snapshot_record(connection)
            before_snapshot_id, before = db.latest_snapshot(connection)
            zeros = db.score_diagnostics(connection, 5)
            unscored = len(db.unsccored_sessions(connection))
        current = ast_graph.snapshot_codebase(cfg.project_path)
        changed_weight, changed_nodes = ast_graph.weighted_delta(before, current)
        return {
            "latest_snapshot": latest,
            "before_snapshot_id": before_snapshot_id,
            "latest_node_count": len(before),
            "current_node_count": len(current),
            "changed_node_count": len(changed_nodes),
            "changed_weight": changed_weight,
            "changed_preview": _changed_preview(changed_nodes),
            "unscored_sessions": unscored,
            "zero_score_diagnostics": zeros,
        }

    @app.get("/api/graph/visual")
    def graph_visual() -> dict:
        with con() as connection:
            return db.graph_visual(connection)

    @app.get("/api/suggestions")
    def suggestions() -> list[dict]:
        with con() as connection:
            score_rows = db.score_series(connection)
            summary_data = db.summary(connection)
            session_rows = db.latest_sessions(connection, 100)
        return gemini_suggestions(summary_data, session_rows, score_rows) or build_suggestions(
            summary_data, session_rows, score_rows
        )

    @app.get("/api/badges")
    def badges() -> list[dict]:
        with con() as connection:
            return compute_badges(db.summary(connection), db.score_series(connection))

    @app.post("/api/export-profile")
    def export(username: str = "developer") -> dict:
        identity = current_identity()
        if username == "developer" and identity:
            username = str(identity["username"])
        with con() as connection:
            out = Path.cwd() / "tokenops-profile"
            json_path, html_path = export_profile(
                out,
                username,
                db.summary(connection),
                db.score_series(connection),
                identity=identity,
                graph_backend=cognee_status(),
                models=db.model_summary(connection),
                token_usage=db.token_usage_summary(connection),
                productivity=productivity_estimate(
                    db.summary(connection),
                    db.token_usage_summary(connection),
                    db.intent_summary(connection),
                    project_path=cfg.project_path,
                    quality=db.quality_summary(connection),
                ),
                folders=db.project_token_summary(connection, cfg.project_path),
            )
            return {"json": str(json_path), "html": str(html_path)}

    return app


def _changed_preview(nodes: list[dict], limit: int = 8) -> list[dict]:
    return [
        {
            "change_type": node.get("change_type"),
            "node_type": node.get("node_type"),
            "name": node.get("name"),
            "file_path": node.get("file_path"),
            "weight": node.get("weight"),
        }
        for node in nodes[:limit]
    ]


def _score_heatmap(scores: list[dict]) -> list[dict]:
    days: dict[str, dict[str, int]] = {}
    latest_date: datetime | None = None
    for row in scores:
        date = str(row.get("timestamp") or "")[:10] or "unknown"
        try:
            parsed = datetime.fromisoformat(date)
            latest_date = parsed if latest_date is None or parsed > latest_date else latest_date
        except ValueError:
            pass
        bucket = days.setdefault(date, {"date": date, "sessions": 0, "tokens": 0, "nodes": 0, "score_total": 0})
        bucket["sessions"] += 1
        bucket["tokens"] += int(row.get("total_tokens") or 0)
        bucket["nodes"] += int(row.get("weighted_delta") or 0)
        bucket["score_total"] += int(row.get("score") or 0)
    end = latest_date or datetime.now()
    start = end - timedelta(days=370)
    heatmap = []
    for index in range(371):
        current = start + timedelta(days=index)
        key = current.date().isoformat()
        row = days.get(key, {"date": key, "sessions": 0, "tokens": 0, "nodes": 0, "score_total": 0})
        sessions = max(row["sessions"], 1)
        heatmap.append(
            {
                "date": key,
                "sessions": row["sessions"],
                "tokens": row["tokens"],
                "nodes": row["nodes"],
                "average_score": round(row["score_total"] / sessions, 2),
            }
        )
    return heatmap


def _budget_summary(token_usage: dict, daily: list[dict]) -> dict:
    observed = token_usage.get("observed") or {}
    total_tokens = int(observed.get("total_tokens") or 0)
    budget_tokens = int(os.getenv("TOKENOPS_MONTHLY_TOKEN_BUDGET") or 0)
    budget_usd = float(os.getenv("TOKENOPS_MONTHLY_USD_BUDGET") or 0)
    price_per_million = float(os.getenv("TOKENOPS_USD_PER_1M_TOKENS") or 3.0)
    estimated_cost = round((total_tokens / 1_000_000) * price_per_million, 4)
    used_today = 0
    if daily:
      today = max(row["date"] for row in daily)
      used_today = sum(int(row.get("total_tokens") or 0) for row in daily if row.get("date") == today)
    token_remaining = max(0, budget_tokens - total_tokens) if budget_tokens else None
    usd_remaining = round(max(0, budget_usd - estimated_cost), 4) if budget_usd else None
    return {
        "observed_tokens": total_tokens,
        "used_today": used_today,
        "monthly_token_budget": budget_tokens,
        "monthly_usd_budget": budget_usd,
        "estimated_cost_usd": estimated_cost,
        "estimated_price_per_1m_tokens": price_per_million,
        "token_remaining": token_remaining,
        "usd_remaining": usd_remaining,
        "token_budget_used_percent": round((total_tokens / budget_tokens) * 100, 2) if budget_tokens else None,
        "usd_budget_used_percent": round((estimated_cost / budget_usd) * 100, 2) if budget_usd else None,
        "source": "estimated from local logs and TOKENOPS_* budget env vars",
    }


def _plan_usage_summary(token_usage: dict, daily: list[dict]) -> dict:
    summary = _budget_summary(token_usage, daily)
    summary["label"] = "Local observed usage"
    summary["source"] = "local logs, Codex token_count status events, and Codex models_cache.json"
    summary["codex"] = codex_plan_status()
    return summary


def _render_markdown_page(title: str, path: Path) -> str:
    if not path.exists():
        body = "Document not found."
    else:
        body = path.read_text(encoding="utf-8")
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <style>
    body {{ margin: 0; background: #eef2f5; color: #151922; font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
    main {{ max-width: 920px; margin: 0 auto; padding: 28px 18px 56px; }}
    nav {{ display: flex; justify-content: space-between; gap: 12px; align-items: center; margin-bottom: 18px; }}
    a {{ color: #1f5f98; text-decoration: none; font-weight: 700; }}
    pre {{ white-space: pre-wrap; overflow-wrap: anywhere; border: 1px solid #d8e0e8; border-radius: 8px; background: rgba(255,255,255,.86); padding: 18px; line-height: 1.55; }}
  </style>
</head>
<body>
  <main>
    <nav><a href="/">TokenOps</a><span>{html.escape(title)}</span></nav>
    <pre>{html.escape(body)}</pre>
  </main>
</body>
</html>"""


LANDING_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>TokenOps Waitlist</title>
  <style>
    :root {
      --bg: #eef2f5;
      --ink: #121822;
      --muted: #5f6c7b;
      --panel: rgba(255,255,255,.88);
      --line: #d6e0e8;
      --teal: #1f766f;
      --teal-dark: #143f3b;
      --blue: #2d63b3;
      --coral: #c45d45;
      --shadow: 0 22px 60px rgba(31,46,70,.14);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      color: var(--ink);
      font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background:
        linear-gradient(180deg, rgba(255,255,255,.88), rgba(238,242,245,.98)),
        radial-gradient(circle at 12% 8%, rgba(31,118,111,.16), transparent 34%),
        radial-gradient(circle at 88% 4%, rgba(196,93,69,.12), transparent 30%),
        var(--bg);
    }
    a { color: inherit; text-decoration: none; }
    .shell { width: min(1180px, calc(100vw - 28px)); margin: 0 auto; padding: 22px 0 56px; }
    .topbar { display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 34px; }
    .brand { display: flex; align-items: center; gap: 12px; font-weight: 900; font-size: 19px; }
    .mark { display: grid; place-items: center; width: 40px; height: 40px; border-radius: 8px; background: #16201f; color: #9ee2d8; box-shadow: var(--shadow); }
    .nav { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
    .pill, button, input, select, textarea { font: inherit; }
    .pill { display: inline-flex; align-items: center; min-height: 36px; border: 1px solid var(--line); border-radius: 999px; background: rgba(255,255,255,.72); padding: 8px 12px; color: #334051; font-size: 14px; font-weight: 700; }
    .hero { display: grid; grid-template-columns: minmax(0,1.08fr) minmax(340px,.92fr); gap: 22px; align-items: start; }
    .eyebrow { display: inline-flex; align-items: center; gap: 8px; color: var(--teal-dark); border: 1px solid #bddbd5; background: #e5f2ef; border-radius: 999px; padding: 8px 12px; font-size: 13px; font-weight: 850; }
    h1 { margin: 18px 0 0; font-size: clamp(42px, 7vw, 82px); line-height: .94; letter-spacing: 0; max-width: 820px; }
    .lead { margin: 20px 0 0; color: var(--muted); font-size: clamp(18px, 2.2vw, 23px); line-height: 1.42; max-width: 760px; }
    .heroActions { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 24px; }
    button, .button { border: 1px solid var(--line); border-radius: 8px; background: white; color: var(--ink); padding: 11px 14px; cursor: pointer; font-weight: 800; }
    .primary { background: var(--teal-dark); border-color: var(--teal-dark); color: white; }
    .panel { border: 1px solid var(--line); border-radius: 8px; background: var(--panel); box-shadow: var(--shadow); }
    .formCard { padding: 18px; }
    .formCard h2, .section h2 { margin: 0; font-size: 22px; }
    .formCard p, .section p { color: var(--muted); line-height: 1.48; }
    form { display: grid; gap: 10px; margin-top: 14px; }
    input, select, textarea { width: 100%; border: 1px solid var(--line); border-radius: 8px; background: rgba(255,255,255,.86); color: var(--ink); padding: 11px 12px; }
    textarea { min-height: 96px; resize: vertical; }
    .status { min-height: 22px; color: var(--teal-dark); font-weight: 800; }
    .grid { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 12px; margin-top: 22px; }
    .card { padding: 17px; border: 1px solid var(--line); border-radius: 8px; background: rgba(255,255,255,.78); }
    .card b { display: block; font-size: 18px; }
    .card p { margin: 9px 0 0; color: var(--muted); line-height: 1.45; }
    .section { margin-top: 32px; }
    .split { display: grid; grid-template-columns: minmax(0,.95fr) minmax(0,1.05fr); gap: 12px; }
    .metricGrid { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 10px; }
    .metric { padding: 14px; border-radius: 8px; border: 1px solid var(--line); background: #fbfcfd; }
    .metric span { display: block; color: var(--muted); font-size: 12px; font-weight: 850; text-transform: uppercase; }
    .metric strong { display: block; margin-top: 6px; font-size: 26px; }
    footer { display: flex; justify-content: space-between; gap: 12px; margin-top: 34px; color: var(--muted); font-size: 13px; }
    @media (max-width: 850px) { .hero, .grid, .split { grid-template-columns: 1fr; } h1 { font-size: 44px; } .topbar, footer { flex-direction: column; align-items: flex-start; } }
  </style>
</head>
<body>
  <main class="shell">
    <header class="topbar">
      <a class="brand" href="/landing"><span class="mark">T</span><span>TokenOps</span></a>
      <nav class="nav">
        <a class="pill" href="#why">Why it matters</a>
        <a class="pill" href="#waitlist">Join waitlist</a>
      </nav>
    </header>

    <section class="hero">
      <div>
        <span class="eyebrow">AI coding observability for real teams</span>
        <h1>Know where AI tokens go. Prove what AI work shipped.</h1>
        <p class="lead">TokenOps helps engineering teams measure AI coding usage across projects, models, and developers while giving developers an evidence-backed proof-of-work profile that is more honest than raw commit counts or token totals.</p>
        <div class="heroActions">
          <a class="button primary" href="#waitlist">Join the waitlist</a>
          <a class="button" href="#why">See the pain point</a>
        </div>
      </div>
      <aside class="panel formCard" id="waitlist">
        <h2>Get early access</h2>
        <p>Join the waitlist if your team needs AI usage visibility, model spend tracking, or credible proof of AI-assisted engineering work.</p>
        <form id="waitlistForm">
          <input name="email" type="email" placeholder="Work email" required>
          <input name="name" placeholder="Name">
          <select name="role">
            <option value="">Role</option>
            <option>Engineering leader</option>
            <option>Developer</option>
            <option>Founder</option>
            <option>Product / operations</option>
          </select>
          <select name="company_size">
            <option value="">Team size</option>
            <option>Solo / indie</option>
            <option>2-10 engineers</option>
            <option>11-50 engineers</option>
            <option>51+ engineers</option>
          </select>
          <textarea name="pain_point" placeholder="What is hardest to measure today? Token spend, model choice, proof of work, or workflow quality?"></textarea>
          <button class="primary" type="submit">Request access</button>
          <div class="status" id="formStatus"></div>
        </form>
      </aside>
    </section>

    <section class="grid" id="why">
      <div class="card"><b>For organizations</b><p>See AI token usage by provider, model, day, month, and project folder. Stop guessing which tools and workflows are burning budget.</p></div>
      <div class="card"><b>For developers</b><p>Build a proof-of-work trail that shows graph-backed output evidence, quality checks, reviewability, and confidence without exposing raw prompts or source code.</p></div>
      <div class="card"><b>For AI governance</b><p>Make AI coding inspectable. TokenOps separates usage, evidence, quality, churn, and confidence instead of pretending more code means better work.</p></div>
    </section>

    <section class="section split">
      <div class="panel formCard">
        <h2>What TokenOps measures</h2>
        <p>TokenOps connects local coding-agent logs to code graph snapshots and quality checks. The result is a practical workflow evidence layer for AI-assisted engineering.</p>
        <div class="grid" style="grid-template-columns:1fr; margin-top:14px;">
          <div class="card"><b>Token spend</b><p>Model, provider, project, daily/monthly usage, and Codex rate-limit windows.</p></div>
          <div class="card"><b>Proof of work</b><p>Graph-backed evidence from changed files, functions, classes, endpoints, and interfaces.</p></div>
          <div class="card"><b>Workflow quality</b><p>Validation, rework control, reviewability, evidence coverage, and confidence.</p></div>
        </div>
      </div>
      <div class="panel formCard">
        <h2>Powered by Cognee</h2>
        <p>Cognee gives TokenOps the code intelligence layer. It turns a repo into graph-backed knowledge, letting TokenOps compare before/after snapshots and connect token usage to inspectable structural evidence.</p>
        <div class="metricGrid">
          <div class="metric"><span>Core problem</span><strong>Visibility</strong></div>
          <div class="metric"><span>Core evidence</span><strong>Code graph</strong></div>
          <div class="metric"><span>Org value</span><strong>Usage control</strong></div>
          <div class="metric"><span>Dev value</span><strong>Proof of work</strong></div>
        </div>
      </div>
    </section>

    <footer>
      <span>Local-first. No raw source upload for core tracking.</span>
      <span>Built for teams adopting Codex, Claude, OpenCode, and future AI coding agents.</span>
    </footer>
  </main>
  <script>
    const form = document.getElementById("waitlistForm");
    const status = document.getElementById("formStatus");
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      status.textContent = "Submitting...";
      const payload = Object.fromEntries(new FormData(form).entries());
      payload.source = "landing";
      try {
        const response = await fetch("/api/waitlist", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload)
        });
        const data = await response.json();
        if (!data.ok) throw new Error(data.error || "Signup failed");
        status.textContent = `You are on the list. Current signups: ${data.count}.`;
        form.reset();
      } catch (error) {
        status.textContent = error.message;
      }
    });
  </script>
</body>
</html>"""


DASHBOARD_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>TokenOps</title>
  <style>
    :root {
      --bg: #f4f6f8;
      --panel: #ffffff;
      --ink: #171a1f;
      --muted: #65707d;
      --line: #dce2ea;
      --line-strong: #c4ccd7;
      --teal: #21756e;
      --blue: #2b66b1;
      --amber: #9a6a00;
      --red: #b64b4b;
      --soft: #eef3f6;
    }
    * { box-sizing: border-box; }
    body { margin: 0; font-family: Inter, ui-sans-serif, system-ui, sans-serif; background: var(--bg); color: var(--ink); }
    main { max-width: 1280px; margin: 0 auto; padding: 20px 16px 44px; }
    header { display: flex; justify-content: space-between; align-items: end; gap: 16px; border-bottom: 1px solid var(--line); padding-bottom: 18px; }
    h1 { margin: 0; font-size: 30px; line-height: 1.1; letter-spacing: 0; }
    h2 { margin: 0; font-size: 17px; line-height: 1.2; letter-spacing: 0; }
    p { margin: 8px 0 0; line-height: 1.45; }
    button, input { font: inherit; }
    button { border: 1px solid var(--line-strong); border-radius: 8px; background: var(--panel); color: var(--ink); padding: 8px 11px; cursor: pointer; }
    button:hover { border-color: #8e99a8; }
    input { border: 1px solid var(--line-strong); border-radius: 8px; padding: 8px 10px; min-width: 0; background: var(--panel); color: var(--ink); }
    .top-actions { display: flex; align-items: center; justify-content: flex-end; gap: 8px; flex-wrap: wrap; }
    .export { display: flex; gap: 8px; align-items: center; }
    .score { font-size: 58px; line-height: 0.95; font-weight: 800; font-variant-numeric: tabular-nums; }
    .label { color: var(--muted); font-size: 12px; font-weight: 650; text-transform: uppercase; letter-spacing: 0.04em; }
    .muted { color: var(--muted); }
    .section { margin-top: 16px; }
    .section-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin-bottom: 10px; }
    .grid { display: grid; grid-template-columns: repeat(4, minmax(150px, 1fr)); gap: 10px; margin-top: 14px; }
    .token-grid { display: grid; grid-template-columns: repeat(2, minmax(130px, 1fr)); gap: 12px; }
    .two-col { display: grid; grid-template-columns: minmax(0, 1.6fr) minmax(280px, 0.9fr); gap: 12px; }
    .three-col { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
    .dense { display: grid; grid-template-columns: minmax(0, 1.2fr) minmax(260px, .8fr) minmax(260px, .8fr); gap: 12px; }
    .card { background: var(--panel); border: 1px solid var(--line); border-radius: 8px; padding: 15px; }
    details.card { padding: 0; overflow: hidden; }
    details > summary { list-style: none; cursor: pointer; padding: 14px 15px; display: flex; justify-content: space-between; gap: 12px; align-items: center; }
    details > summary::-webkit-details-marker { display: none; }
    .details-body { border-top: 1px solid var(--line); padding: 12px 15px 15px; }
    .metric .value { font-size: 27px; line-height: 1.1; font-weight: 760; margin-top: 7px; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
    .metric .sub { color: var(--muted); font-size: 12px; margin-top: 7px; min-height: 18px; }
    .bars { display: grid; grid-template-columns: 34px 1fr; height: 184px; gap: 8px; align-items: stretch; }
    .axis { display: flex; flex-direction: column; justify-content: space-between; align-items: end; color: var(--muted); font-size: 11px; padding: 4px 0 18px; }
    .plot { position: relative; border-left: 1px solid var(--line); border-bottom: 1px solid var(--line); background: linear-gradient(to bottom, transparent 24%, #edf1f5 25%, transparent 26%, transparent 49%, #edf1f5 50%, transparent 51%, transparent 74%, #edf1f5 75%, transparent 76%); }
    .bar { position: absolute; bottom: 0; background: var(--teal); border-radius: 4px 4px 0 0; min-height: 4px; }
    .bar.low { background: var(--amber); }
    .bar.zero { background: #c9d1dc; }
    .heatmap { display: grid; grid-template-columns: repeat(14, 1fr); gap: 5px; }
    .heat { aspect-ratio: 1; border-radius: 4px; background: #d9e2e8; border: 1px solid #cbd5df; }
    .heat.l1 { background: #cde2df; }
    .heat.l2 { background: #8fc3bb; }
    .heat.l3 { background: #3c8c82; }
    .heat.l4 { background: #1e615b; }
    .mini-row { display: grid; grid-template-columns: minmax(90px, 1fr) 2fr auto; gap: 10px; align-items: center; padding: 8px 0; border-top: 1px solid #edf1f5; }
    .meter { height: 8px; background: var(--soft); border-radius: 999px; overflow: hidden; }
    .meter span { display: block; height: 100%; background: var(--blue); border-radius: inherit; }
    .sparkline { width: 100%; height: 178px; display: block; }
    .list { display: grid; gap: 10px; }
    .item { display: flex; justify-content: space-between; gap: 14px; align-items: start; border: 1px solid var(--line); border-radius: 8px; background: var(--panel); padding: 13px 14px; }
    .item strong { display: block; overflow-wrap: anywhere; }
    .item p { color: var(--muted); font-size: 13px; }
    .rank { min-width: 38px; text-align: right; font-weight: 760; font-variant-numeric: tabular-nums; }
    .confidence { color: var(--muted); font-size: 12px; margin-top: 5px; }
    .chips { display: flex; flex-wrap: wrap; gap: 8px; }
    .pill { display: inline-flex; align-items: center; min-height: 32px; padding: 7px 10px; border: 1px solid var(--line-strong); border-radius: 999px; background: var(--panel); font-size: 13px; }
    .table-wrap { overflow-x: auto; }
    .table { width: 100%; min-width: 760px; border-collapse: collapse; font-size: 14px; }
    .table th, .table td { border-bottom: 1px solid #e7ebf1; padding: 10px 8px; text-align: left; vertical-align: top; }
    .table th { color: var(--muted); font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; }
    .table td { line-height: 1.35; }
    .empty { color: var(--muted); padding: 18px; text-align: center; }
    .status { min-height: 18px; color: var(--muted); font-size: 12px; }
    .severity-info { border-left: 4px solid var(--blue); }
    .severity-warning { border-left: 4px solid var(--amber); }
    .severity-success { border-left: 4px solid var(--teal); }
    .severity-danger { border-left: 4px solid var(--red); }
    @media (max-width: 860px) {
      header { align-items: start; flex-direction: column; }
      .top-actions { width: 100%; justify-content: space-between; }
      .grid, .token-grid, .two-col, .three-col, .dense { grid-template-columns: 1fr; }
      .score { font-size: 50px; }
      .export { width: 100%; }
      .export input { flex: 1; }
    }
  </style>
</head>
<body>
<main>
  <header>
    <div>
      <h1>TokenOps</h1>
      <div class="muted">Local AI coding efficiency dashboard</div>
    </div>
    <div class="top-actions">
      <form class="export" id="exportForm">
        <input id="username" name="username" value="developer" aria-label="Profile username">
        <button type="submit">Export Profile</button>
        <button type="button" id="openProfile">Open Profile</button>
      </form>
      <div class="pill" id="identity">No account</div>
      <div>
        <div class="label">Current Score</div>
        <div class="score" id="score">0</div>
      </div>
    </div>
  </header>
  <section class="grid">
    <div class="card metric"><div class="label">Tokens Used</div><div class="value" id="tokens">0</div><div class="sub" id="tokensFull"></div></div>
    <div class="card metric"><div class="label">Avg Churn</div><div class="value" id="churn">0</div><div class="sub">repeat scope pressure</div></div>
    <div class="card metric"><div class="label">Nodes Shipped</div><div class="value" id="nodes">0</div><div class="sub">weighted graph points</div></div>
    <div class="card metric"><div class="label">Scored Sessions</div><div class="value" id="sessions">0</div><div class="sub" id="scoreAverage"></div></div>
  </section>
  <section class="section dense">
    <div>
      <div class="section-head"><h2>Efficiency Over Time</h2><span class="muted" id="scoreCount"></span></div>
      <div class="card"><div class="bars" id="chart"></div></div>
    </div>
    <div>
      <div class="section-head"><h2>Activity Heatmap</h2><span class="muted" id="activityCount"></span></div>
      <div class="card"><div class="heatmap" id="heatmap"></div></div>
    </div>
    <div>
      <div class="section-head"><h2>Folder Tokens</h2><span class="muted">top folders</span></div>
      <div class="card"><div id="folders"></div></div>
    </div>
  </section>
  <section class="section dense">
    <div>
      <div class="section-head"><h2>Productivity Estimate</h2><span class="muted" id="productivityConfidence"></span></div>
      <div class="card">
        <div class="score" id="productivityScore">0</div>
        <div class="muted">developer productivity estimate from output, efficiency, task evidence, quality, and data coverage</div>
      </div>
    </div>
    <div>
      <div class="section-head"><h2>Productivity Parts</h2><span class="muted">weighted estimate</span></div>
      <div class="list" id="productivityParts"></div>
    </div>
  </section>
  <section class="section dense">
    <div>
      <div class="section-head"><h2>Quality Checks</h2><span class="muted">local command results</span></div>
      <div class="list" id="qualityChecks"></div>
    </div>
    <div>
      <div class="section-head"><h2>Git Signals</h2><span class="muted">working tree context</span></div>
      <div class="list" id="gitSignals"></div>
    </div>
  </section>
  <section class="section two-col">
    <div>
      <div class="section-head"><h2>Model Efficiency</h2><span class="muted">best signal first</span></div>
      <div class="list" id="models"></div>
    </div>
    <div>
      <div class="section-head"><h2>Badges</h2><span class="muted">local criteria</span></div>
      <div class="chips" id="badges"></div>
    </div>
  </section>
  <section class="section two-col">
    <div>
      <div class="section-head"><h2>Token Usage</h2><span class="muted">observed vs scored</span></div>
      <div class="token-grid" id="tokenUsage"></div>
    </div>
    <div>
      <div class="section-head"><h2>Token Split</h2><span class="muted">by provider model</span></div>
      <div class="list" id="tokenUsageModels"></div>
    </div>
  </section>
  <section class="section">
    <div class="section-head"><h2>Provider Health</h2><span class="muted">local log detection</span></div>
    <div class="three-col" id="providers"></div>
  </section>
  <section class="section">
    <div class="section-head"><h2>Recent Scores</h2><span class="muted">changed-node sessions only</span></div>
    <div class="card table-wrap"><table class="table"><thead><tr><th>Time</th><th>Model</th><th>Score</th><th>Tokens</th><th>Changed</th><th>Why</th></tr></thead><tbody id="scoreDetails"></tbody></table></div>
  </section>
  <section class="section three-col">
    <div>
      <div class="section-head"><h2>Intent Mix</h2></div>
      <div class="list" id="intents"></div>
    </div>
    <div>
      <div class="section-head"><h2>Code Graph</h2></div>
      <div class="list" id="domains"></div>
    </div>
    <div>
      <div class="section-head"><h2>Prompting Insights</h2></div>
      <div class="list" id="suggestions"></div>
    </div>
  </section>
  <section class="section">
    <div class="section-head"><h2>Scoring Window</h2><span class="muted">latest snapshot vs current files</span></div>
    <div class="three-col" id="graphStatus"></div>
    <div class="list" id="zeroDiagnostics"></div>
  </section>
  <section class="section">
    <div class="section-head"><h2>Cognee Graph Backend</h2><span class="muted">sponsor integration</span></div>
    <div class="three-col" id="cogneeStatus"></div>
  </section>
  <div class="status section" id="status"></div>
</main>
<script>
async function load() {
  const [identity, summary, tokenUsage, productivity, scores, scoreRows, models, intents, domains, activity, heatmap, folders, graphStatus, cognee, suggestions, badges, providers] = await Promise.all([
    fetch('/api/identity').then(r => r.json()),
    fetch('/api/summary').then(r => r.json()),
    fetch('/api/token-usage').then(r => r.json()),
    fetch('/api/productivity').then(r => r.json()),
    fetch('/api/scores').then(r => r.json()),
    fetch('/api/score-details').then(r => r.json()),
    fetch('/api/models').then(r => r.json()),
    fetch('/api/intents').then(r => r.json()),
    fetch('/api/domains').then(r => r.json()),
    fetch('/api/activity').then(r => r.json()),
    fetch('/api/heatmap').then(r => r.json()),
    fetch('/api/folders').then(r => r.json()),
    fetch('/api/graph-status').then(r => r.json()),
    fetch('/api/cognee').then(r => r.json()),
    fetch('/api/suggestions').then(r => r.json()),
    fetch('/api/badges').then(r => r.json()),
    fetch('/api/providers').then(r => r.json())
  ]);
  renderIdentity(identity);
  byId('score').textContent = summary.score;
  byId('tokens').textContent = compactNumber(summary.total_tokens);
  byId('tokensFull').textContent = `${Number(summary.total_tokens || 0).toLocaleString()} scored · ${compactNumber(summary.ignored_tokens)} ignored`;
  byId('churn').textContent = summary.average_churn;
  byId('nodes').textContent = summary.nodes_shipped;
  byId('sessions').textContent = summary.scored_sessions;
  byId('scoreAverage').textContent = `avg score ${summary.average_score} · ${summary.ignored_sessions || 0} ignored`;
  byId('scoreCount').textContent = `${scores.length} point${scores.length === 1 ? '' : 's'}`;
  byId('activityCount').textContent = `${activity.length} active day${activity.length === 1 ? '' : 's'}`;
  renderScoreBars(scores);
  renderHeatmap(heatmap);
  renderFolders(folders);
  renderProductivity(productivity);
  renderQuality(productivity);
  renderModels(models);
  document.getElementById('scoreDetails').innerHTML = scoreRows.length
    ? scoreRows.map(row => `<tr><td>${escapeHtml(shortTime(row.timestamp))}</td><td>${escapeHtml(row.model)}<div class="muted">${escapeHtml(row.provider)}</div></td><td>${row.score}</td><td>${compactNumber(row.total_tokens)}</td><td>${row.weighted_delta} pts<div class="muted">${row.new_node_count} node${row.new_node_count === 1 ? '' : 's'}</div></td><td>${escapeHtml(row.explanation)}</td></tr>`).join('')
    : '<tr><td colspan="6" class="muted">No scored sessions with changed nodes yet.</td></tr>';
  document.getElementById('intents').innerHTML = intents.length
    ? intents.map(i => `<div class="item"><div><strong>${escapeHtml(i.task_type)}</strong><p>${escapeHtml(i.action)}</p></div><div class="rank">${i.count}</div></div>`).join('')
    : '<div class="card empty">No intent data yet.</div>';
  document.getElementById('domains').innerHTML = domains.length
    ? domains.map(d => `<div class="item"><div><strong>${escapeHtml(d.domain)}</strong><p>latest graph snapshot</p></div><div class="rank">${d.count}</div></div>`).join('')
    : '<div class="card empty">No graph nodes yet.</div>';
  renderGraphStatus(graphStatus);
  renderCogneeStatus(cognee);
  renderProviders(providers);
  renderTokenUsage(tokenUsage);
  document.getElementById('suggestions').innerHTML = suggestions.length
    ? suggestions.map(s => `<div class="item ${severityClass(s.severity)}"><div><strong>${escapeHtml(s.title)}</strong><p>${escapeHtml(s.body)}</p></div></div>`).join('')
    : '<div class="card empty">No suggestions yet.</div>';
  document.getElementById('badges').innerHTML = badges.length
    ? badges.map(b => `<span class="pill">${escapeHtml(b.name)}</span>`).join('')
    : '<span class="pill">No badges yet</span>';
  byId('status').textContent = `Updated ${new Date().toLocaleTimeString()}`;
}
function renderIdentity(identity) {
  if (!identity || !identity.username) {
    byId('identity').textContent = 'No account';
    return;
  }
  byId('identity').textContent = `GitHub @${identity.username}${identity.verified ? ' verified' : ''}`;
  byId('username').value = identity.username;
}
function renderScoreBars(scores) {
  const el = byId('chart');
  if (!scores.length) {
    el.innerHTML = '<div class="empty">No score history yet.</div>';
    return;
  }
  const rows = scores.slice(-40);
  const width = 100 / rows.length;
  const bars = rows.map((s, index) => {
    const score = Number(s.score || 0);
    const height = Math.max(4, Math.min(100, score));
    const klass = score === 0 ? 'zero' : score < 35 ? 'low' : '';
    return `<div class="bar ${klass}" title="score ${score}, ${compactNumber(s.total_tokens)} tokens" style="height:${height}%; left:${index * width}%; width:${Math.max(3, width - 1)}%"></div>`;
  }).join('');
  el.innerHTML = `<div class="axis"><span>100</span><span>50</span><span>0</span></div><div class="plot">${bars}</div>`;
}
function renderHeatmap(rows) {
  const el = byId('heatmap');
  if (!rows.length) {
    el.innerHTML = '<div class="empty">No activity yet</div>';
    return;
  }
  const max = Math.max(...rows.map(row => Number(row.tokens || 0)), 1);
  byId('activityCount').textContent = `${rows.length} active day${rows.length === 1 ? '' : 's'}`;
  el.innerHTML = rows.map(row => {
    const ratio = Number(row.tokens || 0) / max;
    const level = ratio > .75 ? 4 : ratio > .45 ? 3 : ratio > .15 ? 2 : ratio > 0 ? 1 : 0;
    return `<div class="heat l${level}" title="${escapeHtml(row.date)} · ${row.sessions} sessions · ${compactNumber(row.tokens)} tokens · ${row.nodes} nodes"></div>`;
  }).join('');
}
function renderFolders(rows) {
  const max = Math.max(...rows.map(row => Number(row.tokens || 0)), 1);
  byId('folders').innerHTML = rows.length
    ? rows.slice(0, 5).map(row => `<div class="mini-row"><strong>${escapeHtml(row.folder)}</strong><div class="meter"><span style="width:${Math.max(4, Number(row.tokens || 0) / max * 100)}%"></span></div><span>${compactNumber(row.tokens)}</span></div>`).join('')
    : '<div class="empty">No folder token data yet.</div>';
}
function renderModels(models) {
  byId('models').innerHTML = models.length
    ? models.map((m, index) => `<details class="card" ${index === 0 ? 'open' : ''}><summary><div><strong>${escapeHtml(m.model)}</strong><p>${escapeHtml(m.provider)} · ${m.confidence} confidence</p></div><div class="rank">#${index + 1}</div></summary><div class="details-body"><div class="mini-row"><span>Average score</span><div class="meter"><span style="width:${Math.min(100, Number(m.average_score || 0))}%"></span></div><strong>${m.average_score}</strong></div><div class="mini-row"><span>Tokens/node</span><div class="meter"><span style="width:${m.tokens_per_node === null ? 0 : 70}%"></span></div><strong>${m.tokens_per_node === null ? 'n/a' : compactNumber(m.tokens_per_node)}</strong></div><div class="mini-row"><span>Sessions</span><div></div><strong>${m.scored_sessions}</strong></div><div class="mini-row"><span>Nodes</span><div></div><strong>${m.nodes_shipped}</strong></div></div></details>`).join('')
    : '<div class="card empty">No model data yet.</div>';
}
function renderProductivity(data) {
  byId('productivityScore').textContent = data.score || 0;
  byId('productivityConfidence').textContent = `${data.confidence || 'none'} confidence`;
  const components = data.components || {};
  const weights = data.weights || {};
  byId('productivityParts').innerHTML = Object.keys(components).length
    ? Object.entries(components).map(([name, value]) => `<div class="item"><div><strong>${escapeHtml(labelize(name))}</strong><p>weight ${Math.round(Number(weights[name] || 0) * 100)}%</p></div><div class="rank">${value}</div></div>`).join('')
    : '<div class="card empty">No productivity estimate yet.</div>';
}
function renderQuality(data) {
  const quality = data.quality || {};
  const git = data.git || {};
  const checks = quality.latest || [];
  byId('qualityChecks').innerHTML = checks.length
    ? checks.slice(0, 5).map(check => `<div class="item ${check.status === 'passed' ? 'severity-success' : 'severity-warning'}"><div><strong>${escapeHtml(check.name)}</strong><p>${escapeHtml(check.command)} · ${check.duration_ms} ms</p></div><div class="rank">${escapeHtml(check.status)}</div></div>`).join('')
    : '<div class="card empty">No quality checks recorded. Run tokenops quality.</div>';
  byId('gitSignals').innerHTML = [
    ['Changed Files', git.changed_files || 0, `${git.source_files || 0} source · ${git.test_files || 0} test · ${git.doc_files || 0} docs`],
    ['Line Churn', `${git.insertions || 0}+ / ${git.deletions || 0}-`, 'working tree vs HEAD'],
    ['Recent Commits', git.commits_last_7_days || 0, 'last 7 days'],
    ['Notes', (data.notes || []).length, (data.notes || []).join(' ')]
  ].map(row => metricCard(row[0], row[1], row[2])).join('');
}
function renderGraphStatus(data) {
  const latest = data.latest_snapshot || {};
  byId('graphStatus').innerHTML = [
    metricCard('Latest Snapshot', latest.snapshot_id || 'none', latest.reason ? `${escapeHtml(latest.reason)} · ${escapeHtml(latest.created_at || '')}` : 'run tokenops snapshot before focused work'),
    metricCard('Current Graph', `${data.current_node_count || 0} nodes`, `${data.changed_node_count || 0} changed · ${data.changed_weight || 0} weighted points`),
    metricCard('Unscored Sessions', data.unscored_sessions || 0, data.unscored_sessions ? 'run tokenops score to close the window' : 'score window is closed')
  ].join('');
  const preview = (data.changed_preview || []).map(node =>
    `<div class="item"><div><strong>${escapeHtml(node.name)}</strong><p>${escapeHtml(node.change_type)} ${escapeHtml(node.node_type)} · ${escapeHtml(node.file_path)}</p></div><div class="rank">${node.weight || 0}</div></div>`
  ).join('');
  const zeros = (data.zero_score_diagnostics || []).map(row =>
    `<div class="item"><div><strong>${escapeHtml(row.model)} · ${escapeHtml(shortTime(row.timestamp))}</strong><p>${escapeHtml(row.reason)}</p></div><div class="rank">${row.score}</div></div>`
  ).join('');
  byId('zeroDiagnostics').innerHTML = preview || zeros
    ? `${preview}${zeros ? `<div class="section-head"><h2>Recent Zero Scores</h2></div>${zeros}` : ''}`
    : '<div class="card empty">No changed nodes or zero-score diagnostics to show.</div>';
}
function renderCogneeStatus(data) {
  const cloud = data.cloud || {};
  byId('cogneeStatus').innerHTML = [
    metricCard('Mode', data.mode || 'python-fallback', data.available ? 'Cognee package detected' : 'using built-in AST fallback'),
    metricCard('Available', data.available ? 'yes' : 'no', data.available ? 'Cognee normalized into TokenOps graph nodes' : 'install with pip install -e ".[cognee]"'),
    metricCard('Cloud', cloud.configured ? 'configured' : 'not configured', cloud.configured ? `push target: ${cloud.service_url || 'Cognee Cloud'}` : 'set COGNEE_SERVICE_URL + COGNEE_API_KEY'),
    metricCard('Role', 'graph + cloud', 'local scoring now, cloud publishing when configured')
  ].join('');
}
function renderProviders(rows) {
  byId('providers').innerHTML = rows.length
    ? rows.map(row => {
      const state = row.available ? 'found' : 'missing';
      const sub = `${row.matched_events || 0} matched · ${row.skipped_events || 0} skipped · ${row.files || 0} file${row.files === 1 ? '' : 's'}`;
      return metricCard(row.name, state, sub);
    }).join('')
    : '<div class="card empty">No providers configured.</div>';
}
function renderTokenUsage(data) {
  const observed = data.observed || {};
  const scored = data.scored || {};
  const rows = data.by_model || [];
  const existing = byId('tokenUsage');
  if (!existing) return;
  existing.innerHTML = [
    metricCard('Observed Tokens', compactNumber(observed.total_tokens || 0), `${observed.sessions || 0} provider session${observed.sessions === 1 ? '' : 's'}`),
    metricCard('Scored Tokens', compactNumber(scored.proven_tokens || 0), `${scored.proven_sessions || 0} sessions with graph nodes`),
    metricCard('Ignored Tokens', compactNumber(scored.ignored_tokens || 0), `${scored.ignored_sessions || 0} sessions without graph nodes`),
    metricCard('Estimated Rows', observed.estimated_sessions || 0, 'provider did not expose input/output split')
  ].join('');
  byId('tokenUsageModels').innerHTML = rows.length
    ? rows.slice(0, 6).map(row => `<div class="item"><div><strong>${escapeHtml(row.model)}</strong><p>${escapeHtml(row.provider)} · input ${compactNumber(row.input_tokens)} · output ${compactNumber(row.output_tokens)} · ${row.estimated_sessions} estimated row${row.estimated_sessions === 1 ? '' : 's'}</p></div><div class="rank">${compactNumber(row.total_tokens)}</div></div>`).join('')
    : '<div class="card empty">No token rows yet.</div>';
}
function metricCard(label, value, sub) {
  return `<div class="card metric"><div class="label">${escapeHtml(label)}</div><div class="value">${escapeHtml(value)}</div><div class="sub">${escapeHtml(sub || '')}</div></div>`;
}
function compactNumber(value) {
  const number = Number(value || 0);
  const absolute = Math.abs(number);
  for (const [suffix, threshold] of [['B', 1000000000], ['M', 1000000], ['K', 1000]]) {
    if (absolute >= threshold) {
      return `${(number / threshold).toFixed(1).replace(/\\.0$/, '')}${suffix}`;
    }
  }
  return `${Math.round(number)}`;
}
function labelize(value) {
  return String(value || '').replace(/_/g, ' ').replace(/\\b\\w/g, char => char.toUpperCase());
}
function shortTime(value) {
  if (!value) return 'unknown';
  return String(value).replace('T', ' ').slice(0, 16);
}
function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, char => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;'
  }[char]));
}
function byId(id) {
  return document.getElementById(id);
}
function severityClass(value) {
  const severity = String(value || 'info').toLowerCase();
  return ['info', 'warning', 'success', 'danger'].includes(severity) ? `severity-${severity}` : 'severity-info';
}
byId('exportForm').addEventListener('submit', async event => {
  event.preventDefault();
  const username = byId('username').value.trim() || 'developer';
  const response = await fetch(`/api/export-profile?username=${encodeURIComponent(username)}`, { method: 'POST' });
  const payload = await response.json();
  byId('status').textContent = `Profile exported: ${payload.html}`;
});
byId('openProfile').addEventListener('click', () => {
  const username = encodeURIComponent(byId('username').value.trim() || 'developer');
  window.open(`/u/${username}`, '_blank');
});
load();
</script>
</body>
</html>
"""
