import React, { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  BadgeCheck,
  BarChart3,
  BrainCircuit,
  CheckCircle2,
  ChevronDown,
  Code2,
  Cpu,
  Database,
  FolderGit2,
  Gauge,
  GitBranch,
  Layers3,
  Network,
  ShieldCheck,
  Sparkles,
  TrendingUp,
  UserRound,
  Zap,
} from "lucide-react";
import "./styles.css";

const endpoints = {
  identity: "/api/identity",
  project: "/api/project",
  summary: "/api/summary",
  tokenUsage: "/api/token-usage",
  productivity: "/api/productivity",
  scores: "/api/scores",
  details: "/api/score-details",
  models: "/api/models",
  heatmap: "/api/heatmap",
  folders: "/api/folders",
  graph: "/api/graph-status",
  cognee: "/api/cognee",
  quality: "/api/quality",
  providers: "/api/providers",
  suggestions: "/api/suggestions",
  badges: "/api/badges",
  intents: "/api/intents",
  domains: "/api/domains",
  parserHealth: "/api/parser-health",
  projects: "/api/projects",
  timeline: "/api/timeline",
};

function App() {
  const [data, setData] = useState(null);
  const [status, setStatus] = useState("Loading local metrics...");
  const [exporting, setExporting] = useState(false);

  useEffect(() => {
    let alive = true;
    Promise.all(
      Object.entries(endpoints).map(([key, url]) =>
        fetch(url)
          .then((response) => response.json())
          .then((value) => [key, value])
      )
    )
      .then((entries) => {
        if (!alive) return;
        setData(Object.fromEntries(entries));
        setStatus(`Updated ${new Date().toLocaleTimeString()}`);
      })
      .catch((error) => {
        if (!alive) return;
        setStatus(`Dashboard failed to load: ${error.message}`);
      });
    return () => {
      alive = false;
    };
  }, []);

  const username = data?.identity?.username || "developer";
  const bestModel = data?.models?.[0];
  const scoreCoverage = coverage(data?.tokenUsage);

  async function exportProfile() {
    setExporting(true);
    try {
      const response = await fetch(`/api/export-profile?username=${encodeURIComponent(username)}`, { method: "POST" });
      const payload = await response.json();
      setStatus(`Profile exported: ${payload.html}`);
    } finally {
      setExporting(false);
    }
  }

  if (!data) {
    return (
      <main className="shell">
        <div className="loading">
          <div className="loadingMark">
            <Zap size={24} />
          </div>
          <div>
            <h1>TokenOps</h1>
            <p>{status}</p>
          </div>
        </div>
      </main>
    );
  }

  return (
    <main className="shell">
      <header className="topbar">
        <div className="brand">
          <div className="brandMark">
            <Zap size={22} />
          </div>
          <div>
            <h1>TokenOps</h1>
            <p>{data.project?.name || "Local project"} · local AI coding intelligence</p>
          </div>
        </div>
        <div className="actions">
          <IdentityPill identity={data.identity} />
          <button onClick={exportProfile} disabled={exporting}>
            <BadgeCheck size={16} />
            Export
          </button>
          <button onClick={() => window.open(`/u/${encodeURIComponent(username)}`, "_blank")}>
            <UserRound size={16} />
            Profile
          </button>
        </div>
      </header>

      <section className="heroGrid">
        <HeroCard title="Observed Tokens" value={compact(data.tokenUsage.observed.total_tokens)} icon={<Database />} tone="teal" sub={`${data.tokenUsage.observed.sessions || 0} local session records`} />
        <HeroCard
          title="Exact Usage"
          value={`${data.tokenUsage.data_quality?.exact_percent || 0}%`}
          icon={<ShieldCheck />}
          tone="blue"
          sub={`${compact(data.tokenUsage.data_quality?.estimated_tokens || 0)} estimated`}
        />
        <HeroCard
          title="Attribution Coverage"
          value={`${data.graph.attribution?.coverage_percent || 0}%`}
          icon={<GitBranch />}
          tone="amber"
          sub={`${data.graph.attribution?.unattributed_changes || 0} changes unattributed`}
        />
        <HeroCard
          title="Validation"
          value={`${data.quality.passed || 0}/${data.quality.checks || 0}`}
          icon={<CheckCircle2 />}
          tone={data.quality.failed ? "red" : "teal"}
          sub="recorded checks passed"
        />
      </section>

      <section className="focusGrid">
        <Panel title="Experimental Efficiency Trend" eyebrow={`${data.scores.length} evidenced sessions`} icon={<TrendingUp />}>
          <TrendChart scores={data.scores} />
        </Panel>
        <Panel title="Token Calendar" eyebrow="53 weeks" icon={<Activity />}>
          <CalendarHeatmap rows={data.heatmap} />
        </Panel>
        <Panel title="Token Spend by Area" eyebrow="folder-wise" icon={<FolderGit2 />}>
          <FolderList rows={data.folders} />
        </Panel>
      </section>

      <section className="insightGrid">
        <Panel title="Model Signals" eyebrow={bestModel ? "current highest signal" : "not enough data"} icon={<Cpu />}>
          <ModelSpotlight models={data.models} />
        </Panel>
        <Panel title="Data Confidence" eyebrow="trust meter" icon={<ShieldCheck />}>
          <ConfidencePanel summary={data.summary} tokenUsage={data.tokenUsage} productivity={data.productivity} />
        </Panel>
        <Panel title="Change Attribution" eyebrow="unknown remains unknown" icon={<Network />}>
          <AttributionPanel attribution={data.graph.attribution} />
        </Panel>
      </section>

      <section className="productivityGrid">
        <Panel title="Experimental Estimate Parts" eyebrow="heuristic weights" icon={<BrainCircuit />}>
          <ComponentBars components={data.productivity.components} weights={data.productivity.weights} />
        </Panel>
        <Panel title="Quality" eyebrow="latest checks" icon={<CheckCircle2 />}>
          <QualityPanel quality={data.quality} git={data.productivity.git} />
        </Panel>
      </section>

      <details className="advanced">
        <summary>
          <span>
            <ChevronDown size={18} />
            Advanced diagnostics
          </span>
          <small>intent, graph internals, provider health, score diagnostics</small>
        </summary>
        <div className="advancedGrid">
          <AdvancedList title="Prompt Intent" rows={data.intents} labelKey="task_type" valueKey="count" subKey="action" />
          <AdvancedList title="Code Graph" rows={data.domains} labelKey="domain" valueKey="count" subText="latest snapshot" />
          <ProviderPanel providers={data.providers} />
          <ScoreDiagnostics details={data.details} graph={data.graph} />
        </div>
      </details>

      <footer>
        <span>{status}</span>
        <span>Local-first · no source upload · profile export is metadata only</span>
      </footer>
    </main>
  );
}

function HeroCard({ title, value, sub, icon, tone }) {
  return (
    <div className={`heroCard ${tone}`}>
      <div className="cardHead">
        <span>{title}</span>
        {React.cloneElement(icon, { size: 18 })}
      </div>
      <strong>{value}</strong>
      <p>{sub}</p>
    </div>
  );
}

function Panel({ title, eyebrow, icon, children }) {
  return (
    <section className="panel">
      <div className="panelTitle">
        <div>
          <h2>{title}</h2>
          <p>{eyebrow}</p>
        </div>
        {React.cloneElement(icon, { size: 18 })}
      </div>
      {children}
    </section>
  );
}

function IdentityPill({ identity }) {
  if (!identity?.username) return <span className="pill">No account</span>;
  return <span className="pill">GitHub @{identity.username}{identity.verified ? " verified" : ""}</span>;
}

function TrendChart({ scores }) {
  if (!scores.length) return <Empty text="No scored sessions yet" />;
  const rows = scores.slice(-30);
  const points = rows
    .map((row, index) => {
      const x = rows.length === 1 ? 50 : (index / (rows.length - 1)) * 100;
      const y = 100 - Math.max(0, Math.min(100, Number(row.score || 0)));
      return `${x},${y}`;
    })
    .join(" ");
  return (
    <div className="trendWrap">
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="trendSvg">
        <line x1="0" y1="25" x2="100" y2="25" />
        <line x1="0" y1="50" x2="100" y2="50" />
        <line x1="0" y1="75" x2="100" y2="75" />
        <polyline points={points} />
      </svg>
      <div className="trendBars">
        {rows.map((row) => (
          <span
            key={`${row.timestamp}-${row.score}`}
            title={`${shortDate(row.timestamp)} · score ${row.score} · ${compact(row.total_tokens)} tokens`}
            style={{ height: `${Math.max(6, Math.min(100, Number(row.score || 0)))}%` }}
          />
        ))}
      </div>
    </div>
  );
}

function CalendarHeatmap({ rows }) {
  const max = Math.max(...rows.map((row) => Number(row.tokens || 0)), 1);
  const weeks = [];
  for (let i = 0; i < rows.length; i += 7) weeks.push(rows.slice(i, i + 7));
  return (
    <div className="calendar">
      <div className="weekLabels">
        <span>Mon</span>
        <span>Wed</span>
        <span>Fri</span>
      </div>
      <div className="weeks">
        {weeks.map((week, weekIndex) => (
          <div className="week" key={weekIndex}>
            {week.map((day) => {
              const level = heatLevel(day.tokens, max);
              return (
                <span
                  key={day.date}
                  className={`day l${level}`}
                  title={`${day.date} · ${day.sessions} sessions · ${compact(day.tokens)} tokens · ${day.nodes} nodes`}
                />
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
}

function FolderList({ rows }) {
  if (!rows.length) return <Empty text="No folder attribution yet" />;
  const max = Math.max(...rows.map((row) => Number(row.tokens || 0)), 1);
  return (
    <div className="meterList">
      {rows.slice(0, 6).map((row) => (
        <div className="meterRow" key={row.folder}>
          <div>
            <strong>{row.folder}</strong>
            <small>{row.sessions} sessions · {row.top_model}</small>
          </div>
          <span className="meterTrack"><span style={{ width: `${Math.max(4, (row.tokens / max) * 100)}%` }} /></span>
          <b>{compact(row.tokens)}</b>
        </div>
      ))}
    </div>
  );
}

function ModelSpotlight({ models }) {
  if (!models.length) return <Empty text="No model comparison yet" />;
  const top = models[0];
  return (
    <div>
      <div className="modelHero">
        <span><Cpu size={18} /> Favorite model</span>
        <strong>{top.model}</strong>
        <p>{top.provider} · {top.confidence} confidence · {compact(top.tokens_per_node || 0)} tokens/node</p>
      </div>
      <div className="accordionList">
        {models.map((model, index) => (
          <details key={`${model.provider}-${model.model}`} open={index === 0}>
            <summary>
              <span>{model.model}</span>
              <b>#{index + 1}</b>
            </summary>
            <div className="detailGrid">
              <Metric label="Avg score" value={model.average_score} />
              <Metric label="Sessions" value={model.scored_sessions} />
              <Metric label="Nodes" value={model.nodes_shipped} />
              <Metric label="Tokens/node" value={model.tokens_per_node === null ? "n/a" : compact(model.tokens_per_node)} />
            </div>
          </details>
        ))}
      </div>
    </div>
  );
}

function ConfidencePanel({ summary, tokenUsage, productivity }) {
  const proven = tokenUsage.scored.proven_sessions || 0;
  const observed = tokenUsage.observed.sessions || 0;
  const scoreCoverage = coverage(tokenUsage);
  return (
    <div>
      <div className="coverage">
        <strong>{scoreCoverage}%</strong>
        <span>structural evidence coverage</span>
      </div>
      <div className="detailGrid">
        <Metric label="Evidenced" value={proven} />
        <Metric label="Without evidence" value={summary.ignored_sessions || 0} />
        <Metric label="Observed" value={observed} />
        <Metric label="Confidence" value={productivity.confidence} />
      </div>
      <ul className="notes">
        {(productivity.notes || []).slice(0, 3).map((note) => <li key={note}>{note}</li>)}
      </ul>
    </div>
  );
}

function CogneePanel({ cognee, graph }) {
  const cloud = cognee.cloud || {};
  return (
    <div>
      <div className="integrationHero">
        <Network size={19} />
        <div>
          <strong>{cognee.available ? "Cognee active" : "Python graph fallback"}</strong>
          <p>{graph.current_node_count || 0} graph nodes · {graph.changed_node_count || 0} changed now</p>
        </div>
      </div>
      <div className="detailGrid">
        <Metric label="Mode" value={cognee.mode || "fallback"} />
        <Metric label="Cloud" value={cloud.configured ? "configured" : "local"} />
        <Metric label="Current graph" value={graph.current_node_count || 0} />
        <Metric label="Changed" value={graph.changed_weight || 0} />
      </div>
    </div>
  );
}

function AttributionPanel({ attribution = {} }) {
  return (
    <div>
      <div className="coverage"><strong>{attribution.coverage_percent || 0}%</strong><span>attributed changes</span></div>
      <div className="detailGrid">
        <Metric label="Attributed" value={attribution.attributed_changes || 0} />
        <Metric label="Unattributed" value={attribution.unattributed_changes || 0} />
        <Metric label="Total" value={attribution.total_changes || 0} />
        <Metric label="Policy" value="no fallback" />
      </div>
    </div>
  );
}

function ComponentBars({ components, weights }) {
  return (
    <div className="componentList">
      {Object.entries(components || {}).map(([key, value]) => (
        <div className="component" key={key}>
          <div>
            <strong>{labelize(key)}</strong>
            <small>weight {Math.round(Number(weights?.[key] || 0) * 100)}%</small>
          </div>
          <span><span style={{ width: `${Math.max(3, Math.min(100, Number(value || 0)))}%` }} /></span>
          <b>{value}</b>
        </div>
      ))}
    </div>
  );
}

function QualityPanel({ quality, git }) {
  const latest = quality.latest || [];
  return (
    <div>
      {latest.length ? (
        <div className="qualityLine">
          <CheckCircle2 size={20} />
          <div>
            <strong>{latest[0].name}: {latest[0].status}</strong>
            <p>{latest[0].duration_ms} ms · {shortDate(latest[0].created_at)}</p>
          </div>
        </div>
      ) : <Empty text="Run tokenops quality to record checks" />}
      <div className="detailGrid">
        <Metric label="Changed files" value={git.changed_files || 0} />
        <Metric label="Line churn" value={`${git.insertions || 0}+/${git.deletions || 0}-`} />
        <Metric label="Tests" value={git.test_files || 0} />
        <Metric label="Commits" value={git.commits_last_7_days || 0} />
      </div>
    </div>
  );
}

function ProviderPanel({ providers }) {
  return (
    <Panel title="Provider Health" eyebrow="local logs" icon={<Layers3 />}>
      <div className="meterList">
        {providers.map((provider) => (
          <div className="providerRow" key={provider.name}>
            <strong>{provider.name}</strong>
            <span>{provider.available ? "found" : "missing"}</span>
            <small>{provider.matched_events} matched · {provider.skipped_events} skipped</small>
          </div>
        ))}
      </div>
    </Panel>
  );
}

function ScoreDiagnostics({ details, graph }) {
  return (
    <Panel title="Data Diagnostics" eyebrow="latest scored rows" icon={<Code2 />}>
      <div className="diagList">
        <Metric label="Latest snapshot" value={graph.latest_snapshot?.reason || "none"} />
        <Metric label="Changed now" value={graph.changed_node_count || 0} />
        {details.slice(0, 4).map((row) => (
          <p key={row.session_row_id}><b>{row.score}</b> · {row.model} · {row.explanation}</p>
        ))}
      </div>
    </Panel>
  );
}

function AdvancedList({ title, rows, labelKey, valueKey, subKey, subText }) {
  return (
    <Panel title={title} eyebrow={`${rows.length} rows`} icon={<BarChart3 />}>
      <div className="meterList">
        {rows.length ? rows.map((row) => (
          <div className="providerRow" key={`${row[labelKey]}-${row[valueKey]}-${row[subKey] || subText}`}>
            <strong>{row[labelKey]}</strong>
            <span>{row[valueKey]}</span>
            <small>{subKey ? row[subKey] : subText}</small>
          </div>
        )) : <Empty text="No rows yet" />}
      </div>
    </Panel>
  );
}

function Metric({ label, value }) {
  return (
    <div className="tinyMetric">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function Empty({ text }) {
  return <div className="empty">{text}</div>;
}

function compact(value) {
  const number = Number(value || 0);
  const absolute = Math.abs(number);
  for (const [suffix, threshold] of [["B", 1_000_000_000], ["M", 1_000_000], ["K", 1_000]]) {
    if (absolute >= threshold) return `${(number / threshold).toFixed(1).replace(/\\.0$/, "")}${suffix}`;
  }
  return `${Math.round(number)}`;
}

function coverage(tokenUsage) {
  const observed = Number(tokenUsage?.observed?.sessions || 0);
  const proven = Number(tokenUsage?.scored?.proven_sessions || 0);
  return observed ? Math.round((proven / observed) * 100) : 0;
}

function heatLevel(tokens, max) {
  const ratio = Number(tokens || 0) / max;
  if (ratio > 0.75) return 4;
  if (ratio > 0.45) return 3;
  if (ratio > 0.15) return 2;
  if (ratio > 0) return 1;
  return 0;
}

function labelize(value) {
  return String(value || "").replace(/_/g, " ").replace(/\b\w/g, (char) => char.toUpperCase());
}

function shortDate(value) {
  return String(value || "").replace("T", " ").slice(0, 16);
}

createRoot(document.getElementById("root")).render(<App />);
