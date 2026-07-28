from __future__ import annotations

import html
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .suggestions import compute_badges


def build_profile_payload(
    username: str,
    summary: dict[str, Any],
    scores: list[dict[str, Any]],
    *,
    identity: dict[str, Any] | None = None,
    graph_backend: dict[str, Any] | None = None,
    models: list[dict[str, Any]] | None = None,
    token_usage: dict[str, Any] | None = None,
    productivity: dict[str, Any] | None = None,
    folders: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    best_model = _best_model(models or [])
    return {
        "username": username,
        "identity": _public_identity(identity),
        "graph_backend": _public_graph_backend(graph_backend),
        "score": summary["score"],
        "productivity_score": (productivity or {}).get("score", 0),
        "productivity_confidence": (productivity or {}).get("confidence", "none"),
        "productivity_components": (productivity or {}).get("components", {}),
        "average_score": summary["average_score"],
        "total_tokens": summary["total_tokens"],
        "observed_total_tokens": summary.get("observed_total_tokens", summary["total_tokens"]),
        "ignored_tokens": summary.get("ignored_tokens", 0),
        "average_churn": summary["average_churn"],
        "nodes_shipped": summary["nodes_shipped"],
        "scored_sessions": summary["scored_sessions"],
        "best_model": best_model,
        "models": (models or [])[:5],
        "token_usage": token_usage or {},
        "folders": (folders or [])[:6],
        "scores": scores[-20:],
        "badges": compute_badges(summary, scores),
        "trend": _trend(scores),
    }


def export_profile(
    output_dir: Path,
    username: str,
    summary: dict[str, Any],
    scores: list[dict[str, Any]],
    *,
    identity: dict[str, Any] | None = None,
    graph_backend: dict[str, Any] | None = None,
    models: list[dict[str, Any]] | None = None,
    token_usage: dict[str, Any] | None = None,
    productivity: dict[str, Any] | None = None,
    folders: list[dict[str, Any]] | None = None,
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    payload = build_profile_payload(
        username,
        summary,
        scores,
        identity=identity,
        graph_backend=graph_backend,
        models=models,
        token_usage=token_usage,
        productivity=productivity,
        folders=folders,
    )
    json_path = output_dir / "profile.json"
    html_path = output_dir / "index.html"
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    html_path.write_text(render_profile(payload), encoding="utf-8")
    return json_path, html_path


def render_profile(profile: dict[str, Any]) -> str:
    username = html.escape(profile["username"])
    identity = profile.get("identity") if isinstance(profile.get("identity"), dict) else {}
    graph_backend = profile.get("graph_backend") if isinstance(profile.get("graph_backend"), dict) else {}
    verified = bool(identity.get("verified"))
    github_url = html.escape(str(identity.get("html_url") or f"https://github.com/{profile['username']}"))
    verification = "Verified GitHub identity" if verified else "Local profile export"
    backend_name = html.escape(str(graph_backend.get("mode") or "python-fallback"))
    cognee_state = "available" if graph_backend.get("available") else "fallback"
    cloud = graph_backend.get("cloud") if isinstance(graph_backend.get("cloud"), dict) else {}
    cloud_state = "configured" if cloud.get("configured") else "not configured"
    cloud_target = cloud.get("service_url") or "local only"
    badges = "".join(f"<li>{html.escape(badge['name'])}</li>" for badge in profile["badges"]) or "<li>No badges yet</li>"
    components = _component_bars(profile.get("productivity_components") or {})
    model_rows = _model_rows(profile.get("models") or [])
    folder_rows = _folder_rows(profile.get("folders") or [])
    score_bars = _score_bars(profile.get("scores") or [])
    heatmap = _profile_heatmap(profile.get("scores") or [])
    best_model = profile.get("best_model") or {}
    favorite_model = html.escape(str(best_model.get("model") or "Not enough data"))
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{username} - TokenOps Profile</title>
  <style>
    body {{ margin: 0; font-family: Inter, ui-sans-serif, system-ui, sans-serif; background: #f4f6f8; color: #17191c; }}
    main {{ max-width: 1080px; margin: 0 auto; padding: 30px 18px 44px; }}
    header {{ display: flex; justify-content: space-between; gap: 18px; align-items: end; border-bottom: 1px solid #d9dde3; padding-bottom: 20px; }}
    h1 {{ font-size: 36px; margin: 0 0 8px; letter-spacing: 0; }}
    h2 {{ font-size: 17px; margin: 0 0 10px; }}
    .score {{ font-size: 58px; line-height: 1; font-weight: 800; }}
    .heroScore {{ text-align: right; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin-top: 16px; }}
    .two {{ display: grid; grid-template-columns: minmax(0, 1.2fr) minmax(260px, .8fr); gap: 12px; margin-top: 16px; }}
    .metric {{ border: 1px solid #d9dde3; border-radius: 8px; padding: 16px; background: white; }}
    .label {{ color: #5c6470; font-size: 13px; }}
    .value {{ font-size: 24px; font-weight: 700; margin-top: 6px; }}
    .band {{ margin-top: 18px; border: 1px solid #d9dde3; border-radius: 8px; padding: 16px; background: white; }}
    .bars {{ display: flex; align-items: end; gap: 5px; height: 110px; border-bottom: 1px solid #d9dde3; padding-top: 8px; }}
    .bar {{ flex: 1; min-width: 8px; background: #21756e; border-radius: 4px 4px 0 0; }}
    .bar.low {{ background: #9a6a00; }}
    .calendar {{ display: grid; grid-template-columns: repeat(53, 12px); grid-auto-rows: 12px; grid-auto-flow: column; gap: 4px; overflow-x: auto; padding-bottom: 4px; }}
    .heat {{ width: 12px; height: 12px; border-radius: 3px; background: #dbe3eb; border: 1px solid #cdd7e2; }}
    .heat.h1 {{ background: #cfe4df; }}
    .heat.h2 {{ background: #89c3b8; }}
    .heat.h3 {{ background: #3f8d83; }}
    .heat.h4 {{ background: #155c55; }}
    .part {{ display: grid; grid-template-columns: 120px 1fr 42px; align-items: center; gap: 10px; margin-top: 10px; }}
    .track {{ height: 8px; background: #e7ebf1; border-radius: 999px; overflow: hidden; }}
    .fill {{ height: 100%; background: #2b66b1; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
    td {{ border-top: 1px solid #e7ebf1; padding: 9px 4px; }}
    td:last-child {{ text-align: right; font-weight: 700; }}
    ul {{ display: flex; flex-wrap: wrap; gap: 8px; padding: 0; list-style: none; }}
    li {{ border: 1px solid #bec6d0; border-radius: 999px; padding: 8px 12px; background: white; }}
    @media (max-width: 780px) {{ header, .two {{ grid-template-columns: 1fr; display: grid; }} .heroScore {{ text-align: left; }} }}
  </style>
</head>
<body>
  <main>
    <header>
      <div>
        <h1>@{username}</h1>
        <p>{html.escape(verification)} · <a href="{github_url}">GitHub</a> · verified by local TokenOps data.</p>
      </div>
      <div class="heroScore">
        <div class="label">Experimental efficiency signal</div>
        <div class="score">{profile["score"]}</div>
      </div>
    </header>
    <section class="grid">
      <div class="metric"><div class="label">Experimental workflow estimate</div><div class="value">{profile["productivity_score"]}</div><p>{html.escape(str(profile["productivity_confidence"]))} confidence</p></div>
      <div class="metric"><div class="label">Scored tokens</div><div class="value">{profile["total_tokens"]}</div></div>
      <div class="metric"><div class="label">Weighted structural changes</div><div class="value">{profile["nodes_shipped"]}</div></div>
      <div class="metric"><div class="label">Highest current model signal</div><div class="value">{favorite_model}</div></div>
      <div class="metric"><div class="label">Trend</div><div class="value">{html.escape(profile["trend"])}</div></div>
    </section>
    <section class="two">
      <div class="band">
        <h2>Efficiency Over Time</h2>
        <div class="bars">{score_bars}</div>
      </div>
      <div class="band">
        <h2>Productivity Parts</h2>
        {components}
      </div>
    </section>
    <section class="band">
      <h2>AI Coding Calendar</h2>
      <div class="calendar">{heatmap}</div>
    </section>
    <section class="two">
      <div class="band">
        <h2>Model Detail</h2>
        <table>{model_rows}</table>
      </div>
      <div class="band">
        <h2>Folder Token Use</h2>
        <table>{folder_rows}</table>
      </div>
    </section>
    <section class="band">
      <div class="label">Graph backend</div>
      <div class="value">Cognee {html.escape(cognee_state)} · {backend_name}</div>
      <p>Cognee Cloud {html.escape(cloud_state)} · {html.escape(str(cloud_target))}</p>
    </section>
    <h2>Badges</h2>
    <ul>{badges}</ul>
  </main>
</body>
</html>
"""


def _public_identity(identity: dict[str, Any] | None) -> dict[str, Any] | None:
    if not identity:
        return None
    return {
        "provider": identity.get("provider"),
        "username": identity.get("username"),
        "account_id": identity.get("account_id"),
        "name": identity.get("name") or "",
        "avatar_url": identity.get("avatar_url") or "",
        "html_url": identity.get("html_url") or "",
        "verified": bool(identity.get("verified")),
    }


def _public_graph_backend(graph_backend: dict[str, Any] | None) -> dict[str, Any] | None:
    if not graph_backend:
        return None
    public = {
        "available": bool(graph_backend.get("available")),
        "mode": graph_backend.get("mode") or "",
    }
    cloud = graph_backend.get("cloud")
    if isinstance(cloud, dict):
        public["cloud"] = {
            "configured": bool(cloud.get("configured")),
            "service_url": str(cloud.get("service_url") or ""),
            "has_api_key": bool(cloud.get("has_api_key")),
            "has_api_token": bool(cloud.get("has_api_token")),
        }
    return public


def _trend(scores: list[dict[str, Any]]) -> str:
    if len(scores) < 2:
        return "New"
    return "Improving" if scores[-1]["score"] >= scores[0]["score"] else "Needs focus"


def _best_model(models: list[dict[str, Any]]) -> dict[str, Any]:
    candidates = [model for model in models if int(model.get("nodes_shipped") or 0) > 0]
    return candidates[0] if candidates else {}


def _component_bars(components: dict[str, Any]) -> str:
    if not components:
        return "<p>No productivity components yet.</p>"
    rows = []
    for name, value in components.items():
        safe_name = html.escape(str(name).replace("_", " ").title())
        number = max(0, min(100, int(float(value or 0))))
        rows.append(
            f'<div class="part"><div class="label">{safe_name}</div><div class="track"><div class="fill" style="width:{number}%"></div></div><div>{number}</div></div>'
        )
    return "".join(rows)


def _model_rows(models: list[dict[str, Any]]) -> str:
    if not models:
        return "<tr><td>No model data yet</td><td></td></tr>"
    return "".join(
        f"<tr><td>{html.escape(str(model.get('model') or 'unknown'))}<div class=\"label\">{html.escape(str(model.get('provider') or ''))}</div></td><td>{model.get('average_score', 0)} avg · {model.get('nodes_shipped', 0)} nodes</td></tr>"
        for model in models[:5]
    )


def _folder_rows(folders: list[dict[str, Any]]) -> str:
    if not folders:
        return "<tr><td>No folder data yet</td><td></td></tr>"
    return "".join(
        f"<tr><td>{html.escape(str(folder.get('folder') or 'unknown'))}<div class=\"label\">{folder.get('sessions', 0)} sessions</div></td><td>{folder.get('tokens', 0)}</td></tr>"
        for folder in folders[:6]
    )


def _score_bars(scores: list[dict[str, Any]]) -> str:
    if not scores:
        return '<div class="label">No score history yet</div>'
    bars = []
    for row in scores[-20:]:
        score = max(4, min(100, int(row.get("score") or 0)))
        klass = "low" if score < 35 else ""
        bars.append(f'<div class="bar {klass}" title="score {score}" style="height:{score}%"></div>')
    return "".join(bars)


def _profile_heatmap(scores: list[dict[str, Any]]) -> str:
    days: dict[str, int] = {}
    latest: datetime | None = None
    for row in scores:
        date = str(row.get("timestamp") or "")[:10]
        if not date:
            continue
        try:
            parsed = datetime.fromisoformat(date)
            latest = parsed if latest is None or parsed > latest else latest
        except ValueError:
            pass
        days[date] = days.get(date, 0) + int(row.get("total_tokens") or 0)
    end = latest or datetime.now()
    start = end - timedelta(days=370)
    max_tokens = max(days.values()) if days else 1
    cells = []
    for index in range(371):
        date = (start + timedelta(days=index)).date().isoformat()
        tokens = days.get(date, 0)
        ratio = tokens / max_tokens if max_tokens else 0
        level = 4 if ratio > 0.75 else 3 if ratio > 0.45 else 2 if ratio > 0.15 else 1 if ratio > 0 else 0
        cells.append(f'<span class="heat h{level}" title="{html.escape(date)} · {tokens} tokens"></span>')
    return "".join(cells)
