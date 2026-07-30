import React, { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity, AlertTriangle, BarChart3, BookOpen, Check, CheckCircle2, ChevronDown,
  ChevronRight, CircleDashed, Clock3, Code2, Database, Download, Eye, FileCode2,
  Filter, FolderGit2, Gauge, GitBranch, HeartPulse, Info, Lightbulb, ListChecks,
  Menu, Moon, MoreHorizontal, Network, PanelLeftClose, RefreshCw, Search, Settings,
  ShieldCheck, Sparkles, Sun, TerminalSquare, TestTube2, Wrench, X, Zap,
} from "lucide-react";
import type {
  Confidence, EvidenceType, Insight, Metric, ProductData, Project, ProviderHealth,
  TimelineEvent, WorkUnit, WorkUnitDetail,
} from "./types";
import "./styles.css";

type Page = "overview" | "work" | "insights" | "usage" | "models" | "data-health" | "settings";
type LoadState = "loading" | "ready" | "error";

const NAV: Array<{ id: Page; label: string; icon: React.ReactNode }> = [
  { id: "overview", label: "Overview", icon: <Gauge size={18} /> },
  { id: "work", label: "Work", icon: <FolderGit2 size={18} /> },
  { id: "insights", label: "Insights", icon: <Lightbulb size={18} /> },
  { id: "usage", label: "Usage", icon: <BarChart3 size={18} /> },
  { id: "models", label: "Models", icon: <Sparkles size={18} /> },
  { id: "data-health", label: "Data Health", icon: <HeartPulse size={18} /> },
  { id: "settings", label: "Settings", icon: <Settings size={18} /> },
];

function App() {
  const [data, setData] = useState<ProductData | null>(null);
  const [loadState, setLoadState] = useState<LoadState>("loading");
  const [error, setError] = useState("");
  const [route, setRoute] = useState(readRoute());
  const [scope, setScope] = useState(localStorage.getItem("tokenops-scope") || "");
  const [period, setPeriod] = useState("7d");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [theme, setTheme] = useState(localStorage.getItem("tokenops-theme") || "system");
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    const onHash = () => setRoute(readRoute());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("tokenops-theme", theme);
  }, [theme]);

  useEffect(() => {
    const controller = new AbortController();
    setLoadState("loading");
    setError("");
    const params = new URLSearchParams({ period });
    if (scope) params.set("scope", scope);
    if (period === "custom") {
      if (!customStart || !customEnd) {
        setLoadState(data ? "ready" : "loading");
        return () => controller.abort();
      }
      params.set("start", customStart);
      params.set("end", customEnd);
    }
    fetch(`/api/v2/product?${params}`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) {
          const payload = await response.json().catch(() => ({}));
          throw new Error(payload.detail || `Request failed (${response.status})`);
        }
        return response.json();
      })
      .then((payload: ProductData) => {
        setData(payload);
        setScope(String(payload.meta.scope.id ?? ""));
        localStorage.setItem("tokenops-scope", String(payload.meta.scope.id ?? ""));
        setLoadState("ready");
      })
      .catch((reason) => {
        if (reason.name === "AbortError") return;
        setError(reason.message);
        setLoadState("error");
      });
    return () => controller.abort();
  }, [scope, period, customStart, customEnd, refreshKey]);

  const page = route.page;
  const selectedProject = data?.meta.projects.find((project) => String(project.id) === scope);

  function selectScope(nextScope: string) {
    setScope(nextScope);
    localStorage.setItem("tokenops-scope", nextScope);
  }

  if (!data && loadState === "loading") return <LoadingScreen />;
  if (!data && loadState === "error") {
    return <ErrorScreen message={error} retry={() => setRefreshKey((value) => value + 1)} />;
  }
  if (!data) return null;

  return (
    <div className="appShell">
      <a className="skipLink" href="#main-content">Skip to content</a>
      <Sidebar page={page} open={sidebarOpen} close={() => setSidebarOpen(false)} />
      <div className="appMain">
        <header className="appHeader">
          <div className="headerLeft">
            <button className="iconButton mobileMenu" onClick={() => setSidebarOpen(true)} aria-label="Open navigation">
              <Menu size={20} />
            </button>
            <ProjectSelector
              projects={data.meta.projects}
              selected={scope || String(data.meta.scope.id ?? "")}
              onChange={selectScope}
            />
          </div>
          <div className="headerMeta">
            <span className="refreshLabel">
              <RefreshCw size={14} className={loadState === "loading" ? "spin" : ""} />
              {data.meta.last_refresh ? `Refreshed ${relativeTime(data.meta.last_refresh)}` : "No refresh recorded"}
            </span>
            <ConfidenceBadge
              value={data.data_health.overall.level === "good" ? "high" : data.data_health.overall.level === "needs_improvement" ? "low" : "insufficient"}
              label={data.data_health.overall.label}
            />
            <button
              className="iconButton"
              aria-label="Toggle color theme"
              onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
            >
              {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
            </button>
          </div>
        </header>

        <main id="main-content" className="content">
          {loadState === "error" && <InlineError message={error} retry={() => setRefreshKey((value) => value + 1)} />}
          {page === "overview" && (
            <OverviewPage
              data={data}
              period={period}
              customStart={customStart}
              customEnd={customEnd}
              onPeriod={setPeriod}
              onCustomStart={setCustomStart}
              onCustomEnd={setCustomEnd}
              loading={loadState === "loading"}
            />
          )}
          {page === "work" && !route.detailId && <WorkPage data={data} />}
          {page === "work" && route.detailId && <WorkUnitDetailPage id={route.detailId} />}
          {page === "insights" && <InsightsPage insights={data.insights} />}
          {page === "usage" && <UsagePage data={data} />}
          {page === "models" && <ModelsPage data={data} />}
          {page === "data-health" && <DataHealthPage data={data} />}
          {page === "settings" && (
            <SettingsPage
              data={data}
              selectedProject={selectedProject}
              refresh={() => setRefreshKey((value) => value + 1)}
            />
          )}
        </main>
      </div>
    </div>
  );
}

function Sidebar({ page, open, close }: { page: Page; open: boolean; close: () => void }) {
  return (
    <>
      {open && <button className="sidebarBackdrop" onClick={close} aria-label="Close navigation" />}
      <aside className={`sidebar ${open ? "open" : ""}`}>
        <div className="brand">
          <span className="brandMark"><Zap size={20} /></span>
          <div><strong>TokenOps</strong><small>Local observability</small></div>
          <button className="iconButton closeSidebar" onClick={close} aria-label="Close navigation"><PanelLeftClose size={18} /></button>
        </div>
        <nav aria-label="Primary navigation">
          {NAV.map((item) => (
            <a
              key={item.id}
              href={`#${item.id}`}
              className={page === item.id ? "active" : ""}
              onClick={close}
            >
              {item.icon}<span>{item.label}</span>
            </a>
          ))}
        </nav>
        <div className="localNotice">
          <ShieldCheck size={17} />
          <div><strong>Stored locally</strong><span>No account required</span></div>
        </div>
      </aside>
    </>
  );
}

function OverviewPage({
  data, period, customStart, customEnd, onPeriod, onCustomStart, onCustomEnd, loading,
}: {
  data: ProductData;
  period: string;
  customStart: string;
  customEnd: string;
  onPeriod: (value: string) => void;
  onCustomStart: (value: string) => void;
  onCustomEnd: (value: string) => void;
  loading: boolean;
}) {
  return (
    <>
      <PageHeader
        eyebrow="Engineering outcomes"
        title="Overview"
        description="How recorded AI activity connects to completed, validated, and delivered work."
        actions={
          <PeriodSelector
            value={period}
            customStart={customStart}
            customEnd={customEnd}
            onChange={onPeriod}
            onCustomStart={onCustomStart}
            onCustomEnd={onCustomEnd}
          />
        }
      />
      <ScopeStrip data={data} />
      <NarrativeSummary data={data} />
      <section className="metricGrid" aria-label="Outcome metrics">
        {data.overview.metrics.map((metric) => <MetricCard key={metric.key} metric={metric} />)}
      </section>
      <section className="sectionBlock">
        <SectionHeading
          title="Needs attention"
          description="The most important findings supported by current evidence."
          link={{ label: "View all insights", href: "#insights" }}
        />
        {data.insights.length ? (
          <div className="attentionGrid">
            {data.insights.slice(0, 3).map((insight) => <InsightCard key={insight.id} insight={insight} compact />)}
          </div>
        ) : (
          <EmptyState
            icon={<CheckCircle2 />}
            title="Nothing urgent is supported by the evidence"
            body="TokenOps will surface validation gaps, unattributed activity, and broad work units here."
          />
        )}
      </section>
      <section className="sectionBlock">
        <SectionHeading
          title="Recent work units"
          description="The operational record connecting sessions, engineering output, validation, and delivery."
          link={{ label: "Open all work", href: "#work" }}
        />
        <WorkUnitTable rows={data.work_units.slice(0, 8)} />
      </section>
      <section className="supportGrid sectionBlock">
        <TrendPanel data={data} />
        <UsageQualityPanel data={data} />
      </section>
      <section className="sectionBlock compactHealth">
        <DataQualitySummary data={data} />
      </section>
      {loading && <div className="loadingOverlay" aria-live="polite">Refreshing selected period…</div>}
    </>
  );
}

function WorkPage({ data }: { data: ProductData }) {
  const [status, setStatus] = useState("all");
  const [validation, setValidation] = useState("all");
  const [confidence, setConfidence] = useState("all");
  const [query, setQuery] = useState("");
  const rows = useMemo(() => data.work_units.filter((unit) => {
    if (status !== "all" && unit.status !== status && unit.delivery_state !== status) return false;
    if (validation !== "all" && unit.validation.state !== validation) return false;
    if (confidence !== "all" && unit.confidence !== confidence) return false;
    const haystack = `${unit.title} ${unit.project} ${unit.category} ${unit.branch}`.toLowerCase();
    return haystack.includes(query.toLowerCase());
  }), [data.work_units, status, validation, confidence, query]);
  return (
    <>
      <PageHeader
        eyebrow="Work units"
        title="Work"
        description="Automatically grouped activity with inspectable engineering evidence and correctable outcomes."
      />
      <FilterBar>
        <label className="searchControl"><Search size={16} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search work units" /></label>
        <SelectFilter label="Status" value={status} onChange={setStatus} options={["all", "in_progress", "completed", "working_tree_only", "unknown"]} />
        <SelectFilter label="Validation" value={validation} onChange={setValidation} options={["all", "passed", "failed", "stale", "not_recorded"]} />
        <SelectFilter label="Confidence" value={confidence} onChange={setConfidence} options={["all", "high", "medium", "low"]} />
      </FilterBar>
      <div className="resultCount">{rows.length} work unit{rows.length === 1 ? "" : "s"} in this view</div>
      <WorkUnitTable rows={rows} />
    </>
  );
}

function WorkUnitDetailPage({ id }: { id: number }) {
  const [detail, setDetail] = useState<WorkUnitDetail | null>(null);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({ generated_title: "", status: "", outcome: "", reason: "" });

  function load() {
    setError("");
    fetch(`/api/v2/work-units/${id}`)
      .then(async (response) => {
        if (!response.ok) throw new Error((await response.json()).detail || "Work unit could not be loaded.");
        return response.json();
      })
      .then((payload: WorkUnitDetail) => {
        setDetail(payload);
        setForm({ generated_title: payload.title, status: payload.status, outcome: payload.outcome, reason: "" });
      })
      .catch((reason) => setError(reason.message));
  }
  useEffect(load, [id]);

  async function saveCorrection(event: React.FormEvent) {
    event.preventDefault();
    setSaving(true);
    try {
      const response = await fetch(`/api/v2/work-units/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(form),
      });
      if (!response.ok) throw new Error((await response.json()).detail || "Correction could not be saved.");
      const payload = await response.json();
      setDetail(payload.work_unit);
      setEditing(false);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Correction could not be saved.");
    } finally {
      setSaving(false);
    }
  }

  if (error && !detail) return <ErrorScreen message={error} retry={load} embedded />;
  if (!detail) return <PageSkeleton />;
  return (
    <>
      <div className="breadcrumb"><a href="#work">Work</a><ChevronRight size={14} /><span>{detail.title}</span></div>
      <PageHeader
        eyebrow={`${detail.project} · ${labelize(detail.category)}`}
        title={detail.title}
        description={detail.attribution_explanation}
        actions={<button className="primaryButton" onClick={() => setEditing(!editing)}><Wrench size={16} />Correct work unit</button>}
      />
      {error && <InlineError message={error} retry={() => setError("")} />}
      <div className="detailMeta">
        <StatusBadge value={detail.status} />
        <EvidenceBadge value={detail.attribution_state} />
        <ConfidenceBadge value={detail.confidence} />
        <span><Clock3 size={15} />{formatDuration(detail.duration_seconds)}</span>
        <span><GitBranch size={15} />{detail.branch || "Branch unknown"}</span>
        <span><Code2 size={15} />{detail.commit ? detail.commit.slice(0, 10) : "Commit unknown"}</span>
      </div>
      {editing && (
        <form className="correctionPanel" onSubmit={saveCorrection}>
          <div>
            <h2>Correct the inference</h2>
            <p>Corrections are stored as an audit record. Original sessions and provider events are not rewritten.</p>
          </div>
          <label>Title<input value={form.generated_title} onChange={(event) => setForm({ ...form, generated_title: event.target.value })} /></label>
          <label>Status<select value={form.status} onChange={(event) => setForm({ ...form, status: event.target.value })}><option value="in_progress">In progress</option><option value="completed">Completed</option><option value="unknown">Unknown</option></select></label>
          <label>Outcome<select value={form.outcome} onChange={(event) => setForm({ ...form, outcome: event.target.value })}><option value="unknown">Unknown</option><option value="completed">Completed</option><option value="committed">Committed</option><option value="merged">Merged</option><option value="reverted">Reverted</option><option value="abandoned">Abandoned</option></select></label>
          <label>Reason<input value={form.reason} onChange={(event) => setForm({ ...form, reason: event.target.value })} placeholder="Optional correction note" /></label>
          <div className="formActions"><button type="button" onClick={() => setEditing(false)}>Cancel</button><button className="primaryButton" disabled={saving}>{saving ? "Saving…" : "Save correction"}</button></div>
          <div className="unsupportedActions"><strong>Not supported yet:</strong> merge, split, and attribution reassignment. These require stable boundary-edit semantics and are not simulated.</div>
        </form>
      )}
      <section className="detailSummaryGrid">
        <SummaryBlock title="AI usage" icon={<Zap size={17} />}>
          <BigValue>{compact(detail.usage.tokens)} tokens</BigValue>
          <p>{detail.usage.sessions} sessions · {detail.usage.exact_percent}% exact</p>
          <ChipList values={detail.usage.provider_models.map((row) => `${row.provider} / ${row.model}`)} />
        </SummaryBlock>
        <SummaryBlock title="Engineering output" icon={<FileCode2 size={17} />}>
          <BigValue>{detail.output.files_modified.length ? `${detail.output.files_modified.length} modified files` : "No modified file evidence"}</BigValue>
          <p>{detail.output.structural_changes} weighted structural changes · {detail.output.files_referenced.length} referenced files</p>
          <EvidenceBadge value={detail.output.evidence_type} />
        </SummaryBlock>
        <SummaryBlock title="Validation" icon={<TestTube2 size={17} />}>
          <BigValue>{labelize(detail.validation.state)}</BigValue>
          <p>{detail.validation.checks.length ? `${detail.validation.checks.length} recorded checks` : "No associated test, lint, build, or type-check result"}</p>
          <StatusBadge value={detail.validation.state} />
        </SummaryBlock>
        <SummaryBlock title="Delivery" icon={<GitBranch size={17} />}>
          <BigValue>{labelize(detail.delivery_state)}</BigValue>
          <p>{detail.commit ? `Commit ${detail.commit.slice(0, 12)}` : "No commit or pull request is directly associated"}</p>
          <EvidenceBadge value={detail.delivery_evidence} />
        </SummaryBlock>
        <SummaryBlock title="Rework" icon={<RefreshCw size={17} />}>
          <BigValue>{detail.rework.cycles === null ? "Not measurable" : `${detail.rework.cycles} cycles`}</BigValue>
          <p>{detail.rework.repeat_scope_count} repeated-scope signals. A true cycle requires failed validation, later edits, and another validation.</p>
          <ConfidenceBadge value={detail.rework.confidence} />
        </SummaryBlock>
      </section>
      <section className="sectionBlock">
        <SectionHeading title="Evidence timeline" description="Observed events are separated from inferred boundaries and user corrections." />
        <EvidenceTimeline rows={detail.timeline} />
      </section>
      <section className="twoColumn sectionBlock">
        <Panel title="Files and structural evidence" description="Only positively attributed changes are labelled modified.">
          {detail.output.files_modified.length ? <FileList files={detail.output.files_modified} /> : <EmptyInline text="No positively attributed modified files." />}
          {!!detail.output.files_referenced.length && <details className="disclosure"><summary>Referenced files ({detail.output.files_referenced.length})</summary><FileList files={detail.output.files_referenced} /></details>}
        </Panel>
        <Panel title="Validation record" description="Passing checks can become stale when later snapshot evidence differs.">
          {detail.validation.checks.length ? detail.validation.checks.map((check) => (
            <div className="validationRow" key={check.id}>
              <StatusBadge value={check.stale ? "stale" : check.status} />
              <div><strong>{check.name}</strong><span>{check.command}</span><small>{formatDateTime(check.created_at)} · {check.duration_ms} ms</small></div>
            </div>
          )) : <EmptyInline text="No validation is associated with this work unit." />}
        </Panel>
      </section>
    </>
  );
}

function InsightsPage({ insights }: { insights: Insight[] }) {
  const [type, setType] = useState("all");
  const [confidence, setConfidence] = useState("all");
  const [visible, setVisible] = useState(insights);
  useEffect(() => setVisible(insights), [insights]);
  const rows = visible.filter((insight) => (type === "all" || insight.type === type) && (confidence === "all" || insight.confidence === confidence));
  const types = ["all", ...Array.from(new Set(insights.map((insight) => insight.type)))];
  async function updateState(insight: Insight, state: "resolved" | "dismissed") {
    if (typeof insight.id !== "number") {
      setVisible((current) => current.filter((row) => row.id !== insight.id));
      return;
    }
    const response = await fetch(`/api/v2/insights/${insight.id}/state`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ state }),
    });
    if (response.ok) setVisible((current) => current.filter((row) => row.id !== insight.id));
  }
  return (
    <>
      <PageHeader eyebrow="Evidence-backed guidance" title="Insights" description="Deterministic observations with inspectable evidence—not generic AI coaching." />
      <FilterBar>
        <SelectFilter label="Type" value={type} onChange={setType} options={types} />
        <SelectFilter label="Confidence" value={confidence} onChange={setConfidence} options={["all", "high", "medium", "low"]} />
      </FilterBar>
      {rows.length ? <div className="insightList">{rows.map((insight) => <InsightCard key={insight.id} insight={insight} onState={(state) => updateState(insight, state)} />)}</div> : (
        <EmptyState icon={<Lightbulb />} title="No insight matches these filters" body="Change the filters or collect more connected work evidence." />
      )}
    </>
  );
}

function UsagePage({ data }: { data: ProductData }) {
  const totals = data.usage.totals;
  return (
    <>
      <PageHeader eyebrow="Observed consumption" title="Usage" description="Where AI usage is recorded and how much connects to work and validation." />
      <section className="metricGrid">
        <SimpleMetric label="Observed tokens" value={compact(Number(totals.tokens))} note="Provider-reported or estimated local usage" evidence="observed" />
        <SimpleMetric label="Connected to work" value={percent(Number(totals.connected_tokens), Number(totals.tokens))} note={`${compact(Number(totals.connected_tokens))} tokens`} evidence="inferred" />
        <SimpleMetric label="Connected to validation" value={percent(Number(totals.validated_tokens), Number(totals.tokens))} note={`${compact(Number(totals.validated_tokens))} tokens`} evidence="inferred" />
        <SimpleMetric label="Estimated cost" value={totals.estimated_cost_usd === null ? "Unavailable" : `$${Number(totals.estimated_cost_usd).toFixed(2)}`} note={totals.estimated_cost_usd === null ? "Configure a blended price to estimate cost" : "Blended estimate, not a provider bill"} evidence={totals.cost_evidence as EvidenceType} />
      </section>
      <section className="threeColumn sectionBlock">
        <BreakdownPanel title="By provider" rows={data.usage.by_provider.map((row) => ({ label: row.provider, value: row.tokens }))} />
        <BreakdownPanel title="By model" rows={data.usage.by_model.map((row) => ({ label: `${row.model} · ${row.provider}`, value: row.tokens }))} />
        <BreakdownPanel title="By project" rows={data.usage.by_project.map((row) => ({ label: row.project, value: row.tokens }))} />
      </section>
      <section className="sectionBlock">
        <Panel title="Usage over the selected period" description="Daily observed tokens; token volume alone is not an outcome.">
          <DailyBars rows={data.usage.by_date} />
        </Panel>
      </section>
      <div className="noteCallout"><Info size={17} /><span>{data.usage.folder_note}</span></div>
    </>
  );
}

function ModelsPage({ data }: { data: ProductData }) {
  const [category, setCategory] = useState("all");
  const categories = ["all", ...Array.from(new Set(data.models.rows.map((row) => row.category)))];
  const rows = data.models.rows.filter((row) => category === "all" || row.category === category);
  return (
    <>
      <PageHeader eyebrow="Comparable work only" title="Models" description="Observed outcomes grouped by work category, with sample-size confidence gates." />
      <div className="narrative neutral"><Sparkles size={21} /><p>{data.models.summary}</p></div>
      <FilterBar><SelectFilter label="Work category" value={category} onChange={setCategory} options={categories} /></FilterBar>
      {rows.length ? (
        <div className="tableWrap">
          <table className="dataTable modelTable">
            <thead><tr><th>Category / model</th><th>Sample</th><th>Tokens / completed</th><th>Tokens / validated</th><th>First-pass validation</th><th>Completion</th><th>Median duration</th><th>Confidence</th></tr></thead>
            <tbody>{rows.map((row) => (
              <tr key={`${row.category}-${row.provider}-${row.model}`}>
                <td><strong>{labelize(row.category)}</strong><span>{row.model} · {row.provider}</span></td>
                <td>{row.sample_size}</td>
                <td>{nullableCompact(row.median_tokens_completed)}</td>
                <td>{nullableCompact(row.median_tokens_validated)}</td>
                <td>{nullablePercent(row.first_pass_rate)}</td>
                <td>{nullablePercent(row.completion_rate)}</td>
                <td>{formatDuration(row.median_duration_seconds)}</td>
                <td><ConfidenceBadge value={row.confidence} /></td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      ) : <EmptyState icon={<Sparkles />} title="No comparable model work yet" body="Complete at least five work units in the same category before drawing model comparisons." />}
      <div className="methodNote"><Info size={17} /><p>Model rows are observational. Task difficulty, prompt strategy, and developer context are not controlled, so TokenOps does not declare a “best” model.</p></div>
    </>
  );
}

function DataHealthPage({ data }: { data: ProductData }) {
  const health = data.data_health;
  return (
    <>
      <PageHeader eyebrow="Trust and readiness" title="Data Health" description="What TokenOps can support, what remains inferred, and what evidence is missing." />
      <div className={`healthHero ${health.overall.level}`}>
        <div><EvidenceIcon level={health.overall.level} /><div><span>Overall readiness</span><h2>{health.overall.label}</h2><p>{health.overall.explanation}</p></div></div>
        <a className="secondaryButton" href="#settings">Review setup</a>
      </div>
      <section className="threeColumn sectionBlock">
        <HealthBreakdown title="Usage provenance" rows={[
          ["Exact", health.usage.exact_percent],
          ["Estimated", health.usage.estimated_percent],
          ["Unknown", health.usage.unknown_percent],
        ]} explanation="Exact usage comes from provider totals or explicit input/output fields." />
        <HealthBreakdown title="Attribution" rows={[
          ["Direct", health.attribution.direct_percent],
          ["Likely", health.attribution.likely_percent],
          ["User corrected", health.attribution.corrected_percent],
          ["Unattributed", health.attribution.unattributed_percent],
        ]} explanation="Unknown change attribution remains unattributed; TokenOps does not use a latest-session fallback." />
        <HealthBreakdown title="Validation coverage" rows={[
          ["Current validated", health.validation.coverage_percent],
        ]} explanation={`${health.validation.current_validated || 0} of ${health.validation.work_units || 0} selected work units have current passing validation.`} />
      </section>
      <section className="sectionBlock">
        <SectionHeading title="Provider and parser health" description="Parser status, event freshness, unsupported records, and concrete setup actions." />
        {health.providers.length ? <div className="providerGrid">{health.providers.map((provider) => <ProviderHealthCard key={provider.provider} provider={provider} />)}</div> : (
          <EmptyState icon={<Network />} title="No provider-health records" body="Run tokenops collect after using Codex, Claude Code, or OpenCode in this project." />
        )}
      </section>
      <section className="twoColumn sectionBlock">
        <Panel title="Missing evidence" description="The smallest actions that improve downstream confidence.">
          {health.missing_evidence.length ? health.missing_evidence.map((row) => <ActionRow key={row.title} title={row.title} body={row.action} />) : <EmptyInline text="No critical evidence gap is detected for this period." />}
        </Panel>
        <Panel title="Methodology" description="Progressive disclosure for the calculations behind this page.">
          <Methodology />
        </Panel>
      </section>
    </>
  );
}

function SettingsPage({ data, selectedProject, refresh }: { data: ProductData; selectedProject?: Project; refresh: () => void }) {
  const [mode, setMode] = useState(data.settings.privacy_mode);
  const [retention, setRetention] = useState(data.settings.retention_days === null ? "" : String(data.settings.retention_days));
  const [message, setMessage] = useState("");
  const canEdit = data.meta.scope.type === "project" && selectedProject;
  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (!selectedProject) return;
    setMessage("Saving…");
    const response = await fetch(`/api/v2/projects/${selectedProject.id}/settings`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode, retention_days: retention === "" ? null : Number(retention) }),
    });
    const payload = await response.json();
    if (!response.ok) {
      setMessage(payload.detail || "Settings could not be saved.");
      return;
    }
    setMessage("Privacy settings saved and applied.");
    refresh();
  }
  return (
    <>
      <PageHeader eyebrow="Local configuration" title="Settings" description="Privacy, retention, validation, provider setup, export, and deletion." />
      {!canEdit && <div className="noteCallout warning"><AlertTriangle size={17} /><span>Select one project to change project-level settings.</span></div>}
      <section className="settingsGrid sectionBlock">
        <Panel title="Privacy and storage" description="Plain-language controls for what TokenOps keeps on this device.">
          <form className="settingsForm" onSubmit={save}>
            <label>Privacy mode<select value={mode} onChange={(event) => setMode(event.target.value)} disabled={!canEdit}><option value="local_full">Local full context</option><option value="strict_metadata">Strict metadata</option></select><small>Strict metadata redacts stored prompts and raw payload content.</small></label>
            <label>Raw-event retention<input type="number" min="0" value={retention} onChange={(event) => setRetention(event.target.value)} disabled={!canEdit} placeholder="Unlimited" /><small>Days to retain raw provider events. Empty means unlimited.</small></label>
            <button className="primaryButton" disabled={!canEdit}>Save privacy settings</button>
            {message && <p className="formMessage" aria-live="polite">{message}</p>}
          </form>
        </Panel>
        <Panel title="What is stored" description="TokenOps Local does not require a cloud account.">
          <DefinitionList rows={[
            ["Prompt text", data.settings.prompt_storage],
            ["Source code", data.settings.source_storage],
            ["Network behavior", data.settings.network],
            ["Retention", data.settings.retention_days === null ? "Unlimited until you change it" : `${data.settings.retention_days} days`],
          ]} />
        </Panel>
        <Panel title="Validation commands" description="Validation becomes useful only after a command is recorded against work evidence.">
          {data.settings.validation_commands?.length ? <FileList files={data.settings.validation_commands} /> : <EmptyInline text={'No saved commands. Run tokenops quality --cmd "<your test command>".'} />}
        </Panel>
        <Panel title="Export and deletion" description="Data ownership remains local and explicit.">
          <div className="settingsActions">
            <a className="secondaryButton" href={selectedProject ? `/api/v2/projects/${selectedProject.id}/export` : "#settings"} download><Download size={16} />Export project JSON</a>
            <div className="dangerZone"><strong>Delete local data</strong><p>Use <code>tokenops data delete PROJECT</code>. The CLI requires an explicit project identifier and keeps destructive actions visible.</p></div>
          </div>
        </Panel>
      </section>
    </>
  );
}

function NarrativeSummary({ data }: { data: ProductData }) {
  const weak = data.overview.readiness === "insufficient" || data.overview.readiness === "collecting";
  return (
    <section className={`narrative ${weak ? "warning" : "positive"}`}>
      <span className="narrativeIcon">{weak ? <CircleDashed size={23} /> : <CheckCircle2 size={23} />}</span>
      <div><span className="overline">What the evidence supports</span><p>{data.overview.narrative}</p><a href="#work">Inspect supporting work units <ChevronRight size={14} /></a></div>
    </section>
  );
}

function ScopeStrip({ data }: { data: ProductData }) {
  return (
    <div className="scopeStrip">
      <span><FolderGit2 size={15} />{data.meta.scope.label}</span>
      <span><Clock3 size={15} />{data.meta.period.label}</span>
      <span>Compare: {data.meta.period.comparison_start}–{data.meta.period.comparison_end}</span>
      <span><ShieldCheck size={15} />{data.data_health.overall.label}</span>
    </div>
  );
}

function MetricCard({ metric }: { metric: Metric }) {
  return (
    <a className={`metricCard ${metric.available ? "" : "unavailable"}`} href={metric.key === "validated" ? "#work" : metric.key === "tokens_per_validated" ? "#usage" : "#work"}>
      <div className="metricTop"><span>{metric.label}</span><ExplanationPopover metric={metric} /></div>
      <strong>{metric.available ? metric.value : metric.empty_message}</strong>
      <p>{metric.definition}</p>
      <div className="metricFooter"><EvidenceBadge value={metric.evidence_type} /><ConfidenceBadge value={metric.confidence} /><ChevronRight size={16} /></div>
    </a>
  );
}

function WorkUnitTable({ rows }: { rows: WorkUnit[] }) {
  if (!rows.length) return <EmptyState icon={<FolderGit2 />} title="No work units in this view" body="Collect supported AI activity or broaden the selected period." action={{ label: "Review Data Health", href: "#data-health" }} />;
  return (
    <div className="tableWrap">
      <table className="dataTable workTable">
        <thead><tr><th>Work unit</th><th>Status</th><th>Duration</th><th>AI usage</th><th>Engineering output</th><th>Validation</th><th>Rework</th><th>Delivery</th><th>Confidence</th><th><span className="srOnly">Open</span></th></tr></thead>
        <tbody>{rows.map((unit) => <WorkUnitRow key={unit.id} unit={unit} />)}</tbody>
      </table>
    </div>
  );
}

function WorkUnitRow({ unit }: { unit: WorkUnit }) {
  return (
    <tr>
      <td><a className="workTitle" href={`#work/${unit.id}`}><strong>{unit.title}</strong><span>{unit.project} · {labelize(unit.category)}</span></a></td>
      <td><StatusBadge value={unit.status} /></td>
      <td>{formatDuration(unit.duration_seconds)}</td>
      <td><strong>{compact(unit.usage.tokens)}</strong><span>{unit.usage.sessions} sessions</span></td>
      <td>{unit.output.files_modified.length ? <><strong>{unit.output.files_modified.length} files</strong><span>{unit.output.structural_changes} structural weight</span></> : <span className="unknownValue">No modified-file evidence</span>}</td>
      <td><StatusBadge value={unit.validation.state} /></td>
      <td>{unit.rework.cycles === null ? <span className="unknownValue">Not measurable</span> : `${unit.rework.cycles} cycles`}</td>
      <td><StatusBadge value={unit.delivery_state} /></td>
      <td><ConfidenceBadge value={unit.confidence} /></td>
      <td><a className="rowOpen" href={`#work/${unit.id}`} aria-label={`Open ${unit.title}`}><ChevronRight size={17} /></a></td>
    </tr>
  );
}

function InsightCard({ insight, compact: compactView = false, onState }: { insight: Insight; compact?: boolean; onState?: (state: "resolved" | "dismissed") => void }) {
  return (
    <article className={`insightCard ${compactView ? "compact" : ""}`}>
      <div className="insightHeader"><span className="insightIcon"><AlertTriangle size={17} /></span><div><span>{labelize(insight.type)}</span><h3>{insight.title}</h3></div><ConfidenceBadge value={insight.confidence} /></div>
      <p><strong>What happened:</strong> {insight.observation}</p>
      {!compactView && <p><strong>Why it may matter:</strong> {insight.why_it_matters}</p>}
      <div className="recommendation"><Lightbulb size={16} /><p><strong>Recommended action</strong>{insight.recommendation}</p></div>
      <div className="insightFooter">
        <EvidenceBadge value={insight.evidence_type} />
        {onState && <div className="insightActions"><button onClick={() => onState("resolved")}><Check size={14} />Resolve</button><button onClick={() => onState("dismissed")}><X size={14} />Dismiss</button></div>}
        {insight.affected_work_units.length ? <a href={`#work/${insight.affected_work_units[0].id}`}>View {insight.affected_work_units.length} work unit{insight.affected_work_units.length === 1 ? "" : "s"} <ChevronRight size={14} /></a> : <a href={`#${insight.destination}`}>Inspect evidence <ChevronRight size={14} /></a>}
      </div>
    </article>
  );
}

function DataQualitySummary({ data }: { data: ProductData }) {
  const health = data.data_health;
  return (
    <div className="dataQualitySummary">
      <div className="qualityIntro"><EvidenceIcon level={health.overall.level} /><div><span>Data quality</span><h2>{health.overall.label}</h2><p>{health.overall.explanation}</p></div></div>
      <div className="qualityStat"><span>Usage</span><strong>{health.usage.exact_percent}% exact</strong><small>{health.usage.estimated_percent}% estimated · {health.usage.unknown_percent}% unknown</small></div>
      <div className="qualityStat"><span>Attribution</span><strong>{health.attribution.direct_percent}% direct</strong><small>{health.attribution.likely_percent}% likely · {health.attribution.unattributed_percent}% unattributed</small></div>
      <div className="qualityStat"><span>Validation</span><strong>{health.validation.current_validated} of {health.validation.work_units}</strong><small>work units currently validated</small></div>
      <a className="secondaryButton" href="#data-health">Improve data quality</a>
    </div>
  );
}

function TrendPanel({ data }: { data: ProductData }) {
  const byDate = new Map<string, { completed: number; validated: number }>();
  data.work_units.forEach((unit) => {
    const key = unit.ended_at.slice(0, 10);
    const row = byDate.get(key) || { completed: 0, validated: 0 };
    if (unit.completed) row.completed += 1;
    if (unit.validation.current_passed) row.validated += 1;
    byDate.set(key, row);
  });
  const rows = Array.from(byDate.entries()).sort(([a], [b]) => a.localeCompare(b));
  return (
    <Panel title="Completed and validated work" description="Counts of work units by observed end date.">
      {rows.length ? <MiniBars rows={rows.map(([label, row]) => ({ label, primary: row.completed, secondary: row.validated }))} /> : <EmptyInline text="No completed or validated work is available for this period." />}
      <p className="interpretation">Validation is shown separately because completion does not establish correctness.</p>
    </Panel>
  );
}

function UsageQualityPanel({ data }: { data: ProductData }) {
  const usage = data.data_health.usage;
  return (
    <Panel title="Exact, estimated, and unknown usage" description="Token provenance, not a performance score.">
      <StackedBar rows={[
        { label: "Exact", value: usage.exact_percent, tone: "positive" },
        { label: "Estimated", value: usage.estimated_percent, tone: "estimated" },
        { label: "Unknown", value: usage.unknown_percent, tone: "unknown" },
      ]} />
      <p className="interpretation">Use outcome comparisons cautiously when exact usage coverage is low.</p>
    </Panel>
  );
}

function ProjectSelector({ projects, selected, onChange }: { projects: Project[]; selected: string; onChange: (value: string) => void }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const current = selected === "all" ? null : projects.find((project) => String(project.id) === selected);
  const filtered = projects.filter((project) => `${project.name} ${project.root_path}`.toLowerCase().includes(query.toLowerCase()));
  return (
    <div className="projectSelector">
      <button className="projectButton" onClick={() => setOpen(!open)} aria-expanded={open}>
        <FolderGit2 size={18} /><span><small>Scope</small><strong>{selected === "all" ? "All projects" : current?.name || "Current project"}</strong></span><ChevronDown size={16} />
      </button>
      {open && (
        <>
          <button className="popoverBackdrop" onClick={() => setOpen(false)} aria-label="Close project selector" />
          <div className="projectPopover">
            <label className="searchControl"><Search size={15} /><input autoFocus value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search projects" /></label>
            <button className={selected === "all" ? "selected" : ""} onClick={() => { onChange("all"); setOpen(false); }}><Database size={16} /><span><strong>All projects</strong><small>Aggregate local scope</small></span>{selected === "all" && <Check size={16} />}</button>
            <div className="projectListLabel">Recent projects</div>
            {filtered.map((project) => (
              <button key={project.id} className={selected === String(project.id) ? "selected" : ""} onClick={() => { onChange(String(project.id)); setOpen(false); }}>
                <FolderGit2 size={16} /><span><strong>{project.name}</strong><small>{project.root_path}</small></span>{selected === String(project.id) && <Check size={16} />}
              </button>
            ))}
            {!filtered.length && <div className="emptySearch">No matching project</div>}
          </div>
        </>
      )}
    </div>
  );
}

function PeriodSelector({ value, customStart, customEnd, onChange, onCustomStart, onCustomEnd }: { value: string; customStart: string; customEnd: string; onChange: (value: string) => void; onCustomStart: (value: string) => void; onCustomEnd: (value: string) => void }) {
  return (
    <div className="periodControls">
      <div className="segmented" role="group" aria-label="Date range">
        {[["today", "Today"], ["7d", "7 days"], ["30d", "30 days"], ["month", "Month"], ["custom", "Custom"]].map(([key, label]) => <button key={key} className={value === key ? "active" : ""} onClick={() => onChange(key)}>{label}</button>)}
      </div>
      {value === "custom" && <div className="customDates"><label>From<input type="date" value={customStart} onChange={(event) => onCustomStart(event.target.value)} /></label><label>To<input type="date" value={customEnd} onChange={(event) => onCustomEnd(event.target.value)} /></label></div>}
    </div>
  );
}

function PageHeader({ eyebrow, title, description, actions }: { eyebrow: string; title: string; description: string; actions?: React.ReactNode }) {
  return <div className="pageHeader"><div><span className="overline">{eyebrow}</span><h1>{title}</h1><p>{description}</p></div>{actions && <div>{actions}</div>}</div>;
}

function SectionHeading({ title, description, link }: { title: string; description: string; link?: { label: string; href: string } }) {
  return <div className="sectionHeading"><div><h2>{title}</h2><p>{description}</p></div>{link && <a href={link.href}>{link.label}<ChevronRight size={15} /></a>}</div>;
}

function Panel({ title, description, children }: { title: string; description?: string; children: React.ReactNode }) {
  return <section className="panel"><div className="panelHeading"><h2>{title}</h2>{description && <p>{description}</p>}</div>{children}</section>;
}

function FilterBar({ children }: { children: React.ReactNode }) {
  return <div className="filterBar"><span className="filterIcon"><Filter size={16} /></span>{children}</div>;
}

function SelectFilter({ label, value, onChange, options }: { label: string; value: string; onChange: (value: string) => void; options: string[] }) {
  return <label className="selectControl"><span>{label}</span><select value={value} onChange={(event) => onChange(event.target.value)}>{options.map((option) => <option key={option} value={option}>{labelize(option)}</option>)}</select></label>;
}

function SummaryBlock({ title, icon, children }: { title: string; icon: React.ReactNode; children: React.ReactNode }) {
  return <section className="summaryBlock"><div className="summaryTitle">{icon}<span>{title}</span></div>{children}</section>;
}

function BigValue({ children }: { children: React.ReactNode }) {
  return <strong className="bigValue">{children}</strong>;
}

function StatusBadge({ value }: { value: string }) {
  const normalized = value || "unknown";
  const tone = ["passed", "completed", "committed", "merged", "healthy"].includes(normalized) ? "positive" : ["failed", "broken", "reverted"].includes(normalized) ? "danger" : ["stale", "warning", "delayed", "not_recorded", "working_tree_only"].includes(normalized) ? "warning" : "neutral";
  return <span className={`badge status ${tone}`}><span aria-hidden="true" />{labelize(normalized)}</span>;
}

function ConfidenceBadge({ value, label }: { value: Confidence | string; label?: string }) {
  const normalized = value || "insufficient";
  return <span className={`badge confidence ${normalized}`}>{label || `${labelize(normalized)} confidence`}</span>;
}

function EvidenceBadge({ value }: { value: EvidenceType | string }) {
  return <span className={`badge evidence ${value || "unavailable"}`}>{labelize(value || "unavailable")}</span>;
}

function ExplanationPopover({ metric }: { metric: Metric }) {
  return (
    <span className="explanation">
      <button aria-label={`Explain ${metric.label}`} onClick={(event) => event.preventDefault()}><Info size={15} /></button>
      <span role="tooltip"><strong>What this is</strong>{metric.definition}<strong>Evidence</strong>{labelize(metric.evidence_type)} · {labelize(metric.confidence)} confidence<strong>Missing evidence</strong>{metric.available ? "Open supporting work units to inspect the underlying records." : metric.empty_message}</span>
    </span>
  );
}

function EvidenceTimeline({ rows }: { rows: TimelineEvent[] }) {
  if (!rows.length) return <EmptyInline text="No timeline evidence is available." />;
  return <ol className="timeline">{rows.map((row, index) => <li key={`${row.timestamp}-${row.type}-${index}`}><time>{formatTime(row.timestamp)}</time><span className="timelineDot" /><div><div><strong>{row.title}</strong><EvidenceBadge value={row.evidence_type} /></div><p>{row.detail}</p></div></li>)}</ol>;
}

function ProviderHealthCard({ provider }: { provider: ProviderHealth }) {
  return <article className="providerCard"><div className="providerHeader"><div><span>{provider.provider}</span><StatusBadge value={provider.status} /></div><Network size={18} /></div><p>{provider.explanation}</p><dl><div><dt>Parser</dt><dd>{provider.parser_version}</dd></div><div><dt>Processed</dt><dd>{provider.processed}</dd></div><div><dt>Skipped</dt><dd>{provider.skipped}</dd></div><div><dt>Unknown</dt><dd>{provider.unknown}</dd></div><div><dt>Last event</dt><dd>{provider.last_event ? relativeTime(provider.last_event) : "Never"}</dd></div></dl><div className="providerAction"><Wrench size={15} />{provider.action}</div></article>;
}

function HealthBreakdown({ title, rows, explanation }: { title: string; rows: Array<[string, number]>; explanation: string }) {
  return <Panel title={title} description={explanation}><div className="healthRows">{rows.map(([label, value]) => <div key={label}><span>{label}</span><strong>{value}%</strong><div className="healthTrack"><span style={{ width: `${value}%` }} /></div></div>)}</div></Panel>;
}

function BreakdownPanel({ title, rows }: { title: string; rows: Array<{ label: string; value: number }> }) {
  const max = Math.max(...rows.map((row) => row.value), 1);
  return <Panel title={title}>{rows.length ? <div className="breakdownRows">{rows.slice(0, 8).map((row) => <div key={row.label}><div><strong>{row.label}</strong><span>{compact(row.value)}</span></div><div><span style={{ width: `${row.value / max * 100}%` }} /></div></div>)}</div> : <EmptyInline text="No usage rows for this period." />}</Panel>;
}

function SimpleMetric({ label, value, note, evidence }: { label: string; value: string; note: string; evidence: EvidenceType }) {
  return <div className="simpleMetric"><span>{label}</span><strong>{value}</strong><p>{note}</p><EvidenceBadge value={evidence} /></div>;
}

function DailyBars({ rows }: { rows: Array<{ date: string; tokens: number }> }) {
  if (!rows.length) return <EmptyInline text="No daily usage is available." />;
  const max = Math.max(...rows.map((row) => row.tokens), 1);
  return <div className="dailyBars" role="img" aria-label="Daily observed token usage">{rows.map((row) => <div key={row.date} title={`${row.date}: ${row.tokens} tokens`}><span style={{ height: `${Math.max(4, row.tokens / max * 100)}%` }} /><small>{row.date.slice(5)}</small></div>)}</div>;
}

function MiniBars({ rows }: { rows: Array<{ label: string; primary: number; secondary: number }> }) {
  const max = Math.max(...rows.flatMap((row) => [row.primary, row.secondary]), 1);
  return <div className="miniBars">{rows.map((row) => <div key={row.label}><div><span className="primary" style={{ height: `${row.primary / max * 100}%` }} /><span className="secondary" style={{ height: `${row.secondary / max * 100}%` }} /></div><small>{row.label.slice(5)}</small></div>)}</div>;
}

function StackedBar({ rows }: { rows: Array<{ label: string; value: number; tone: string }> }) {
  return <div><div className="stackedBar">{rows.map((row) => <span key={row.label} className={row.tone} style={{ width: `${row.value}%` }} title={`${row.label}: ${row.value}%`} />)}</div><div className="stackLegend">{rows.map((row) => <span key={row.label}><i className={row.tone} />{row.label}<strong>{row.value}%</strong></span>)}</div></div>;
}

function ActionRow({ title, body }: { title: string; body: string }) {
  return <div className="actionRow"><span><Wrench size={16} /></span><div><strong>{title}</strong><p>{body}</p></div></div>;
}

function DefinitionList({ rows }: { rows: Array<[string, string]> }) {
  return <dl className="definitionList">{rows.map(([term, definition]) => <div key={term}><dt>{term}</dt><dd>{definition}</dd></div>)}</dl>;
}

function Methodology() {
  return <div className="methodology"><details><summary>Usage provenance</summary><p>Exact usage is provider-reported or calculated from explicit input/output fields. Tokenizer and word estimates remain estimated.</p></details><details><summary>Attribution states</summary><p>Direct uses strong provider-session or high-confidence file evidence. Likely uses weaker positive evidence. User-corrected values are audit-recorded. Missing matches remain unattributed.</p></details><details><summary>Validated work</summary><p>A work unit is validated only when an associated, non-stale recorded check currently passes.</p></details><details><summary>Model confidence</summary><p>Fewer than 5 comparable units is insufficient; 5–9 low; 10–24 medium; 25 or more high.</p></details><a href="/manual">Read full methodology</a></div>;
}

function ChipList({ values }: { values: string[] }) {
  return <div className="chipList">{values.length ? values.map((value) => <span key={value}>{value}</span>) : <span>Unknown</span>}</div>;
}

function FileList({ files }: { files: string[] }) {
  return <ul className="fileList">{files.map((file) => <li key={file}><FileCode2 size={15} /><code>{file}</code></li>)}</ul>;
}

function EvidenceIcon({ level }: { level: string }) {
  return <span className={`evidenceIcon ${level}`}>{level === "good" ? <CheckCircle2 /> : level === "needs_improvement" ? <AlertTriangle /> : <CircleDashed />}</span>;
}

function EmptyState({ icon, title, body, action }: { icon: React.ReactNode; title: string; body: string; action?: { label: string; href: string } }) {
  return <div className="emptyState"><span>{icon}</span><h3>{title}</h3><p>{body}</p>{action && <a className="secondaryButton" href={action.href}>{action.label}</a>}</div>;
}

function EmptyInline({ text }: { text: string }) {
  return <div className="emptyInline"><CircleDashed size={17} />{text}</div>;
}

function LoadingScreen() {
  return <div className="centerScreen"><span className="brandMark"><Zap size={22} /></span><div><h1>Loading TokenOps</h1><p>Connecting local activity to engineering outcomes…</p></div></div>;
}

function PageSkeleton() {
  return <div className="skeletonPage" aria-label="Loading work unit"><div /><div /><section><span /><span /><span /><span /></section><div /></div>;
}

function ErrorScreen({ message, retry, embedded = false }: { message: string; retry: () => void; embedded?: boolean }) {
  return <div className={embedded ? "embeddedError" : "centerScreen errorScreen"}><AlertTriangle size={24} /><div><h2>TokenOps could not load this view</h2><p>{message}</p><button onClick={retry}><RefreshCw size={16} />Try again</button></div></div>;
}

function InlineError({ message, retry }: { message: string; retry: () => void }) {
  return <div className="inlineError" role="alert"><AlertTriangle size={17} /><span>{message}</span><button onClick={retry}>Retry</button></div>;
}

function readRoute(): { page: Page; detailId?: number } {
  const value = window.location.hash.replace(/^#\/?/, "") || "overview";
  const [pageValue, id] = value.split("/");
  const page = NAV.some((item) => item.id === pageValue) ? pageValue as Page : "overview";
  return { page, detailId: page === "work" && id && /^\d+$/.test(id) ? Number(id) : undefined };
}

function formatDuration(seconds: number | null): string {
  if (seconds === null) return "Unknown";
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.round(seconds / 60)}m`;
  if (seconds < 86_400) return `${(seconds / 3600).toFixed(seconds < 7200 ? 1 : 0)}h`;
  return `${(seconds / 86_400).toFixed(1)}d`;
}

function formatDateTime(value: string): string {
  if (!value) return "Unknown";
  const parsed = new Date(value);
  return Number.isNaN(parsed.valueOf()) ? value : parsed.toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
}

function formatTime(value: string): string {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.valueOf()) ? value.slice(11, 16) : parsed.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function relativeTime(value: string): string {
  const timestamp = new Date(value).valueOf();
  if (Number.isNaN(timestamp)) return value;
  const seconds = Math.round((Date.now() - timestamp) / 1000);
  if (seconds < 60) return "just now";
  if (seconds < 3600) return `${Math.round(seconds / 60)}m ago`;
  if (seconds < 86_400) return `${Math.round(seconds / 3600)}h ago`;
  return `${Math.round(seconds / 86_400)}d ago`;
}

function compact(value: number): string {
  const absolute = Math.abs(value);
  for (const [suffix, threshold] of [["B", 1e9], ["M", 1e6], ["K", 1e3]] as const) {
    if (absolute >= threshold) return `${(value / threshold).toFixed(1).replace(/\.0$/, "")}${suffix}`;
  }
  return String(Math.round(value));
}

function nullableCompact(value: number | null): string {
  return value === null ? "Not enough data" : compact(value);
}

function nullablePercent(value: number | null): string {
  return value === null ? "Not enough data" : `${value}%`;
}

function percent(value: number, total: number): string {
  return total ? `${Math.round(value / total * 100)}%` : "Unavailable";
}

function labelize(value: string): string {
  return String(value || "unknown").replace(/_/g, " ").replace(/\b\w/g, (character) => character.toUpperCase());
}

createRoot(document.getElementById("root")!).render(<App />);
